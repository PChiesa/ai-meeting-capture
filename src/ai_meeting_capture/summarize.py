"""Meeting summarization — handled by Claude via MCP tools.

Summarization is delegated to the LLM (Claude) through the MCP server's
/process-meetings and /daily-digest prompts. This module provides any
local pre-processing helpers if needed.
"""

from __future__ import annotations


def truncate_transcript(text: str, max_chars: int = 50000) -> str:
    """Truncate a transcript to fit within LLM context limits."""
    if len(text) <= max_chars:
        return text
    # Keep the beginning and end, noting the truncation
    half = max_chars // 2
    return (
        text[:half]
        + "\n\n[... transcript truncated ...]\n\n"
        + text[-half:]
    )
