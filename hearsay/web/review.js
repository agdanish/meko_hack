const main = document.getElementById("main");

function card(item, clinicians) {
  const box = add(main, "article");
  add(box, "h2", item.patient);
  label(add(box, "p"), item.status, false, item.topic);
  const { ruling } = item;
  if (ruling) {
    add(box, "p", `${ruling.clinician} marked it ${WORDS[ruling.status]} on ${day(ruling.date)}. Newer evidence says to look again.`);
  }
  const list = add(box, "ul", "", "evidence");
  item.evidence.forEach((e) => {
    const row = add(list, "li", "", e.decides ? "decides" : "");
    add(row, "b", e.title);
    add(row, "span", `${day(e.date)}, ${e.label}`);
    add(row, "q", words(e.text));
    if (e.decides) add(row, "strong", ruling ? "New since the ruling" : "Needs your decision");
  });
  decide(box, item, clinicians, item.evidence.map((e) => e.id), load);
  link(box, `Why does the record say this about ${item.patient}?`, page("why", item.patient, item.topic));
}

async function load() {
  const { waiting, settled, lessons, clinicians, live } = await api("api/ward");
  main.replaceChildren();
  if (!waiting.length) add(main, "p", "Nothing is waiting for a decision.", "label");
  waiting.forEach((item) => card(item, clinicians));
  if (settled.length) {
    add(main, "h2", "No decision needed");
    const list = add(main, "ul", "", "rows");
    settled.forEach((item) => {
      const row = add(list, "li");
      link(row, item.patient, page("why", item.patient, item.topic));
      row.append(`: ${item.topic} is ${WORDS[item.status]}`);
    });
  }
  if (lessons.length) {
    add(main, "h2", "What the agents have learned");
    const list = add(main, "ul", "", "rows");
    lessons.forEach((text) => add(list, "li", text));
  }
  add(main, "p", live ? "These records are in your Meko account." : "These records are in an offline stand-in for Meko. Restarting the server resets them.", "why");
}

load().catch((problem) => { main.replaceChildren(); add(main, "p", `The patients didn’t load. ${problem.message}`); });
