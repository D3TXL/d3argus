"""Names and paths that carry security meaning. Kept in one place so they can be reviewed."""

import re

AUTH_CALL = re.compile(
    r"(^|\.)(auth|getServerSession|getSession|getServerAuthSession|currentUser|getCurrentUser|"
    r"getToken|getUser|getAuth|requireAuth|requireUser|requireSession|requireAdmin|requireRole|"
    r"verifyToken|verifySession|validateRequest|withAuth|protect|ensureAuthenticated|"
    r"isAuthenticated|checkAuth|authenticate|authorize|getKindeServerSession|"
    r"authenticateRequest|withApiAuthRequired|getIronSession|"
    r"get_current_user|get_current_active_user|require_user|require_auth|require_admin|"
    r"require_role|verify_token|verify_jwt|decode_token|check_permissions?|has_permission|"
    r"authenticate_user|get_user_from_token|login_required)$",
)
"""Calls that establish who the caller is."""

AUTH_NAME = re.compile(
    r"(auth|login|session|token|jwt|passport|protect|require_?user|current_?user|"
    r"permission|admin|role|guard|verify|security|oauth|api_?key|clerk)",
    re.IGNORECASE,
)
"""Middleware or dependency names that look like an authentication or authorization check."""

NOT_A_GUARD = re.compile(
    r"^(session|cookieSession|expressSession|passport\.initialize|passport\.session|"
    r"csrf|csurf|lusca\.csrf|rateLimit|tokenBucket|sessionMiddleware|SessionMiddleware)$",
)
"""Middleware that manages sessions or tokens without deciding who may call the route."""

_OWNERS = (
    r"(user|owner|author|creator|account|org|organization|organisation|tenant|team|workspace|"
    r"company|customer)"
)
OWNERSHIP_FIELD = re.compile(rf"^{_OWNERS}(_?id|Id|ID)?$")
"""Filter keys that scope a query to an owner or tenant (``orgId``, or a relation like ``user``)."""

OWNERSHIP_REF = re.compile(rf"^{_OWNERS}(_id|Id|ID)$")
"""Properties that hold an owner or tenant identifier (``project.ownerId``, ``item.owner_id``)."""

REQUEST_INPUT = re.compile(r"(^|\.)(params|query|body|searchParams|path_params|query_params)$")
"""Objects holding caller-controlled input; reading an id from them is not an ownership check."""

WEBHOOK_VERIFY = re.compile(
    r"(constructEvent|verifyWebhook|verify_signature|verifySignature|validateSignature|"
    r"compare_digest|timingSafeEqual|Webhook\.verify|webhooks\.verify|construct_event|"
    r"verify_webhook)",
)

PUBLIC_PATH = re.compile(
    r"(^|/)(login|logout|signin|sign-in|signup|sign-up|register|forgot|reset|callback|health|"
    r"healthz|status|ping|public|webhooks?|auth|oauth|csrf|well-known|robots|sitemap|favicon)"
    r"(/|$|\.)",
    re.IGNORECASE,
)
"""Endpoints that are expected to work without a signed-in user."""

SENSITIVE_PATH = re.compile(
    r"(^|/)(admin|billing|payments?|checkout|invoices?|subscriptions?|users?|members?|"
    r"accounts?|orgs?|organizations?|tenants?|teams?|roles?|permissions?|invites?|api-?keys?|"
    r"tokens?|settings|export|delete|upload|webhooks?)(/|$)",
    re.IGNORECASE,
)

HTTP_METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")


def action_tags(name: str) -> list[str]:
    """Tags for a server action, from its exported name (it has no URL path)."""
    tags = ["server-action"]
    lower = name.lower()
    if lower.startswith(("delete", "remove", "destroy", "purge", "drop")):
        tags.append("destructive")
    if "admin" in lower:
        tags.append("admin")
    if re.search(r"(billing|payment|checkout|subscription|invoice|refund)", lower):
        tags.append("payments")
    if re.search(r"(user|member|role|permission|invite|apikey|api_key|token|org|team)", lower):
        tags.append("sensitive")
    return tags


def tags_for(path: str, method: str) -> list[str]:
    tags: list[str] = []
    lower = path.lower()
    if re.search(r"(^|/)admin(/|$)", lower):
        tags.append("admin")
    if re.search(r"(^|/)(billing|payments?|checkout|subscriptions?|invoices?)(/|$)", lower):
        tags.append("payments")
    if "webhook" in lower:
        tags.append("webhook")
    if PUBLIC_PATH.search(lower):
        tags.append("public-by-design")
    if SENSITIVE_PATH.search(lower):
        tags.append("sensitive")
    if method == "DELETE":
        tags.append("destructive")
    if re.search(r"[:{*]", path):
        tags.append("by-identifier")
    return tags
