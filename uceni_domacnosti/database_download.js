"use strict";

function bindDatabaseDownload(prepare, save, direct, status, words, locale) {
  const mime = "application/vnd.sqlite3";
  const limit = 16 * 1024 * 1024;
  const signature = new TextEncoder().encode("SQLite format 3\0");
  let pending = null;
  let prepared = null;
  let message = "";
  let httpStatus = 0;

  function render() {
    const text = words();
    const error = ["fileFailed", "fileInvalid", "fileHttp"].includes(message);
    prepare.textContent = pending ? text.fileCancel : error ? text.fileRetry : text.databaseAction;
    status.className = error ? "notice error" : "meta";
    status.textContent = text[message] || "";
    if (message === "fileHttp") status.textContent += " (HTTP " + httpStatus + ")";
    if (prepared) {
      status.textContent += " " + new Intl.NumberFormat(locale(), {style:"unit", unit:"byte"}).format(prepared.size);
      save.textContent = text.fileSave + " " + prepared.name;
    }
    save.hidden = !prepared;
  }

  function clear() {
    pending?.abort();
    pending = null;
    if (prepared) URL.revokeObjectURL(prepared.url);
    prepared = null;
    save.removeAttribute("href");
    save.removeAttribute("download");
    message = "";
    render();
  }

  async function prepareFile() {
    clear();
    const request = new AbortController();
    pending = request;
    message = "filePreparing";
    render();
    try {
      const response = await fetch(direct.href, {
        mode:"same-origin", credentials:"same-origin", redirect:"error", cache:"no-store",
        headers:{Accept:mime}, signal:request.signal,
      });
      if (request.signal.aborted) return;
      if (response.status !== 200) {
        httpStatus = response.status;
        message = "fileHttp";
        return;
      }
      if (response.headers.get("Content-Type")?.split(";")[0].trim().toLowerCase() !== mime) {
        message = "fileInvalid";
        return;
      }
      const encoding = response.headers.get("Content-Encoding");
      const length = response.headers.get("Content-Length");
      const expected = length !== null && (!encoding || encoding === "identity") ? Number(length) : null;
      if (expected !== null && (!Number.isSafeInteger(expected) || expected < 512)) {
        message = "fileInvalid";
        return;
      }
      if (expected > limit || !response.body?.getReader) {
        message = "fileDirect";
        return;
      }
      const reader = response.body.getReader();
      const chunks = [];
      let size = 0;
      while (true) {
        const {done, value} = await reader.read();
        if (request.signal.aborted) return;
        if (done) break;
        size += value.byteLength;
        if (size > limit) {
          message = "fileDirect";
          return;
        }
        chunks.push(value);
      }
      const blob = new Blob(chunks, {type:mime});
      const prefix = new Uint8Array(await blob.slice(0, signature.length).arrayBuffer());
      if (request.signal.aborted) return;
      if (blob.size < 512 || (expected !== null && blob.size !== expected) ||
          !signature.every((byte, i) => byte === prefix[i])) {
        message = "fileInvalid";
        return;
      }
      const disposition = response.headers.get("Content-Disposition") || "";
      const name = disposition.match(/\bfilename="(naucit-domacnost-\d{8}-\d{6}Z\.sqlite)"/i)?.[1] ||
        "naucit-domacnost.sqlite";
      prepared = {name, size, url:URL.createObjectURL(blob)};
      save.href = prepared.url;
      save.download = name;
      message = "fileReady";
    } catch {
      if (!request.signal.aborted) message = "fileFailed";
    } finally {
      if (pending === request) {
        // Stop the transfer on errors or when switching to the direct download.
        request.abort();
        pending = null;
        render();
      }
    }
  }
  prepare.addEventListener("click", () => {
    if (!pending) return prepareFile();
    clear();
    message = "fileCancelled";
    render();
  });
  window.addEventListener("pagehide", clear);
  return {clear, render};
}
