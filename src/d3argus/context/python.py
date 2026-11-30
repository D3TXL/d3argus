"""Route, dependency and data-access extraction for FastAPI, using the standard library ``ast``.

Nothing is imported or executed: modules are parsed as text, and names are resolved between
modules of the snapshot by their dotted path.
"""

import ast
import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from d3argus.context.heuristics import (
    AUTH_CALL,
    AUTH_NAME,
    OWNERSHIP_REF,
    REQUEST_INPUT,
    WEBHOOK_VERIFY,
    tags_for,
)
from d3argus.context.model import DataAccess, Guard, Route, SourceRef

_ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
_NOT_AUTH_DEPENDENCY = re.compile(
    r"^(get_)?(async_)?(db|database|db_session|session|sessionmaker|engine|settings|config|"
    r"redis|cache|client|http_client|async_session|session_local)$",
    re.IGNORECASE,
)
"""Dependencies that provide resources rather than deciding who the caller is."""
_DB_RECEIVER = re.compile(r"(^|_)(db|session|sess|conn|connection|database|tx)$", re.IGNORECASE)
_QUERY_TERMINALS = {
    "first",
    "one",
    "one_or_none",
    "all",
    "get",
    "delete",
    "update",
    "count",
    "scalar",
}
_MAX_DEPENDENCY_DEPTH = 3


@dataclass
class Facts:
    guards: list[Guard] = field(default_factory=list)
    access: list[DataAccess] = field(default_factory=list)
    signature_check: SourceRef | None = None
    ownership_check: SourceRef | None = None


@dataclass
class Router:
    prefix: str
    guards: list[Guard]


@dataclass
class Include:
    owner: str
    target: str
    prefix: str
    guards: list[Guard]


@dataclass
class Endpoint:
    owner: str
    methods: list[str]
    path: str
    guards: list[Guard]
    function: ast.FunctionDef | ast.AsyncFunctionDef


@dataclass
class PyModule:
    path: str
    names: list[str]
    """Dotted module names this file can be imported as (every suffix of its path)."""
    package: str
    tree: ast.Module
    apps: dict[str, list[Guard]] = field(default_factory=dict)
    routers: dict[str, Router] = field(default_factory=dict)
    endpoints: list[Endpoint] = field(default_factory=list)
    includes: list[Include] = field(default_factory=list)
    imports: dict[str, str] = field(default_factory=dict)
    aliases: dict[str, ast.expr] = field(default_factory=dict)
    functions: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = field(default_factory=dict)
    imports_fastapi: bool = False


def parse(path: str, data: bytes) -> ast.Module | None:
    try:
        return ast.parse(data, filename=path, type_comments=False)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def _dotted(path: str) -> list[str]:
    stem = posixpath.splitext(path)[0]
    parts = stem.split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return [".".join(parts[i:]) for i in range(len(parts)) if parts[i:]]


def _name(node: ast.AST | None) -> str:
    """Dotted name of a name, attribute chain or call (``a.b.c``). Iterative: chains can be deep."""
    parts: list[str] = []
    while node is not None:
        if isinstance(node, ast.Name):
            parts.append(node.id)
            break
        if isinstance(node, ast.Attribute):
            parts.append(node.attr)
            node = node.value
        elif isinstance(node, ast.Call):
            node = node.func
        else:
            break
    return ".".join(reversed(parts))


def _string(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def _ref(module: PyModule, node: ast.AST, symbol: str | None = None) -> SourceRef:
    return SourceRef(path=module.path, line=max(1, getattr(node, "lineno", 1)), symbol=symbol)


def _depends_target(node: ast.AST | None) -> ast.Call | None:
    """Return the ``Depends(...)``/``Security(...)`` call if ``node`` is one."""
    if isinstance(node, ast.Call) and _name(node.func).split(".")[-1] in ("Depends", "Security"):
        return node
    return None


def _dependency_list(node: ast.AST | None) -> list[ast.Call]:
    if isinstance(node, (ast.List, ast.Tuple)):
        return [call for item in node.elts if (call := _depends_target(item)) is not None]
    return []


# --- module scan ---------------------------------------------------------------------------------


def scan_module(path: str, tree: ast.Module) -> PyModule:
    names = _dotted(path)
    package = names[0].rsplit(".", 1)[0] if "." in names[0] else ""
    if path.endswith("__init__.py"):
        package = names[0]
    module = PyModule(path=path, names=names, package=package, tree=tree)
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                module.imports[alias.asname or alias.name.split(".")[0]] = (
                    alias.name if alias.asname else alias.name.split(".")[0]
                )
                module.imports_fastapi |= alias.name.split(".")[0] == "fastapi"
        elif isinstance(node, ast.ImportFrom):
            base = _absolute(module, node.module, node.level)
            module.imports_fastapi |= (node.module or "").split(".")[0] == "fastapi"
            for alias in node.names:
                if alias.name != "*":
                    module.imports[alias.asname or alias.name] = f"{base}.{alias.name}".strip(".")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            module.functions[node.name] = node
            _endpoint(module, node)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            _assignment(module, node)
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            _include(module, node.value)
    return module


def _absolute(module: PyModule, name: str | None, level: int) -> str:
    if level == 0:
        return name or ""
    parts = module.package.split(".") if module.package else []
    if level > 1:
        parts = parts[: len(parts) - (level - 1)] if level - 1 <= len(parts) else []
    return ".".join([*parts, *([name] if name else [])])


def _assignment(module: PyModule, node: ast.Assign | ast.AnnAssign) -> None:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    value = node.value
    if value is None or len(targets) != 1 or not isinstance(targets[0], ast.Name):
        return
    target = targets[0].id
    if isinstance(value, ast.Call):
        constructor = _name(value.func).split(".")[-1]
        guards = [
            g
            for call in _dependency_list(_keyword(value, "dependencies"))
            if (g := _dependency_guard(module, call, {})) is not None
        ]
        if constructor == "FastAPI":
            module.apps[target] = guards
        elif constructor == "APIRouter":
            module.routers[target] = Router(_string(_keyword(value, "prefix")) or "", guards)
    elif isinstance(value, ast.Subscript) and _name(value.value).split(".")[-1] == "Annotated":
        module.aliases[target] = value


def _include(module: PyModule, call: ast.Call) -> None:
    if not isinstance(call.func, ast.Attribute) or call.func.attr != "include_router":
        return
    if not call.args:
        return
    guards = [
        g
        for dep in _dependency_list(_keyword(call, "dependencies"))
        if (g := _dependency_guard(module, dep, {})) is not None
    ]
    module.includes.append(
        Include(
            owner=_name(call.func.value),
            target=_name(call.args[0]),
            prefix=_string(_keyword(call, "prefix")) or "",
            guards=guards,
        ),
    )


def _endpoint(module: PyModule, function: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
    for decorator in function.decorator_list:
        if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
            continue
        verb = decorator.func.attr
        if verb in _ROUTE_METHODS:
            methods = [verb.upper()]
        elif verb == "api_route":
            listed = _keyword(decorator, "methods")
            methods = (
                [m.upper() for e in listed.elts if (m := _string(e))]
                if isinstance(listed, (ast.List, ast.Tuple, ast.Set))
                else ["GET"]
            )
        else:
            continue
        route_path = _string(decorator.args[0]) if decorator.args else None
        if route_path is None:
            route_path = _string(_keyword(decorator, "path"))
        if route_path is None:
            continue
        guards = [
            g
            for dep in _dependency_list(_keyword(decorator, "dependencies"))
            if (g := _dependency_guard(module, dep, {})) is not None
        ]
        module.endpoints.append(
            Endpoint(_name(decorator.func.value), methods, route_path, guards, function),
        )


# --- dependencies --------------------------------------------------------------------------------


def _dependency_guard(
    module: PyModule,
    call: ast.Call,
    modules: dict[str, PyModule],
    depth: int = 0,
) -> Guard | None:
    target = call.args[0] if call.args else _keyword(call, "dependency")
    name = _name(target)
    if not name:
        return None
    if _is_auth_dependency(module, name, modules, depth):
        return Guard(kind="dependency", name=name[:120], ref=_ref(module, call))
    return None


def _is_auth_dependency(
    module: PyModule, name: str, modules: dict[str, PyModule], depth: int
) -> bool:
    short = name.split(".")[-1]
    if _NOT_AUTH_DEPENDENCY.match(short):
        return False
    if AUTH_NAME.search(short):
        return True
    if depth >= _MAX_DEPENDENCY_DEPTH or not modules:
        return False
    found = _resolve_function(module, name, modules)
    if found is None:
        return False
    owner, function = found
    return any(True for _ in _parameter_guards(owner, function, modules, depth + 1))


def _resolve_function(
    module: PyModule, name: str, modules: dict[str, PyModule]
) -> tuple[PyModule, ast.FunctionDef | ast.AsyncFunctionDef] | None:
    if name in module.functions:
        return module, module.functions[name]
    head, _, attr = name.rpartition(".")
    dotted = module.imports.get(name) if not head else f"{module.imports.get(head, head)}.{attr}"
    if not dotted or "." not in dotted:
        return None
    owner_name, _, function = dotted.rpartition(".")
    owner = modules.get(owner_name)
    if owner is not None and function in owner.functions:
        return owner, owner.functions[function]
    return None


def _resolve_alias(
    module: PyModule, name: str, modules: dict[str, PyModule]
) -> tuple[PyModule, ast.expr] | None:
    if name in module.aliases:
        return module, module.aliases[name]
    dotted = module.imports.get(name)
    if dotted and "." in dotted:
        owner_name, _, alias = dotted.rpartition(".")
        owner = modules.get(owner_name)
        if owner is not None and alias in owner.aliases:
            return owner, owner.aliases[alias]
    return None


def _annotation_dependency(
    module: PyModule, annotation: ast.expr | None, modules: dict[str, PyModule]
) -> tuple[PyModule, ast.Call] | None:
    if annotation is None:
        return None
    if isinstance(annotation, ast.Subscript) and _name(annotation.value).endswith("Annotated"):
        items = annotation.slice.elts if isinstance(annotation.slice, ast.Tuple) else []
        for item in items[1:]:
            if (call := _depends_target(item)) is not None:
                return module, call
        return None
    if isinstance(annotation, ast.Name | ast.Attribute):
        resolved = _resolve_alias(module, _name(annotation), modules)
        if resolved is not None:
            return _annotation_dependency(resolved[0], resolved[1], modules)
    return None


def _parameter_guards(
    module: PyModule,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    modules: dict[str, PyModule],
    depth: int = 0,
) -> Iterator[Guard]:
    args = function.args
    positional = [*args.posonlyargs, *args.args]
    defaults: list[ast.expr | None] = [None] * (len(positional) - len(args.defaults))
    defaults.extend(args.defaults)
    pairs = [
        *zip(positional, defaults, strict=True),
        *zip(args.kwonlyargs, args.kw_defaults, strict=True),
    ]
    for arg, default in pairs:
        found: tuple[PyModule, ast.Call] | None = None
        if (call := _depends_target(default)) is not None:
            found = (module, call)
        else:
            found = _annotation_dependency(module, arg.annotation, modules)
        if found is None:
            continue
        owner, call = found
        guard = _dependency_guard(owner, call, modules, depth)
        if guard is not None:
            # Report the guard where the endpoint asks for it, not where an alias is declared.
            yield guard.model_copy(update={"ref": _ref(module, arg)})


# --- body analysis -------------------------------------------------------------------------------


def _chain(call: ast.Call) -> tuple[list[tuple[str, ast.Call]], ast.expr]:
    links: list[tuple[str, ast.Call]] = []
    node: ast.expr = call
    while isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        links.append((node.func.attr, node))
        node = node.func.value
    return list(reversed(links)), node


def _compared_fields(nodes: list[ast.expr]) -> list[str]:
    fields: list[str] = []
    for root in nodes:
        for node in ast.walk(root):
            if isinstance(node, ast.Compare):
                fields.extend(
                    side.attr
                    for side in (node.left, *node.comparators)
                    if isinstance(side, ast.Attribute)
                    and isinstance(side.value, ast.Name)
                    and side.value.id[:1].isupper()
                )
            elif isinstance(node, ast.Call) and _name(node.func).endswith(("is_", "in_")):
                inner = node.func.value if isinstance(node.func, ast.Attribute) else None
                if isinstance(inner, ast.Attribute):
                    fields.append(inner.attr)
    return fields


def _model_name(node: ast.AST | None) -> str | None:
    name = _name(node)
    short = name.split(".")[-1]
    return short if short[:1].isupper() else None


def _data_access(module: PyModule, call: ast.Call, seen: set[int]) -> DataAccess | None:
    links, base = _chain(call)
    if not links:
        if isinstance(call.func, ast.Name) and call.func.id == "text" and call.args:
            return DataAccess(kind="raw_sql", operation="text", ref=_ref(module, call))
        return None
    for _, link in links:
        seen.add(id(link))
    names = [name for name, _ in links]
    filters: list[str] = []
    for name, link in links:
        if name in ("filter", "where"):
            filters.extend(_compared_fields(list(link.args)))
        elif name == "filter_by":
            filters.extend(k.arg for k in link.keywords if k.arg)

    receiver = _name(base)
    # db.execute("SELECT ...").fetchone(): SQL built as a string, possibly formatted
    if names[0] in ("execute", "exec", "executemany") and _DB_RECEIVER.search(receiver or "x"):
        first = links[0][1].args[0] if links[0][1].args else None
        if isinstance(first, (ast.JoinedStr, ast.BinOp)) or _string(first) is not None:
            return DataAccess(kind="raw_sql", operation=names[0], ref=_ref(module, call))
    # db.query(Model)...
    if names[0] == "query" and _DB_RECEIVER.search(receiver or "x"):
        terminal = next((n for n in reversed(names) if n in _QUERY_TERMINALS), "query")
        return DataAccess(
            kind="orm",
            operation=terminal,
            model=_model_name(links[0][1].args[0]) if links[0][1].args else None,
            ref=_ref(module, call),
            filters=filters,
        )
    # select(Model).where(...)
    if isinstance(base, ast.Call) and _name(base.func).split(".")[-1] in (
        "select",
        "update",
        "delete",
    ):
        seen.add(id(base))
        return DataAccess(
            kind="orm",
            operation=_name(base.func).split(".")[-1],
            model=_model_name(base.args[0]) if base.args else None,
            ref=_ref(module, call),
            filters=filters,
        )
    if len(links) == 1 and _DB_RECEIVER.search(receiver or "x"):
        operation, link = links[0]
        if operation == "get" and link.args and _model_name(link.args[0]):
            return DataAccess(
                kind="orm",
                operation="get",
                model=_model_name(link.args[0]),
                ref=_ref(module, call),
                filters=["id"],
            )
        if operation == "delete" and link.args:
            return DataAccess(kind="orm", operation="delete", ref=_ref(module, call))
    return None


def analyze_function(module: PyModule, function: ast.FunctionDef | ast.AsyncFunctionDef) -> Facts:
    facts = Facts()
    seen: set[int] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Call):
            name = _name(node.func)
            if WEBHOOK_VERIFY.search(name) and facts.signature_check is None:
                facts.signature_check = _ref(module, node)
            if AUTH_CALL.search(name):
                facts.guards.append(Guard(kind="call", name=name[:120], ref=_ref(module, node)))
            if id(node) not in seen and (access := _data_access(module, node, seen)) is not None:
                facts.access.append(access)
        elif (
            isinstance(node, ast.Attribute)
            and OWNERSHIP_REF.match(node.attr)
            and not REQUEST_INPUT.search(_name(node.value))
            and facts.ownership_check is None
        ):
            facts.ownership_check = _ref(module, node)
    for decorator in function.decorator_list:
        name = _name(decorator)
        is_route = isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute)
        if not is_route and AUTH_NAME.search(name.split(".")[-1]):
            facts.guards.append(
                Guard(kind="decorator", name=name[:120], ref=_ref(module, decorator))
            )
    return facts


# --- routes --------------------------------------------------------------------------------------


def _join(*parts: str) -> str:
    joined = "/".join(p.strip("/") for p in parts if p.strip("/"))
    return "/" + joined


def fastapi_routes(modules: list[PyModule]) -> list[Route]:
    index: dict[str, PyModule] = {}
    ambiguous: set[str] = set()
    for module in modules:
        for name in module.names:
            if name in index and index[name] is not module:
                ambiguous.add(name)
            index.setdefault(name, module)
    for name in ambiguous:
        # Prefer the module whose full path matches; drop names that stay ambiguous.
        exact = [m for m in modules if m.names[0] == name]
        if exact:
            index[name] = exact[0]
        else:
            index.pop(name, None)

    # Re-evaluate guards now that dependencies can be resolved across modules.
    for module in modules:
        _rescan_guards(module, index)

    routes: list[Route] = []
    included: set[tuple[int, str]] = set()

    def resolve_router(module: PyModule, target: str) -> tuple[PyModule, str] | None:
        if target in module.routers:
            return module, target
        head, _, attr = target.rpartition(".")
        dotted = (
            f"{module.imports.get(head, head)}.{attr}" if head else module.imports.get(target, "")
        )
        if not dotted:
            return None
        if dotted in index:  # a module was passed; FastAPI convention is its ``router``
            passed = index[dotted]
            return (passed, "router") if "router" in passed.routers else None
        owner_name, _, router = dotted.rpartition(".")
        owner = index.get(owner_name)
        if owner is not None and router in owner.routers:
            return owner, router
        return None

    def emit(module: PyModule, obj: str, prefix: str, inherited: list[Guard], depth: int) -> None:
        if depth > 6:
            return
        included.add((id(module), obj))
        own = module.routers.get(obj)
        local_prefix = _join(prefix, own.prefix) if own else prefix
        local_guards = [*inherited, *(own.guards if own else module.apps.get(obj, []))]
        for endpoint in module.endpoints:
            if endpoint.owner != obj:
                continue
            facts = analyze_function(module, endpoint.function)
            params = list(_parameter_guards(module, endpoint.function, index))
            full = (
                _join(local_prefix, endpoint.path)
                if endpoint.path != "/"
                else (local_prefix or "/")
            )
            guards = _unique([*local_guards, *endpoint.guards, *params, *facts.guards])
            routes.extend(
                Route(
                    framework="fastapi",
                    method=method,
                    path=full,
                    handler=_ref(module, endpoint.function, endpoint.function.name),
                    guards=guards,
                    data_access=facts.access,
                    tags=tags_for(full, method),
                    signature_check=facts.signature_check,
                    ownership_check=facts.ownership_check,
                )
                for method in endpoint.methods
            )
        for include in module.includes:
            if include.owner != obj:
                continue
            found = resolve_router(module, include.target)
            if found is not None:
                emit(
                    found[0],
                    found[1],
                    _join(local_prefix, include.prefix),
                    [*local_guards, *include.guards],
                    depth + 1,
                )

    apps = [(m, name) for m in modules for name in sorted(m.apps)]
    for module, app in apps:
        emit(module, app, "", [], 0)
    if not apps:
        for module in modules:
            for router in sorted(module.routers):
                if (id(module), router) not in included:
                    emit(module, router, "", [], 0)
    return routes


def _rescan_guards(module: PyModule, index: dict[str, PyModule]) -> None:
    for name, call_source in _constructor_calls(module):
        guards = [
            g
            for dep in _dependency_list(_keyword(call_source, "dependencies"))
            if (g := _dependency_guard(module, dep, index)) is not None
        ]
        if name in module.apps:
            module.apps[name] = guards
        elif name in module.routers:
            module.routers[name].guards = guards
    for endpoint in module.endpoints:
        for decorator in endpoint.function.decorator_list:
            if (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and _name(decorator.func.value) == endpoint.owner
            ):
                endpoint.guards = [
                    g
                    for dep in _dependency_list(_keyword(decorator, "dependencies"))
                    if (g := _dependency_guard(module, dep, index)) is not None
                ]
    for include in module.includes:
        call = _find_include(module, include)
        if call is not None:
            include.guards = [
                g
                for dep in _dependency_list(_keyword(call, "dependencies"))
                if (g := _dependency_guard(module, dep, index)) is not None
            ]


def _constructor_calls(module: PyModule) -> Iterator[tuple[str, ast.Call]]:
    for node in module.tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and isinstance(node.value, ast.Call):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                yield targets[0].id, node.value


def _find_include(module: PyModule, include: Include) -> ast.Call | None:
    for node in module.tree.body:
        if (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Attribute)
            and node.value.func.attr == "include_router"
            and _name(node.value.func.value) == include.owner
            and node.value.args
            and _name(node.value.args[0]) == include.target
        ):
            return node.value
    return None


def _unique(guards: list[Guard]) -> list[Guard]:
    seen: set[tuple[str, str, int]] = set()
    unique = []
    for guard in guards:
        key = (guard.name, guard.ref.path, guard.ref.line)
        if key not in seen:
            seen.add(key)
            unique.append(guard)
    return unique
