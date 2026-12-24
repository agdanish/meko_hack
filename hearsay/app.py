"""The web server: the pages, their data, and the plug-in for other agents at /mcp.

Meant for one person on their own computer. There is no login: a clinician picks their name.
"""
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .desk import Desk
from .gateway import Gateway
from .plugin import make_plugin


class NewRuling(BaseModel):
    clinician: str
    patient: str
    topic: str
    status: str
    read: list[str]         # the evidence that was on the screen


def make_app(gateway: Gateway | None = None) -> FastAPI:
    desk = Desk(gateway)
    plugin = make_plugin(desk)
    # Its own checks already refuse other websites and other host names.
    plugin_routes = plugin.streamable_http_app(stateless_http=True, json_response=True).routes
    app = FastAPI(title="Hearsay", lifespan=lambda _: plugin.session_manager.run())
    # Only pages opened from this computer may talk to it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.get("/api/{what}")
    def read(what: str, request: Request) -> JSONResponse:
        status, answer = desk.answer(what, dict(request.query_params)) if what != "rulings" else (405, {})
        return JSONResponse(answer, status)

    @app.post("/api/rulings")
    def rulings(new: NewRuling, x_hearsay: str = Header()) -> JSONResponse:
        # The header is there because another website can't send it without permission.
        status, answer = desk.answer("rulings", new.model_dump())
        return JSONResponse(answer, status)

    app.router.routes.extend(plugin_routes)
    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app
