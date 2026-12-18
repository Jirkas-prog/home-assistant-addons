'use strict';

// Keep the package names in sync with the desktop release workflow.
const companionVersion = '0.11.0';
const companionRelease = 'https://github.com/Jirkas-prog/immich-expander-clients/releases/download/immich-expander-desktop-v' + companionVersion + '/';
const companionSystems = ['Windows', 'Linux', 'macOS'];
let companionSelected = 'Windows';

function companionPackage(system) {
 const windows = system === 'Windows';
 const linux = system === 'Linux';
 const suffix = windows ? 'Windows-x64-Setup.exe' : system + '.zip';
 const filename = 'Immich-Expander-' + companionVersion + '-' + suffix;
 const requirements = windows
  ? t('Windows 10 or 11 x64 · OpenGL graphics driver', 'Windows 10 nebo 11 x64 · ovladač s podporou OpenGL')
  : linux ? 'Linux x86-64 / ARM64 · systemd · Python 3.10+'
          : 'Apple Silicon / Intel · Python 3.10+';
 const formats = windows
  ? t('Desktop app · GPU or CPU', 'Aplikace pro plochu · GPU nebo CPU')
  : linux ? t('Terminal · NVENC, VA-API or CPU', 'Terminál · NVENC, VA-API nebo CPU')
          : t('Terminal · CPU encoding', 'Terminál · kódování na CPU');
 const download = t('Download for ', 'Stáhnout pro ') + system;
 const external = ' target="_blank" rel="noopener noreferrer"';
 const link = '<a class="primary companion-download" href="' + safe(companionRelease + filename) + '"' + external + '>' +
  icon('download') + safe(download) + '</a>';
 const checksums = '<a href="' + safe(companionRelease + 'SHA256SUMS') + '"' + external + '>' +
  safe(t('SHA-256 checksums', 'Kontrolní součty SHA-256')) + '</a>';
 let instructions;
 if (windows) {
  instructions = '<p>' + safe(t('Run Setup.exe and choose a language. In the setup guide, leave H.264 on Automatic or select an encoder that passed the test.',
   'Spusť instalační soubor a vyber jazyk. V průvodci nech pro H.264 automatickou volbu nebo vyber kodér, který prošel testem.')) + '</p><p>' +
   safe(t('In Network, enter the private IPv4 address of Home Assistant without a port. Allow that host in Windows Firewall if prompted. Copy the code from Pairing. Finish the Windows guide once the add-on verifies the connection.',
    'V části Síť zadej soukromou IPv4 adresu Home Assistantu bez portu. Pokud je třeba, povol mu přístup v bráně Windows Firewall. V části Párování zkopíruj kód. Jakmile doplněk ověří spojení, dokonči průvodce ve Windows.')) + '</p>';
 } else {
  const commands = linux
   ? 'sudo python3 install.py\nsudo immich-expander status\nsudo immich-expander pair'
   : 'python3 expander_macos.py\npython3 expander_macos.py serve';
  instructions = '<p>' + safe(t('Extract the ZIP and open a terminal in the extracted folder. On first setup, enter the LAN IPv4 address of Home Assistant and confirm installation.',
   'Rozbal ZIP a otevři v této složce terminál. Při prvním nastavení zadej místní IPv4 adresu Home Assistantu a potvrď instalaci.')) + '</p>' +
   '<pre><code>' + safe(commands) + '</code></pre><p>' + safe(linux
    ? t('Copy the code from the last command. The service starts at boot. Run immich-expander help for troubleshooting.', 'Zkopíruj kód z posledního příkazu. Služba se spustí i po restartu. Nápovědu otevřeš příkazem immich-expander help.')
    : t('Keep serve running. Open another terminal in the same folder and run python3 expander_macos.py pair to copy the code. For help, replace pair with help.', 'Nech serve běžet. Ve stejné složce otevři druhý terminál a spusť python3 expander_macos.py pair. Zkopíruj kód. Nápovědu získáš nahrazením pair za help.')) + '</p>';
 }
 return '<div class="companion-panel" role="tabpanel" id="companion-panel-' + system + '" aria-labelledby="companion-tab-' + system + '"' +
  (system === companionSelected ? '' : ' hidden') + '><div class="companion-package"><strong>' + safe(formats) +
  '</strong><p>' + safe(requirements) + '</p>' + link + '<small>v' + companionVersion + ' · ' + (windows ? 'EXE' : 'ZIP') + ' · ' +
  checksums + '</small></div><div class="companion-install"><h3>' + safe(t('Install on the computer', 'Instalace na počítači')) +
  '</h3>' + instructions + '</div></div>';
}

function companionGuide() {
 const tabs = companionSystems.map(system => {
  const active = system === companionSelected;
  return '<button type="button" role="tab" id="companion-tab-' + system + '" aria-controls="companion-panel-' + system +
   '" aria-selected="' + active + '" tabindex="' + (active ? '0' : '-1') + '" data-companion-os="' + system + '">' + system + '</button>';
 }).join('');
 const pair = t('Pair computer', 'Spárovat počítač');
 return '<details class="companion"><summary><span class="glyph mint">' + icon('download') +
  '</span><span><strong>' + safe(t('Download and set up a client', 'Stažení a nastavení klienta')) +
  '</strong><small>Windows · Linux · macOS</small></span><svg aria-hidden="true" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6"/></svg></summary>' +
  '<div class="companion-body"><div role="tablist" aria-label="' + safe(t('Operating system', 'Operační systém')) + '">' + tabs + '</div>' +
  companionSystems.map(companionPackage).join('') +
  '<ol class="companion-next"><li><div><h3>' + safe(t('Pair with Home Assistant', 'Spárování s Home Assistantem')) + '</h3><p>' +
  safe(t('Give this computer a name, start with one video at a time and paste its pairing code. Save the pairing.',
   'Zadej název počítače, pro začátek nech limit na jednom videu a vlož párovací kód. Pak párování ulož.')) +
  '</p></div>' + btn('newPeer', pair) + '</li><li><div><h3>' + safe(t('Verify the encoder', 'Ověření kodéru')) + '</h3><p>' +
  safe(t('Expand the computer below. Run Test connection, then Test video. A successful test returns all 12 frames. If the computer is connected but not ready, check its pause and idle settings.',
   'Rozbal kartu počítače níže. Zvol Ověřit spojení a potom Otestovat video. Úspěšný test vrátí všech 12 snímků. Pokud je počítač připojený, ale nepřipravený, zkontroluj pozastavení a podmínky nečinnosti.')) +
  '</p></div></li><li><div><h3>' + safe(t('Assign video encoding', 'Přiřazení ke kódování videí')) + '</h3><p>' +
  safe(t('Open Encoding rules, add the computer, choose a mode that includes computers and save the rules. For a new installation, follow Connect Immich.',
   'Otevři Pravidla kódování, přidej počítač, zvol režim s počítači a ulož pravidla. Při první instalaci projdi postup Připojit Immich.')) +
  '</p></div><button type="button" data-section="routing">'+safe(names().routing)+'</button></li></ol>' +
  '<p class="companion-private">' + icon('guards') + '<span>' +
  safe(t('Keep each pairing code private. Videos travel to the selected computer. Use a trusted network and allow only Home Assistant to reach the encoder port (TCP 5050 by default).',
   'Párovací kód každého počítače uchovej v tajnosti. Videa se přenášejí do vybraného počítače. Použij důvěryhodnou síť a přístup k portu kodéru (standardně TCP 5050) povol jen Home Assistantu.')) +
  '</span></p></div></details>';
}

// Change only the selected panel. Preserve focus and the rest of the Pairing page.
function companionNavigate(event) {
 const tab = event.target.closest('[data-companion-os]');
 if (!tab) return;
 const root = tab.closest('.companion');
 if (!root) return;
 const tabs = Array.from(root.querySelectorAll('[role="tab"]'));
 let index = tabs.indexOf(tab);
 if (event.type === 'keydown') {
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  if (event.key === 'Home') index = 0;
  else if (event.key === 'End') index = tabs.length - 1;
  else if (event.key === 'ArrowLeft') index = (index + tabs.length - 1) % tabs.length;
  else if (event.key === 'ArrowRight') index = (index + 1) % tabs.length;
  else return;
  event.preventDefault();
 }
 event.stopPropagation();
 companionSelected = tabs[index].dataset.companionOs;
 tabs.forEach((item, i) => {
  item.setAttribute('aria-selected', String(i === index));
  item.tabIndex = i === index ? 0 : -1;
 });
 root.querySelectorAll('[role="tabpanel"]').forEach(panel => {
  panel.hidden = panel.id !== tabs[index].getAttribute('aria-controls');
 });
 tabs[index].focus();
}

document.getElementById('main').addEventListener('click', companionNavigate);
document.getElementById('main').addEventListener('keydown', companionNavigate);
