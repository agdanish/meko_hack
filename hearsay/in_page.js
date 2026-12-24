// Runs Hearsay's own Python inside the page, in place of the server. Only used by `python -m hearsay site`.
(() => {
  const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
  const KEPT = "hearsay-changes";
  const kept = () => JSON.parse(sessionStorage.getItem(KEPT) || "[]");
  const bar = document.createElement("p");
  bar.className = "in-page";
  bar.setAttribute("role", "status");
  bar.textContent = "Starting the demo. The first visit downloads about 7 MB.";
  document.body.prepend(bar);

  async function start() {
    const [{ loadPyodide }, files] = await Promise.all([
      import(`${PYODIDE}pyodide.mjs`), fetch("hearsay.json").then((r) => r.json())]);
    const python = await loadPyodide({ indexURL: PYODIDE });
    python.FS.mkdirTree("/app/hearsay");
    Object.entries(files).forEach(([name, text]) => python.FS.writeFile(`/app/hearsay/${name}`, text));
    python.runPython(`
import json, sys
sys.path.insert(0, "/app")
from hearsay.desk import Desk
desk = Desk()
def answer(what, asked):
    return json.dumps(desk.answer(what, json.loads(asked)))
`);
    const answer = python.globals.get("answer");
    // Each page starts afresh, so give it back the notes and rulings from earlier pages.
    kept().forEach(([what, body]) => answer(what, JSON.stringify(body)));
    bar.textContent = "This demo runs entirely in your browser, with invented patients. ";
    const again = document.createElement("button");
    again.className = "plain";
    again.textContent = "Start again";
    again.onclick = () => { sessionStorage.removeItem(KEPT); location.reload(); };
    bar.append(again);
    return answer;
  }

  const started = start();
  started.catch(() => { bar.textContent = "The demo couldn’t start. It needs a recent browser and access to cdn.jsdelivr.net."; });

  window.hearsayInPage = async (path, body) => {
    const answer = await started;
    const url = new URL(path, location.href);
    const what = url.pathname.split("/").pop();
    const [status, found] = JSON.parse(answer(what, JSON.stringify(body || Object.fromEntries(url.searchParams))));
    if (status !== 200) throw new Error(found.detail);
    if (body && ["notes", "rulings", "recalls"].includes(what)) sessionStorage.setItem(KEPT, JSON.stringify([...kept(), [what, body]]));
    return found;
  };
})();
