const main = document.getElementById("main");
const asked = new URLSearchParams(location.search);
const patient = asked.get("patient") || "", topic = asked.get("topic") || "epilepsy";
const many = (n, one, more) => `${n} ${n === 1 ? one : more}`;
const SAYS = { first: "First written", repeat: "Repeated, with no evidence of its own", evidence: "Backed by evidence", ruling: "Ruling" };

function step(list, s) {
  const row = add(list, "li", "", s.step);
  add(row, "span", `${day(s.date)}, ${s.agent || s.clinician}`);
  add(row, "b", SAYS[s.step]);
  if (s.step === "ruling") {
    add(row, "p", `Marked ${WORDS[s.status]}, after considering ${many(s.considered.length, "document", "documents")}.`);
    return;
  }
  add(row, "p", `Said ${topic} is ${WORDS[s.said]}, from: ${s.cites.map((e) => e.title).join(", ") || "nothing"}.`);
  add(row, "p", s.reason, "why");
  if (s.caution) add(row, "p", `Lesson from other patients: ${s.caution}`, "why");
  if (s.had_read.length) add(row, "p", `Had already read ${many(s.had_read.length, "earlier claim", "earlier claims")}.`, "why");
}

async function load() {
  const found = await api(`api/why?${new URLSearchParams({ patient, topic })}`);
  main.replaceChildren();
  add(main, "h2", patient);
  label(add(main, "p"), found.status, false, topic);
  add(main, "p", `${many(found.voices, "agent has", "agents have")} called it probable or certain. ${many(found.sources, "original piece of evidence supports", "original pieces of evidence support")} it.`);
  if (found.raised && found.status === "unknown") add(main, "p", "It has been written down with no evidence behind it. That doesn’t mean it is wrong.");
  if (found.waiting) link(add(main, "p"), "A decision is waiting", "review.html");
  link(add(main, "p"), "Read this in plain words", page("patient", patient, topic));
  add(main, "h2", "How it got here");
  const list = add(main, "ol", "", "steps");
  found.steps.forEach((s) => step(list, s));
  add(main, "h2", "What is on file");
  const files = add(main, "ul", "", "evidence");
  found.evidence.forEach((e) => {
    const row = add(files, "li");
    add(row, "b", e.title);
    add(row, "span", `${day(e.date)}, ${e.label}`);
    add(row, "q", words(e.text));
    add(row, "span", e.refutes ? "Can rule it out, once a clinician agrees" : e.supports === "unknown" ? "Supports nothing by itself" : `Supports ${WORDS[e.supports]} at most`);
  });
  const save = add(add(main, "p"), "button", "Download as FHIR", "plain");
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
    add(main, "h2", "Change the ruling");
    decide(main, found, found.clinicians, found.evidence.map((e) => e.id), load);
  }
}

load().catch((problem) => { main.replaceChildren(); add(main, "p", `This page didn’t load. ${problem.message}`); });
