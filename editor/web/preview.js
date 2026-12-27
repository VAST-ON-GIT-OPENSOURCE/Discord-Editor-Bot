import { $ } from "./common.js";

export function renderPreview({ title, body, color, image, plain, channels }) {
  $("embed").classList.toggle("plain", plain);
  $("p-title").textContent = title;
  $("p-title").hidden = !title;
  $("p-body").innerHTML = body ? markdown(body, channels) : '<span class="empty">No text yet.</span>';
  $("p-image").hidden = !image;
  if (image) $("p-image").src = image.url;
  document.documentElement.style.setProperty("--post-color", color);
}

function escapeHtml(text) {
  const map = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return text.replace(/[&<>"']/g, (c) => map[c]);
}

/** Discord's markdown as far as embeds show it. The text is escaped first; code and links are set aside so nothing
 *  formats inside them. */
export function markdown(text, channels) {
  const kept = [];
  const keep = (html) => `\u0000${kept.push(html) - 1}\u0000`;
  const link = (url, label) => keep(`<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`);
  const name = (id) => escapeHtml((channels.find((c) => c.id === id) || { name: "unknown" }).name);
  let html = escapeHtml(text.replaceAll("\u0000", ""))
    .replace(/```(?:[\w-]*\n)?([\s\S]*?)```/g, (_, code) => keep(`<pre>${code}</pre>`))
    .replace(/`([^`\n]+)`/g, (_, code) => keep(`<code>${code}</code>`))
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => link(url, label))
    .replace(/(^|\s)(https?:\/\/[^\s<]+)/g, (_, before, url) => before + link(url, url))
    .replace(/&lt;#(\d+)&gt;/g, (_, id) => keep(`<span class="chan">#${name(id)}</span>`));
  html = html
    .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
    .replace(/__(.+?)__/g, "<u>$1</u>")
    .replace(/\*(.+?)\*/g, "<i>$1</i>")
    .replace(/~~(.+?)~~/g, "<s>$1</s>")
    .replace(/\|\|(.+?)\|\|/g, '<span class="spoiler">$1</span>');
  html = html.split("\n").map(line).join("<br>");
  const restore = (value) => value.replace(/\u0000(\d+)\u0000/g, (_, index) => restore(kept[Number(index)]));
  return restore(html);
}

function line(text) {
  if (text.startsWith("&gt; ")) return `<blockquote>${text.slice(5)}</blockquote>`;
  return text.startsWith("- ") ? `• ${text.slice(2)}` : text;
}
