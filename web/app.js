const $ = id => document.getElementById(id);
const make = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const clock = s => {
  s = Math.floor(s);
  const two = n => String(n).padStart(2, "0");
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
};

async function api(path, options) {
  let r;
  try { r = await fetch(path, options); }
  catch { throw new Error("The app is not running. Start it again, then reload this page."); }
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : "The app could not do that. Try again.");
  }
  return r;
}
const json = async (path, options) => (await api(path, options)).json();
const post = body => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

let config = {}, current = null, job = null, upload = null;

const STEPS = {
  upload: ["Reading your file", "Copying it into the app. It stays on this computer."],
  info: ["Reading the video's details", ""],
  captions: ["Getting the captions", ""],
  audio: ["Downloading the sound", "This video has no usable captions, or you chose to transcribe it."],
  listen: ["Listening to the video", "Your computer is writing down the speech. Long videos take a while, and the first time also downloads the speech model."],
  summary: ["Writing the summary", ""],
};

function show(view) {
  for (const id of ["start", "working", "result"]) $(id).hidden = id !== view;
  $("another").hidden = view !== "result";
  listPast();
}

function fail(message) {
  show(current ? "result" : "start");
  const box = current ? $("notice") : $("error");
  box.textContent = message;
  box.hidden = false;
}

function step(name, progress) {
  const [title, note] = STEPS[name] || ["Waiting for the video before this one", ""];
  if ($("stepname").textContent !== title) $("stepname").textContent = title;
  $("stepnote").textContent = note;
  if (progress == null) $("bar").removeAttribute("value");
  else $("bar").value = progress;
  $("percent").textContent = progress == null ? "" : Math.round(progress * 100) + "%";
}

async function follow(started) {
  job = started.id;
  while (job === started.id) {
    let j;
    try { j = await json(`/api/jobs/${started.id}`); }
    catch (e) { job = null; return fail(e.message); }
    if (job !== started.id) return;
    if (j.state === "done") { job = null; return open_(j.video, j.notice); }
    if (j.state === "error") { job = null; return fail(j.error); }
    if (j.state === "cancelled") { job = null; return show(current ? "result" : "start"); }
    step(j.step, j.progress);
    await new Promise(r => setTimeout(r, 700));
  }
}

$("form").addEventListener("submit", async e => {
  e.preventDefault();
  const url = $("url").value.trim();
  $("error").hidden = true;
  if (!url) return fail("Paste a video link first.");
  step("info"); show("working");
  try {
    follow(await json("/api/jobs", post({
      url, listen: $("listen").checked, model: $("model").value, summarize: $("summarize").checked })));
  } catch (err) { fail(err.message); }
});

function sendFile(file) {
  if (!file) return;
  $("error").hidden = true;
  step("upload", 0); show("working");
  const q = new URLSearchParams({ name: file.name, model: $("model").value, summarize: $("summarize").checked });
  upload = new XMLHttpRequest();
  upload.open("POST", `/api/upload?${q}`);
  upload.upload.onprogress = e => step("upload", e.loaded / e.total);
  upload.onload = () => {
    const ok = upload.status === 200, text = upload.responseText;
    upload = null;
    ok ? follow(JSON.parse(text)) : fail("The file could not be read. Try another one.");
  };
  upload.onerror = () => { upload = null; fail("The file could not be read. Check that the app is still running."); };
  upload.onabort = () => { upload = null; show("start"); };
  upload.send(file);
}
$("pick").onclick = () => $("file").click();
$("file").onchange = e => { sendFile(e.target.files[0]); e.target.value = ""; };
addEventListener("dragover", e => { e.preventDefault(); document.body.classList.add("drop"); });
addEventListener("dragleave", e => { if (!e.relatedTarget) document.body.classList.remove("drop"); });
addEventListener("drop", e => {
  e.preventDefault();
  document.body.classList.remove("drop");
  if (!$("start").hidden) sendFile(e.dataTransfer.files[0]);
});
$("cancel").onclick = async () => {
  if (upload) return upload.abort();
  const id = job;
  job = null;
  show(current ? "result" : "start");
  if (id) await api(`/api/jobs/${id}`, { method: "DELETE" }).catch(() => {});
};

/* The summary is AI text, so it is built from plain text nodes and never as HTML. */
function inline(parent, text) {
  text.split(/\*\*(.+?)\*\*/).forEach((part, i) => part && parent.append(i % 2 ? make("b", part) : part));
  return parent;
}
function markdown(box, text) {
  box.replaceChildren();
  let list = null;
  for (const line of text.split("\n")) {
    const head = line.match(/^#+\s+(.*)/), item = line.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
    if (item) {
      if (!list) box.append(list = make("ul"));
      list.append(inline(make("li"), item[1]));
      continue;
    }
    if (!line.trim()) continue;
    list = null;
    box.append(head ? make("h3", head[1].replaceAll("**", "")) : inline(make("p"), line));
  }
}

const ORIGIN = { creator: "From the creator's own captions.", automatic: "From automatic captions, so some names and words may be wrong." };

function link(v, at) {
  if (!/^https?:/.test(v.url)) return null;
  const u = new URL(v.url);
  if (at != null) {
    if (v.site !== "Youtube") return null;
    u.searchParams.set("t", Math.floor(at) + "s");
  }
  return u.href;
}

/* A long transcript is cut into at most ten parts, one divider tab each. */
let parts = [], part = 0;
function cut(blocks) {
  const end = blocks.at(-1).start;
  const size = 60 * ([3, 5, 10, 15, 20, 30, 60].find(m => end / 60 / m < 10) ?? Math.ceil(end / 600));
  const found = [];
  blocks.forEach((b, i) => {
    const n = Math.floor(b.start / size);
    if (found.at(-1)?.n !== n) found.push({ n, start: n * size, rows: [] });
    found.at(-1).rows.push(i);
  });
  found.forEach((p, i) => { p.end = found[i + 1]?.start ?? Math.max(current.video.duration, end); });
  return found;
}

/* Captions mark a change of speaker with >>, so each one starts a new line. */
function spoken(text, query) {
  const box = make("div", null, "said");
  for (const turn of text.split(">>").map(t => t.trim()).filter(Boolean)) {
    const p = make("p");
    if (!query) p.textContent = turn;
    else {
      const low = turn.toLowerCase();
      let from = 0;
      for (let at; (at = low.indexOf(query, from)) >= 0; from = at + query.length) {
        p.append(turn.slice(from, at), make("mark", turn.slice(at, at + query.length)));
      }
      p.append(turn.slice(from));
    }
    box.append(p);
  }
  return box;
}
function row(i, query) {
  const b = current.transcript.blocks[i], li = make("li"), at = link(current.video, b.start);
  const stamp = make(at ? "a" : "span", clock(b.start), "at");
  if (at) { stamp.href = at; stamp.target = "_blank"; stamp.rel = "noopener noreferrer"; stamp.title = "Watch this moment"; }
  const said = spoken(b.text, query);
  if (!query) li.append(...(current.heads[i] || []).map(h => make("h3", h)));
  else {
    li.className = "hit";
    const go = make("button", "Read it in place", "text");
    go.type = "button";
    go.onclick = () => {
      $("find").value = "";
      turnTo(parts.findIndex(p => p.rows.includes(i)));
      const line = $("transcript").children[parts[part].rows.indexOf(i)];
      line.scrollIntoView({ block: "center" });
      $("sheet").focus({ preventScroll: true });
    };
    said.append(go);
  }
  li.append(stamp, said);
  return li;
}
function turnTo(n) {
  part = n;
  const p = parts[n];
  $("tabs").hidden = parts.length < 2;
  [...$("tabs").children].forEach((t, i) => { t.ariaSelected = i === n; t.tabIndex = i === n ? 0 : -1; });
  const tab = $("tabs").children[n];
  $("sheet").setAttribute("aria-labelledby", tab.id);
  $("parth").textContent = parts.length < 2 ? "Full transcript" : `${clock(p.start)} to ${clock(p.end)}`;
  $("origin").textContent = ORIGIN[current.transcript.origin] || "Transcribed on this computer, so some names and words may be wrong.";
  $("origin").hidden = n > 0;
  $("transcript").replaceChildren(...p.rows.map(i => row(i)));
  $("prev").hidden = n === 0;
  $("next").hidden = n === parts.length - 1;
}
function flip(n) {
  turnTo(n);
  $("sheet").focus({ preventScroll: true });
  $("p-transcript").scrollIntoView();
}
$("prev").onclick = () => flip(part - 1);
$("next").onclick = () => flip(part + 1);

let typing;
$("find").oninput = () => { clearTimeout(typing); typing = setTimeout(search, 150); };
function search() {
  const q = $("find").value.trim().toLowerCase();
  if (!q) return turnTo(part);
  view("transcript");
  const hits = current.transcript.blocks.flatMap((b, i) => b.text.toLowerCase().includes(q) ? [i] : []);
  $("tabs").hidden = $("prev").hidden = $("next").hidden = true;
  $("sheet").removeAttribute("aria-labelledby");
  $("parth").textContent = hits.length ? `Found in ${hits.length} ${hits.length === 1 ? "place" : "places"}` : "Not found";
  $("origin").hidden = hits.length > 0 && hits.length <= 100;
  $("origin").textContent = hits.length ? "Showing the first 100." : "Try a shorter word, or another spelling. Names in captions are often misspelled.";
  $("transcript").replaceChildren(...hits.slice(0, 100).map(i => row(i, q)));
}

function view(name) {
  for (const v of ["transcript", "summary"]) {
    $("v-" + v).ariaSelected = v === name;
    $("v-" + v).tabIndex = v === name ? 0 : -1;
    $("p-" + v).hidden = v !== name;
  }
}
$("v-transcript").onclick = () => view("transcript");
$("v-summary").onclick = () => view("summary");

/* Arrow keys move between tabs, as people who use the keyboard expect. */
for (const list of document.querySelectorAll("[role=tablist]")) {
  list.addEventListener("keydown", e => {
    const all = [...list.children], at = all.indexOf(e.target);
    const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: all.length - 1 }[e.key];
    if (at < 0 || !all[to]) return;
    e.preventDefault();
    all[to].click();
    all[to].focus({ preventScroll: true });
  });
}

async function open_(id, notice) {
  let r;
  try { r = await json(`/api/videos/${id}`); } catch (e) { current = null; return fail(e.message); }
  current = r;
  const v = r.video, t = r.transcript, blocks = t.blocks;
  $("title").textContent = v.title;
  const facts = [v.channel, v.duration && clock(v.duration) + " long", v.published && "published " + v.published,
    t.words.toLocaleString() + " words"].filter(Boolean).join(", ");
  $("meta").replaceChildren(facts);
  picture($("cover"), id, v.url);
  if (link(v)) {
    const a = make("a", "Open video");
    a.href = link(v); a.target = "_blank"; a.rel = "noopener noreferrer";
    $("meta").append(". ", a);
  }
  const notes = [notice, t.sparse && "This video has little speech, so ideas based on the transcript may miss what was only shown."].filter(Boolean);
  $("notice").textContent = notes.join(" ");
  $("notice").hidden = !notes.length;

  // A chapter can begin inside a block, so its heading goes to the block that starts nearest to it.
  r.heads = {};
  for (const c of v.chapters) {
    let at = 0;
    blocks.forEach((x, i) => { if (Math.abs(x.start - c.start) < Math.abs(blocks[at].start - c.start)) at = i; });
    (r.heads[at] ??= []).push(c.title);
  }
  parts = cut(blocks);
  $("tabs").replaceChildren(...parts.map((p, i) => {
    const b = make("button", clock(p.start));
    b.type = "button"; b.role = "tab"; b.id = "part-" + i;
    b.setAttribute("aria-controls", "sheet");
    b.onclick = () => turnTo(i);
    return b;
  }));
  $("find").value = "";

  if (r.summary) markdown($("summary"), r.summary.text + "\n\nWritten by " + r.summary.by + ".");
  else {
    const p = make("p", config.provider ? "This video has no summary yet."
      : "Your AI writes the summary when you give it the idea file. To get one here as well, add an API key. The README shows how.");
    $("summary").replaceChildren(p);
  }
  $("makesum").hidden = !!r.summary || !config.provider;
  $("nosum").hidden = !!r.summary;
  if (config.provider) $("makesum").textContent = "Write summary with " + config.provider.name;
  $("said").textContent = "";
  resetRemove();
  // Each video gets its own address, so the browser's Back button returns to the link box.
  if (location.hash !== "#" + id) history.pushState(null, "", "#" + id);
  show("result");
  view(r.summary ? "summary" : "transcript");
  turnTo(0);
  scrollTo(0, 0);
}

$("makesum").onclick = async () => {
  step("summary"); show("working");
  try { follow(await json(`/api/videos/${current.id}/summary`, { method: "POST" })); } catch (e) { fail(e.message); }
};

/* Remember the creator's own details between videos. */
const SAVED = ["niche", "length", "language"];
for (const id of SAVED) {
  $(id).value = localStorage.getItem(id) ?? $(id).value;
  $(id).onchange = () => localStorage.setItem(id, $(id).value);
}
function fileUrl() {
  const q = new URLSearchParams({ mode: document.querySelector("[name=mode]:checked").value });
  SAVED.forEach(id => q.set(id, $(id).value));
  return `/api/videos/${current.id}/file?${q}`;
}
$("ideas").onsubmit = async e => {
  e.preventDefault();
  try {
    const r = await api(fileUrl());
    const a = make("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = decodeURIComponent(r.headers.get("Content-Disposition").match(/filename(?:\*=UTF-8''|=")([^"]+)/)[1]);
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
    $("said").textContent = `Downloaded ${a.download}. Attach it to a new chat with your AI.`;
  } catch (err) { $("said").textContent = err.message; }
};
$("copy").onclick = async () => {
  try {
    const text = await (await api(fileUrl())).text();
    await navigator.clipboard.writeText(text);
    $("said").textContent = "Copied. Paste it into a new chat with your AI." +
      (text.length > 60000 ? " It is long, so if your AI refuses it, attach the downloaded file instead." : "");
  } catch { $("said").textContent = "Your browser blocked copying. Download the file instead."; }
};
let sure = false;
function resetRemove() {
  sure = false;
  $("remove").textContent = "Remove this video from history";
}
$("remove").onblur = resetRemove;
$("remove").onclick = async () => {
  if (!sure) {
    sure = true;
    $("remove").textContent = "Click again to delete its transcript and summary";
    setTimeout(resetRemove, 6000);
    return;
  }
  try { await api(`/api/videos/${current.id}`, { method: "DELETE" }); } catch (e) { return fail(e.message); }
  home();
};

/* A video's picture, or the app's mark when it has none (uploaded files). */
function picture(box, id, linked) {
  const ns = "http://www.w3.org/2000/svg", mark = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#mark");
  mark.setAttribute("aria-hidden", "true");
  mark.append(use);
  box.replaceChildren(mark);
  if (!linked) return box;
  const img = make("img");
  img.alt = "";
  img.onload = () => mark.replaceWith(img);
  img.src = `/api/videos/${id}/thumb`;
  return box;
}

async function listPast() {
  const rows = await json("/api/videos").catch(() => []);
  $("list").replaceChildren(...rows.map(r => {
    const li = make("li"), b = make("button");
    b.type = "button";
    const box = picture(make("div", null, "thumb"), r.id, r.linked);
    if (r.duration) box.append(make("span", clock(r.duration)));
    b.append(box, make("b", r.title), make("small", r.channel));
    b.onclick = () => open_(r.id);
    li.append(b);
    return li;
  }));
  $("past").hidden = !rows.length;
}
function paintTheme() {
  const dark = document.documentElement.dataset.theme === "dark";
  $("theme").ariaLabel = $("theme").title = dark ? "Light mode" : "Dark mode";
  $("themeicon").setAttribute("href", dark ? "#i-sun" : "#i-moon");
}
$("theme").onclick = () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("theme", next);
  paintTheme();
};
paintTheme();

function home() {
  if (job || upload) return;
  current = null;
  $("error").hidden = true;
  show("start");
  if (location.hash) history.pushState(null, "", location.pathname);
  $("url").value = "";
  $("url").focus();
}
$("home").onclick = e => { e.preventDefault(); home(); };
$("another").onclick = home;
addEventListener("popstate", () => {
  if (job || upload) return;
  location.hash ? open_(location.hash.slice(1)) : home();
});

(async () => {
  try {
    config = await json("/api/config");
    const about = { "large-v3-turbo": "Accurate, and best for Tagalog", small: "Quick, for clear English" };
    $("model").replaceChildren(...config.models.map(m => new Option(about[m] || m, m, false, m === config.model)));
    if (config.provider) { $("sumrow").hidden = false; $("provider").textContent = config.provider.name; }
  } catch (e) { fail(e.message); }
  location.hash ? open_(location.hash.slice(1)) : show("start");
})();
