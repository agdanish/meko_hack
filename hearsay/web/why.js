const main = document.getElementById("main");
const asked = new URLSearchParams(location.search);
const patient = asked.get("patient") || "", topic = asked.get("topic") || "epilepsy";
const SAYS = { first: "First written", repeat: "Repeated, with no evidence of its own", evidence: "Backed by evidence", ruling: "Ruling" };

const source = ({ by, status }) => (status ? `${by} (${WORDS[status]})` : "a lesson from other patients");

function step(list, s) {
  const row = add(list, "li", "", s.step);
  add(row, "span", `${day(s.date)}, ${s.agent || s.clinician}`);
  add(row, "b", SAYS[s.step]);
  if (s.step === "ruling") {
    add(row, "p", `Marked ${WORDS[s.status]}, after considering ${many(s.considered.length, "document", "documents")}. Shared with every agent.`);
    return;
  }
  add(row, "p", `Said ${topic} is ${WORDS[s.said]}, from: ${s.cites.map((e) => e.title).join(", ") || "nothing"}.`);
  add(row, "p", s.reason, "why");
  if (s.because) add(row, "p", `The agent’s own reason: ${s.because}${s.used.length ? ` Memory used: ${s.used.map(source).join(", ")}.` : ""}`, "why");
  if (s.caution) add(row, "p", `Lesson from other patients: ${s.caution}`, "why");
  if (s.had_read.length) add(row, "p", `Had first recalled from Meko: ${[...new Set(s.had_read.map(source))].join(", ")}.`, "why");
}

// The forms stay put while the record above them is redrawn, so an answer isn't wiped by its own effect.
let record = null, forgetOrder;
async function actions(parent) {
  const choices = await api("api/choices");
  add(parent, "h2", "Add a note").id = "note";
  noteForm(parent, choices, { patient, topic }, () => show(load));
  add(parent, "h2", "Check a drug order").id = "order";
  forgetOrder = orderForm(parent, choices, { patient, topic });
}

async function load() {
  const found = await api(`api/why?${new URLSearchParams({ patient, topic })}`);
  if (!record) {
    main.replaceChildren();
    record = add(main, "div");
    await actions(add(main, "div"));
  }
  record.replaceChildren();
  forgetOrder();        // it was checked against the record as it was before
  add(record, "h2", patient);
  label(add(record, "p"), found.status, false, topic);
  add(record, "p", `${many(found.voices, "agent has", "agents have")} called it probable or certain. ${many(found.sources, "original piece of evidence supports", "original pieces of evidence support")} it.`);
  if (found.raised && found.status === "unknown") {
    add(record, "p", found.bare ? "It has been written down with no evidence behind it. That doesn’t mean it is wrong." : "A document is on file, but no agent has drawn a conclusion from it.");
  }
  if (found.waiting) link(add(record, "p"), "A decision is waiting", "review.html");
  const more = add(record, "p", "", "links");
  link(more, "Read this in plain words", page("patient", patient, topic));
  link(more, "Add a note", "#note");
  link(more, "Check a drug order", "#order");
  add(record, "h2", "How it got here");
  const list = add(record, "ol", "", "steps");
  found.steps.forEach((s) => step(list, s));
  add(record, "h2", "What is on file");
  const files = add(record, "ul", "", "evidence");
  found.evidence.forEach((e) => {
    const row = add(files, "li");
    add(row, "b", e.title);
    add(row, "span", `${day(e.date)}, ${e.label}`);
    add(row, "q", words(e.text));
    add(row, "span", e.refutes ? "Can rule it out, once a clinician agrees" : e.supports === "unknown" ? "Supports nothing by itself" : `Supports ${WORDS[e.supports]} at most`);
  });
  const save = add(add(record, "p"), "button", "Download as FHIR", "plain");
  save.onclick = async () => {
    save.disabled = true;
    try {
      const file = new Blob([JSON.stringify(await api(`api/fhir?${new URLSearchParams({ patient, topic })}`), null, 2)], { type: "application/fhir+json" });
      const to = document.createElement("a");
      to.href = URL.createObjectURL(file);
      to.download = `${patient}-${topic.replace(" ", "-")}.fhir.json`;
      to.click();
      URL.revokeObjectURL(to.href);
      save.textContent = "Download as FHIR";
    } catch (problem) {
      save.textContent = `Not downloaded. ${problem.message}`;
    }
    save.disabled = false;
  };
  if (!found.waiting && ["ruled_out", "confirmed"].includes(found.status)) {
    add(record, "h2", "Change the ruling");
    decide(record, found, found.clinicians, found.evidence.map((e) => e.id), () => show(load));
  }
}

keepShowing(load, "This page didn’t load.");
