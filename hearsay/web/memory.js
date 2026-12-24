const main = document.getElementById("main");
const about = (m) => `${m.patient}, ${m.topic}`;
let shared = null, refused, notes, who, choose;

function group(list) {
  const groups = new Map();
  list.forEach((m) => groups.set(about(m), [...(groups.get(about(m)) || []), m]));
  return [...groups].sort(([a], [b]) => a.localeCompare(b, "en", { numeric: true }));
}

function searchForm(parent, agents) {
  const form = add(parent, "form", "", "sheet");
  who = field(form, "Search as", "select");
  options(who, Object.keys(agents).map((a) => [a, first(a)]));
  choose = field(form, "About", "select");
  sends(form, "Search Meko", async (answer) => {
    const [patient, topic] = JSON.parse(choose.value);
    const got = await api("api/recalls", { agent: who.value, patient, topic });
    answer.replaceChildren();
    if (got.refused) {
      add(answer, "p", "Refused", "label");
      add(answer, "p", got.refused);
      await show(load);
      return;
    }
    if (got.access === "limited") add(answer, "p", `${first(who.value)} can search collective memory only, so other agents’ claims don’t reach it.`);
    const part = (title, list) => {
      if (!list.length) return;
      add(answer, "h3", title);
      const rows = add(answer, "ul", "", "evidence");
      list.forEach((m) => memory(rows, m));
    };
    part("From collective memory", got.found.filter((m) => m.shared));
    part("From agents’ memories", got.found.filter((m) => !m.shared));
    if (!got.found.length) add(answer, "p", "Meko found nothing for that.");
    if (got.ignored) add(answer, "p", `${got.ignored} more left out: about someone else, or not signed by Hearsay.`, "why");
  });
}

async function load() {
  const { memories, agents, means, live } = await api("api/memories");
  if (!shared) {
    main.replaceChildren();
    if (!live) add(main, "p", "This page is using an offline stand-in for Meko, which keeps nothing once it stops.", "care");
    add(main, "h2", "Shared with every agent");
    add(main, "p", "Clinicians’ rulings, and lessons that name no patient. These go into Meko’s collective memory.");
    shared = add(main, "ul", "", "evidence");
    add(main, "h2", "Search as an agent");
    add(main, "p", "This runs the search an agent runs before it makes a claim.");
    searchForm(main, agents);
    add(main, "h2", "Who may see what");
    const levels = add(main, "ul", "", "evidence");
    Object.entries(means).forEach(([level, text]) => {
      const row = add(levels, "li");
      add(row, "b", Object.keys(agents).filter((a) => agents[a] === level).map(first).join(", "));
      add(row, "p", `${text}.`);
    });
    add(main, "p", "Any other agent gets the same view as pharmacy. Agents give their own names, and nothing proves them yet.", "why");
    add(main, "h2", "Refused");
    refused = add(main, "ul", "", "evidence");
    add(main, "h2", "Who wrote it, and who recalled it");
    notes = add(main, "div");
  }
  const everyone = memories.filter((m) => m.shared), groups = group(memories.filter((m) => m.patient && m.type !== "refusal"));
  shared.replaceChildren();
  everyone.forEach((m) => recalled(memory(shared, m), m));
  if (!everyone.length) add(shared, "li", "Nothing yet.");
  refused.replaceChildren();
  const tries = memories.filter((m) => m.type === "refusal");
  tries.forEach((m) => { const row = add(refused, "li"); add(row, "p", m.text); add(row, "span", day(m.date)); });
  if (!tries.length) add(refused, "li", "Nothing has been refused.");
  const was = choose.value;
  options(choose, groups.map(([name, [m]]) => [JSON.stringify([m.patient, m.topic]), name]));
  if ([...choose.options].some((o) => o.value === was)) choose.value = was;
  const open = new Set([...notes.querySelectorAll("details[open]")].map((d) => d.dataset.name));
  const before = notes.childNodes.length;
  notes.replaceChildren();
  groups.forEach(([name, list], i) => {
    const box = add(notes, "details", "", "group");
    box.dataset.name = name;
    box.open = before ? open.has(name) : i === 0;
    const writers = new Set(list.map((m) => m.by)).size, times = list.reduce((n, m) => n + m.recalled_by.length, 0);
    add(box, "summary", `${name}: ${many(list.length, "memory", "memories")}, ${many(writers, "writer", "writers")}, recalled ${many(times, "time", "times")} by others`);
    const rows = add(box, "ul", "", "evidence");
    list.forEach((m) => recalled(memory(rows, m, m.shared ? "decides" : ""), m));
  });
  if (!groups.length) add(notes, "p", "No agent has written anything yet.");
}

function recalled(row, m) {
  add(row, "span", [m.date && day(m.date), m.recalled_by.length ? `Then recalled by ${m.recalled_by.join(", ")}` : "Not recalled by another agent yet"].filter(Boolean).join(". "));
}

keepShowing(load, "The memories didn’t load.");
