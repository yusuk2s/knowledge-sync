---
name: openproject-rest-api-executor
description: Execute OpenProject REST API v3 calls safely and reproducibly based on the official spec at https://community.openproject.org/api/v3/spec.yml. Use this skill whenever the user asks to call OpenProject APIs, list or update work packages/projects, test OpenProject endpoints, debug OpenProject API requests, or automate OpenProject REST operations.
---

# OpenProject REST API Executor

Use this skill to execute OpenProject API v3 requests in a consistent, safe workflow.
Always prefer the canonical API definition at:

- https://community.openproject.org/api/v3/spec.yml

## What this skill does

- Collect required request inputs before sending requests.
- Build authenticated REST calls for OpenProject API v3.
- Support GET, POST, PATCH, and DELETE.
- Handle common list parameters like `offset`, `pageSize`, `filters`, and `sortBy`.
- Validate responses and report actionable error details.

## When to use

Use this skill whenever the user asks to:

- execute an OpenProject REST API call
- retrieve projects, work packages, users, memberships, or statuses
- create or update OpenProject resources via API
- filter/sort/paginate API collections
- troubleshoot OpenProject API authentication or request errors

## Inputs to collect first

Collect these fields before making API calls:

- `base_url` (example: `http://localhost:8080`)
- `auth_mode` (`bearer` or `basic_apikey`)
- `api_token`
- `method` (`GET`, `POST`, `PATCH`, `DELETE`)
- `endpoint_path` (example: `/api/v3/work_packages`)
- `query` object (optional)
- `body` object (required for most POST/PATCH)
- optional `headers` overrides

If any critical input is missing, ask concise follow-up questions.

## Authentication rules (from API v3 spec)

OpenProject API v3 supports multiple auth strategies. For automation, use one of these first:

1. Bearer token:
`Authorization: Bearer <api_token>`

2. Basic auth with API key:
- username must be `apikey`
- password must be the API token

Prefer bearer token unless the user explicitly requests basic auth.

## Request construction defaults

- Default `Accept` to `application/hal+json`.
- For POST/PATCH, set `Content-Type` to `application/json`.
- Serialize complex query params (`filters`, `sortBy`) as JSON strings.
- Use `offset` and `pageSize` for collection pagination.

## Standard workflow

1. Confirm target endpoint and operation from user intent.
2. Confirm auth mode and token source.
3. Build request (URL, headers, query, body).
4. Execute request.
5. Validate status code and summarize key response fields.
6. If failed, report status code + API error payload and propose fix.

## PowerShell template (recommended)

Use this template to run any OpenProject request.

```powershell
$baseUrl = "http://localhost:8080"
$token = "<OPENPROJECT_API_TOKEN>"
$method = "GET"
$path = "/api/v3/work_packages"

# Query values: convert complex values (filters, sortBy) to JSON strings.
$query = @{
  offset = 1
  pageSize = 25
  filters = '[{"status":{"operator":"o","values":[]}}]'
  sortBy = '[["id","asc"]]'
}

$headers = @{
  Authorization = "Bearer $token"
  Accept = "application/hal+json"
}

$url = "$baseUrl$path"
$response = Invoke-RestMethod -Method $method -Uri $url -Headers $headers -Body $null -ContentType "application/json" -ErrorAction Stop
$response | ConvertTo-Json -Depth 12
```

## Python template (fallback)

Use this when shell tools are constrained or the user wants scripting.

```python
import json
import urllib.parse
import urllib.request

base_url = "http://localhost:8080"
path = "/api/v3/projects"
token = "<OPENPROJECT_API_TOKEN>"

query = {
    "offset": 1,
    "pageSize": 20,
    "sortBy": json.dumps([["id", "asc"]]),
}

url = f"{base_url}{path}?{urllib.parse.urlencode(query)}"
req = urllib.request.Request(
    url,
    method="GET",
    headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/hal+json",
    },
)

with urllib.request.urlopen(req, timeout=30) as resp:
    payload = resp.read().decode("utf-8")
    print(payload)
```

## Common operations

### List projects

- `GET /api/v3/projects`
- common query params: `filters`, `sortBy`, `select`

### List work packages

- `GET /api/v3/work_packages`
- common query params: `offset`, `pageSize`, `filters`, `sortBy`, `groupBy`, `select`

### View one work package

- `GET /api/v3/work_packages/{id}`

### Update a work package field

- `PATCH /api/v3/work_packages/{id}`
- include JSON body with editable attributes

## Error handling contract

When a request fails, always return:

- HTTP method + URL
- status code
- OpenProject `errorIdentifier` and `message` if present
- likely cause
- concrete next action

## Response reporting contract

When a request succeeds, report:

- endpoint called
- auth mode used (without revealing token)
- key resource identifiers returned (for example `id`, `_type`, `self.href`)
- count/pagination info for collections (`count`, `total`, links)

## Safety and privacy

- Never print full API tokens in logs or summaries.
- Redact secrets in command output examples.
- Confirm destructive operations (`DELETE`, irreversible updates) before executing.

## Minimal request checklist

Before execution, verify:

- path starts with `/api/v3/`
- auth header is set correctly
- query JSON strings are valid (`filters`, `sortBy`)
- POST/PATCH payload is valid JSON

After execution, verify:

- expected status code class (`2xx`)
- expected resource shape exists (`_type`, `_links` where relevant)
