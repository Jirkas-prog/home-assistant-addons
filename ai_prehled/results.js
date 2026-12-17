"use strict";

const byId = id => document.getElementById(id);
const folder = new URLSearchParams(location.search).get("folder") || "";
const reader = byId("reader");
const dateFormat = new Intl.DateTimeFormat(locale, {dateStyle:"medium", timeStyle:"short", timeZone:"Europe/Prague"});
let listing = null;
let listRequest = 0;
let previewRequest = 0;

document.title = t("Task results") + " · " + t("AI overview");
function folderURL(path) {
  return pageLink("./results" + (path ? "?" + new URLSearchParams({folder:path}) : ""));
}
function fileURL(action, name) {
  return "./api/" + action + "?" + new URLSearchParams({folder, name});
}
function node(tag, text, cls) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function folderLabel(path, name) {
  return path === "Odpovedi" ? t("Chat replies") : name;
}
function breadcrumbs() {
  const nav = byId("crumbs");
  let path = "";
  const parts = folder ? ["AI_workspace", ...folder.split("/")] : ["AI_workspace"];
  parts.forEach((part, i) => {
    if (i) {
      nav.append(node("span", "›"));
      path = path ? path + "/" + part : part;
    }
    const last = i === parts.length - 1;
    const label = node(last ? "strong" : "a", folderLabel(path, part));
    if (!last) label.href = folderURL(path);
    else label.setAttribute("aria-current", "page");
    nav.append(label);
  });
}
function displayName(name) {
  if (folder !== "Odpovedi") return name;
  const match = name.match(/^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z .+? - (.+) msg_[\w-]+\.(?:md|txt)$/i);
  return match ? match[1] : name;
}
async function preview(file) {
  const request = ++previewRequest;
  byId("reader-title").textContent = displayName(file.name);
  byId("download").href = fileURL("download", file.name);
  byId("download").download = file.name;
  byId("preview").textContent = "";
  byId("reader-status").textContent = t("Loading preview…");
  reader.showModal();
  try {
    const response = await fetch(fileURL("preview", file.name), {cache:"no-store"});
    if (!response.ok) throw Error();
    const data = await response.json();
    if (request !== previewRequest) return;
    byId("preview").textContent = data.text;
    byId("reader-status").textContent = data.truncated ? t("Preview shortened. Download the file for the full text.") : "";
  } catch {
    if (request === previewRequest) byId("reader-status").textContent = t("File unavailable. Refresh the folder.");
  }
}
function draw() {
  if (!listing) return;
  const entries = byId("entries");
  entries.replaceChildren();
  const search = byId("filter").value.trim().toLocaleLowerCase(locale);
  const matches = text => text.toLocaleLowerCase(locale).includes(search);
  for (const name of listing.folders) {
    const path = folder ? folder + "/" + name : name;
    const label = folderLabel(path, name);
    if (!matches(name) && !matches(label)) continue;
    const link = node("a", label + " ›", "folder-link");
    link.href = folderURL(path);
    entries.append(link);
  }
  for (const file of listing.files) {
    if (!matches(file.name)) continue;
    const row = node("div", "", "file-row");
    const open = node("button", displayName(file.name), "file-name");
    open.title = file.name;
    open.onclick = () => preview(file);
    const extension = file.name.split(".").pop().toUpperCase();
    const size = new Intl.NumberFormat(locale, {maximumFractionDigits:1}).format(file.size / 1024);
    row.append(open, node("small", extension + " · " + size + " KiB · " + dateFormat.format(file.modified * 1000)));
    entries.append(row);
  }
  byId("status").textContent = entries.childElementCount ? "" : search ? t("No matching files or folders.") : t("No Markdown or text files in this folder.");
}
async function refreshFiles() {
  const request = ++listRequest;
  try {
    const response = await fetch("./api/results?" + new URLSearchParams({folder}), {cache:"no-store"});
    if (!response.ok) throw Error();
    const data = await response.json();
    if (request !== listRequest) return;
    listing = data;
    draw();
  } catch {
    if (request !== listRequest) return;
    listing = null;
    byId("entries").replaceChildren();
    byId("status").textContent = t("Workspace folder unavailable. Check Paseo and refresh.");
  }
}
byId("filter").oninput = draw;
byId("refresh").onclick = refreshFiles;
byId("close-reader").onclick = () => reader.close();
reader.addEventListener("close", () => { previewRequest++; });
document.addEventListener("visibilitychange", () => { if (!document.hidden) refreshFiles(); });
breadcrumbs();
refreshFiles();
