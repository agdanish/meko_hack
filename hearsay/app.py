"""The comparison page. It runs offline and holds no patient data."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .demo import MODES, run

app = FastAPI(title="Hearsay")


@app.get("/api/comparison")
def comparison() -> dict:
    return {"modes": MODES, "runs": {mode: run(mode) for mode in MODES}}


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))
