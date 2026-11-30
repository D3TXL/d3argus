"""The dashboard API driven end to end with real audits, a scripted chat model and a fake Ollama."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from d3argus.appdirs import resolve_app_dirs
from d3argus.config.models import ScannersConfig, UserConfig
from d3argus.engine.audit import AuditOptions, run_audit
from d3argus.reporting.model import AuditReport
from tests.dashboard import AUTH, ScriptedChat, make_client, sse
from tests.fakes import FakeAdapter, Hit, always_found
from tests.helpers import write

pytestmark = pytest.mark.usefixtures("memory_keyring")

LEAKY_LINE = "API_TOKEN = 'ghp_" + "q8W2e4R6t8Y0u2I4o6P8a0S2d4F6g8H0j2K4'  # do the thing\n"


def fake_runner(hits: list[Hit]) -> Callable[[Path, Callable[[str, str], None]], AuditReport]:
    config = UserConfig(scanners=ScannersConfig(enabled=["sast"], required=["sast"]))

    def run(root: Path, progress: Callable[[str, str], None]) -> AuditReport:
        return run_audit(
            root,
            config,
            resolve_app_dirs(),
            options=AuditOptions(scan_history=False),
            progress=progress,
            adapters={"sast": FakeAdapter("sast", hits)},
            locator=always_found,
        )

    return run


def audited(client: TestClient, repo: Path) -> str:
    response = client.post(
        "/api/audits", headers=AUTH, json={"path": str(repo), "authorized": True}
    )
    assert response.status_code == 200, response.text
    job = response.json()["job_id"]
    with client.stream("GET", f"/api/audits/{job}/events", headers=AUTH) as stream:
        events = sse(stream)
    kinds = [name for name, _ in events]
    assert "stage" in kinds
    assert kinds[-1] == "done", events
    return str(events[-1][1]["scan_id"])


@pytest.fixture
def leaky_repo(repo: Path) -> Path:
    write(repo, "app.py", LEAKY_LINE)
    return repo


def test_audit_from_the_dashboard_streams_progress_and_is_stored(leaky_repo: Path) -> None:
    client = make_client(runner=fake_runner([Hit("app.py", 1)]))
    scan_id = audited(client, leaky_repo)
    listed = client.get("/api/scans", headers=AUTH).json()
    assert [s["id"] for s in listed] == [scan_id]
    assert listed[0]["name"] == "repo"
    report = client.get(f"/api/scans/{scan_id[:8]}", headers=AUTH).json()
    assert report["schema_version"] == "report/v1"
    assert len(report["findings"]) == 1
    assert client.get("/api/audits/active", headers=AUTH).json() is None


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"path": "REPO", "authorized": False}, 400),
        ({"path": "~", "authorized": True}, 400),
        ({"path": "/", "authorized": True}, 400),
        ({"path": "REPO/missing", "authorized": True}, 400),
        ({"path": "REPO", "authorized": True, "extra": 1}, 422),
    ],
)
def test_audit_requests_are_validated(repo: Path, body: dict[str, Any], status: int) -> None:
    client = make_client(runner=fake_runner([]))
    body = {k: (v.replace("REPO", str(repo)) if isinstance(v, str) else v) for k, v in body.items()}
    assert client.post("/api/audits", headers=AUTH, json=body).status_code == status


def test_doctor_lists_the_scanners() -> None:
    data = make_client().get("/api/doctor", headers=AUTH).json()
    assert {tool["name"] for tool in data["tools"]} >= {"gitleaks", "osv-scanner", "sast", "trivy"}


# --- chat ---------------------------------------------------------------------------------------


def test_local_chat_is_grounded_and_needs_no_preview(leaky_repo: Path) -> None:
    local = ScriptedChat("ollama", reply="The token in [F1] must be revoked.")
    client = make_client(runner=fake_runner([Hit("app.py", 1)]), chat={"ollama": local})
    scan_id = audited(client, leaky_repo)
    body = {
        "scan_id": scan_id,
        "provider": "ollama",
        "model": "llama3.2:3b",
        "messages": [{"role": "user", "content": "What is the worst problem?"}],
    }
    with client.stream("POST", "/api/chat", headers=AUTH, json=body) as stream:
        events = sse(stream)
    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert "F1" in events[0][1]["finding_ids"]
    text = "".join(data["text"] for name, data in events if name == "text")
    assert "[F1]" in text
    (request,) = local.requests
    assert "<audit>" in request.system
    assert "fake-rule in app.py" in request.system
    assert str(leaky_repo) not in request.system  # only the folder name, never the full path


def test_cloud_chat_requires_the_previewed_context(leaky_repo: Path) -> None:
    cloud = ScriptedChat("anthropic")
    client = make_client(runner=fake_runner([Hit("app.py", 1)]), chat={"anthropic": cloud})
    scan_id = audited(client, leaky_repo)
    target = {"scan_id": scan_id, "provider": "anthropic", "model": "claude-opus-5-5"}
    question = {"messages": [{"role": "user", "content": "Explain [F1]"}]}

    refused = client.post("/api/chat", headers=AUTH, json={**target, **question})
    assert refused.status_code == 409
    assert cloud.requests == []

    preview = client.post("/api/chat/preview", headers=AUTH, json=target).json()
    assert preview["destination"] == "api.anthropic.com"
    assert preview["leaves_machine"] is True
    assert preview["redactions"] >= 1
    assert "ghp_q8W2e4R6" not in preview["context"]

    stale = {**target, **question, "context_sha256": "0" * 64}
    assert client.post("/api/chat", headers=AUTH, json=stale).status_code == 409

    accepted = {**target, **question, "context_sha256": preview["context_sha256"]}
    with client.stream("POST", "/api/chat", headers=AUTH, json=accepted) as stream:
        events = sse(stream)
    assert events[-1][0] == "done"
    (request,) = cloud.requests
    sent = request.system + "".join(m.content for m in request.messages)
    assert "q8W2e4R6t8Y0u2I4o6P8a0S2d4F6g8H0j2K4" not in sent

    (transfer,) = client.get("/api/transfers", headers=AUTH).json()
    assert transfer["destination"] == "api.anthropic.com"
    assert transfer["outcome"] == "done"
    assert transfer["bytes_sent"] > 0
    assert transfer["redactions"] >= 1


def test_secrets_typed_into_the_chat_are_masked(leaky_repo: Path) -> None:
    local = ScriptedChat("ollama")
    client = make_client(runner=fake_runner([]), chat={"ollama": local})
    scan_id = audited(client, leaky_repo)
    secret = "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc"
    body = {
        "scan_id": scan_id,
        "provider": "ollama",
        "model": "llama3.2:3b",
        "messages": [{"role": "user", "content": f"is {secret} safe to commit?"}],
    }
    with client.stream("POST", "/api/chat", headers=AUTH, json=body) as stream:
        sse(stream)
    assert secret not in local.requests[0].messages[0].content


def test_chat_about_an_unknown_audit_is_404() -> None:
    client = make_client(chat={"ollama": ScriptedChat("ollama")})
    body = {
        "scan_id": "deadbeef",
        "provider": "ollama",
        "model": "x",
        "messages": [{"role": "user", "content": "hi"}],
    }
    assert client.post("/api/chat", headers=AUTH, json=body).status_code == 404


# --- models -------------------------------------------------------------------------------------


def test_models_overview_reports_ollama_and_keys() -> None:
    data = make_client().get("/api/models", headers=AUTH).json()
    assert data["ollama"]["running"] is True
    assert data["ollama"]["version"] == "0.9.0"
    assert [m["id"] for m in data["ollama"]["models"]] == ["llama3.2:3b"]
    assert data["ollama"]["models"][0]["details"] == "3B"
    assert data["providers"]["anthropic"]["configured"] is False


def test_pull_streams_progress_and_delete_removes() -> None:
    client = make_client()
    with client.stream(
        "POST", "/api/models/ollama/pull", headers=AUTH, json={"model": "qwen2.5-coder:7b"}
    ) as stream:
        steps = [data for _, data in sse(stream)]
    assert steps[1]["completed"] == 40
    assert steps[1]["total"] == 100
    assert steps[-1]["done"] is True
    models = client.get("/api/models", headers=AUTH).json()["ollama"]["models"]
    assert "qwen2.5-coder:7b" in [m["id"] for m in models]
    assert client.delete("/api/models/ollama/qwen2.5-coder:7b", headers=AUTH).status_code == 200
    assert client.delete("/api/models/ollama/qwen2.5-coder:7b", headers=AUTH).status_code == 404


@pytest.mark.parametrize("name", ["../etc", "bad name", "-rf", "a" * 300, "x;rm"])
def test_invalid_model_names_are_refused(name: str) -> None:
    client = make_client()
    response = client.post("/api/models/ollama/pull", headers=AUTH, json={"model": name})
    assert response.status_code in (400, 422)  # 422: refused by the body schema already


def test_ollama_not_running_is_reported_not_raised() -> None:
    import httpx2

    def down(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused")

    client = make_client(ollama_transport=httpx2.MockTransport(down))
    data = client.get("/api/models", headers=AUTH).json()
    assert data["ollama"] == {"running": False, "version": None, "models": []}
