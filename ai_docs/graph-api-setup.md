# Microsoft Graph API Setup

## Overview

The detection daemon uses Microsoft Graph API for calendar pre-scheduling (Layer 1), Teams presence detection (Layer 2), and post-meeting call records (Layer 4).

## Azure AD App Registration

### Step 1: Register the Application

1. Go to [Azure Portal](https://portal.azure.com) → Azure Active Directory → App registrations
2. Click "New registration"
3. Name: "AI Meeting Capture"
4. Supported account types: "Accounts in this organizational directory only"
5. Redirect URI: "http://localhost" (for interactive browser auth)
6. Click "Register"

### Step 2: Configure API Permissions

Add these permissions under "API permissions":

| Permission | Type | Purpose |
|---|---|---|
| `Calendars.Read` | Delegated | Read calendar events (Layer 1) |
| `Presence.Read` | Delegated | Detect Teams call status (Layer 2) |
| `User.Read` | Delegated | Basic profile for token exchange |
| `CallRecords.Read.All` | Application | Post-meeting records (Layer 4) |

**Note:** `CallRecords.Read.All` requires admin consent. Layer 4 is optional — the system works without it.

### Step 3: Get Client ID and Tenant ID

From the app registration overview page:
- **Application (client) ID** → set in config as `graph.client_id`
- **Directory (tenant) ID** → set in config as `graph.tenant_id`

### Step 4: Configure in config.yaml

```yaml
graph:
  client_id: "your-app-client-id"
  tenant_id: "your-tenant-id"
  scopes:
    - "Calendars.Read"
    - "Presence.Read"
    - "User.Read"
```

## Authentication Flow

The daemon uses `InteractiveBrowserCredential` from `azure-identity` for the first login, which opens a browser for OAuth consent. After initial auth, tokens are cached for subsequent runs.

```python
from azure.identity import InteractiveBrowserCredential
from msgraph import GraphServiceClient

credential = InteractiveBrowserCredential(
    client_id=config.graph.client_id,
    tenant_id=config.graph.tenant_id,
)

# This will open a browser on first run
client = GraphServiceClient(credential, scopes=config.graph.scopes)
```

## Testing the Connection

```python
# Test calendar access
events = await client.me.calendar_view.get(...)

# Test presence access
presence = await client.me.presence.get()
```

## Rate Limits

Microsoft Graph API has these relevant throttling limits:
- Calendar: 10,000 requests per 10 minutes per app per tenant
- Presence: 1,500 requests per 30 seconds per app per tenant
- Our polling rates (60s/15s) are well within these limits

## Troubleshooting

- **"AADSTS65001: The user or administrator has not consented"** — Go to Azure Portal → Enterprise Applications → find your app → Permissions → Grant admin consent
- **"AADSTS700016: Application with identifier not found"** — Check client_id matches your app registration
- **Presence returns stale data** — Teams updates presence with a 1–3 minute delay. This is expected behavior.
