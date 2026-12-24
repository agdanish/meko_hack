const main = document.getElementById("main");
let list = null;

async function load() {
  const { waiting, settled } = await api("api/ward");
  if (!list) {
    const choices = await api("api/choices");
    main.replaceChildren();
    list = add(main, "div");
    add(main, "h2", "Add a note").id = "note";
    noteForm(main, choices, {}, () => show(load));
  }
  list.replaceChildren();
  const everyone = [...waiting.map((w) => ({ ...w, waits: true })), ...settled];
  if (!everyone.length) { add(list, "p", "Nobody is on file yet. Add a note to start."); return; }
  everyone.sort((a, b) => a.patient.localeCompare(b.patient, "en", { numeric: true }));
  const rows = add(list, "ul", "", "people");
  everyone.forEach((p) => {
    const row = add(rows, "li");
    link(add(row, "b"), p.patient, page("why", p.patient, p.topic));
    const says = add(row, "span");
    label(says, p.status, false, p.topic);
    if (p.status === "unknown") add(says, "span", p.bare ? `${first(p.topic)} was written down with no evidence` : p.raised ? `A document about ${p.topic} is on file, with no conclusion yet` : `No claim of ${p.topic}`, "why");
    const next = add(row, "span");
    if (p.waits) link(next, "Decision waiting", "review.html");
  });
}

keepShowing(load, "The patients didn’t load.");
