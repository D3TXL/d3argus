from fastapi import Depends, FastAPI

from app.deps import require_admin
from app.routers import admin, items, webhooks

from .routers.health import router as health_router

app = FastAPI(title="Inventory")

app.include_router(health_router)
app.include_router(items.router, prefix="/api")
app.include_router(admin.router, prefix="/api/admin", dependencies=[Depends(require_admin)])
app.include_router(webhooks.router)
