import { activeOwner, pendingResults, refreshCookie, removePack, savedPacks, saveResult, syncResults } from "./store.js";

const text = {
  en: { title: "Offline revision", notes: "Short notes", cards: "Flashcards", quiz: "Quiz", submit: "Check answers",
    empty: "No packs for the signed-in account. Download a pack from a lesson first.", remove: "Delete download",
    expired: "Download expired", offline: "Offline · Quiz results will sync when you reconnect.", waiting: "Results waiting to sync",
    synced: "Quiz results synced", online: "Online", failed: "Sync couldn’t finish. Check your connection or sign in again.",
    syncExpired: "Some results could no longer be synced because their pack expired.", retry: "Retry sync" },
  si: { title: "නොබැඳි පුනරීක්ෂණය", notes: "කෙටි සටහන්", cards: "මතක කාඩ්පත්", quiz: "ප්‍රශ්නාවලිය", submit: "පිළිතුරු පරීක්ෂා කරන්න",
    empty: "මෙම ගිණුමට බාගත් කට්ටල නැත. පාඩමකින් කට්ටලයක් බාගන්න.", remove: "බාගත කිරීම ඉවත් කරන්න",
    expired: "බාගත කිරීමේ කාලය අවසන්", offline: "නොබැඳි · නැවත සම්බන්ධ වූ විට ප්‍රතිඵල සමමුහුර්ත වේ.", waiting: "සමමුහුර්ත කිරීමට ඇති ප්‍රතිඵල",
    synced: "ප්‍රතිඵල සමමුහුර්ත කළා", online: "සම්බන්ධයි", failed: "සමමුහුර්ත කළ නොහැක. සම්බන්ධතාව පරීක්ෂා කරන්න හෝ යළි පිවිසෙන්න.",
    syncExpired: "කට්ටලයේ කාලය අවසන් වූ බැවින් ඇතැම් ප්‍රතිඵල සමමුහුර්ත කළ නොහැකි විය.", retry: "යළි සමමුහුර්ත කරන්න" },
};
let language = localStorage.getItem("examiner.offline.language") === "si" ? "si" : "en";
let syncing = false;
const list = document.querySelector("#packs");
const status = document.querySelector("#sync");
const retry = document.querySelector("#retry");

function node(tag, value, parent) {
  const el = document.createElement(tag);
  if (value) el.textContent = value;
  if (parent) parent.append(el);
  return el;
}

function section(parent, name) {
  const el = node("details", "", parent);
  node("summary", name, el);
  return el;
}

async function sync() {
  if (syncing) return;
  const t = text[language];
  const owner = activeOwner();
  retry.hidden = true;
  if (!navigator.onLine) { status.textContent = t.offline; return; }
  syncing = true;
  try {
    const pending = owner ? await pendingResults(owner) : [];
    if (!pending.length) { status.textContent = t.online; return; }
    status.textContent = `${t.waiting} ${pending.length}`;
    const response = await refreshCookie();
    if (!response.ok) throw new Error();
    const session = await response.json();
    if (String(session.account.id) !== owner) throw new Error();
    const result = await syncResults(owner, value => fetch("/api/offline/sync", {
      method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${session.access_token}` },
      body: JSON.stringify(value),
    }));
    status.textContent = [result.count ? t.synced : "", result.expired ? t.syncExpired : ""].filter(Boolean).join(" ");
  } catch { status.textContent = t.failed; retry.hidden = false; }
  finally { syncing = false; }
}

async function display() {
  const t = text[language];
  const owner = activeOwner();
  document.documentElement.lang = language;
  document.querySelector("#language").textContent = language === "si" ? "EN" : "සිංහල";
  document.querySelector("#language").lang = language === "si" ? "en" : "si";
  retry.textContent = t.retry;
  document.querySelector("#title").textContent = t.title;
  list.replaceChildren();
  const packs = owner ? await savedPacks(owner) : [];
  if (owner !== activeOwner()) return;
  if (!packs.length) node("p", t.empty, list);
  for (const pack of packs) {
    const article = node("article", "", list);
    node("h2", pack.title, article);
    const remove = node("button", t.remove, article);
    remove.onclick = async () => { await removePack(pack.id); await display(); };
    if (Date.parse(pack.expires_at) <= Date.now()) { node("p", t.expired, article); continue; }
    if (pack.notes.length) {
      const notes = section(article, t.notes);
      for (const note of pack.notes) node("p", note, notes);
    }
    if (!pack.questions.length) continue;
    const cards = section(article, t.cards);
    const quiz = node("form", "", section(article, t.quiz));
    pack.questions.forEach((item, i) => {
      node("p", item.correct.map(id => item.choices[id]).join(" / "), section(cards, item.prompt));
      const field = node("fieldset", "", quiz);
      node("legend", item.prompt, field);
      for (const [id, choice] of Object.entries(item.choices)) {
        const label = node("label", "", field);
        const input = node("input", "", label);
        input.type = "radio";
        input.name = String(i);
        input.value = id;
        input.required = true;
        label.append(" ", choice);
      }
    });
    const submit = node("button", t.submit, quiz);
    const score = node("output", "", quiz);
    quiz.onsubmit = async event => {
      event.preventDefault();
      if (activeOwner() !== owner || Date.parse(pack.expires_at) <= Date.now()) return display();
      const form = new FormData(quiz);
      const choices = pack.questions.map((_, index) => Number(form.get(String(index))));
      submit.disabled = true;
      try {
        await saveResult({ id: crypto.randomUUID(), owner, pack_id: pack.id, choices });
        const correct = pack.questions.filter((item, index) => item.correct.includes(choices[index])).length;
        score.textContent = ` ${correct} / ${choices.length}`;
        void sync();
      } catch { score.textContent = t.failed; }
      finally { submit.disabled = false; }
    };
  }
}

document.querySelector("#language").onclick = () => {
  language = language === "en" ? "si" : "en";
  localStorage.setItem("examiner.offline.language", language);
  void display().catch(() => { status.textContent = text[language].failed; });
  void sync();
};
window.addEventListener("online", sync);
window.addEventListener("offline", sync);
retry.onclick = () => { void sync(); };
window.addEventListener("storage", event => {
  if (event.key === "examiner.offline.owner") void display().catch(() => { status.textContent = text[language].failed; });
});
void display().catch(() => { status.textContent = text[language].failed; });
void sync();
