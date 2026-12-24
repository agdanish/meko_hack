"""Build the demo as plain files that any web host can serve.

The visitor's browser runs this same Python code (through Pyodide), so there is no server and
nothing they do leaves their computer. Notes and rulings are kept until they close the tab.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
MODULES = ("__init__", "rules", "meko", "gateway", "reader", "scenario", "demo", "access", "attack", "fhir", "plain", "desk")


def build(folder: Path) -> None:
    if folder.exists() and any(folder.iterdir()):
        raise SystemExit(f"{folder} isn't empty. Choose a new folder.")
    shutil.copytree(HERE / "web", folder, dirs_exist_ok=True)
    shutil.copy(HERE / "in_page.js", folder)
    (folder / "hearsay.json").write_text(json.dumps({f"{m}.py": (HERE / f"{m}.py").read_text() for m in MODULES}))
    for page in folder.glob("*.html"):
        text = page.read_text()
        page.write_text(text.replace('<script src="common.js">', '<script src="in_page.js"></script>\n<script src="common.js">'))
