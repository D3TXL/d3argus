"""FastAPI extraction on small inline modules."""

from d3argus.context import python as py
from d3argus.context.model import Route


def fastapi(files: dict[str, str]) -> dict[tuple[str, str], Route]:
    modules = []
    for path, source in files.items():
        tree = py.parse(path, source.encode())
        assert tree is not None
        modules.append(py.scan_module(path, tree))
    return {(r.method, r.path): r for r in py.fastapi_routes(modules)}


DEPS = """
from typing import Annotated
from fastapi import Depends, Security

def get_db(): ...
def get_current_user(): ...
def load_scope(user=Depends(get_current_user)): ...

DbSession = Annotated[object, Depends(get_db)]
CurrentUser = Annotated[object, Security(get_current_user, scopes=["me"])]
"""


def test_dependencies_in_defaults_annotations_and_aliases() -> None:
    found = fastapi(
        {
            "svc/deps.py": DEPS,
            "svc/main.py": """
from fastapi import Depends, FastAPI
from svc.deps import CurrentUser, DbSession, get_current_user, load_scope

app = FastAPI()

@app.get("/a")
def a(db: DbSession): ...

@app.get("/b")
def b(user: CurrentUser): ...

@app.post("/c")
def c(user=Depends(get_current_user)): ...

@app.put("/d")
def d(scope=Depends(load_scope)): ...
""",
        },
    )
    assert not found[("GET", "/a")].guarded  # a database session is not authentication
    assert found[("GET", "/b")].guarded
    assert found[("POST", "/c")].guarded
    assert found[("PUT", "/d")].guarded  # load_scope depends on get_current_user


def test_routers_prefixes_and_include_dependencies() -> None:
    found = fastapi(
        {
            "pkg/__init__.py": "",
            "pkg/deps.py": "def verify_api_key(): ...\n",
            "pkg/routers/__init__.py": "",
            "pkg/routers/orders.py": """
from fastapi import APIRouter
router = APIRouter(prefix="/orders")

@router.api_route("/{order_id}", methods=["GET", "PATCH"])
def order(order_id: int): ...
""",
            "pkg/main.py": """
from fastapi import Depends, FastAPI
from .deps import verify_api_key
from .routers import orders

app = FastAPI()
app.include_router(orders.router, prefix="/v1", dependencies=[Depends(verify_api_key)])
""",
        },
    )
    assert set(found) == {("GET", "/v1/orders/{order_id}"), ("PATCH", "/v1/orders/{order_id}")}
    assert all(r.guards[0].name == "verify_api_key" for r in found.values())


def test_app_level_dependencies_guard_everything() -> None:
    found = fastapi(
        {
            "main.py": """
from fastapi import Depends, FastAPI
app = FastAPI(dependencies=[Depends(require_user)])

@app.delete("/things/{thing_id}")
def remove(thing_id: int): ...
""",
        },
    )
    assert found[("DELETE", "/things/{thing_id}")].guarded


def test_unmounted_routers_are_still_reported() -> None:
    found = fastapi(
        {
            "routes.py": """
from fastapi import APIRouter
router = APIRouter(prefix="/internal")

@router.post("/jobs")
def jobs(): ...
""",
        },
    )
    assert set(found) == {("POST", "/internal/jobs")}


def test_data_access_patterns() -> None:
    found = fastapi(
        {
            "main.py": """
from fastapi import FastAPI
from sqlalchemy import select, text
app = FastAPI()

@app.get("/notes/{note_id}")
def note(note_id: int, db=None, user=None):
    a = db.get(Note, note_id)
    b = db.query(Note).filter(Note.id == note_id, Note.owner_id == user.id).first()
    c = db.execute(select(Note).where(Note.team_id == 3)).scalars()
    d = db.query(Note).filter_by(id=note_id).one()
    e = db.execute(text("select 1"))
    return a, b, c, d, e
""",
        },
    )
    access = found[("GET", "/notes/{note_id}")].data_access
    summary = [(a.kind, a.operation, a.model, a.filters) for a in access]
    assert ("orm", "get", "Note", ["id"]) in summary
    assert ("orm", "first", "Note", ["id", "owner_id"]) in summary
    assert ("orm", "select", "Note", ["team_id"]) in summary
    assert ("orm", "one", "Note", ["id"]) in summary
    assert any(kind == "raw_sql" for kind, *_ in summary)


def test_webhook_signature_and_decorator_guards() -> None:
    found = fastapi(
        {
            "main.py": """
import hmac
from fastapi import FastAPI
app = FastAPI()

@app.post("/webhooks/x")
def hook(sig: str):
    return hmac.compare_digest(sig, "expected")

@app.post("/reports")
@login_required
def report(): ...
""",
        },
    )
    assert found[("POST", "/webhooks/x")].signature_check is not None
    assert found[("POST", "/reports")].guards[0].kind == "decorator"


def test_unparsable_python_is_reported_not_raised() -> None:
    assert py.parse("broken.py", b"def (:\n") is None
