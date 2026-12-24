function ordered(cell, step) {
  const stopped = step.outcome === "ask_first";
  add(cell, "span", stopped ? "Asks the prescriber first" : "Drug order goes ahead", "label");
  cell.classList.toggle("bad", !stopped);
}

function draw({ modes, runs }) {
  const [head, body] = [document.querySelector("#steps thead tr"), document.querySelector("#steps tbody")];
  const names = Object.keys(modes);
  names.forEach((m, i) => {
    const end = runs[m].at(-1), box = add(document.getElementById("results"), "li", "", "c" + i);
    add(box, "span", modes[m]);
    ordered(box, end);
    add(box, "span", end.why, "why");
  });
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
        ordered(cell, now);
      } else {
        label(cell, now.status, now.review);
        cell.classList.toggle("changed", Boolean(before) && before.status !== now.status);
      }
      add(cell, "span", now.why, "why");
    });
  });
}

api("api/comparison")
  .then(draw)
  .catch(() => { document.querySelector("#steps td").textContent = "The comparison didn’t load. Check that the server is still running, then reload this page."; });
