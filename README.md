# mcp-devops

Standalone MCP server with the read-only dev-ops surface that split out of [Gateway](https://github.com/awfulwoman/gateway) (see the split spec, [meta#72](https://github.com/awfulwoman/meta/issues/72)): inspection of Ansible Semaphore, an overview of the GitHub repositories, and the issues in GitHub `awfulwoman/meta`. 17 tools, served as a stateless streamable-HTTP MCP at `/mcp`, gated by per-caller bearer tokens.

## Tools (17 total)

| Group | Tools |
|---|---|
| **Semaphore** (Ansible Semaphore UI, read-only) | `projects_list`, `projects_search`, `workflows_search`, `pipelines_list`, `pipeline_jobs`, `jobs_describe`, `jobs_logs` |
| **Repos** (GitHub, read-only) | `list_repos`, `get_repo_overview` |
| **Issues** (GitHub `awfulwoman/meta`) | `list_issues`, `get_issue`, `create_issue`, `update_issue`, `delete_issue`, `add_issue_comment`, `add_checklist_item`, `toggle_checklist_item` |

The Semaphore tools are read-only on purpose. A Semaphore task takes a template id
plus arbitrary arguments, which is a privileged capability; here that surface simply
does not exist. Starting or stopping an Ansible run is **playrunner's** job (REST,
addressed by playbook path in reviewed main, with submit-time validation and per-caller
tokens) — it must not move back into this server. The tools show the nightly runs,
their history and their logs.

## Running

```bash
# Install dependencies
uv sync

# HTTP mode (stateless MCP, default) — listens on the configured host/port
uv run mcp-devops

# stdio mode (spawned on demand)
uv run mcp-devops --transport stdio
```

### Docker

```bash
docker build -t mcp-devops .
docker run -d --name mcp-devops -p 4200:4200 --env-file .env \
  -e MCP_DEVOPS_SERVER__HOST=0.0.0.0 mcp-devops
```

The image runs as a non-root `app` user (uid 1000) and owns
`/var/log/mcp-devops` for the usage log.

## Configuration

All config via environment variables (or `.env` file):

| Variable | Description |
|---|---|
| `MCP_DEVOPS_SEMAPHORE__BASE_URL` | Ansible Semaphore UI URL, for the read-only Semaphore tools (projects, templates, history, logs). |
| `MCP_DEVOPS_SEMAPHORE__TOKEN` | Semaphore API token (Bearer), minted under Admin → API Tokens in the Semaphore UI — not the admin password. |
| `MCP_DEVOPS_GITHUB__REPO` | Repo holding issues (default `awfulwoman/meta`), reached via the GitHub REST API. |
| `MCP_DEVOPS_GITHUB__TOKEN` | GitHub PAT with issues read/write on that repo. Also backs the two Repos tools. |
| `MCP_DEVOPS_SERVER__HOST` | HTTP server bind address (default 127.0.0.1). |
| `MCP_DEVOPS_SERVER__PORT` | HTTP server port (default 4200). |
| `MCP_DEVOPS_SERVER__AUTH_TOKENS` | Comma-separated bearer tokens required on `/mcp`. Each entry is `label:secret` (label names the caller in the usage log); a bare `secret` gets an auto label. Unset = auth disabled (startup warning). |
| `MCP_DEVOPS_USAGE_LOG__ENABLED` | Log one JSON line per `/mcp` request (default `true`). |
| `MCP_DEVOPS_USAGE_LOG__PATH` | Also append pure JSONL to this rotating file (default empty: stdout-only, like gateway; the deployment sets it to `/var/log/mcp-devops/usage.jsonl`). |
| `MCP_DEVOPS_USAGE_LOG__MAX_BYTES` / `__BACKUPS` | Rotation size and kept-file count (defaults 10 MiB, 5). |

## Auth model

Every `/mcp` request must carry `Authorization: Bearer <token>`. Callers are
identified per purpose with `label:secret` entries in
`MCP_DEVOPS_SERVER__AUTH_TOKENS` — e.g. one token per agent — and the label, IP,
tool and full arguments of every call are logged by the usage middleware, so
audit trails name the caller.

```json
{"ts":"2026-12-17T19:00:00.000000Z","caller":"hermes","ip":"172.17.0.1",
 "ua":"mcp/1.0","status":200,"duration_ms":7.1,
 "method":"tools/call","tool":"jobs_logs","args":{"project_id":1,"job_id":101},"rpc_id":3}
```

`caller` is the label of the matched `MCP_DEVOPS_SERVER__AUTH_TOKENS` entry, or
`null` for an unauthenticated / rejected request. `args` is the full tool
arguments object. A JSON-RPC batch logs one line per sub-call. Lines are
written to stdout prefixed `usage `, and as pure JSONL to
`MCP_DEVOPS_USAGE_LOG__PATH`.
