"""Audits started from the dashboard run in a worker thread; progress is kept for streaming."""

import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from d3argus.engine.audit import Progress
from d3argus.errors import D3argusError
from d3argus.reporting.model import AuditReport

Runner = Callable[[Path, Progress], AuditReport]


@dataclass
class Job:
    id: str
    root: str
    started: float = field(default_factory=time.time)
    events: list[dict[str, Any]] = field(default_factory=list)
    done: bool = False
    scan_id: str | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def emit(self, event: dict[str, Any]) -> None:
        with self._lock:
            self.events.append(event)

    def since(self, index: int) -> list[dict[str, Any]]:
        with self._lock:
            return self.events[index:]


class Jobs:
    """At most one audit runs at a time: scanners are heavy and share the advisory cache."""

    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        self._active: Job | None = None

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    @property
    def active(self) -> Job | None:
        active = self._active
        return active if active is not None and not active.done else None

    def start(self, root: Path, runner: Runner) -> Job:
        with self._lock:
            if self.active is not None:
                raise D3argusError("an audit is already running")
            job = Job(id=uuid.uuid4().hex, root=str(root))
            self._jobs[job.id] = job
            self._active = job

        def progress(stage: str, detail: str, /, **facts: Any) -> None:
            job.emit(
                {**facts, "type": "stage", "stage": stage, "detail": detail, "at": time.time()}
            )

        def work() -> None:
            try:
                report = runner(root, progress)
            except D3argusError as exc:
                job.emit({"type": "error", "message": str(exc)})
            except Exception as exc:  # noqa: BLE001 - reported to the UI, never swallowed silently
                job.emit({"type": "error", "message": f"audit failed: {type(exc).__name__}"})
            else:
                job.scan_id = str(report.scan_id)
                job.emit(
                    {
                        "type": "done",
                        "scan_id": job.scan_id,
                        "verdict": report.gate.verdict.value,
                        "findings": len(report.active_findings),
                    },
                )
            finally:
                job.done = True

        threading.Thread(target=work, name=f"audit-{job.id[:8]}", daemon=True).start()
        return job
