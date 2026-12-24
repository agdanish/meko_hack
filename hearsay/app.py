"""The web server: the pages, their data, and the plug-in for other agents at /mcp.

Meant for one person on their own computer. There is no login: a clinician picks their name.
"""
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .desk import CHANGES, Desk
from .gateway import Gateway
from .plugin import make_plugin
from .reader import read as read_words


class NewRuling(BaseModel):
    clinician: str
    patient: str
    topic: str
    status: str
    read: list[str]         # the evidence that was on the screen


class NewNote(BaseModel):
    agent: str
    patient: str
    topic: str
    kind: str
    form: str = ""
    title: str
    author: str
    written_on: str
    text: str


class NewOrder(BaseModel):
    patient: str
    topic: str
    drug: str
    emergency: bool = False


class NewRecall(BaseModel):
    agent: str
    patient: str
    topic: str


def make_app(gateway: Gateway | None = None, reader=read_words) -> FastAPI:
    desk = Desk(gateway, reader)
    plugin = make_plugin(desk)
    # Its own checks already refuse other websites and other host names.
    plugin_routes = plugin.streamable_http_app(stateless_http=True, json_response=True).routes
    app = FastAPI(title="Hearsay", lifespan=lambda _: plugin.session_manager.run())
    # Only pages opened from this computer may talk to it.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.get("/api/{what}")
    def read(what: str, request: Request) -> JSONResponse:
        status, answer = desk.answer(what, dict(request.query_params)) if what not in CHANGES else (405, {})
        return JSONResponse(answer, status)

    # The X-Hearsay header is there because another website can't send it without permission.
    def send(what: str, new: BaseModel) -> JSONResponse:
        status, answer = desk.answer(what, new.model_dump())
        return JSONResponse(answer, status)

    @app.post("/api/rulings")
    def rulings(new: NewRuling, x_hearsay: str = Header()) -> JSONResponse:
        return send("rulings", new)

    @app.post("/api/notes")
    def notes(new: NewNote, x_hearsay: str = Header()) -> JSONResponse:
        return send("notes", new)

    @app.post("/api/orders")
    def orders(new: NewOrder, x_hearsay: str = Header()) -> JSONResponse:
        return send("orders", new)

    # It changes nothing, but each search counts against a Meko account, so another website mustn't be able to ask.
    @app.post("/api/recalls")
    def recalls(new: NewRecall, x_hearsay: str = Header()) -> JSONResponse:
        return send("recalls", new)

    app.router.routes.extend(plugin_routes)
    app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
    return app
