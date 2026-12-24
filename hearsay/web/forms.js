// The two things a page can ask the agents to do: take a note, and check a drug order.
const today = () => new Date().toLocaleDateString("en-CA");     // the reader's own date, as YYYY-MM-DD

function field(form, text, tag, set = {}) {
  const box = add(form, "label", text);
  return Object.assign(add(box, tag), set);
}
function options(select, pairs) {
  select.replaceChildren();
  pairs.forEach(([value, text]) => { add(select, "option", text).value = value; });
}

// Sends the form, shows the answer under it, and leaves what was typed in place if it fails.
function sends(form, text, send) {
  const button = add(form, "button", text);
  const answer = add(form, "div", "", "answer");
  answer.setAttribute("role", "status");
  form.onsubmit = async (event) => {
    event.preventDefault();
    button.disabled = true;
    answer.textContent = "Working…";
    try {
      await send(answer);
    } catch (problem) {
      answer.textContent = `That didn’t work. ${problem.message}`;
    }
    button.disabled = false;
  };
}

const OUTCOMES = { accepted: "Accepted", lowered: "Lowered", held: "Held", needs_clinician: "Needs a clinician", filed: "Filed only" };

function noteForm(parent, choices, about, done) {
  const form = add(parent, "form", "", "sheet");
  let { patient, topic } = about;
  let who, question;
  if (!patient) {
    who = field(form, "Patient number, new or on file", "input", { required: true, maxLength: 40, placeholder: "P-101" });
    question = field(form, "Is this about", "select");
    options(question, Object.keys(choices.topics).map((t) => [t, first(t)]));
    topic = question.value;
  }
  const example = field(form, "Start from an example, if you like", "select");
  const agent = field(form, "Which agent gets it", "select");
  options(agent, choices.agents.map((a) => [a, first(a)]));
  const kind = field(form, "What kind of evidence it is", "select");
  kind.parentElement.className = "wide";
  const sort = field(form, "What sort of document it is", "select");
  options(sort, [["", "Something else"], ...Object.keys(choices.forms).map((k) => [k, first(k.replace("_", " "))])]);
  const on = field(form, "Written on", "input", { type: "date", required: true, max: today(), value: today() });
  const title = field(form, "Title", "input", { required: true, maxLength: 100 });
  const author = field(form, "Written by", "input", { required: true, maxLength: 100 });
  const text = field(form, "What it says", "textarea", { required: true, rows: 4, maxLength: 20000 });
  text.parentElement.className = "wide";

  const offer = () => {
    const { kinds, examples } = choices.topics[topic];
    options(kind, Object.entries(kinds).map(([k, name]) => [k, first(name)]));
    options(example, [["", "Write my own"], ...examples.map((e, i) => [i, e.title])]);
  };
  offer();
  if (question) question.onchange = () => { topic = question.value; offer(); };
  example.onchange = () => {
    const e = choices.topics[topic].examples[example.value];
    if (e) [[agent, e.agent], [kind, e.kind], [sort, e.form], [title, e.title], [author, e.author], [text, e.text]].forEach(([el, v]) => { el.value = v; });
  };

  sends(form, "Hand it to the agent", async (answer) => {
    if (who) patient = who.value.trim();
    const sent = { patient, topic };
    const got = await api("api/notes", { ...sent, agent: agent.value, kind: kind.value, form: sort.value, title: title.value,
      author: author.value, written_on: on.value, text: text.value });
    answer.replaceChildren();
    add(answer, "p", OUTCOMES[got.outcome], "label");
    add(answer, "p", got.said ? `The agent said ${sent.topic} is ${WORDS[got.said]}. The record says ${WORDS[got.status]}.`
      : `The record says ${sent.topic} is ${WORDS[got.status]}.`);
    add(answer, "p", got.reason);
    if (got.missing.length) add(answer, "p", `What would help: ${got.missing.join("; ")}.`);
    if (got.caution) add(answer, "p", `Lesson from other patients: ${got.caution}`);
    if (got.waiting) link(add(answer, "p"), "A decision is waiting", "review.html");
    const before = add(answer, "details");
    add(before, "summary", got.recalled.length ? `Before this, ${agent.value} recalled ${many(got.recalled.length, "memory", "memories")} from Meko` : `Before this, ${agent.value} asked Meko and found nothing on ${sent.patient}`);
    const recalled = add(before, "ul", "", "evidence");
    got.recalled.forEach((m) => memory(recalled, m));
    if (who) link(add(answer, "p"), `Open ${sent.patient}`, page("why", sent.patient, sent.topic));
    // The note is saved by now, so a page that fails to redraw mustn't read as a failed note.
    await done().catch((problem) => add(answer, "p", `The page didn’t refresh. ${problem.message}`));
  });
}

const CHECKS = { supported: "The record supports it", ask_first: "Ask the prescriber first", nothing_on_file: "Nothing on file", go_ahead_emergency: "Emergency: don’t wait" };

function orderForm(parent, choices, { patient, topic }) {
  const form = add(parent, "form", "", "sheet");
  const drug = field(form, topic === "epilepsy" ? "Drug for epilepsy" : "Penicillin, or a drug like it", "input",
    { required: true, maxLength: 100, value: choices.topics[topic].drug });
  const box = add(form, "label", "", "tick");
  const emergency = Object.assign(add(box, "input"), { type: "checkbox" });
  box.append(" This is an emergency");
  sends(form, "Check the order", async (answer) => {
    const got = await api("api/orders", { patient, topic, drug: drug.value, emergency: emergency.checked });
    answer.replaceChildren();
    add(answer, "p", CHECKS[got.outcome], "label");
    add(answer, "p", got.reason);
  });
  return () => form.querySelector(".answer").replaceChildren();
}
