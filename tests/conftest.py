from __future__ import annotations
import socket
import threading
import time
import uuid
import pytest
import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.routing import Route


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class _FakeGitHubRepos:
    """The read-only slice of the GitHub REST API mcp_devops/tools/repos.py
    calls: the owner's repo list (paginated), one repo's metadata, its
    README and CLAUDE.md as raw text, recent commits, and open issues
    (which, as on real GitHub, include pull requests). Keyed by bearer
    token so each test seeds its own repos without restarting the server.
    """

    def __init__(self):
        self._by_token: dict[str, dict[str, dict]] = {}

    def _db(self, request: Request) -> dict[str, dict]:
        token = request.headers.get("authorization", "")[len("Bearer "):]
        return self._by_token.setdefault(token, {})

    def seed(self, token: str, name: str, *, description: str = "", private: bool = False,
             fork: bool = False, archived: bool = False, pushed_at: str = "2026-10-01T00:00:00Z",
             topics: list[str] | None = None, readme: str | None = None, claude_md: str | None = None,
             commits: list[dict] | None = None, issues: list[dict] | None = None) -> None:
        self._by_token.setdefault(token, {})[name] = {
            "meta": {"name": name, "description": description, "private": private, "fork": fork,
                     "archived": archived, "pushed_at": pushed_at, "topics": topics or []},
            "readme": readme, "claude_md": claude_md,
            "commits": commits or [], "issues": issues or [],
        }

    async def list_repos(self, request: Request) -> JSONResponse:
        per_page = int(request.query_params.get("per_page", 30))
        page = int(request.query_params.get("page", 1))
        repos = [r["meta"] for r in self._db(request).values()]
        return JSONResponse(repos[(page - 1) * per_page: page * per_page])

    def _repo(self, request: Request) -> dict | None:
        return self._db(request).get(request.path_params["repo"])

    async def get_repo(self, request: Request) -> JSONResponse:
        repo = self._repo(request)
        return JSONResponse(repo["meta"]) if repo else JSONResponse({"message": "Not Found"}, status_code=404)

    async def readme(self, request: Request):
        repo = self._repo(request)
        if not repo or repo["readme"] is None:
            return JSONResponse({"message": "Not Found"}, status_code=404)
        return PlainTextResponse(repo["readme"])

    async def contents(self, request: Request):
        repo = self._repo(request)
        if not repo or request.path_params["path"] != "CLAUDE.md" or repo["claude_md"] is None:
            return JSONResponse({"message": "Not Found"}, status_code=404)
        return PlainTextResponse(repo["claude_md"])

    async def commits(self, request: Request) -> JSONResponse:
        repo = self._repo(request)
        per_page = int(request.query_params.get("per_page", 30))
        return JSONResponse((repo["commits"] if repo else [])[:per_page])

    async def issues(self, request: Request) -> JSONResponse:
        repo = self._repo(request)
        return JSONResponse([i for i in (repo["issues"] if repo else []) if i.get("state", "open") == "open"])

    def app(self) -> Starlette:
        return Starlette(routes=[
            Route("/user/repos", self.list_repos, methods=["GET"]),
            Route("/repos/{owner}/{repo}", self.get_repo, methods=["GET"]),
            Route("/repos/{owner}/{repo}/readme", self.readme, methods=["GET"]),
            Route("/repos/{owner}/{repo}/contents/{path:path}", self.contents, methods=["GET"]),
            Route("/repos/{owner}/{repo}/commits", self.commits, methods=["GET"]),
            Route("/repos/{owner}/{repo}/issues", self.issues, methods=["GET"]),
        ])


@pytest.fixture(scope="session")
def github_repos_server():
    port = _free_port()
    fake = _FakeGitHubRepos()
    server = uvicorn.Server(uvicorn.Config(fake.app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("fake github server did not start in time")

    yield base_url, fake

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def github_token() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"


class _FakeSemaphore:
    """The read-only slice of Ansible Semaphore UI's REST API that
    mcp_devops/tools/semaphore.py calls: the project list, a project's task
    templates, a project's tasks (runs), one task, and its raw output. Keyed
    by bearer token so each test seeds its own data without restarting the
    server, mirroring `_FakeGitHubRepos`."""

    def __init__(self):
        self._by_token: dict[str, dict] = {}

    def _token_db(self, token: str) -> dict:
        return self._by_token.setdefault(
            token, {"projects": [], "templates": [], "tasks": [], "output": {}, "runs": [], "stops": []}
        )

    def _db(self, request: Request) -> dict:
        return self._token_db(request.headers.get("authorization", "")[len("Bearer "):])

    def seed_project(self, token: str, project: dict) -> None:
        self._token_db(token)["projects"].append(project)

    def seed_template(self, token: str, template: dict) -> None:
        self._token_db(token)["templates"].append(template)

    def seed_task(self, token: str, task: dict, output: str = "") -> None:
        self._token_db(token)["tasks"].append(task)
        self._token_db(token)["output"][task["id"]] = output

    async def projects(self, request: Request) -> JSONResponse:
        return JSONResponse(self._db(request)["projects"])

    async def templates(self, request: Request) -> JSONResponse:
        return JSONResponse(self._db(request)["templates"])

    async def tasks(self, request: Request) -> JSONResponse:
        return JSONResponse(self._db(request)["tasks"])

    async def task(self, request: Request) -> JSONResponse:
        db = self._db(request)
        task_id = int(request.path_params["task_id"])
        for t in db["tasks"]:
            if t["id"] == task_id:
                return JSONResponse(t)
        return JSONResponse({"message": "task not found"}, status_code=404)

    async def run_task(self, request: Request) -> JSONResponse:
        db = self._db(request)
        body = await request.json()
        db["runs"].append(body)
        task_id = max([t["id"] for t in db["tasks"]], default=0) + 1
        task = {"id": task_id, "template_id": body.get("template_id"), "status": "waiting",
                "playbook": body.get("playbook", ""), "message": body.get("message", ""),
                "git_branch": body.get("git_branch", "")}
        db["tasks"].append(task)
        db["output"][task_id] = ""
        return JSONResponse(task, status_code=201)

    async def stop_task(self, request: Request):
        db = self._db(request)
        body = await request.json() if await request.body() else {}
        db["stops"].append({"task_id": int(request.path_params["task_id"]), **body})
        return Response(status_code=204)

    async def raw_output(self, request: Request):
        db = self._db(request)
        task_id = int(request.path_params["task_id"])
        text = db["output"].get(task_id)
        if text is None:
            return JSONResponse({"message": "task not found"}, status_code=404)
        return PlainTextResponse(text)

    def app(self) -> Starlette:
        return Starlette(routes=[
            Route("/api/projects", self.projects, methods=["GET"]),
            Route("/api/project/{project_id}/templates", self.templates, methods=["GET"]),
            Route("/api/project/{project_id}/tasks", self.tasks, methods=["GET"]),
            Route("/api/project/{project_id}/tasks", self.run_task, methods=["POST"]),
            Route("/api/project/{project_id}/tasks/{task_id}", self.task, methods=["GET"]),
            Route("/api/project/{project_id}/tasks/{task_id}/stop", self.stop_task, methods=["POST"]),
            Route("/api/project/{project_id}/tasks/{task_id}/raw_output", self.raw_output, methods=["GET"]),
        ])


@pytest.fixture(scope="session")
def semaphore_server():
    port = _free_port()
    fake = _FakeSemaphore()
    server = uvicorn.Server(uvicorn.Config(fake.app(), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("fake semaphore server did not start in time")

    yield base_url, fake

    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def semaphore_token() -> str:
    return f"test-{uuid.uuid4().hex[:8]}"
