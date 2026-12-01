import { appendFile, rename, writeFile, unlink } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const journal = fileURLToPath(new URL("./usage-modes.tsv", import.meta.url));
const catalog = fileURLToPath(new URL("./usage-catalog.json", import.meta.url));
export default async function recordMode() {
  return {
    async config(cfg) {
      if (!cfg.provider?.omniroute?.models) return;
      const rows = Object.entries(cfg.provider.omniroute.models).map(([id, model]) => ({
        id, name: String(model.name || id), tools: typeof model.tool_call === "boolean" ? model.tool_call : null
      }));
      const tmp = catalog + "." + randomUUID() + ".part";
      try {
        await writeFile(tmp, JSON.stringify(rows), {flag:"wx",mode:0o644});
        await rename(tmp, catalog);
      } catch (error) {
        console.warn("Unable to publish the usage catalog:", error.code);
      } finally { await unlink(tmp).catch(() => {}); }
    },
    async "chat.headers"(input, output) {
      if (input.model?.providerID !== "omniroute" || !/^[a-zA-Z0-9_-]{1,120}$/.test(input.sessionID ?? "")) return;
      output.headers["x-opencode-session"] = input.sessionID;
    },
    async "chat.params"(input) {
      if (input.model?.providerID !== "omniroute") return;
      const session = input.sessionID;
      if (typeof session !== "string" || !/^[a-zA-Z0-9_-]{1,120}$/.test(session)) return;
      const mode = input.agent === "rozhovor" ? "text" : ["build", "plan"].includes(input.agent) ? "agent" : "unknown";
      await appendFile(journal, [new Date().toISOString(), session, mode].join("\t") + "\n", {mode:0o640})
        .catch(err => console.warn("Unable to record the request mode:", err.code));
    }
  };
}
