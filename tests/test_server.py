"""The tool surface the server registers."""
from mcp_devops.config import Config
from mcp_devops.main import create_server


async def test_server_registers_only_the_github_tools():
    names = {t.name for t in await create_server(Config(_env_file=None)).list_tools()}
    assert names == {
        "list_repos", "get_repo_overview",
        "list_issues", "get_issue", "create_issue", "update_issue", "delete_issue",
        "add_issue_comment", "add_checklist_item", "toggle_checklist_item",
    }


async def test_leftover_semaphore_settings_do_not_stop_the_server(monkeypatch):
    # The deployment's env file can outlive the setting by one deploy.
    monkeypatch.setenv("MCP_DEVOPS_SEMAPHORE__TOKEN", "x")
    assert await create_server(Config(_env_file=None)).list_tools()
