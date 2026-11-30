"""Next.js and Express extraction on small inline sources."""

import pytest

from d3argus.context import javascript as js
from d3argus.context.model import Route


def routes_of(path: str, source: str, inner: str | None = None) -> list[Route]:
    root = js.parse(path, source.encode())
    assert root is not None
    return js.nextjs_routes(path, root, inner)


def express(files: dict[str, str]) -> dict[tuple[str, str], Route]:
    parsed = {}
    for path, source in files.items():
        root = js.parse(path, source.encode())
        assert root is not None
        info = js.express_file(path, root)
        if info is not None:
            parsed[path] = info
    return {(r.method, r.path): r for r in js.express_routes(parsed)}


@pytest.mark.parametrize(
    ("segments", "expected"),
    [
        ("", "/"),
        ("(marketing)/blog/[slug]", "/blog/:slug"),
        ("docs/[...parts]", "/docs/:parts+"),
        ("shop/[[...filters]]", "/shop/:filters*"),
        ("@modal/photos/[id]", "/photos/:id"),
    ],
)
def test_next_route_paths(segments: str, expected: str) -> None:
    assert js.next_route_path(segments) == expected


@pytest.mark.parametrize(
    ("matcher", "path", "covered"),
    [
        ("/dashboard/:path*", "/dashboard", True),
        ("/dashboard/:path*", "/dashboard/a/b", True),
        ("/dashboard/:path*", "/api/x", False),
        ("/api/:path+", "/api", False),
        ("/((?!api|_next/static|favicon.ico).*)", "/settings", True),
        ("/((?!api|_next/static|favicon.ico).*)", "/api/users", False),
        ("/([unbalanced", "/x", False),
    ],
)
def test_middleware_matchers(matcher: str, path: str, covered: bool) -> None:
    assert js.matcher_covers(matcher, path) is covered


def test_app_router_methods_and_wrapped_handlers() -> None:
    found = routes_of(
        "app/api/items/[id]/route.ts",
        """
        export async function GET() { const s = await getServerSession(); }
        export const DELETE = withAuth(async () => {});
        export const config = {};
        function helper() {}
        """,
    )
    by_method = {r.method: r for r in found}
    assert set(by_method) == {"GET", "DELETE"}
    assert [g.name for g in by_method["GET"].guards] == ["getServerSession"]
    assert [g.kind for g in by_method["DELETE"].guards] == ["wrapper"]
    assert by_method["GET"].path == "/api/items/:id"


def test_private_folders_and_non_route_files_are_ignored() -> None:
    assert routes_of("app/_lib/route.ts", "export function GET() {}") == []
    assert routes_of("app/page.tsx", "export default function Page() {}") == []


def test_server_actions_need_the_directive() -> None:
    body = "export async function removeTeam(id) { await db.team.delete({ where: { id } }); }"
    assert routes_of("lib/actions.ts", body) == []
    (action,) = routes_of("lib/actions.ts", f'"use server";\n{body}')
    assert action.framework == "nextjs-action"
    assert action.method == "POST"
    assert "destructive" in action.tags
    assert "sensitive" in action.tags
    assert action.data_access[0].model == "team"


def test_middleware_without_matcher_covers_routes_but_not_actions() -> None:
    root = js.parse("middleware.ts", b"export default clerkMiddleware();")
    assert root is not None
    middleware = js.nextjs_middleware("middleware.ts", root)
    route = routes_of("app/api/x/route.ts", "export function POST() {}")
    action = routes_of("a.ts", '"use server";\nexport async function save() {}')
    applied = js.apply_middleware([*route, *action], middleware)
    assert applied[0].guards[0].inferred
    assert not applied[1].guards


def test_middleware_that_does_not_authenticate_adds_nothing() -> None:
    root = js.parse("middleware.ts", b"export function middleware(req) { return next(); }")
    assert root is not None
    middleware = js.nextjs_middleware("middleware.ts", root)
    route = routes_of("app/api/x/route.ts", "export function POST() {}")
    assert js.apply_middleware(route, middleware)[0].guards == []


def test_express_guard_order_matters() -> None:
    found = express(
        {
            "server.js": """
            const express = require("express");
            const app = express();
            app.get("/before", (req, res) => res.end());
            app.use(requireAuth);
            app.get("/after", (req, res) => res.end());
            """,
        },
    )
    assert not found[("GET", "/before")].guarded
    assert found[("GET", "/after")].guarded


def test_prefix_scoped_middleware() -> None:
    found = express(
        {
            "server.ts": """
            import express from "express";
            import { requireAuth } from "./auth";
            const app = express();
            app.use("/api", requireAuth);
            app.get("/api/me", (req, res) => res.end());
            app.get("/apis", (req, res) => res.end());
            app.post("/login", (req, res) => res.end());
            """,
            "auth.ts": "export function requireAuth(req, res, next) { next(); }",
        },
    )
    assert found[("GET", "/api/me")].guarded
    assert not found[("GET", "/apis")].guarded
    assert not found[("POST", "/login")].guarded


def test_session_middleware_is_not_authentication() -> None:
    found = express(
        {
            "server.js": """
            const app = require("express")();
            const express = require("express");
            const api = express();
            api.use(session({ secret: "x" }));
            api.use(passport.session());
            api.post("/items", (req, res) => res.end());
            """,
        },
    )
    assert not found[("POST", "/items")].guarded


def test_express_routers_across_files_with_prefixes() -> None:
    found = express(
        {
            "src/app.ts": """
            import express from "express";
            import { adminRouter } from "./admin";
            import teams from "./teams/index";
            const app = express();
            app.use("/admin", ensureAuthenticated, adminRouter);
            app.use("/api/teams", teams);
            """,
            "src/admin.ts": """
            import { Router } from "express";
            export const adminRouter = Router();
            adminRouter.delete("/users/:id", (req, res) => res.end());
            """,
            "src/teams/index.ts": """
            const router = require("express").Router();
            router.get("/:teamId", async (req, res) => {
              res.json(await prisma.team.findFirst({ where: { id: req.params.teamId } }));
            });
            export default router;
            """,
        },
    )
    assert set(found) == {("DELETE", "/admin/users/:id"), ("GET", "/api/teams/:teamId")}
    assert [g.name for g in found[("DELETE", "/admin/users/:id")].guards] == ["ensureAuthenticated"]
    team = found[("GET", "/api/teams/:teamId")]
    assert not team.guarded
    assert team.data_access[0].filters == ["id"]


def test_ownership_reads_ignore_request_input() -> None:
    (route,) = routes_of(
        "app/api/x/[id]/route.ts",
        "export async function GET(req) { const id = req.query.orgId; }",
    )
    assert route.ownership_check is None
    (route,) = routes_of(
        "app/api/x/[id]/route.ts",
        "export async function GET() { if (doc.ownerId !== me.id) throw 1; }",
    )
    assert route.ownership_check is not None


def test_syntax_errors_do_not_raise() -> None:
    root = js.parse("app/api/x/route.ts", b"export async function GET( {{{")
    assert root is not None
    js.nextjs_routes("app/api/x/route.ts", root)
    assert js.parse("styles.css", b"body{}") is None
