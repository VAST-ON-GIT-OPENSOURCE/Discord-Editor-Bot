import { $, api, showStatus } from "./common.js";
import { renderPreview } from "./preview.js";

const LIMITS = { title: 256, body: 4096, plain: 2000, image: 10 * 1024 * 1024 };
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const DEFAULT_COLOR = "#5865f2";
const SHORTCUTS = { b: "**", i: "*", u: "__" };
const EMPTY = {
  connection: null, channels: [], entries: [], older: null, listRequest: 0,
  edit: null, // the opened post { id, style, channel }
  image: null, // { url } to show, plus { data } once picked here
  imageChanged: false, colorChanged: false, busy: false,
};
let state = EMPTY;
const set = (changes) => { state = { ...state, ...changes }; };
const report = (kind, text) => showStatus("status", kind, text);
const isPlain = () => Boolean(state.edit && state.edit.style === "plain");

export function bindEditor() {
  bindTools();
  bindImage();
  ["title", "body"].forEach((id) => $(id).addEventListener("input", update));
  $("color").addEventListener("input", () => { set({ colorChanged: true }); update(); });
  $("channel").addEventListener("change", () => { update(); loadList(); });
  $("send").addEventListener("click", save);
  $("new").addEventListener("click", () => { newPost(); report("", ""); });
  $("discard").addEventListener("click", newPost);
  $("older").addEventListener("click", () => loadList(state.older));
  $("open-form").addEventListener("submit", (event) => {
    event.preventDefault();
    openPost($("open-link").value);
  });
}

export function openEditor(connection) {
  set({ ...EMPTY, connection, channels: connection.channels, listRequest: state.listRequest });
  $("open-form").hidden = connection.kind !== "webhook";
  $("p-name").textContent = connection.name;
  $("p-avatar").textContent = [...connection.name][0].toUpperCase();
  fillChannels();
  report("", "");
  newPost();
  if ($("channel").value) loadList();
  else report("bad", "This server has no text or announcement channel.");
}

// ---------- channels and the list of posts ----------

function fillChannels() {
  const groups = new Map();
  state.channels.filter((c) => c.postable).forEach((c) => groups.set(c.category, [...(groups.get(c.category) || []), c]));
  $("channel").replaceChildren(...[...groups].flatMap(([category, list]) => {
    const options = list.map((c) => new Option(`${c.type === "announcement" ? "📢" : "#"} ${c.name}`, c.id));
    if (!category) return options;
    const group = Object.assign(document.createElement("optgroup"), { label: category });
    group.append(...options);
    return [group];
  }));
  $("chan-link").replaceChildren(new Option("# Channel …", ""), ...state.channels.map((c) => new Option(`#${c.name}`, c.id)));
}

const currentChannel = () => state.channels.find((c) => c.id === $("channel").value);

/** Without `before` the list starts over; a slower answer for a channel left meanwhile is ignored. */
async function loadList(before) {
  const request = state.listRequest + 1;
  set(before ? { listRequest: request } : { listRequest: request, entries: [], older: null });
  renderList(before ? "" : "Loading …");
  $("older").disabled = true;
  try {
    const query = new URLSearchParams({ channel: $("channel").value, ...(before && { before }) });
    const found = await api(`/api/entries?${query}`);
    if (request !== state.listRequest) return;
    set({ entries: [...state.entries, ...found.entries], older: found.older });
    renderList("No posts of yours here yet.");
  } catch (err) {
    if (request === state.listRequest) renderList(err.message);
  } finally {
    $("older").disabled = false;
  }
}

function renderList(emptyText) {
  const channel = currentChannel();
  $("list-title").textContent = channel ? `Posts in #${channel.name}` : "Posts";
  const empty = Object.assign(document.createElement("li"), { className: "empty", textContent: emptyText });
  $("entries").replaceChildren(...(state.entries.length ? state.entries.map(entryItem) : [empty]));
  $("older").hidden = !state.older;
}

function entryItem(entry) {
  const button = Object.assign(document.createElement("button"), { type: "button", disabled: !entry.editable });
  button.setAttribute("aria-current", String(Boolean(state.edit && state.edit.id === entry.id)));
  const notes = [new Date(entry.date).toLocaleDateString(), entry.has_image && "image", !entry.editable && "not editable"];
  button.append(
    Object.assign(document.createElement("span"), { className: "what", textContent: entry.label || "(no text)" }),
    Object.assign(document.createElement("span"), { className: "meta", textContent: notes.filter(Boolean).join(" · ") }),
  );
  button.addEventListener("click", () => openPost(entry.id));
  const item = document.createElement("li");
  item.append(button);
  return item;
}

async function openPost(id) {
  if (state.busy) return;
  const channel = $("channel").value;
  setBusy(true);
  report("busy", "Loading the post …");
  try {
    const post = await api(`/api/entry?${new URLSearchParams({ channel, id })}`);
    set({ edit: { id: post.id, style: post.style, channel }, image: post.image, imageChanged: false, colorChanged: false });
    $("title").value = post.title;
    $("body").value = post.body;
    $("color").value = post.color === null ? DEFAULT_COLOR : `#${post.color.toString(16).padStart(6, "0")}`;
    $("open-link").value = "";
    report("", "");
  } catch (err) {
    report("bad", err.message);
  }
  setBusy(false);
  renderList("");
}

function newPost() {
  set({ edit: null, image: null, imageChanged: false, colorChanged: false });
  $("title").value = "";
  $("body").value = "";
  $("publish").checked = false;
  $("color").value = DEFAULT_COLOR;
  renderList("No posts of yours here yet.");
  update();
}

// ---------- formatting toolbar ----------

function bindTools() {
  document.querySelectorAll("[data-wrap]").forEach((b) => b.addEventListener("click", () => wrap(b.dataset.wrap)));
  document.querySelectorAll("[data-lines]").forEach((b) => b.addEventListener("click", () => prefixLines(b.dataset.lines)));
  document.querySelector("[data-block]").addEventListener("click", () => wrap("```\n", "\n```", "code"));
  $("link-btn").addEventListener("click", insertLink);
  $("chan-link").addEventListener("change", (event) => {
    if (event.target.value) replaceSelection(`<#${event.target.value}>`);
    event.target.value = "";
  });
  $("body").addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey)) return;
    const key = event.key.toLowerCase();
    const action = SHORTCUTS[key] ? () => wrap(SHORTCUTS[key]) : { k: insertLink, enter: save }[key];
    if (!action) return;
    event.preventDefault();
    action();
  });
}

function replaceSelection(text, selectFrom, selectTo) {
  const area = $("body");
  area.focus();
  const start = area.selectionStart;
  // insertText keeps Ctrl+Z working; setRangeText is the fallback where the browser refuses it
  if (!document.execCommand("insertText", false, text)) {
    area.setRangeText(text, area.selectionStart, area.selectionEnd, "end");
  }
  if (selectFrom !== undefined) area.setSelectionRange(start + selectFrom, start + selectTo);
  update();
}

function selection(fallback) {
  const area = $("body");
  return area.value.slice(area.selectionStart, area.selectionEnd) || fallback;
}

function wrap(before, after = before, placeholder = "text") {
  const selected = selection(placeholder);
  replaceSelection(before + selected + after, before.length, before.length + selected.length);
}

function prefixLines(prefix) {
  const area = $("body");
  const text = area.value;
  const from = area.selectionStart === 0 ? 0 : text.lastIndexOf("\n", area.selectionStart - 1) + 1;
  const lineEnd = text.indexOf("\n", area.selectionEnd);
  const to = lineEnd === -1 ? text.length : lineEnd;
  area.setSelectionRange(from, to);
  replaceSelection(text.slice(from, to).split("\n").map((line) => prefix + line).join("\n"));
}

function insertLink() {
  const label = selection("link text");
  const url = (prompt("Link address", "https://") || "").trim();
  if (!url || url === "https://") return;
  if (!/^https?:\/\/\S+$/.test(url)) {
    report("bad", "Links must start with https://.");
    return;
  }
  replaceSelection(`[${label}](${url})`, 1, 1 + label.length);
}

// ---------- image ----------

function bindImage() {
  const drop = $("drop");
  const file = $("file");
  drop.addEventListener("click", () => file.click());
  drop.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    file.click();
  });
  file.addEventListener("change", () => {
    if (file.files[0]) readImage(file.files[0]);
    file.value = "";
  });
  ["dragenter", "dragover"].forEach((type) => drop.addEventListener(type, (event) => {
    event.preventDefault();
    drop.classList.add("over");
  }));
  ["dragleave", "drop"].forEach((type) => drop.addEventListener(type, () => drop.classList.remove("over")));
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    if (event.dataTransfer.files[0]) readImage(event.dataTransfer.files[0]);
  });
  document.addEventListener("paste", (event) => {
    const picture = [...event.clipboardData.files].find((f) => f.type.startsWith("image/"));
    if (!picture || $("editor").hidden || isPlain()) return;
    event.preventDefault();
    readImage(picture);
  });
  $("unimage").addEventListener("click", () => setImage(null));
}

function readImage(file) {
  if (!IMAGE_TYPES.includes(file.type)) return report("bad", "Please use a PNG, JPG, GIF or WebP image.");
  if (file.size > LIMITS.image) return report("bad", "The image is larger than 10 MB.");
  const reader = new FileReader();
  reader.onload = () => {
    const url = String(reader.result);
    setImage({ data: url.slice(url.indexOf(",") + 1), url });
    report("", "");
  };
  reader.onerror = () => report("bad", "The image could not be read.");
  return reader.readAsDataURL(file);
}

function setImage(image) {
  set({ image, imageChanged: true });
  update();
}

// ---------- form state and saving ----------

function update() {
  const title = $("title").value.trim();
  const body = $("body").value.trim();
  const plain = isPlain();
  counter("title-count", title.length, LIMITS.title);
  counter("body-count", body.length, plain ? LIMITS.plain : LIMITS.body);
  $("channel").disabled = Boolean(state.edit) || state.busy;
  ["title-row", "embed-only"].forEach((id) => { $(id).hidden = plain; });
  $("plain-hint").hidden = !plain;
  $("publish-row").hidden = Boolean(state.edit) || (currentChannel() || {}).type !== "announcement";
  $("thumb").hidden = !state.image;
  if (state.image) $("thumb").src = state.image.url;
  $("unimage").hidden = !state.image;
  $("send").disabled = state.busy || !$("channel").value;
  $("send").textContent = state.edit ? "Save changes" : "Post";
  $("mode-text").textContent = state.edit ? `Editing: ${title || body.split("\n")[0]}` : "New post";
  $("discard").hidden = !state.edit;
  renderPreview({ title, body, color: $("color").value, image: state.image, plain, channels: state.channels });
}

function counter(id, length, limit) {
  $(id).textContent = `${length} / ${limit}`;
  $(id).classList.toggle("over", length > limit);
}

function setBusy(busy) {
  set({ busy });
  update();
}

function collectDraft() {
  const keepImage = state.edit && !state.imageChanged;
  const keepColor = state.edit && !state.colorChanged;
  return {
    title: $("title").value.trim(),
    body: $("body").value.trim(),
    color: keepColor ? null : parseInt($("color").value.slice(1), 16),
    image: keepImage ? "keep" : state.image && { data: state.image.data },
  };
}

async function save() {
  if (state.busy) return;
  const channel = currentChannel();
  if (!channel || !confirm(state.edit ? `Change this post in #${channel.name}?` : `Post to #${channel.name} now?`)) return;
  const edit = state.edit && state.edit.id;
  const publish = !$("publish-row").hidden && $("publish").checked;
  setBusy(true);
  report("busy", "Sending to Discord …");
  try {
    const { note } = await api("/api/save", { channel: channel.id, draft: collectDraft(), edit, publish });
    newPost();
    report("ok", `${edit ? "Changed" : "Posted"} in #${channel.name}. ${note}`.trim());
    loadList();
  } catch (err) {
    report("bad", err.message);
  } finally {
    setBusy(false);
  }
}
