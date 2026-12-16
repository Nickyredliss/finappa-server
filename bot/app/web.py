from __future__ import annotations

import hmac
from typing import Awaitable, Callable, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse

from .config import Config
from .db import Database

Notifier = Callable[[Optional[int], str, float], Awaitable[None]]


def create_app(db: Database, cfg: Config, notifier: Optional[Notifier] = None) -> FastAPI:
    app = FastAPI(title="binop tracking", docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    @app.get("/go/{tg_id}")
    async def go(tg_id: int, signal: int = 0) -> RedirectResponse:
        url = cfg.broker_url(tg_id)
        if not url:
            raise HTTPException(status_code=404, detail="broker link is not configured")
        db.log_click(tg_id, cfg.broker_name, f"{tg_id}:{signal}")
        return RedirectResponse(url, status_code=302)

    @app.api_route("/postback", methods=["GET", "POST"])
    async def postback(request: Request) -> dict:
        params = dict(request.query_params)
        if request.method == "POST":
            form = await request.form()
            params.update({key: str(value) for key, value in form.items()})

        secret = params.get("secret", "")
        if not hmac.compare_digest(secret, cfg.postback_secret):
            raise HTTPException(status_code=403, detail="bad secret")

        sub1 = params.get("sub1", "")
        tg_id = int(sub1) if sub1.isdigit() else None
        event_type = params.get("event") or "reg"
        try:
            amount = float(params.get("sum") or 0)
        except ValueError:
            amount = 0.0

        payload = params.get("payload") or f"sum={amount}"
        db.log_event(tg_id, event_type, payload)
        if notifier is not None:
            try:
                await notifier(tg_id, event_type, amount)
            except Exception:
                pass
        return {"ok": True}

    return app
