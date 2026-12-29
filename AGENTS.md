# mcp-devops

This server covers GitHub repo overviews and issues in `awfulwoman/meta`.

- Running Ansible, and reading its runs, is playrunner's job (REST, by playbook
  path, with submit-time validation). It must never move here.
- All configuration arrives via `MCP_DEVOPS_*` environment variables (or `.env`).
  Never hard-code endpoints or tokens in code.
