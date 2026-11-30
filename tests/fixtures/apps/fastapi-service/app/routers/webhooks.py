import hashlib
import hmac
import os

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/webhooks")


@router.post("/payments")
async def payments_webhook(request: Request) -> dict[str, bool]:
    payload = await request.body()
    signature = request.headers.get("x-signature", "")
    secret = os.environ.get("PAYMENTS_WEBHOOK_SECRET", "").encode()
    expected = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401)
    return {"ok": True}


@router.post("/shipping")
async def shipping_webhook(event: dict[str, str]) -> dict[str, bool]:
    return {"queued": bool(event)}
