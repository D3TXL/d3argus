"""Route, guard and data-access extraction for Next.js and Express, using tree-sitter."""

import posixpath
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import tree_sitter_javascript as ts_javascript
import tree_sitter_typescript as ts_typescript
from tree_sitter import Language, Node, Parser

from d3argus.context.heuristics import (
    AUTH_CALL,
    AUTH_NAME,
    HTTP_METHODS,
    NOT_A_GUARD,
    OWNERSHIP_REF,
    REQUEST_INPUT,
    WEBHOOK_VERIFY,
    action_tags,
    tags_for,
)
from d3argus.context.model import DataAccess, Framework, Guard, Route, SourceRef

_LANGUAGES = {
    ".js": Language(ts_javascript.language()),
    ".jsx": Language(ts_javascript.language()),
    ".mjs": Language(ts_javascript.language()),
    ".cjs": Language(ts_javascript.language()),
    ".ts": Language(ts_typescript.language_typescript()),
    ".tsx": Language(ts_typescript.language_tsx()),
}
SUFFIXES = tuple(_LANGUAGES)

_APP_ROUTE = re.compile(r"^app/(?:(.*)/)?route\.(?:ts|tsx|js|jsx|mjs)$")
_PAGES_API = re.compile(r"^pages/(api(?:/.*)?)\.(?:ts|tsx|js|jsx)$")
_MIDDLEWARE = re.compile(r"^(?:middleware|proxy)\.(?:ts|js|mjs)$")
"""``proxy`` is the name Next.js 16 gives to what was ``middleware``."""
_PRISMA_CALL = re.compile(
    r"^(\w+)\.(\w+)\.(findUnique|findUniqueOrThrow|findFirst|findFirstOrThrow|findMany|create|"
    r"createMany|update|updateMany|upsert|delete|deleteMany|count|aggregate|groupBy)$",
)
_RAW_SQL_CALL = re.compile(r"\.\$(queryRaw|queryRawUnsafe|executeRaw|executeRawUnsafe)$")
_EXPRESS_METHODS = {"get", "post", "put", "patch", "delete", "all", "options", "head"}
_MAX_MOUNT_DEPTH = 6


def parse(path: str, data: bytes) -> Node | None:
    suffix = posixpath.splitext(path)[1]
    language = _LANGUAGES.get(suffix)
    if language is None:
        return None
    return Parser(language).parse(data).root_node


def walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def text(node: Node | None) -> str:
    if node is None or node.text is None:
        return ""
    return node.text.decode("utf-8", errors="replace")


def string_value(node: Node | None) -> str | None:
    if node is None:
        return None
    if node.type == "string":
        return text(node)[1:-1]
    if node.type == "template_string" and not any(
        c.type == "template_substitution" for c in node.children
    ):
        return text(node)[1:-1]
    return None


def line(node: Node) -> int:
    return node.start_point[0] + 1


def callee(node: Node) -> str:
    return text(node.child_by_field_name("function")).replace("?.", ".").replace(" ", "")


# --- body analysis -------------------------------------------------------------------------------


def _where_keys(call: Node) -> list[str]:
    args = call.child_by_field_name("arguments")
    first = args.named_children[0] if args is not None and args.named_children else None
    if first is None or first.type != "object":
        return []
    for pair in first.named_children:
        if pair.type == "pair" and text(pair.child_by_field_name("key")) == "where":
            value = pair.child_by_field_name("value")
            if value is not None and value.type == "object":
                keys = []
                for item in value.named_children:
                    if item.type == "pair":
                        keys.append(text(item.child_by_field_name("key")).strip("'\""))
                    elif item.type == "shorthand_property_identifier":
                        keys.append(text(item))
                return keys
    return []


@dataclass
class BodyFacts:
    guards: list[Guard] = field(default_factory=list)
    access: list[DataAccess] = field(default_factory=list)
    signature_check: SourceRef | None = None
    ownership_check: SourceRef | None = None


def dedupe_guards(guards: list[Guard]) -> list[Guard]:
    seen: set[tuple[str, str, int]] = set()
    unique = []
    for guard in guards:
        key = (guard.name, guard.ref.path, guard.ref.line)
        if key not in seen:
            seen.add(key)
            unique.append(guard)
    return unique


def analyze_body(body: Node, path: str) -> BodyFacts:
    facts = BodyFacts()
    guards, access = facts.guards, facts.access
    for node in walk(body):
        if node.type == "member_expression" and facts.ownership_check is None:
            prop = text(node.child_by_field_name("property"))
            owner = text(node.child_by_field_name("object"))
            if OWNERSHIP_REF.match(prop) and not REQUEST_INPUT.search(owner):
                facts.ownership_check = SourceRef(path=path, line=line(node))
        if node.type != "call_expression":
            continue
        name = callee(node)
        if WEBHOOK_VERIFY.search(name) and facts.signature_check is None:
            facts.signature_check = SourceRef(path=path, line=line(node))
        if AUTH_CALL.search(name):
            guards.append(Guard(kind="call", name=name, ref=SourceRef(path=path, line=line(node))))
        if match := _PRISMA_CALL.match(name):
            access.append(
                DataAccess(
                    kind="prisma",
                    operation=match.group(3),
                    model=match.group(2),
                    ref=SourceRef(path=path, line=line(node)),
                    filters=_where_keys(node),
                ),
            )
        elif match := _RAW_SQL_CALL.search(name):
            access.append(
                DataAccess(
                    kind="raw_sql",
                    operation=match.group(1),
                    ref=SourceRef(path=path, line=line(node)),
                ),
            )
    return facts


# --- Next.js -------------------------------------------------------------------------------------


def next_route_path(segment_path: str) -> str:
    parts = []
    for segment in segment_path.split("/"):
        if (
            not segment
            or (segment.startswith("(") and segment.endswith(")"))
            or segment.startswith("@")
        ):
            continue
        if segment.startswith("[[...") and segment.endswith("]]"):
            parts.append(f":{segment[5:-2]}*")
        elif segment.startswith("[...") and segment.endswith("]"):
            parts.append(f":{segment[4:-1]}+")
        elif segment.startswith("[") and segment.endswith("]"):
            parts.append(f":{segment[1:-1]}")
        else:
            parts.append(segment)
    return "/" + "/".join(parts)


def _functions(root: Node) -> dict[str, Node]:
    """Top-level function-like declarations by name (bodies)."""
    found: dict[str, Node] = {}
    for node in root.named_children:
        target = (
            node.child_by_field_name("declaration") if node.type == "export_statement" else node
        )
        if target is None:
            continue
        if target.type in ("function_declaration", "generator_function_declaration"):
            name = text(target.child_by_field_name("name"))
            body = target.child_by_field_name("body")
            if name and body is not None:
                found[name] = body
        elif target.type in ("lexical_declaration", "variable_declaration"):
            for declarator in target.named_children:
                if declarator.type != "variable_declarator":
                    continue
                value = declarator.child_by_field_name("value")
                name = text(declarator.child_by_field_name("name"))
                if value is not None and value.type in (
                    "arrow_function",
                    "function_expression",
                    "function",
                ):
                    body = value.child_by_field_name("body")
                    if body is not None:
                        found[name] = body
                elif value is not None and value.type == "call_expression":
                    found[name] = value  # wrapped handler, e.g. withAuth(async () => ...)
    return found


def _pattern_names(pattern: Node) -> list[str]:
    """Names bound by a destructuring pattern such as ``{ GET, POST: post }``."""
    names = []
    for item in pattern.named_children:
        if item.type == "shorthand_property_identifier_pattern":
            names.append(text(item))
        elif item.type == "pair_pattern":
            value = item.child_by_field_name("value")
            if value is not None and value.type == "identifier":
                names.append(text(value))
    return names


def _exports(root: Node) -> dict[str, tuple[str, Node]]:
    """Exported name -> (local name, export statement)."""
    exported: dict[str, tuple[str, Node]] = {}
    for node in root.named_children:
        if node.type != "export_statement":
            continue
        declaration = node.child_by_field_name("declaration")
        if declaration is not None:
            if declaration.type in ("function_declaration", "generator_function_declaration"):
                name = text(declaration.child_by_field_name("name"))
                exported[name] = (name, node)
            elif declaration.type in ("lexical_declaration", "variable_declaration"):
                for declarator in declaration.named_children:
                    target = declarator.child_by_field_name("name")
                    if target is not None and target.type == "object_pattern":
                        for name in _pattern_names(target):
                            exported[name] = (name, node)
                    elif name := text(target):
                        exported[name] = (name, node)
            continue
        for clause in node.named_children:
            if clause.type == "export_clause":
                for spec in clause.named_children:
                    local = text(spec.child_by_field_name("name"))
                    alias = text(spec.child_by_field_name("alias")) or local
                    exported[alias] = (local, node)
    return exported


def _default_export(root: Node) -> Node | None:
    for node in root.named_children:
        if node.type == "export_statement" and any(c.type == "default" for c in node.children):
            return (
                node.child_by_field_name("declaration")
                or node.child_by_field_name("value")
                or (node.named_children[-1] if node.named_children else None)
            )
    return None


def _uses_server(root: Node) -> bool:
    for node in root.named_children[:3]:
        if node.type == "expression_statement" and text(node).strip("'\"; ") == "use server":
            return True
    return False


def _handler_route(
    framework: Framework, method: str, route_path: str, path: str, body: Node, name: str
) -> Route:
    facts = analyze_body(body, path)
    guards = facts.guards
    if body.type == "call_expression" and AUTH_NAME.search(callee(body)):
        guards = [
            Guard(kind="wrapper", name=callee(body), ref=SourceRef(path=path, line=line(body))),
            *(g for g in guards if not (g.name == callee(body) and g.ref.line == line(body))),
        ]
    return Route(
        framework=framework,
        method=method,
        path=route_path,
        handler=SourceRef(path=path, line=line(body), symbol=name),
        guards=dedupe_guards(guards),
        data_access=facts.access,
        tags=action_tags(name) if framework == "nextjs-action" else tags_for(route_path, method),
        signature_check=facts.signature_check,
        ownership_check=facts.ownership_check,
    )


def is_middleware(inner: str) -> bool:
    return _MIDDLEWARE.match(inner) is not None


def nextjs_routes(path: str, root: Node, inner: str | None = None) -> list[Route]:
    """Routes declared by one file. ``inner`` is its path inside the Next.js project."""
    routes: list[Route] = []
    functions = _functions(root)
    inner = path if inner is None else inner
    if any(part.startswith("_") for part in inner.split("/")[:-1]):
        return routes  # private folders are not routable
    if match := _APP_ROUTE.match(inner):
        route_path = next_route_path(match.group(1) or "")
        for exported, (local, statement) in _exports(root).items():
            if exported in HTTP_METHODS:
                # Re-exported handlers (``export const { GET } = handlers``) are routes too;
                # their bodies live elsewhere, so only the export statement is analyzed.
                body = functions.get(local, statement)
                routes.append(
                    _handler_route("nextjs-app", exported, route_path, path, body, exported)
                )
    elif match := _PAGES_API.match(inner):
        segment = re.sub(r"/index$", "", match.group(1))
        default = _default_export(root)
        if default is not None:
            body = default
            if default.type == "identifier" and text(default) in functions:
                body = functions[text(default)]
            elif default.type in ("function_declaration", "arrow_function", "function_expression"):
                body = default.child_by_field_name("body") or default
            routes.append(
                _handler_route(
                    "nextjs-pages", "ANY", next_route_path(segment), path, body, "default"
                )
            )
    elif _uses_server(root):
        for exported, (local, _) in _exports(root).items():
            if local in functions:
                routes.append(
                    _handler_route(
                        "nextjs-action",
                        "POST",
                        f"action:{path}#{exported}",
                        path,
                        functions[local],
                        exported,
                    ),
                )
    return routes


@dataclass
class Middleware:
    path: str
    line: int
    authenticates: bool
    matchers: list[str]


def nextjs_middleware(path: str, root: Node) -> Middleware:
    authenticates = False
    matchers: list[str] = []
    for node in walk(root):
        if node.type == "call_expression" and (
            AUTH_CALL.search(callee(node)) or AUTH_NAME.search(callee(node))
        ):
            authenticates = True
        if node.type == "pair" and text(node.child_by_field_name("key")) == "matcher":
            value = node.child_by_field_name("value")
            if value is not None and value.type == "array":
                matchers.extend(s for c in value.named_children if (s := string_value(c)))
            elif (single := string_value(value)) is not None:
                matchers.append(single)
    for name, (local, _) in _exports(root).items():
        if name != "config" and (AUTH_NAME.search(name) or AUTH_NAME.search(local)):
            authenticates = True
    return Middleware(path=path, line=1, authenticates=authenticates, matchers=matchers)


def matcher_covers(matcher: str, route_path: str) -> bool:
    """Approximate Next.js matcher semantics (path-to-regexp, or a regex in parentheses)."""
    if matcher.startswith("/("):
        pattern = matcher
    else:
        pattern = re.sub(r":\w+\*", ".*", matcher)
        pattern = re.sub(r":\w+\+", ".+", pattern)
        pattern = re.sub(r":\w+", "[^/]+", pattern)
    try:
        return (
            re.fullmatch(pattern, route_path) is not None
            or re.fullmatch(pattern, route_path.rstrip("/") + "/") is not None
        )
    except re.error:
        return False


def apply_middleware(routes: list[Route], middleware: Middleware | None) -> list[Route]:
    if middleware is None or not middleware.authenticates:
        return routes
    updated = []
    for route in routes:
        if route.framework == "nextjs-action":
            covered = False
        elif not middleware.matchers:
            covered = True
        else:
            concrete = re.sub(r":\w+[*+]?", "x", route.path)
            covered = any(matcher_covers(m, concrete) for m in middleware.matchers)
        if covered:
            guard = Guard(
                kind="middleware",
                name=middleware.path,
                ref=SourceRef(path=middleware.path, line=middleware.line),
                inferred=True,
            )
            route = route.model_copy(update={"guards": [guard, *route.guards]})
        updated.append(route)
    return updated


# --- Express -------------------------------------------------------------------------------------


@dataclass
class ExpressFile:
    path: str
    apps: set[str] = field(default_factory=set)
    routers: set[str] = field(default_factory=set)
    routes: list[tuple[str, str, str, list[Guard], Node, int]] = field(default_factory=list)
    """(object, method, path, route-level guards, handler node, order)"""
    global_guards: list[tuple[str, Guard, int, str]] = field(default_factory=list)
    """(object, guard, order, path prefix it applies under; "" for everything)"""
    mounts: list[tuple[str, str, str, list[Guard], Guard | None, int]] = field(default_factory=list)
    """(object, prefix, last argument, guards before it, guard the last argument is, order).

    Whether the last argument is a router is only known once every file is parsed: an imported
    ``requireAuth`` is middleware, an imported ``usersRouter`` is a mount."""
    imports: dict[str, tuple[str, str | None]] = field(default_factory=dict)
    """Local name -> (module path, imported name; None for the default export)."""
    exported: str | None = None
    functions: dict[str, Node] = field(default_factory=dict)


def _resolve_import(source: str, spec: str) -> str | None:
    if not spec.startswith("."):
        return None
    return posixpath.normpath(posixpath.join(posixpath.dirname(source), spec))


def _guard_from_arg(node: Node, path: str) -> Guard | None:
    name = callee(node) if node.type == "call_expression" else text(node)
    if NOT_A_GUARD.match(name):
        return None
    if node.type in ("identifier", "member_expression", "call_expression") and AUTH_NAME.search(
        name
    ):
        return Guard(kind="middleware", name=name[:80], ref=SourceRef(path=path, line=line(node)))
    return None


def express_file(path: str, root: Node) -> ExpressFile | None:
    info = ExpressFile(path=path, functions=_functions(root))
    for node in walk(root):
        if node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            name = text(node.child_by_field_name("name"))
            if value is not None and value.type == "call_expression":
                fn = callee(value)
                if fn == "express":
                    info.apps.add(name)
                elif fn == "Router" or fn.endswith(".Router"):
                    info.routers.add(name)
                elif fn == "require":
                    args = value.child_by_field_name("arguments")
                    spec = (
                        string_value(args.named_children[0])
                        if args and args.named_children
                        else None
                    )
                    if spec and (resolved := _resolve_import(path, spec)):
                        binding = node.child_by_field_name("name")
                        if binding is not None and binding.type == "identifier":
                            info.imports[name] = (resolved, None)
                        elif binding is not None and binding.type == "object_pattern":
                            for item in binding.named_children:
                                if item.type == "shorthand_property_identifier_pattern":
                                    info.imports[text(item)] = (resolved, text(item))
                                elif item.type == "pair_pattern":
                                    key = text(item.child_by_field_name("key"))
                                    alias = text(item.child_by_field_name("value"))
                                    info.imports[alias] = (resolved, key)
        elif node.type == "import_statement":
            spec = string_value(node.child_by_field_name("source"))
            resolved = _resolve_import(path, spec) if spec else None
            clause = next((c for c in node.named_children if c.type == "import_clause"), None)
            if resolved and clause is not None:
                for item in clause.named_children:
                    if item.type == "identifier":
                        info.imports[text(item)] = (resolved, None)
                    elif item.type == "named_imports":
                        for specifier in item.named_children:
                            if specifier.type != "import_specifier":
                                continue
                            imported = text(specifier.child_by_field_name("name"))
                            local = text(specifier.child_by_field_name("alias")) or imported
                            info.imports[local] = (resolved, imported)
        elif (
            node.type == "assignment_expression"
            and text(node.child_by_field_name("left")) == "module.exports"
        ):
            info.exported = text(node.child_by_field_name("right"))
        elif node.type == "export_statement" and any(c.type == "default" for c in node.children):
            default = node.named_children[-1] if node.named_children else None
            if default is not None and default.type == "identifier":
                info.exported = text(default)
        elif node.type == "call_expression":
            member = node.child_by_field_name("function")
            if member is None or member.type != "member_expression":
                continue
            obj = text(member.child_by_field_name("object"))
            prop = text(member.child_by_field_name("property"))
            args = node.child_by_field_name("arguments")
            values = list(args.named_children) if args is not None else []
            order = node.start_byte
            if prop in _EXPRESS_METHODS and len(values) >= 2:
                route_path = string_value(values[0])
                if route_path is None or not route_path.startswith("/"):
                    continue
                guards = [g for v in values[1:-1] if (g := _guard_from_arg(v, path))]
                info.routes.append(
                    (obj, prop.upper().replace("ALL", "ANY"), route_path, guards, values[-1], order)
                )
            elif prop == "use" and values:
                prefix = string_value(values[0])
                rest = values[1:] if prefix is not None else values
                target = rest[-1] if rest else None
                if target is not None and target.type == "identifier":
                    guards = [g for v in rest[:-1] if (g := _guard_from_arg(v, path))]
                    info.mounts.append(
                        (
                            obj,
                            prefix or "",
                            text(target),
                            guards,
                            _guard_from_arg(target, path),
                            order,
                        ),
                    )
                else:
                    guards = [g for v in rest if (g := _guard_from_arg(v, path))]
                    info.global_guards.extend((obj, g, order, prefix or "") for g in guards)
    if not (info.routes or info.mounts or info.apps):
        return None
    return info


def _join(prefix: str, path: str) -> str:
    return "/" + "/".join(p for p in (prefix.strip("/"), path.strip("/")) if p)


def _under(prefix: str, path: str) -> bool:
    prefix = prefix.rstrip("/")
    return not prefix or path == prefix or path.startswith(prefix + "/")


def _guards_before(info: ExpressFile, obj: str, order: int, path: str) -> list[Guard]:
    return [
        guard
        for owner, guard, at, prefix in info.global_guards
        if owner == obj and at < order and _under(prefix, path)
    ]


def express_routes(files: dict[str, ExpressFile]) -> list[Route]:
    by_module: dict[str, ExpressFile] = {}
    for path, info in files.items():
        stem = posixpath.splitext(path)[0]
        by_module[stem] = info
        if stem.endswith("/index"):
            by_module[stem[: -len("/index")]] = info

    def mount_target(info: ExpressFile, target: str) -> tuple[ExpressFile, str] | None:
        if target in info.routers or target in info.apps:
            return info, target
        if target in info.imports:
            module_path, imported = info.imports[target]
            module = by_module.get(module_path)
            name = imported or (module.exported if module is not None else None)
            if module is not None and name and (name in module.routers or name in module.apps):
                return module, name
        return None

    # A ``use`` whose last argument is not a router is middleware for everything after it.
    for info in files.values():
        mounts = []
        for owner, prefix, target, guards, target_guard, order in info.mounts:
            if mount_target(info, target) is not None:
                mounts.append((owner, prefix, target, guards, target_guard, order))
            else:
                extra = [target_guard] if target_guard is not None else []
                info.global_guards.extend((owner, g, order, prefix) for g in [*guards, *extra])
        info.mounts = mounts

    routes: list[Route] = []

    def emit(info: ExpressFile, obj: str, prefix: str, inherited: list[Guard], depth: int) -> None:
        if depth > _MAX_MOUNT_DEPTH:
            return
        for owner, method, route_path, guards, handler, order in info.routes:
            if owner != obj:
                continue
            before = _guards_before(info, obj, order, route_path)
            body = handler
            symbol = "handler"
            if handler.type == "identifier" and text(handler) in info.functions:
                symbol = text(handler)
                body = info.functions[symbol]
            elif handler.type in ("arrow_function", "function_expression", "function"):
                body = handler.child_by_field_name("body") or handler
            facts = analyze_body(body, info.path)
            full = _join(prefix, route_path)
            routes.append(
                Route(
                    framework="express",
                    method=method,
                    path=full,
                    handler=SourceRef(path=info.path, line=line(handler), symbol=symbol),
                    guards=dedupe_guards([*inherited, *before, *guards, *facts.guards]),
                    data_access=facts.access,
                    tags=tags_for(full, method),
                    signature_check=facts.signature_check,
                    ownership_check=facts.ownership_check,
                ),
            )
        for owner, mount_prefix, target, guards, _, order in info.mounts:
            if owner != obj:
                continue
            before = _guards_before(info, obj, order, mount_prefix or "/")
            next_prefix = _join(prefix, mount_prefix) if mount_prefix else prefix
            found = mount_target(info, target)
            if found is not None:
                emit(found[0], found[1], next_prefix, [*inherited, *before, *guards], depth + 1)

    mounted = {
        (id(found[0]), found[1])
        for info in files.values()
        for _, _, target, _, _, _ in info.mounts
        if (found := mount_target(info, target)) is not None
    }
    roots = [
        (info, app)
        for info in files.values()
        for app in sorted(info.apps)
        if (id(info), app) not in mounted
    ]
    if not roots:
        # No application object: report routers that are never mounted, without a prefix.
        roots = [
            (info, router)
            for info in files.values()
            for router in sorted(info.routers)
            if (id(info), router) not in mounted
        ]
    for info, obj in roots:
        emit(info, obj, "", [], 0)
    return routes
