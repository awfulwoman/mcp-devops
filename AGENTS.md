# mcp-devops

This server is a **read-only inspection surface**: Semaphore UI state, GitHub repo
overviews, and issues in `awfulwoman/meta`.

- Starting or stopping privileged Ansible runs is playrunner's job (REST, by
  playbook path, with submit-time validation). It must never move here — no
  Semaphore run/stop tool, no direct `ansible-playbook` execution, ever.
- `tools/redact.py` is a last-resort mask for the two undoubted secret shapes
  (vault ciphertext, PEM keys). It is defence in depth, not the control: the
  control is `no_log: true` in the infra playbooks, enforced there by
  `scripts/validate-secret-logging.py` in awfulwoman/infra.
- All configuration arrives via `MCP_DEVOPS_*` environment variables (or `.env`).
  Never hard-code endpoints or tokens in code.
