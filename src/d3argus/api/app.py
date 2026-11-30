"""The dashboard's local HTTP API, served on 127.0.0.1 only. Same engine as the CLI (ADR-0002)."""

import asyncio
import json
import os
import platform
import sys
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from d3argus import __version__
from d3argus.api.jobs import Jobs, Runner
from d3argus.api.security import LocalOnly
from d3argus.appdirs import AppDirs, ensure_private_dir
from d3argus.catalog import models_view, tools_view, total_memory_gb
from d3argus.chat.brief import build_brief, system_prompt
from d3argus.config.loader import load_user_config
from d3argus.engine.audit import AuditOptions, Progress, run_audit
from d3argus.errors import D3argusError
from d3argus.process import run_probe
from d3argus.providers.chat import ChatEvent, ChatMessage, ChatProvider, ChatRequest, ProviderName
from d3argus.providers.egress import Egress, PreparedChat
from d3argus.providers.keys import CloudProvider, KeyStore
from d3argus.providers.lmstudio import LMStudio, LMStudioUnavailableError, valid_model_key
from d3argus.providers.ollama import Ollama, OllamaUnavailableError, valid_model_name
from d3argus.scanners.registry import ADAPTERS, locate
from d3argus.storage.db import Storage
from d3argus.workspace.root import validate_root

ProviderFactory = Callable[[ProviderName], ChatProvider]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AuditRequest(_Body):
    path: str = Field(min_length=1, max_length=4096)
    authorized: bool
    update_advisories: bool = False
    history: bool = True


class KeyRequest(_Body):
    key: str = Field(min_length=1, max_length=400)


class PullRequest(_Body):
    model: str = Field(min_length=1, max_length=200)


class ModelRef(_Body):
    model: str = Field(min_length=1, max_length=200)


class ChatTarget(_Body):
    scan_id: str = Field(min_length=6, max_length=64)
    provider: ProviderName
    model: str = Field(min_length=1, max_length=200)


class ChatBody(ChatTarget):
    messages: list[ChatMessage] = Field(min_length=1, max_length=100)
    context_sha256: str | None = None
    """For providers off this machine: the hash shown in the transfer preview the user accepted."""


@dataclass
class Settings:
    dirs: AppDirs
    token: str
    port: int
    static_dir: Path | None = None
    keys: KeyStore = field(default_factory=KeyStore)
    provider_factory: ProviderFactory | None = None
    ollama_factory: Callable[[], Ollama] = Ollama
    lmstudio_factory: Callable[[], LMStudio] = LMStudio
    runner: Runner | None = None


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _stream(generator: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"x-accel-buffering": "no"},
    )


def create_app(settings: Settings) -> Any:
    app = FastAPI(
        title="d3argus",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    jobs = Jobs()
    database = settings.dirs.data_dir / "d3argus.db"
    egress = Egress(database)

    def storage() -> Storage:
        ensure_private_dir(settings.dirs.data_dir)
        return Storage.open(database)

    def default_runner(options: AuditOptions) -> Runner:
        def run(root: Path, progress: Progress) -> Any:
            loaded = load_user_config(None, settings.dirs)
            return run_audit(root, loaded.config, settings.dirs, options=options, progress=progress)

        return run

    def provider(name: ProviderName) -> ChatProvider:
        if settings.provider_factory is not None:
            return settings.provider_factory(name)
        if name == "ollama":
            return settings.ollama_factory()
        if name == "lmstudio":
            return settings.lmstudio_factory()
        key = settings.keys.get(name)
        if not key:
            raise HTTPException(400, f"No API key for {name}. Add one in Models.")
        if name == "anthropic":
            from d3argus.providers.anthropic import AnthropicChat

            return AnthropicChat(key)
        from d3argus.providers.openai import OpenAIChat

        return OpenAIChat(key)

    async def close(chat: ChatProvider) -> None:
        closer = getattr(chat, "aclose", None)
        if closer is not None:
            await closer()

    def load_report(scan_id: str) -> dict[str, Any]:
        db = storage()
        try:
            try:
                resolved = db.resolve(scan_id)
            except D3argusError as exc:
                raise HTTPException(404, str(exc)) from None
            report = db.report(resolved)
        finally:
            db.close()
        if report is None:
            raise HTTPException(404, "This audit has no report (it did not finish).")
        return report

    # --- session and environment -------------------------------------------------------------

    @app.get("/api/session")
    def session() -> dict[str, Any]:
        return {
            "version": __version__,
            "platform": platform.system(),
            "keychain": settings.keys.backend(),
        }

    @app.get("/api/doctor")
    def doctor() -> dict[str, Any]:
        tools = []
        for name, adapter in ADAPTERS.items():
            found = locate(adapter)
            tools.append(
                {
                    "name": name,
                    "executables": list(adapter.executables),
                    "installed": found is not None,
                    "version": found[1] if found else None,
                },
            )
        git = run_probe(
            ["git", "--version"],
            extra_env={"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
        )
        return {
            "python": ".".join(map(str, sys.version_info[:3])),
            "platform": platform.platform(terse=True),
            "git": git.first_line if git else None,
            "tools": tools,
        }

    # --- audits ------------------------------------------------------------------------------

    @app.get("/api/scans")
    def scans(limit: int = 50) -> list[dict[str, Any]]:
        if not database.exists():
            return []
        db = storage()
        try:
            records = db.list_scans(limit=max(1, min(limit, 500)))
        finally:
            db.close()
        return [
            {
                "id": r.id,
                "created_at": r.created_at.isoformat(),
                "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                "root": r.root,
                "name": Path(r.root).name,
                "state": r.state.value,
                "verdict": r.verdict,
                "findings": r.finding_count,
            }
            for r in records
        ]

    @app.get("/api/scans/{scan_id}")
    def scan(scan_id: str) -> dict[str, Any]:
        return load_report(scan_id)

    @app.delete("/api/scans/{scan_id}")
    def delete_scan(scan_id: str) -> dict[str, str]:
        db = storage()
        try:
            resolved = db.resolve(scan_id)
            db.delete_scan(resolved)
        except D3argusError as exc:
            raise HTTPException(404, str(exc)) from None
        finally:
            db.close()
        return {"deleted": resolved}

    @app.post("/api/audits")
    def start_audit(body: AuditRequest) -> dict[str, str]:
        if not body.authorized:
            raise HTTPException(400, "Confirm that you are allowed to audit this code.")
        try:
            root = validate_root(Path(body.path).expanduser())
        except D3argusError as exc:
            raise HTTPException(400, str(exc)) from None
        options = AuditOptions(update_advisories=body.update_advisories, scan_history=body.history)
        runner = settings.runner or default_runner(options)
        try:
            job = jobs.start(root, runner)
        except D3argusError as exc:
            raise HTTPException(409, str(exc)) from None
        return {"job_id": job.id, "root": job.root}

    @app.get("/api/audits/active")
    def active_audit() -> dict[str, Any] | None:
        job = jobs.active
        return {"job_id": job.id, "root": job.root} if job else None

    @app.get("/api/audits/{job_id}/events")
    async def audit_events(job_id: str) -> StreamingResponse:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Unknown audit job.")

        async def events() -> AsyncIterator[str]:
            index = 0
            while True:
                fresh = job.since(index)
                index += len(fresh)
                for event in fresh:
                    yield _sse(event["type"], event)
                if job.done and not job.since(index):
                    return
                await asyncio.sleep(0.15)

        return _stream(events())

    # --- models and keys ---------------------------------------------------------------------

    @app.get("/api/models")
    async def models_overview() -> dict[str, Any]:
        ollama = settings.ollama_factory()
        try:
            version = await ollama.version()
            local: list[dict[str, Any]] = []
            if version:
                try:
                    local = [m.model_dump() for m in await ollama.models()]
                except OllamaUnavailableError:
                    version = None
        finally:
            await ollama.aclose()
        studio = settings.lmstudio_factory()
        try:
            studio_running = await studio.running()
            try:
                studio_models = [m.model_dump() for m in await studio.models()]
            except LMStudioUnavailableError:
                studio_models = []
        finally:
            await studio.aclose()
        providers: dict[str, Any] = {}
        for name in ("anthropic", "openai"):
            status = settings.keys.status(name)
            providers[name] = {
                "configured": status.configured,
                "source": status.source,
                "hint": status.hint,
            }
        return {
            "keychain": settings.keys.backend(),
            "ollama": {"running": version is not None, "version": version, "models": local},
            "lmstudio": {
                "installed": studio.installed,
                "running": studio_running,
                "models": studio_models,
            },
            "providers": providers,
        }

    @app.get("/api/models/{name}")
    async def provider_models(name: ProviderName) -> list[dict[str, Any]]:
        chat = provider(name)
        try:
            return [m.model_dump() for m in await chat.models()]
        except (OllamaUnavailableError, LMStudioUnavailableError) as exc:
            raise HTTPException(503, str(exc)) from None
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 - surfaced to the user as a message
            raise HTTPException(502, f"Could not list models: {exc}"[:300]) from None
        finally:
            await close(chat)

    @app.post("/api/models/ollama/pull")
    async def pull_model(body: PullRequest) -> StreamingResponse:
        if not valid_model_name(body.model):
            raise HTTPException(400, "That is not a valid Ollama model name.")
        ollama = settings.ollama_factory()

        async def events() -> AsyncIterator[str]:
            try:
                async for step in ollama.pull(body.model):
                    yield _sse("progress", step.__dict__)
            finally:
                await ollama.aclose()

        return _stream(events())

    @app.delete("/api/models/ollama/{model:path}")
    async def delete_model(model: str) -> dict[str, bool]:
        if not valid_model_name(model):
            raise HTTPException(400, "That is not a valid Ollama model name.")
        ollama = settings.ollama_factory()
        try:
            deleted = await ollama.delete(model)
        except OllamaUnavailableError as exc:
            raise HTTPException(503, str(exc)) from None
        finally:
            await ollama.aclose()
        if not deleted:
            raise HTTPException(404, "Ollama has no model with that name.")
        return {"deleted": True}

    # --- catalogs -----------------------------------------------------------------------------

    @app.get("/api/catalog/models")
    async def catalog_models() -> dict[str, Any]:
        ollama = settings.ollama_factory()
        names: list[str] = []
        try:
            running = await ollama.version() is not None
            if running:
                names = [m.id for m in await ollama.models()]
        except OllamaUnavailableError:
            running = False
        finally:
            await ollama.aclose()
        memory = total_memory_gb()
        return {"memory_gb": memory, "ollama": running, "models": models_view(names, memory)}

    @app.get("/api/catalog/tools")
    async def catalog_tools() -> list[dict[str, Any]]:
        return await asyncio.to_thread(tools_view)

    @app.post("/api/models/lmstudio/server")
    async def start_lmstudio() -> dict[str, bool]:
        studio = settings.lmstudio_factory()
        try:
            if not studio.installed:
                raise HTTPException(404, "LM Studio is not installed on this computer.")
            if not await studio.running() and not await studio.start_server():
                raise HTTPException(502, "LM Studio's server did not start. Open LM Studio once.")
        finally:
            await studio.aclose()
        return {"running": True}

    @app.post("/api/models/lmstudio/unload")
    async def unload_lmstudio(body: ModelRef) -> dict[str, bool]:
        if not valid_model_key(body.model):
            raise HTTPException(400, "That is not a valid LM Studio model key.")
        studio = settings.lmstudio_factory()
        try:
            found = await studio.unload(body.model)
        except LMStudioUnavailableError as exc:
            raise HTTPException(503, str(exc)) from None
        finally:
            await studio.aclose()
        if not found:
            raise HTTPException(404, "LM Studio has no model with that key.")
        return {"unloaded": True}

    @app.put("/api/keys/{name}")
    def set_key(name: CloudProvider, body: KeyRequest) -> dict[str, Any]:
        try:
            settings.keys.set(name, body.key)
        except D3argusError as exc:
            raise HTTPException(400, str(exc)) from None
        status = settings.keys.status(name)
        return {"configured": status.configured, "source": status.source, "hint": status.hint}

    @app.delete("/api/keys/{name}")
    def delete_key(name: CloudProvider) -> dict[str, Any]:
        try:
            settings.keys.delete(name)
        except D3argusError as exc:
            raise HTTPException(400, str(exc)) from None
        status = settings.keys.status(name)
        return {"configured": status.configured, "source": status.source, "hint": status.hint}

    # --- chat --------------------------------------------------------------------------------

    def prepare(target: ChatTarget, messages: list[ChatMessage]) -> tuple[PreparedChat, Any]:
        report = load_report(target.scan_id)
        brief = build_brief(report)
        request = ChatRequest(
            model=target.model, system=system_prompt(brief), messages=tuple(messages)
        )
        destination = {
            "ollama": "this computer (Ollama)",
            "lmstudio": "this computer (LM Studio)",
            "anthropic": "api.anthropic.com",
            "openai": "api.openai.com",
        }[target.provider]
        return egress.prepare(target.provider, destination, request), brief

    @app.post("/api/chat/preview")
    def chat_preview(target: ChatTarget) -> dict[str, Any]:
        placeholder = [ChatMessage(role="user", content="(your question)")]
        prepared, brief = prepare(target, placeholder)
        return {
            "destination": prepared.destination,
            "leaves_machine": prepared.leaves_machine,
            "bytes": prepared.bytes,
            "redactions": prepared.redactions,
            "redaction_kinds": list(prepared.redaction_kinds),
            "findings_included": brief.findings_included,
            "findings_total": brief.findings_total,
            "context_sha256": prepared.context_sha256,
            "context": prepared.request.system,
        }

    @app.post("/api/chat")
    async def chat(body: ChatBody) -> StreamingResponse:
        prepared, brief = prepare(body, body.messages)
        if prepared.leaves_machine and body.context_sha256 != prepared.context_sha256:
            raise HTTPException(409, "Review what will be sent before chatting with a cloud model.")
        chat_provider = provider(body.provider)
        scan = load_report(body.scan_id)["scan_id"]

        async def events() -> AsyncIterator[str]:
            yield _sse(
                "meta",
                {
                    "finding_ids": brief.finding_ids,
                    "destination": prepared.destination,
                    "redactions": prepared.redactions,
                },
            )
            final: ChatEvent | None = None
            try:
                async for event in chat_provider.stream(prepared.request):
                    if event.type in ("done", "error", "refusal"):
                        final = event
                    yield _sse(event.type, event.model_dump())
            finally:
                await close(chat_provider)
                outcome = final.type if final else "interrupted"
                await asyncio.to_thread(
                    egress.record,
                    prepared,
                    purpose="chat",
                    scan_id=str(scan),
                    outcome=outcome,
                    input_tokens=final.input_tokens if final else None,
                    output_tokens=final.output_tokens if final else None,
                )

        return _stream(events())

    @app.get("/api/transfers")
    def transfers(limit: int = 100) -> list[dict[str, Any]]:
        if not database.exists():
            return []
        db = storage()
        try:
            records = db.transfers(limit=max(1, min(limit, 1000)))
        finally:
            db.close()
        return [{**r.__dict__, "at": r.at.isoformat()} for r in records]

    # --- interface ---------------------------------------------------------------------------

    static = settings.static_dir
    if static is None:
        candidate = Path(str(files("d3argus") / "api" / "static"))
        static = candidate if (candidate / "index.html").is_file() else None
    if static is not None and (static / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

    @app.get("/api/{rest:path}", include_in_schema=False)
    def unknown_api(rest: str) -> JSONResponse:
        return JSONResponse({"detail": "Not found."}, status_code=404)

    @app.get("/{rest:path}", include_in_schema=False)
    def interface(rest: str) -> Any:
        if static is not None:
            candidate = (static / rest).resolve()
            if rest and candidate.is_file() and candidate.is_relative_to(static.resolve()):
                return FileResponse(candidate)
            return FileResponse(static / "index.html", media_type="text/html")
        return HTMLResponse(_NOT_BUILT)

    return LocalOnly(app, token=settings.token, port=settings.port)


_NOT_BUILT = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>d3argus</title>
</head><body><h1>d3argus</h1><p>The interface has not been built. From a source checkout run
<code>npm ci &amp;&amp; npm run build</code> in <code>web/</code>, or install a released
version.</p></body></html>"""
