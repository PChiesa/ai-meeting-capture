"""Speech-to-text transcription with configurable engine routing.

Supports three engines:
  A) whisper-medium   — local CPU, fastest local option
  B) whisper-turbo    — local CPU, best local accuracy (large-v3-turbo)
  C) scribe           — ElevenLabs Scribe v2 cloud API, best overall
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_meeting_capture.config import AppConfig, WhisperConfig

log = logging.getLogger(__name__)

# Cache loaded Whisper models to avoid reloading from disk on every call.
_whisper_cache: dict[str, Any] = {}


@dataclass
class TranscriptResult:
    """Unified result from any transcription engine."""

    engine: str
    full_text: str
    language: str | None = None
    segments: list[dict[str, Any]] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)
    audio_events: list[dict[str, Any]] = field(default_factory=list)
    word_count: int = 0
    duration_seconds: float = 0.0

    def to_db_row(self) -> dict[str, Any]:
        """Return a dict suitable for INSERT into the transcripts table."""
        return {
            "engine": self.engine,
            "language": self.language,
            "full_text": self.full_text,
            "segments_json": json.dumps(self.segments) if self.segments else None,
            "speakers_json": json.dumps(self.speakers) if self.speakers else None,
            "audio_events_json": json.dumps(self.audio_events) if self.audio_events else None,
            "word_count": self.word_count or len(self.full_text.split()),
            "duration_seconds": self.duration_seconds,
        }


def _get_whisper_model(model: str, wcfg: WhisperConfig) -> Any:
    """Return a cached WhisperModel instance, loading from disk only once per model."""
    cache_key = f"{model}:{wcfg.compute_type}:{wcfg.cpu_threads}"
    if cache_key not in _whisper_cache:
        from faster_whisper import WhisperModel

        _whisper_cache[cache_key] = WhisperModel(
            model,
            device="cpu",
            compute_type=wcfg.compute_type,
            cpu_threads=wcfg.cpu_threads,
        )
    return _whisper_cache[cache_key]


def transcribe_with_whisper(
    audio_path: str, model: str, config: AppConfig
) -> TranscriptResult:
    """Transcribe audio using faster-whisper (local CPU).

    Args:
        audio_path: Path to the audio file (WAV, MP3, etc.).
        model: Whisper model name — "medium" or "large-v3-turbo".
        config: Application config (reads whisper settings).
    """
    wcfg = config.transcription.whisper
    log.info("Transcribing with faster-whisper model=%s: %s", model, audio_path)

    whisper = _get_whisper_model(model, wcfg)

    segments_iter, info = whisper.transcribe(
        audio_path,
        language=None,  # auto-detect
        beam_size=1,  # greedy — faster on CPU
        vad_filter=wcfg.vad_filter,
        vad_parameters={"min_silence_duration_ms": wcfg.vad_min_silence_ms},
    )

    segments: list[dict[str, Any]] = []
    text_parts: list[str] = []

    for seg in segments_iter:
        segments.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text.strip(),
        })
        text_parts.append(seg.text.strip())

    full_text = " ".join(text_parts)
    duration = segments[-1]["end"] if segments else 0.0

    return TranscriptResult(
        engine=f"whisper-{model}",
        full_text=full_text,
        language=info.language if info else None,
        segments=segments,
        word_count=len(full_text.split()),
        duration_seconds=duration,
    )


async def transcribe_with_scribe(audio_path: str, config: AppConfig) -> TranscriptResult:
    """Transcribe audio using ElevenLabs Scribe v2 cloud API.

    Provides the best accuracy, speaker diarization, and code-switching support.
    """
    import httpx

    scribe_cfg = config.transcription.scribe
    log.info("Transcribing with ElevenLabs Scribe: %s", audio_path)

    data: dict[str, Any] = {
        "model_id": "scribe_v2",
        "tag_audio_events": "true",
        "diarize": "true",
        "timestamps_granularity": "word",
    }

    if scribe_cfg.keyterms:
        data["keyterms"] = json.dumps(scribe_cfg.keyterms[:100])

    async with httpx.AsyncClient(timeout=300) as client:
        with open(audio_path, "rb") as f:
            response = await client.post(
                "https://api.elevenlabs.io/v1/speech-to-text",
                headers={"xi-api-key": scribe_cfg.api_key},
                files={"audio": (Path(audio_path).name, f)},
                data=data,
            )
        response.raise_for_status()

    result = response.json()

    # Build segments from words grouped by speaker
    segments: list[dict[str, Any]] = []
    speakers: list[str] = []
    if "words" in result:
        current_speaker = None
        current_segment: dict[str, Any] = {}
        for word in result["words"]:
            speaker = word.get("speaker_id", "unknown")
            if speaker != current_speaker:
                if current_segment:
                    segments.append(current_segment)
                current_speaker = speaker
                if speaker not in speakers:
                    speakers.append(speaker)
                current_segment = {
                    "speaker": speaker,
                    "start": word.get("start", 0),
                    "end": word.get("end", 0),
                    "text": word.get("text", ""),
                }
            else:
                current_segment["end"] = word.get("end", 0)
                current_segment["text"] += word.get("text", "")
        if current_segment:
            segments.append(current_segment)

    full_text = result.get("text", "")
    duration = segments[-1]["end"] if segments else 0.0

    return TranscriptResult(
        engine="scribe",
        full_text=full_text,
        language=result.get("language_code"),
        segments=segments,
        speakers=speakers,
        audio_events=result.get("audio_events", []),
        word_count=len(full_text.split()),
        duration_seconds=duration,
    )


async def transcribe_meeting(audio_path: str, config: AppConfig) -> TranscriptResult:
    """Route transcription to the configured engine, with fallback.

    Engine selection order:
    1. config.transcription.default (user's preferred engine)
    2. config.transcription.fallback (if the primary fails)
    """
    engine = config.transcription.default

    try:
        if engine == "scribe":
            return await transcribe_with_scribe(audio_path, config)
        elif engine == "whisper-turbo":
            return transcribe_with_whisper(audio_path, "large-v3-turbo", config)
        else:  # whisper-medium
            return transcribe_with_whisper(audio_path, "medium", config)
    except Exception as e:
        fallback = config.transcription.fallback
        log.warning("%s failed: %s — falling back to %s", engine, e, fallback)

        if fallback == "scribe":
            return await transcribe_with_scribe(audio_path, config)

        model = "large-v3-turbo" if "turbo" in fallback else "medium"
        return transcribe_with_whisper(audio_path, model, config)
