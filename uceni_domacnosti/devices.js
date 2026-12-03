"use strict";

function renderDeviceCatalog(target, state, language, edit, canEdit) {
  const labels = language === "en"
    ? { aliases: "Spoken aliases", on: "Turn on", off: "Turn off", edit:"Edit", unused: "No saved commands use this light." }
    : { aliases: "Hlasové názvy", on: "Rozsvítit", off: "Zhasnout", edit:"Upravit", unused: "Žádný uložený povel toto světlo nepoužívá." };
  const content = document.createDocumentFragment();
  for (const light of state?.lights || []) {
    const entry = document.createElement("article");
    entry.className = "catalog-device";
    const title = document.createElement("h3");
    title.textContent = light.name;
    entry.append(title);
    if (light.entity_id) {
      const entity = document.createElement("code");
      entity.className = "catalog-entity";
      entity.textContent = light.entity_id;
      entry.append(entity);
    }
    if (light.aliases?.length) {
      const aliases = document.createElement("p");
      aliases.className = "catalog-aliases";
      aliases.textContent = labels.aliases + " · " + light.aliases.join(", ");
      entry.append(aliases);
    }
    const rules = state.records || [];
    const usage = document.createElement("div");
    usage.className = "catalog-usage";
    for (const direction of ["on", "off"]) {
      const matches = rules.filter(record => record[direction].includes(light.id));
      if (!matches.length) continue;
      const label = document.createElement("strong");
      label.textContent = labels[direction] + " (" + matches.length + ")";
      const list = document.createElement("ul");
      for (const record of matches) {
        const item = document.createElement("li");
        const button = document.createElement("button");
        button.type = "button";
        button.id = "edit-device-" + light.id + "-" + record.id;
        button.className = "device-command";
        button.textContent = labels.edit + " · " + (record.name || record.phrase);
        button.disabled = !canEdit || !record.id;
        button.addEventListener("click", () => edit(record, button));
        item.append(button);
        list.append(item);
      }
      usage.append(label, list);
    }
    if (!usage.childElementCount) usage.textContent = labels.unused;
    entry.append(usage);
    content.append(entry);
  }
  target.replaceChildren(content);
}
