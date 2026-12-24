const LABELS = {        // plain text, a question mark, struck-out text
  unknown: () => ["Not established"], possible: (name) => [name, "?"], probable: (name, topic) => [`Probably ${topic}`],
  confirmed: (name) => [name], ruled_out: (name) => ["", "", name],
};
const add = (parent, tag, text = "", cls = "") => {
  const el = parent.appendChild(document.createElement(tag));
  el.textContent = text;
  if (cls) el.className = cls;
  return el;
};
const day = (iso) => new Date(iso + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });

function label(cell, status, review, topic = "epilepsy") {
  const [plain, mark, struck] = LABELS[status](topic[0].toUpperCase() + topic.slice(1), topic);
  const el = add(cell, "span", plain, "label");
  if (mark) add(el, "i", mark);
  if (review) el.append(", under review");
  if (struck) { add(el, "s", struck); el.append(" ruled out"); }
}

const WORDS = {
  unknown: "not established", possible: "possible", probable: "probable", confirmed: "confirmed", ruled_out: "ruled out",
};
// The first lines of a filed document repeat its title, author and date.
const words = (text) => text.split("\n\n").slice(1).join("\n\n").trim();
const page = (name, patient, topic) => `${name}.html?${new URLSearchParams({ patient, topic })}`;
const link = (parent, text, href) => { add(parent, "a", text).href = href; };

async function api(path, body) {
  if (window.hearsayInPage) return window.hearsayInPage(path, body);      // the demo with no server
  const reply = await fetch(path, body && {
    method: "POST", headers: { "Content-Type": "application/json", "X-Hearsay": "1" }, body: JSON.stringify(body),
  });
  const answer = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(typeof answer.detail === "string" ? answer.detail : `The server answered ${reply.status}.`);
  return answer;
}

// The three decisions a clinician can make. `read` is what was on the screen when they made it.
function decide(parent, item, clinicians, read, done) {
  const box = add(parent, "form", "", "decide");
  const who = add(add(box, "label", "Ruling as "), "select");
  clinicians.forEach((name) => add(who, "option", name));
  const settled = item.status === "ruled_out" || item.status === "confirmed";
  const buttons = [["confirmed", `Confirm ${item.topic}`], ["ruled_out", `Rule out ${item.topic}`],
    ["possible", settled ? "Reopen as possible" : "Leave as possible"]].map(([status, text]) => {
    const button = add(box, "button", text);
    button.value = status;
    return button;
  });
  const note = add(box, "p", "", "note");
  note.setAttribute("role", "status");
  box.onsubmit = async (event) => {
    event.preventDefault();
    buttons.forEach((b) => { b.disabled = true; });
    note.textContent = "Saving…";
    try {
      await api("api/rulings", { clinician: who.value, patient: item.patient, topic: item.topic, status: event.submitter.value, read });
      await done();
    } catch (problem) {
      note.textContent = `Not saved. ${problem.message}`;
      buttons.forEach((b) => { b.disabled = false; });
    }
  };
}
