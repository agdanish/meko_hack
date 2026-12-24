const LABELS = {
  unknown: ["Not established"], possible: ["Epilepsy", "?"], probable: ["Probably epilepsy"],
  confirmed: ["Epilepsy"], ruled_out: ["", "", "Epilepsy"],
};
const add = (parent, tag, text = "", cls = "") => {
  const el = parent.appendChild(document.createElement(tag));
  el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const day = (iso) => new Date(iso + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

function label(cell, status, review) {
  const [plain, mark, struck] = LABELS[status];
  const el = add(cell, "span", plain, "label");
  if (mark) add(el, "i", mark);
  if (review) el.append(", under review");
  if (struck) { add(el, "s", struck); el.append(" ruled out"); }
}

function draw({ modes, runs }) {
  const [head, body] = [document.querySelector("thead tr"), document.querySelector("tbody")];
  const names = Object.keys(modes);
  names.forEach((m, i) => { add(head, "th", modes[m], "c" + i).scope = "col"; });
  body.replaceChildren();
  runs[names[0]].forEach((step, n) => {
    const row = add(body, "tr", "", step.order ? "order" : "");
    const first = add(row, "th");
    first.scope = "row";
    add(first, "b", step.document);
    add(first, "span", `${day(step.date)}, ${step.agent}`);
    if (step.text) add(first, "q", step.text);
    names.forEach((m, i) => {
      const now = runs[m][n], before = runs[m][n - 1];
      const cell = add(row, "td", "", "c" + i);
      cell.dataset.mode = modes[m];
      if (now.order) {
        const stopped = now.outcome === "ask_first";
        add(cell, "span", stopped ? "Asks the prescriber first" : "Drug order goes ahead", "label");
        cell.classList.toggle("bad", !stopped);
      } else {
        label(cell, now.status, now.review);
        cell.classList.toggle("changed", Boolean(before) && before.status !== now.status);
      }
      add(cell, "span", now.why, "why");
    });
  });
}

fetch("api/comparison")
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then(draw)
  .catch(() => { document.querySelector("tbody td").textContent = "The comparison didn’t load. Check that the server is still running, then reload this page."; });
