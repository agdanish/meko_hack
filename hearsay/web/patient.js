const main = document.getElementById("main");
const asked = new URLSearchParams(location.search);
const patient = asked.get("patient") || "", topic = asked.get("topic") || "epilepsy";

async function load() {
  const found = await api(`api/patient?${new URLSearchParams({ patient, topic })}`);
  main.replaceChildren();
  const box = add(main, "article");
  add(box, "p", `Your record (${patient}) says:`);
  add(box, "p", found.says, "label");
  add(box, "h2", "How sure is it?");
  add(box, "p", found.sure);
  if (found.decided) add(box, "p", `Last decided by ${found.decided.clinician} on ${day(found.decided.date)}.`);
  if (found.because.length || found.copies) {
    add(box, "h2", "What is it based on?");
    const list = add(box, "ul", "", "rows");
    found.because.forEach((b) => add(list, "li", `${day(b.date)}: ${b.what}`));
    if (found.copies) {
      add(list, "li", found.copies === 1 ? "One more note says it too. It repeats earlier notes, so it doesn’t make this more certain."
        : `${found.copies} more notes say it too. They repeat earlier notes, so they don’t make this more certain.`);
    }
  }
  if (found.ask.length) {
    add(box, "h2", "What you could ask");
    const list = add(box, "ul", "", "rows");
    found.ask.forEach((q) => add(list, "li", q));
  }
  add(box, "p", found.care, "care");
  link(add(main, "p"), "See every step", page("why", patient, topic));
}

load().catch((problem) => { main.replaceChildren(); add(main, "p", `This page didn’t load. ${problem.message}`); });
