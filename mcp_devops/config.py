from typing import Annotated
from pydantic import BaseModel, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _split_csv(v):
    return [t.strip() for t in v.split(",") if t.strip()] if isinstance(v, str) else v


class GitHubConfig(BaseModel):
    """Backs the issues and repos tools, which call the GitHub REST API directly. `repo` is
    owner/name; `token` is a PAT with issues read/write on that repo, supplied as
    MCP_DEVOPS_GITHUB__TOKEN."""
    repo: str = "awfulwoman/meta"
    token: str = ""


class SemaphoreConfig(BaseModel):
    """Ansible Semaphore UI on camina — inspect projects, task templates
    (the "workflows"), task runs (the "pipelines"/"jobs") and their logs.
    Read-only on purpose: starting a run is playrunner's job (REST, by
    playbook path), so there is one privileged action path and it is
    validated at submit. `token` is a Semaphore API token
    (Bearer), minted under Admin → API Tokens in the Semaphore UI; the admin
    *password* and the `fleet_key` access key the infra role stores are not
    interchangeable with it."""
    base_url: str = ""
    token: str = ""


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 4200
    # Each entry is `label:secret` or a bare secret (see mcp_devops.auth.parse_clients).
    auth_tokens: Annotated[list[str], NoDecode] = []

    @field_validator("auth_tokens", mode="before")
    @classmethod
    def _split_tokens(cls, v):
        return _split_csv(v)


class UsageLogConfig(BaseModel):
    """Per-request `/mcp` usage logging. Always writes to stdout (lines prefixed
    `usage `); also appends pure JSONL to `path` when set, rotating it. The
    deployment sets the path in the container env; locally, unset means
    stdout-only (gateway's own default, and it keeps a bare local run from
    trying to write /var/log)."""
    enabled: bool = True
    path: str = ""
    max_bytes: int = 10_485_760
    backups: int = 5


class Config(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MCP_DEVOPS_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    semaphore: SemaphoreConfig = SemaphoreConfig()
    github: GitHubConfig = GitHubConfig()
    server: ServerConfig = ServerConfig()
    usage_log: UsageLogConfig = UsageLogConfig()
