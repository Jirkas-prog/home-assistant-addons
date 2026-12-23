'use strict';
const $=s=>document.querySelector(s);
const dlg=$('#dialog');
let lang=navigator.language.startsWith('cs')?'cs':'en', theme='dark';
try {
  const saved=localStorage.getItem('restic-lang');
  if(['cs','en'].includes(saved)) lang=saved;
  if(localStorage.getItem('restic-theme')==='light') theme='light';
} catch {}
const t=(cs,en)=>lang==='cs'?cs:en;
const locale=()=>t('cs-CZ','en-GB');
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const isLocalFolder=path=>path==='/media'||path==='/share';
const mount=path=>isLocalFolder(path)?state.local_folders?.find(d=>d.path===path):state.mounts.find(d=>d.path===path);
const sourceLabel=path=>path==='/media'?t('Média (Samba)','Media (Samba)'):path==='/share'?t('Sdílení (Samba)','Share (Samba)'):shortPath(path);
const working=()=>sending||!online||state.job.running;
const busy=()=>working()||!!state.replacement;
const needsFileConsent=()=>state.file_backup_ready!==true;
const settingsLocked=()=>busy()||needsFileConsent();
const canBackUp=()=>!settingsLocked()&&state.ready&&state.config.accepted;
function storedRescueTargets(){
  if(Array.isArray(state.rescue_targets))return state.rescue_targets;
  const r=state.last_rescue;
  return r?.folder&&r.files>0&&r.target&&state.jobs.some(j=>j.target===r.target)?[r.target]:[];
}
const canCheck=()=>!busy()&&(state.history.some(r=>mount(jobTarget(r)))||storedRescueTargets().some(mount));
const archiveRisk=()=>t('Datové soubory i archiv Home Assistantu se ukládají bez šifrování. Kdo má přístup k záložnímu disku, třeba přes Sambu, může číst i soukromé soubory, hesla a přístupové údaje. Přístup omezte na důvěryhodné osoby.','Data files and the Home Assistant archive are stored without encryption. Anyone with access to the backup drive, including over Samba, can read private files, passwords and access tokens. Restrict access to trusted people.');
const fileConsent=()=>t('Souhlasím s uložením souborů a archivu Home Assistantu bez šifrování.','I agree to store files and the Home Assistant archive without encryption.');
const fileScope=()=>t('Kopírují se běžné soubory a složky. Vynechává se vlastní složka obnovených dat, $RECYCLE.BIN, lost+found a System Volume Information. Vnořené disky, symbolické odkazy nebo nekompatibilní názvy mohou zálohu zastavit.','The app copies regular files and folders. It skips its own restore folder, $RECYCLE.BIN, lost+found and System Volume Information. Nested mounts, symbolic links or incompatible names may stop the backup.');
const fileLabel=()=>t('Souborová kopie','File copy');
const rootFolder=(r,source)=>r?.folders?.[source]?jobTarget(r)+'/Zalohy/'+r.folders[source]+'/':'';
const archivePath=r=>jobTarget(r)+'/Zalohy/'+r.archive;
const fileLayout=()=>t('Ve složce Aktualni najdete poslední kopii. Starší obsah změněných souborů je v Historie/<čas>/Zmenene, odstraněné soubory v Historie/<čas>/Smazane. Každý zdroj má v Zalohy vlastní složku.','Aktualni holds the current copy. Earlier versions of changed files are in Historie/<time>/Zmenene and deleted files are in Historie/<time>/Smazane. Each source has its own folder under Zalohy.');
const awaitingConsent=()=>t('Zálohování čeká na souhlas','Backups await consent');
const recoveryFiles=()=>t('Návod najdete v Zalohy/Obnova/Postup.txt. Soubor Zalohy/Obnova/recovery.key uložte i na jiné bezpečné místo. Klíč slouží k ověření záloh, data nešifruje.','See Zalohy/Obnova/Postup.txt for instructions. Keep a separate, secure copy of Zalohy/Obnova/recovery.key. The key verifies backups and does not encrypt the files.');
const retention=(config=state.config)=>retentionLabel(policyFor(config));
const setupName=()=>t('Průvodce nastavením','Setup guide');
const recoveryName=()=>t('Jak obnovit','Recovery guide');
const settingsName=()=>t('Nastavení doplňku','App settings');
const restorePageName=()=>t('Obnova dat','Restore data');
const historyName=()=>t('Historie záloh','Backup history');
const backupName=()=>t('Zálohovat teď','Back up now');
const verifyName=()=>t('Rychlá kontrola','Quick check');
const fullCheckName=()=>t('Úplná kontrola SHA-256','Full SHA-256 check');
const restoreName=()=>t('Obnovit','Restore');
const storageName=()=>t('Správce disků','Drive manager');
const planName=()=>t('Správa záloh','Manage backups');
const scheduleName=()=>t('Plán a uchování verzí','Schedule and retention');
const maintenanceName=()=>t('Kontroly a upozornění','Checks & alerts');
const disconnected=()=>t('Disk není dostupný','Drive unavailable');
const amount=value=>Number.isFinite(value)?new Intl.NumberFormat(locale(),{maximumFractionDigits:2}).format(value):'—';
function bytes(value) {
  if(!Number.isFinite(value)||value<0)return '—';
  const unit=Math.min(5,Math.max(0,Math.floor(Math.log10(value||1)/3)));
  return amount(value/1000**unit)+' '+['B','kB','MB','GB','TB','PB'][unit];
}
function date(value,opts={dateStyle:'medium',timeStyle:'short'}){
  const d=new Date(value);
  return value&&!isNaN(d)?d.toLocaleString(locale(),opts):'—';
}
// Preserve persisted job messages while presenting the same terminology in both languages.
const partialBackupMessages = {
  "Confirm the rescue destination.": ["Potvrďte cíl zálohy.","Confirm the backup destination."],
  "The rescue source is unavailable.": ["Zdrojový disk pro zálohu není dostupný.","The backup source is unavailable."],
  "A completed rescue copy is missing.": ["Chybí složka dříve uložené neúplné zálohy.","A previously saved incomplete backup is missing."],
  "Rescue destination verification failed.": ["Ověření cíle zálohy se nezdařilo.","The backup destination could not be verified."],
  "Rescue copy is incomplete. See the report on the backup drive.": ["Seznam vynechaných položek najdete v souboru Chyby.jsonl na zálohovacím disku.","See Chyby.jsonl on the backup drive for the list of skipped items."],
  "Scanning rescue sources": ["Procházím zdrojové disky před zálohováním.","Scanning backup sources"],
  "Rescuing readable files": ["Kopíruji soubory na zálohovací disk.","Copying files to the backup drive"],
  "Rescue copy complete": ["Kopírování čitelných souborů skončilo.","Finished copying readable files"],
  "Too many source errors. Rescue stopped.": ["Zálohování se zastavilo kvůli příliš mnoha chybám čtení.","Backup stopped after too many read errors."],
  "Insufficient space for a rescue copy.": ["Na tuto zálohu není dost místa.","Insufficient space for this backup."],
  "Checking rescue copies": ["Ověřuji neúplné zálohy","Verifying incomplete backups"],
  "Testing rescue copies": ["Zkouším obnovu z neúplných záloh","Testing restores from incomplete backups"],
  "Invalid rescue report.": ["Protokol neúplné zálohy není platný.","Invalid report for an incomplete backup."],
  "Rescue file verification failed.": ["Ověření souboru v neúplné záloze se nezdařilo.","A file in an incomplete backup failed verification."],
  "Expected rescue copy is missing or incomplete.": ["Neúplná záloha chybí nebo nemá platný záznam o dokončení.","An incomplete backup or its completion record is missing."],
  "No readable files were rescued.": ["Nepodařilo se zkopírovat žádný čitelný soubor.","No readable files could be copied."],
  "Rescue copy failed. Check the rescue folder on the backup disk.": ["Zálohování se zastavilo. Zkontrolujte cílovou složku na zálohovacím disku.","Backup stopped. Check the destination folder on the backup drive."],
  "The rescue source folder names conflict.": ["Názvy zdrojových složek jsou v konfliktu.","Backup source folder names conflict."],
};
const messages = {
  "Quick check complete": "Rychlá kontrola dokončena",
  "Quick check incomplete": "Rychlá kontrola je neúplná",
  "Checking backup structure and samples": "Kontroluji strukturu záloh a vzorky dat",
  "Testing sample restore": "Zkouším obnovu vzorků dat",
  "Confirm the full SHA-256 check first.": "Nejprve potvrďte úplnou kontrolu SHA-256.",
  "Quick check failed.": "Rychlá kontrola se nezdařila.",
  "Home Assistant folders can only be restored to a new folder.": "Místní složky Home Assistantu lze obnovit pouze do nové složky.",
  "Cannot verify the local Home Assistant folder mounts.": "Nelze ověřit, které disky jsou připojené v místních složkách Home Assistantu. Zkontrolujte úložiště v systému.",
  "Local Home Assistant folder unavailable.": "Místní složka Home Assistantu není dostupná.",
  "Local folder mount changed.": "Připojení místní složky se během kopírování změnilo.",
  "Invalid local folder selection.": "Neplatný výběr sdílených složek.",
  "Invalid archive folder selection.": "Zkontrolujte výběr složek pro archiv Home Assistantu.",
  "Invalid Home Assistant archive folder selection.": "Zkontrolujte výběr složek pro archiv Home Assistantu.",
  "Share cannot be included in the archive with direct USB writing.": "Před přímým zápisem na USB vypněte přidávání /share do archivu .tar u všech cílů. Samostatnou kopii ponechte aktivní.",
  "Unsafe archive folder. Check mounts or deselect this folder in the Home Assistant archive.": "Nelze bezpečně ověřit obsah složky. Zkontrolujte připojené disky nebo složku odeberte z výběru pro archiv .tar.",
  "No files to test in the selected Home Assistant folder.": "Ve vybrané složce Home Assistantu nejsou soubory pro zkušební obnovu.",
  "Invalid maintenance settings.": "Nastavení kontrol není platné.",
  "Invalid maintenance records.": "Záznamy o kontrolách nejsou platné.",
  "Choose a configured disk.": "Vyberte některý z nastavených disků.",
  "Select active sources first.": "Nejdřív zapněte alespoň jeden zdroj zálohování.",
  "No complete backup to test.": "Chybí úplná záloha pro zkušební obnovu.",
  "No nonempty file fits the test restore limit.": "Pro zkušební obnovu se nenašel žádný neprázdný soubor, který se vejde do dostupného místa a limitu 64 MiB.",
  "Not enough temporary space for a test restore.": "Pro zkušební obnovu není dost dočasného místa.",
  "Unsafe test restore workspace.": "Dočasný prostor pro zkušební obnovu není bezpečný.",
  "Test restore complete": "Zkušební obnova je dokončená.",
  "Saving readable files outside backup history": "Ukládám čitelné soubory mimo historii záloh.",
  "Invalid SMART sensor mapping.": "Neplatné přiřazení senzoru SMART.",
  "Choose a SMART sensor or binary sensor.": "Vyberte senzor SMART nebo binární senzor.",
  "Select a connected drive for SMART monitoring.": "Pro sledování SMART vyberte připojený disk.",
  "Could not save SMART settings.": "Nastavení SMART se nepodařilo uložit.",
  "Invalid SMART settings file.": "Soubor s nastavením SMART není platný.",
  "Testing sample restore": "Zkouším obnovu vzorku souborů.",
  "Checking SMART sensors": "Načítám stav ze senzorů SMART.",
  "SMART sensor query finished.": "Dotaz na senzory SMART skončil.",
  "SMART data incomplete.": "Údaje SMART jsou dostupné jen pro část disků.",
  "SMART data unavailable.": "Stav disků se ze senzorů SMART nepodařilo zjistit.",
  "SMART reported a drive problem.": "SMART hlásí problém s diskem.",
  "Restore test complete": "Zkušební obnova je dokončená.",
  "A backup or maintenance job is running.": "Právě běží záloha nebo kontrola. Počkejte na její dokončení.",
  "Invalid repository identities in settings.": "V nastavení jsou neplatné identifikátory úložišť.",
  "Invalid repository identity in settings.": "V nastavení je neplatný identifikátor úložiště.",
  "Invalid pending file backup drives.": "Seznam disků čekajících na přechod na souborové zálohy není platný.",
  "Invalid Restic repository configuration.": "Původní úložiště má neplatnou konfiguraci.",
  "Configured repository missing. Check the original backup drive.": "Nastavené úložiště chybí. Zkontrolujte původní zálohovací disk.",
  "The repository on the configured drive has changed.": "Na nastaveném disku se změnilo úložiště záloh.",
  "The configured Restic repository has changed.": "Původní úložiště se změnilo. Zkontrolujte zálohovací disk.",
  "Do not restore onto a disk containing a backup repository.": "Na disk obsahující zálohy nelze obnovovat.",
  "Incomplete file read": "Soubor se nepodařilo přečíst celý.",
  "Invalid rollback journal.": "Záznam pro návrat k předchozí verzi není platný.",
  "Initial source unavailable. Choose a drive in the setup wizard.": "Výchozí zdroj není dostupný. Vyberte disk v průvodci nastavením.",
  "Home Assistant Supervisor credentials are missing.": "Chybí přihlašovací údaje k Supervisoru Home Assistantu.",
  "Invalid local Home Assistant export record.": "Záznam o dočasném exportu Home Assistantu není platný.",
  "Invalid Home Assistant backup slug.": "Identifikátor zálohy Home Assistantu není platný.",
  "The archived backup recovery key does not match.": "Klíč k obnově v archivu neodpovídá uloženému klíči.",
  "Invalid Home Assistant archive member.": "Archiv Home Assistantu obsahuje neplatnou položku.",
  "Invalid Home Assistant backup metadata.": "Údaje o záloze Home Assistantu nejsou platné.",
  "Excess Home Assistant archive data.": "Archiv Home Assistantu překračuje uvedenou velikost.",
  "Unable to identify this app in Supervisor.": "Supervisor nedokázal rozpoznat tento doplněk.",
  "Staging backup identity changed.": "Identifikátor dočasné zálohy se změnil.",
  "Invalid storage paths": "Cesty k úložištím nejsou platné.",
  "Drive settings saved": "Nastavení záloh je uložené.",
  "No safe archive rename on this platform": "Na tomto systému nelze archiv bezpečně přejmenovat.",
  "Backup disk operation failed.": "Operace na zálohovacím disku selhala. Zkontrolujte připojení a volné místo.",
  "Backup plan changed. Review it again.": "Od potvrzení se změnil seznam souborů. Zkontrolujte změny znovu.",
  "Home Assistant archive changed. Rotation blocked.": "Archiv Home Assistantu se změnil. Mazání starších verzí bylo zastaveno.",
  "Reconnect all drives for the interrupted rotation.": "Pro dokončení přerušeného úklidu historie připojte všechny disky.",
  "Scanning source files": "Procházím zdrojové soubory.",
  "Invalid backup format.": "Neplatný formát zálohy.",
  "Confirm file backup mode first.": "Nejdřív potvrďte přechod na nešifrované souborové kopie.",
  "File backup mode is already enabled.": "Souborové kopie už jsou zapnuté.",
  "The source drive contains a backup folder.": "Zdrojový disk obsahuje složku záloh. Zkontrolujte přiřazení disků.",
  "Cannot back up a disk containing a backup folder.": "Zdrojový disk nesmí obsahovat složku záloh.",
  "File copy verified": "Kopie souborů je ověřená.",
  "File backups require Linux.": "Souborové zálohy vyžadují Linux.",
  "Unexpected file in staging folder.": "V pracovní složce je neočekávaný soubor.",
  "Incomplete signed file backup.": "Podepsaná souborová záloha není úplná.",
  "Protected backup generation.": "Tato verze zálohy je chráněná.",
  "The last backup is protected.": "Poslední záloha je chráněná.",
  "Invalid destination block size.": "Neplatná velikost bloku na cílovém disku.",
  "Restore and backup folders overlap.": "Složky pro obnovu a zálohu se překrývají.",
  "Restore folder must be empty.": "Složka pro obnovu musí být prázdná.",
  "Preparing file backup folders": "Připravuji složky souborové zálohy.",
  "Checking file backups": "Ověřuji souborové zálohy.",
  "Restoring data files": "Obnovuji datové soubory.",
  "Unsafe file backup destination.": "Cíl souborové zálohy není bezpečný. Zkontrolujte připojení a cestu.",
  "Invalid backup identity.": "Identifikátor zálohy je neplatný.",
  "File backup catalog entry is too large.": "Záznam v katalogu souborové zálohy je příliš velký.",
  "Invalid file backup signature. Automatic removal blocked.": "Podpis souborové zálohy je neplatný. Automatické mazání bylo zastaveno.",
  "Invalid file backup sources.": "Neplatné zdroje souborové zálohy.",
  "The configured file backup identity has changed.": "Identita úložiště souborových záloh se změnila. Ověřte připojený disk.",
  "Invalid file backup folder mapping.": "Složky souborové zálohy nejsou správně přiřazené ke zdrojům.",
  "Backup drive changed during setup.": "Během nastavení se změnil zálohovací disk.",
  "Source is missing from the file backup catalog.": "V katalogu souborových záloh chybí vybraný zdroj.",
  "The file backup folder already exists. Nothing was replaced.": "Složka souborové zálohy už existuje. Nic se nepřepsalo.",
  "Invalid file backup manifest.": "Neplatný popis souborové zálohy.",
  "File backup changed before retention.": "Před úklidem historie se změnila souborová záloha.",
  "Invalid file backup catalog.": "Katalog souborové zálohy není platný.",
  "Safe file rename unavailable": "Soubor nelze bezpečně přejmenovat.",
  "Storage device changed.": "Úložiště se změnilo. Ověřte připojení disků.",
  "Unknown files in backup root.": "V hlavní složce zálohy jsou neznámé soubory.",
  "Missing file backup state.": "Chybí záznam o stavu souborové zálohy.",
  "Backup catalog unavailable.": "Katalog záloh není dostupný.",
  "Backup catalog checksum mismatch.": "Nesouhlasí kontrolní součet katalogu záloh.",
  "Backup generation unavailable.": "Vybraná verze zálohy není dostupná.",
  "Recover the interrupted file backup first.": "Nejprve vyřešte přerušenou souborovou zálohu.",
  "Current backup files are missing.": "V aktuální kopii chybí některé soubory.",
  "Invalid backup ID or date.": "Neplatný identifikátor nebo datum zálohy.",
  "Source and backup folders overlap.": "Zdrojová a zálohovací složka se překrývají.",
  "Recover the previous backup first.": "Nejprve vyřešte stav předchozí zálohy.",
  "History folder already exists.": "Složka pro tuto verzi historie už existuje.",
  "Duplicate backup generation.": "Tato verze zálohy už existuje.",
  "Source drive is empty.": "Zdrojový disk je prázdný.",
  "Source changed during backup.": "Během zálohování se změnil zdroj.",
  "Prepare the file backup first.": "Nejprve připravte souborovou zálohu.",
  "Finish the previous cleanup first.": "Nejprve dokončete předchozí úklid historie.",
  "Insufficient space for the staged backup.": "K přípravě zálohy není na cíli dost místa.",
  "Invalid source identities in settings.": "V nastavení jsou neplatné identifikátory zdrojů.",
  "Invalid replacement state.": "Neplatný stav výměny disku.",
  "Use multi-drive setup for a list of jobs.": "Více zdrojů nastavte ve Správě záloh.",
  "Invalid restore request": "Neplatný požadavek na obnovu.",
  "Invalid request": "Neplatný požadavek.",
  "Invalid action": "Neplatná akce.",
  "Unexpected parameters": "Neočekávané parametry požadavku.",
  "Large changes require confirmation.": "Velký počet změn vyžaduje potvrzení.",
  "Copying data files": "Kopíruji datové soubory.",
  "Incomplete backup. Could not read all source files.": "Záloha je neúplná. Některé soubory se nepodařilo přečíst.",
  "Copying Home Assistant backup": "Kopíruji zálohu Home Assistantu",
  "Finish direct archive setup before backing up.": "Před zálohováním dokončete nastavení přímého zápisu archivu.",
  "The external archive location is unavailable or points to another folder.": "Externí úložiště archivu není dostupné nebo odkazuje na jinou složku.",
  "A previous archive is still in the export folder. Check it before retrying.": "Ve složce pro export je předchozí archiv. Před dalším pokusem ho zkontrolujte.",
  "Insufficient space on the external archive disk.": "Na externím disku není pro archiv dost místa.",
  "Checking the external backup folder": "Kontroluji externí složku pro zálohy.",
  "Writing the Home Assistant archive directly to the backup disk": "Zapisuji archiv Home Assistantu přímo na zálohovací disk.",
  "External archive verified. Refresh the backup list in Home Assistant.": "Externí archiv je ověřený. Aktualizujte seznam záloh v Home Assistantu.",
  "Cannot determine the local Home Assistant address.": "Místní adresu Home Assistantu se nepodařilo zjistit.",
  "Direct archive disk is unavailable.": "Disk pro přímý zápis archivu není dostupný.",
  "USB backup requires the same local disk at both paths.": "Pro zálohu na USB musí obě cesty vést na stejný místní disk.",
  "Invalid direct archive settings.": "Neplatné nastavení přímého zápisu archivu.",
  "Invalid backup settings": "Neplatné nastavení záloh.",
  "Invalid schedule": "Neplatný čas zálohy.",
  "Unknown or inactive backup destination.": "Cíl chybí nebo je pozastavený.",
  "Unknown backup destination.": "Neznámý zálohovací disk.",
  "Use drive management to change configured jobs.": "Uložené dvojice změňte ve Správě záloh.",
  "Invalid drive management request": "Zkontrolujte výběr disků.",
  "Expected the selected drive identities.": "Znovu načtěte seznam disků.",
  "Backup folder appeared during setup. Nothing was replaced.": "Během nastavení již vznikla zálohovací složka. Nic se nepřepsalo.",
  "Invalid recovery key.": "Klíč k obnově je neplatný.",
  "Invalid backup manifest.": "Neplatný popis zálohy.",
  "Invalid backup manifest. Automatic removal blocked.": "Neplatný popis zálohy. Automatické mazání bylo zastaveno.",
  "Invalid backup source list.": "Neplatný seznam zdrojů zálohy.",
  "Duplicate backup references. Automatic removal blocked.": "Opakovaný odkaz na zálohu. Automatické mazání bylo zastaveno.",
  "Conflicting retention journal.": "Záznamy o odstraňování záloh si odporují.",
  "No active backup destination.": "Žádný cílový disk není aktivní.",
  "Newest Home Assistant archive failed verification.": "Nejnovější archiv Home Assistantu neprošel kontrolou.",
  "System clock moved backwards. Automatic rotation cancelled.": "Čas systému se posunul zpět. Mazání verzí bylo zrušeno.",
  "Invalid restore mode.": "Neplatný režim obnovy.",
  "Unknown or ambiguous backup. Select its backup disk.": "Zálohu nelze určit. Vyberte její zálohovací disk.",
  "Choose one of the source disks in this backup.": "Vyberte jeden ze zdrojových disků zálohy.",
  "Creating full Home Assistant backup": "Vytvářím plnou zálohu Home Assistantu.",
  "Creating Home Assistant system backup": "Vytvářím systémovou zálohu Home Assistantu.",
  "Unexpected or encrypted Home Assistant backup.": "Záloha má neočekávaný formát nebo je šifrovaná.",
  "Unexpected media or share folder in the Home Assistant archive.": "Archiv obsahuje zakázanou složku media nebo share.",
  "Verifying Home Assistant backup and recovery key": "Kontroluji archiv Home Assistantu a klíč k obnově.",
  "Verified archive saved. Check Supervisor for a remaining local copy.": "Ověřený archiv byl uložen. Zkontrolujte, zda v Supervisoru nezůstala dočasná kopie.",
  "Timed out waiting for the Home Assistant backup. Check Supervisor.": "Vypršel čas pro zálohu Home Assistantu. Zkontrolujte Supervisor.",
  "Supervisor lost the Home Assistant backup job.": "Supervisor již nemá záznam o úloze zálohování.",
  "Unexpected, partial or encrypted Home Assistant backup.": "Záloha má neočekávaný formát, je částečná nebo šifrovaná.",
  "Home Assistant backup is missing applications or folders.": "V záloze Home Assistantu chybí aplikace nebo složky.",
  "Missing recovery key or settings in the Home Assistant backup.": "V archivu chybí klíč k obnově nebo nastavení doplňku.",
  "Home Assistant configuration or history was omitted.": "V záloze chybí konfigurace nebo historie Home Assistantu.",
  "Missing data inside the Home Assistant archive.": "V archivu Home Assistantu chybí data.",
  "Unexpected size for the Home Assistant archive.": "Velikost archivu Home Assistantu nesouhlasí.",
  "Truncated Home Assistant archive.": "Archiv Home Assistantu není úplný.",
  "Incomplete or protected local Home Assistant backup.": "Místní záloha Home Assistantu je neúplná nebo chráněná heslem.",
  "Backup directory changed during the operation.": "Během úlohy se změnila složka záloh.",
  "Refusing to overwrite an existing Home Assistant archive.": "Existující archiv Home Assistantu nelze přepsat.",
  "Invalid disk selection": "Neplatný výběr disků.",
  "Run setup to verify the backup drive first.": "Nejdřív ověřte disk v průvodci nastavením.",
  "Checking source and backup drives": "Kontroluji datový a zálohovací disk.",
  "Opening the existing backup disk": "Otevírám existující úložiště záloh.",
  "Creating the backup folders and recovery key": "Vytvářím složky a klíč k obnově.",
  "Verifying the selected backup disk": "Ověřuji vybraný zálohovací disk.",
  "A disk changed during setup. Check both drives.": "Během nastavení se změnil disk. Zkontrolujte oba disky.",
  "Unexpected history files. Resolve interrupted backups before setup.": "Historie obsahuje neznámé soubory. Před nastavením zkontrolujte přerušené zálohy.",
  "Untracked Home Assistant archives found. Check the HA folder.": "Nalezeny archivy mimo historii. Zkontrolujte složku HA.",
  "Insufficient free space for the configured reserve.": "Na cíli není dostatek místa pro zvolenou rezervu.",
  "Missing recovery key. Connect the original backup drive.": "Chybí klíč k obnově. Připojte původní zálohovací disk.",
  "Backup drive changed or has insufficient free space.": "Disk se změnil nebo na něm není dostatek místa.",
  "Use setup to change drives.": "Disky změníte v průvodci nastavením.",
  "Backup schedule paused after recovery. Review the drives and re-enable it under Manage backups → Edit schedule.": "Po obnově je plán zálohování pozastavený. Zkontrolujte disky a plán znovu zapněte přes Správa záloh → Upravit plán.",
  "Previous job was interrupted.": "Předchozí úloha byla přerušena.",
  "Direct restore requires an empty disk.": "Pro přímou obnovu je potřeba prázdný disk.",
  "Backup disk unavailable or read-only.": "Cíl zálohy není dostupný nebo na něj nelze zapisovat.",
  "Source disk is not mounted.": "Datový disk není připojen.",
  "Source and destination must be different drives.": "Zdroj a cíl musí být dva různé disky.",
  "Setup complete": "Nastavení je hotové.",
  "Source disk is empty. History will not be rotated.": "Datový disk je prázdný. Historie záloh zůstane beze změny.",
  "The selected disk belongs to another installation.": "Vybraný disk patří k jiné instalaci.",
  "Missing recovery key. Connect the original backup disk.": "Chybí klíč k obnově. Připojte původní zálohovací disk.",
  "Wrong backup disk or key. No operation was performed.": "Nesprávný zálohovací disk nebo klíč. Žádné změny neproběhly.",
  "Reserve exceeds disk capacity.": "Rezerva přesahuje kapacitu disku.",
  "Invalid settings": "Neplatné nastavení.",
  "Finish setup first.": "Nejprve dokončete nastavení.",
  "Wait for the current job to finish.": "Počkejte na dokončení aktuální úlohy.",
  "Reserve must be between 1 and 1000 GB.": "Rezerva musí být v rozsahu 1 až 1000 GB.",
  "Invalid recovery key file.": "Soubor s klíčem k obnově není platný.",
  "Backup complete.": "Záloha je uložená na cílovém disku.",
  "Backup complete": "Záloha byla úspěšně uložena.",
  "Estimating changed data before freeing space": "Počítám velikost změněných dat před uvolněním místa.",
  "Preparing the Home Assistant archive": "Připravuji archiv Home Assistantu.",
  "Home Assistant archive verified": "Archiv Home Assistantu je ověřený.",
  "Backing up the data disk": "Zálohuji datový disk.",
  "Checking Home Assistant archives": "Kontroluji archivy Home Assistantu.",
  "Verification complete": "Ověření proběhlo úspěšně.",
  "This backup would exceed the capacity of the destination.": "Záloha se na cílový disk nevejde.",
  "The last successful backup is protected.": "Poslední úspěšná záloha je chráněná.",
  "A disk changed during the operation.": "Během úlohy došlo ke změně disku.",
  "Missing or truncated Home Assistant archive.": "Archiv Home Assistantu chybí nebo je neúplný.",
  "No complete backup to check.": "Chybí úplná záloha ke kontrole.",
  "Choose a mounted, writable disk other than the backup disk.": "Vyberte jiný připojený disk s povoleným zápisem než zálohovací disk.",
  "Unknown backup": "Neznámá záloha.",
  "Restore destination changed.": "Během obnovy se změnil cílový disk.",
  "Finish or cancel the current drive replacement first.": "Nejprve dokončete nebo zrušte probíhající výměnu disku.",
  "The replacement must be an unassigned drive.": "Jako náhradu vyberte volný disk, který není zdrojem ani cílem záloh.",
  "Cannot identify the replacement filesystem.": "Souborový systém náhradního disku se nepodařilo rozpoznat.",
  "Review the replacement drive again.": "Zkontrolujte náhradní disk znovu.",
  "Reconnect the verified drive at the original source path.": "Připojte ověřený disk pod původní cestou zdroje.",
  "Source drive changed. Check the drive assignments.": "Zdrojový disk se změnil. Zkontrolujte přiřazení disků.",
  "Checking restore size": "Zjišťuji potřebné místo pro obnovu",
  "Restore plan ready": "Kontrola náhradního disku je hotová",
  "The selected drive cannot store files this large.": "Souborový systém vybraného disku nepodporuje tak velké soubory.",
  "Not enough free inodes for restored files.": "Souborový systém nemá dost volných míst pro jednotlivé soubory a složky (inode).",
  "The source is no longer assigned to this backup drive.": "Zdroj už není přiřazen k tomuto zálohovacímu disku.",
  "Invalid replacement request.": "Neplatný požadavek na výměnu disku.",
  "Not enough space for restored files.": "Pro obnovené soubory není dost místa.",
  "The restored folder already exists and is not owned by this app.": "Složku restored už používá někdo jiný. Zvolte jiný cílový disk.",
  "Restore incomplete. Check skipped files or disk connection.": "Obnova je neúplná. Zkontrolujte přeskočené soubory a připojení disku.",
  "Home Assistant backup was incomplete. Check the Supervisor log.": "Záloha Home Assistantu není úplná. Zkontrolujte protokol Supervisoru.",
  "Insufficient space for the Home Assistant archive.": "Pro archiv Home Assistantu není dost místa.",
};
const prefixes = {
  "Testing restore · ": "Zkouším obnovu · ",
  "No complete backup to test for ": "Chybí úplná záloha pro zkušební obnovu zdroje ",
  "Copied file replaced: ": "Zkopírovaný soubor byl nahrazen · ",
  "Copied file changed: ": "Zkopírovaný soubor se změnil · ",
  "Staged file changed: ": "Dočasný soubor se změnil · ",
  "Moved file changed: ": "Přesunutý soubor se změnil · ",
  "Expected a regular file: ": "Očekáván běžný soubor · ",
  "Unsafe folder: ": "Nebezpečná složka · ",
  "Unexpected file size: ": "Neočekávaná velikost souboru · ",
  "Failed to create or verify Home Assistant backup (": "Vytvoření nebo ověření zálohy Home Assistantu se nezdařilo (",
  "File backup recovery is still pending: ": "Obnova přerušené souborové zálohy čeká na dokončení · ",
  "Backup file size changed: ": "Velikost zálohovaného souboru se změnila · ",
  "Invalid root: ": "Neplatná kořenová složka · ",
  "Unrecognized file during rollback: ": "Při návratu k předchozí verzi byl nalezen neznámý soubor · ",
  "History changed: ": "Historie se změnila · ",
  "Previous backup file missing: ": "Chybí soubor z předchozí zálohy · ",
  "Unsupported filename for a portable backup: ": "Název souboru nelze v přenosné záloze použít · ",
  "Unsafe file or link: ": "Nebezpečný soubor nebo odkaz · ",
  "Unsafe root: ": "Nebezpečná kořenová složka · ",
  "Nested mount: ": "Vnořený připojený disk · ",
  "Unsafe path: ": "Nebezpečná cesta · ",
  "Storage changed: ": "Úložiště se změnilo · ",
  "File backup catalog error: ": "Chyba katalogu souborové zálohy · ",
  "Unowned backup folder: ": "Složka nepatří k této záloze · ",
  "Unexpected current file: ": "Neočekávaný soubor v aktuální kopii · ",
  "Current file changed: ": "Soubor v aktuální kopii se změnil · ",
  "Case or Unicode filename collision: ": "Kolize názvů souborů kvůli velikosti písmen nebo kódování Unicode · ",
  "Source changed: ": "Zdroj se změnil · ",
  "File size changed: ": "Velikost souboru se změnila · ",
  "File changed: ": "Soubor se změnil · ",
  "Backup file checksum mismatch: ": "Nesouhlasí kontrolní součet souboru v záloze · ",
  "Copied file checksum mismatch: ": "Nesouhlasí kontrolní součet zkopírovaného souboru · ",
  "Backup · ": "Záloha · ",
  "Check · ": "Kontrola · ",
  "Restored and verified: ": "Data jsou obnovena a ověřena ve složce ",
  "Restoring data to ": "Obnovuji data do složky ",
  "Copying Home Assistant backup ": "Kopíruji zálohu Home Assistantu ",
  "Creating Home Assistant backup ": "Vytvářím zálohu Home Assistantu ",
  "Retiring older backup ": "Odstraňuji starší zálohu ",
  "Verified standalone archive: ": "Ověřený archiv Home Assistantu · ",
  "Archive verification failed: ": "Ověření archivu se nezdařilo · ",
  "Rotation blocked. Damaged backup metadata: ": "Mazání starších záloh je pozastaveno kvůli poškozeným údajům zálohy · "
};
const partialCounts=/^(Scanning rescue sources|Rescuing readable files): (\d+) (?:items|files), (\d+) bytes, (\d+) skipped$/;
// Older job logs survive an upgrade. Retire the obsolete instructions in both languages.
const legacyTargetError='Backup disk unavailable. Mount it as a writable Share.';
const targetError='Backup disk unavailable or read-only.';
function localized(message) {
  if (!message) return message;
  message=message.replaceAll(legacyTargetError,targetError).replaceAll('SMART check complete','SMART sensor query finished.');
  if(Object.hasOwn(partialBackupMessages,message))return t(...partialBackupMessages[message]);
  const rescue=message.match(partialCounts);
  if(rescue){
    const phase=rescue[1]==='Scanning rescue sources'?t('Procházení položek','Items scanned'):t('Zkopírováno souborů','Files copied');
    return phase+' · '+amount(Number(rescue[2]))+' · '+bytes(Number(rescue[3]))+' · '+t('Vynecháno','Skipped')+' '+amount(Number(rescue[4]));
  }
  const copying=message.match(/^Copying files: (\d+) \/ (\d+) bytes$/);
  if(copying)return t('Kopíruji soubory','Copying files')+' · '+bytes(Number(copying[1]))+' / '+bytes(Number(copying[2]));
  const scanned=message.match(/^Scanned (\d+) items$/);
  if(scanned)return t('Procházení souborů · počet položek','File scan · items checked')+' '+amount(Number(scanned[1]));
  if (lang !== 'cs') return message;
  if (Object.hasOwn(messages, message)) return messages[message];
  if(message.includes(' | '))return message.split(' | ').map(localized).join(' | ');
  const previous=message.match(/^Previous unencrypted Drive Backup archive (\S+) is still on the system disk\./);
  if(previous)return `Na systémovém disku zůstal nešifrovaný archiv Drive Backup ${previous[1]}. V Nastavení → Systém → Zálohy ho nejdřív uložte jinam. Před dalším pokusem odstraňte jeho místní kopii.`;
  const rejected=message.match(/^Supervisor rejected (.+)\. Check the Supervisor log\.$/);
  if(rejected)return `Supervisor odmítl požadavek ${rejected[1]}. Zkontrolujte jeho protokol.`;
  const blocked='Rotation blocked. Damaged backup metadata: ';
  if(message.startsWith(blocked))return prefixes[blocked]+localized(message.slice(blocked.length));
  const pathError=message.match(/^(\/(?:share|media)\/[\w-]+): (.*)$/);
  if(pathError)return pathError[1]+' · '+localized(pathError[2]);
  const count=message.match(/^Backing up (\d+) data disks$/);
  if(count)return 'Zálohuji datové disky · '+count[1];
  if(message.startsWith('Source disk is empty: '))return 'Zdroj je prázdný. Staré verze zůstávají na disku. '+message.slice(22).split('. ')[0];
  for (const [prefix, translated] of Object.entries(prefixes)) {
    if (message.startsWith(prefix)) return translated + message.slice(prefix.length);
  }
  return message;
}
const I={
  server:'M3 4h18v6H3zM3 14h18v6H3zM6 7h1m-1 10h1',
  globe:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M3 12h18M12 3q-8 9 0 18 8-9 0-18',
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7zM3 14h7v7H3z',
  album:'M5 5h16v16H5zM2 17V2h15M6 17l4-4 3 3 3-4 5 5M11 9h.01',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  list:'M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1',
  clock:'M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18M12 7v5l3 2',
  history:'M3 11a9 9 0 1 1 2.6 7.3M3 4v7h6M12 7v5l3 2',
  restore:'M4 10a8.5 8.5 0 1 1 1.4 7M4 4v6h6M12 9v8m-3-3 3 3 3-3',
  hdd:'M4.6 5a2 2 0 0 1 2-1.6h10.8a2 2 0 0 1 2 1.6l2.4 9.4M2.2 14.4 4.6 5M5 13h14a3 3 0 0 1 3 3v2a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-2a3 3 0 0 1 3-3M6 17h.1M10 17h.1',
  gear:'M10 2h4l.7 2.4 2 .9 2.3-1.1 2.7 3.4-1.7 2 .4 2.2 2.2 1.4-1.1 4.1-2.7-.1-1.5 1.6.1 2.3-3.9 1.3-1.5-2-2-.2-1.7 1.7-3.6-2 .6-2.6-1.2-1.9-2.5-.5-.1-4.1 2.4-.7 1-2-1.2-2.3 3.3-2.5 2.1 1.2zM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0',
  help:'M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20M9 9a3 3 0 1 1 4 2.8c-1 .4-1 1-1 2M12 17v.1',
  shield:'M12 2 3.6 5v6.2c0 5 3.3 8.8 8.4 10.8 5-2 8.4-5.8 8.4-10.8V5zM8 11.6l3 3 5-5.2',
  bell:'M5 10a7 7 0 0 1 14 0v3l2 4H3l2-4zM10 20a2.5 2.5 0 0 0 4 0M12 2v1',
  activity:'M2 12h5l3-9 4 18 3-9h5',
  check:'M5 12l4.4 4.4L19 6.8',
  ok:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M7.5 12l3 3 6-6',
  verify:'M3 10a7 7 0 1 1 14 0 7 7 0 1 1-14 0M15 15l6 6M7 10l2 2 4-4',
  search:'M3 10.5a7.5 7.5 0 1 1 15 0 7.5 7.5 0 1 1-15 0M16 16l5.5 5.5',
  up:'M12 16V3m-5 5 5-5 5 5M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  cloud:'M6 18a4.8 4.8 0 0 1-.7-9.5A7 7 0 0 1 19 10a4 4 0 0 1 0 8M12 21V10m-4 4 4-4 4 4',
  calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 2v6m10-6v6M3 11h18M7 15h1m4 0h1m3 0h1M7 18h1m4 0h1',
  right:'M9 5l7 7-7 7', left:'M15 5l-7 7 7 7',arrow:'M3 12h17M13 5l7 7-7 7', down:'M5 9l7 7 7-7',
  close:'M5 5l14 14M19 5 5 19',plus:'M4 12h16M12 4v16',menu:'M3 6h18M3 12h18M3 18h18',
  file:'M6 2h8l5 5v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4q0-2 2-2M13 2v6h6M8 13h7M8 17h5',
  book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  house:'M3 11l9-8 9 8v9H3zm9 7v-7m0 4-4-3m4 2 4-3m-4-4v1',
  moon:'M20 15.5A9 9 0 0 1 8.5 4 9 9 0 1 0 20 15.5',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2M12 20v2M2 12h2m16 0h2M4.8 4.8l1.5 1.5m11.4 11.4 1.5 1.5M4.8 19.2l1.5-1.5M17.7 6.3l1.5-1.5',
  folder:'M4 5h6l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2',
  tune:'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0',
  scan:'M8 3H5q-2 0-2 2v3m13-5h3q2 0 2 2v3M3 16v3q0 2 2 2h3m8 0h3q2 0 2-2v-3M2 12h20',
  info:'M12 2a10 10 0 1 1 0 20 10 10 0 0 1 0-20M12 11v5m0-9v.3',
  more:'M5 11.8v.4m7-.4v.4m7-.4v.4',
};
function icon(name,size=20){return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true"><path d="${I[name]}" ${name==='more'?'stroke-width="3.3"':''}/></svg>`}
function btn(action,ico,label='',cls='',tip='',disabled=false){
  return `<button type="button" ${disabled?'disabled':''} class="${cls}${!label?' ib':''}" data-go="${action}"${tip?` title="${esc(tip)}" aria-label="${esc(tip)}"`:''}>${ico?icon(ico):''}${label?`<span>${label}</span>`:''}</button>`;
}
function diskPicture(i){
  const c=['#a9caff','#eaa5ca','#78dfc4'][i];
  const layer=(y,n)=>`<g transform="translate(0 ${y})">
    <path d="M7 39L65 14l58 22v11q0 3-5 5L70 74q-5 2-10 0L12 54q-5-2-5-5Z" fill="url(#side${i})" stroke="${c}" stroke-opacity=".66" stroke-width="1.25"/>
    <path d="M7 39q0-3 5-5L59 13q6-3 12 0l47 19q10 4 0 9L71 63q-6 3-12 0L12 43q-5-1.6-5-4Z" fill="url(#top${i})" stroke="${c}" stroke-width="1.25"/>
    <path d="m15 48 30 12" stroke="${c}" opacity=".72" stroke-width="2" stroke-linecap="round"/>
    <path d="m78 65 6-2.8" stroke="${c}" stroke-width="2.8" stroke-linecap="round"/>
    <path d="m109 51 6-2.8" stroke="#81efc4" stroke-width="2.7" stroke-linecap="round"/>
    ${n?'':`<g transform="matrix(.92 .38 -.92 .42 65 38)" fill="none" stroke="${c}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
      ${i===0?`<path d="M-17 1 0-16 17 1v15h-34z M0 12V-4m0 12-8-7m8 5 8-7"/><path d="M-20 1 0-19 20 1"/>`:i===1?`<circle r="19"/><circle r="12" opacity=".45"/><circle r="5" fill="${c}"/><path d="M-22 17-11 0l-4 14 15 9M-21-19h1m39 0h1m0 37h1"/>`:`<path d="M-15-12Q-5-12 0-19 5-12 15-12v10Q14 12 0 19-14 12-15-2zM-7 0l5 5 9-10" stroke-width="3"/>`}</g>`}</g>`;
  return `<svg class="diskpic" viewBox="0 0 130 102" aria-hidden="true"><defs>
    <linearGradient id="top${i}" x2="1" y2=".6"><stop stop-color="#293348"/><stop offset="1" stop-color="${c}" stop-opacity=".38"/></linearGradient>
    <linearGradient id="side${i}"><stop stop-color="#172233"/><stop offset=".5" stop-color="#2a3545"/><stop offset=".51" stop-color="#101722"/><stop offset="1" stop-color="#223044"/></linearGradient></defs>
    ${i===2?layer(21,1):''}${i?layer(i===1?18:9,1):''}${layer(i===0?12:i===1?5:-3,0)}</svg>`
}

function nav(go,ic,label,active=page===go){
  return `<button type="button" class="navbutton ${active?'selected':''}" data-go="${go}" ${active?'aria-current="page"':''}>${icon(ic,21)}<span>${label}</span></button>`;
}
function sections(){
  const showGuide=page==='wizard'||state&&!needsFileConsent()&&canUseWizard()&&!state.replacement&&['new','pending','waiting'].includes(state.setup);
  return [
    ...(showGuide?[['wizard','tune',setupName()]]:[]),
    ['home','grid',t('Přehled','Overview')],
    ['plan','layers',planName()],
    ['history','history',historyName()],
    ['recover','restore',restorePageName()],
    ['drives','hdd',storageName()],
    ['maintenance','shield',maintenanceName()],
    ['settings','tune',settingsName()],
    ['guide','help',t('Nápověda','Help')]
  ];
}
function shell(){
  const search=t('Hledat zálohy a nastavení','Search backups and settings');
  const themeToggle=btn('theme',theme==='dark'?'sun':'moon','','',t('Změnit vzhled','Toggle theme'));
  document.documentElement.lang=lang;
  document.body.classList.toggle('light',theme==='light');
  document.body.classList.toggle('dark',theme==='dark');
  $('#mast').innerHTML=`
    <button class="menu-button ib" data-go="menu" aria-label="Menu" aria-expanded="false" aria-controls="rail">${icon('menu')}</button>
    <button class="brand" data-go="home" aria-label="Drive Backup">
      <span class="mark" aria-hidden="true"><i></i><i></i><i></i></span><span>Drive <em>Backup</em></span>
    </button>
    <div class="find">${icon('search')}
      <input type="search" autocomplete="off" placeholder="${search}" aria-label="${search}"
        aria-keyshortcuts="Control+k Meta+k" aria-controls="matches"><kbd>Ctrl K</kbd>
      <div id="matches" hidden></div>
    </div>
    <div class="top-tools">${btn('search','search','','mobile-search',search)}${themeToggle}
      ${btn('language',null,t('EN','CS'),'lang',t('Switch to English','Přepnout do češtiny'))}
      ${btn('settings','tune','','cog',settingsName())}</div>`;
  setMenu(false);
  renderRail();
}
let lastRail='';
function renderRail(){
  const rail=$('#rail');
  const html=`<nav aria-label="${t('Hlavní navigace','Main navigation')}">
    <p class="rail-label">${t('Zálohování','Backups')}</p>
    ${sections().map(([id,ic,title])=>(id==='drives'?'<hr><p class="rail-label">'+t('Úložiště','Storage')+'</p>':id==='settings'?'<hr>':'')+nav(id,ic,title)).join('')}
    </nav>
    <div class="rail-end">
      <div class="rail-foot">${icon('server')}<div>Home Assistant
        <small class="healthy ${online?'':'offline'}"><i></i>${online?t('Doplněk online','App online'):t('Obnovuji spojení…','Reconnecting…')}</small>
      </div></div>
      <small>Drive Backup${state?' · v'+esc(state.version):''}</small>
    </div>`;
  // Do not replace focused controls on every status poll.
  if(lastRail!==html){
    const focus=rail.contains(document.activeElement)&&document.activeElement.dataset.go;
    rail.innerHTML=html;lastRail=html;
    if(focus)rail.querySelector(`[data-go="${focus}"]`)?.focus({preventScroll:true});
  }
}
const normalized=s=>s.normalize('NFD').replace(/\p{M}/gu,'').trim().toLowerCase();
function matchesBackup(r,q){
  return normalized([date(r.time),fileLabel(),r.archive,...Object.values(r.folders||{}),...jobSources(r),jobTarget(r),date(r.time,{month:'long'})].join(' ')).includes(q);
}
function suggest(){
  const value=$('.find input').value.trim(), q=normalized(value), box=$('#matches');
  if(!state||!q){box.hidden=true;return}
  const items=sections().filter(([key,,label])=>normalized(label+(key==='settings'?t(' jazyk vzhled',' language theme'):key==='plan'?t(' zálohování plán a pravidla zdroj cíl dny čas rezerva verze média sdílení media share archiv Home Assistant zápis výměna',' backup plan schedule source destination days time reserve retention media share Home Assistant archive storage replacement'):key==='guide'?' '+recoveryName():'')).includes(q));
  const backups=state.history.filter(r=>matchesBackup(r,q)).length;
  const filtered=backups?btn('filter-history','layers',esc(value)+' <small>· '+historyName()+' ('+backups+')</small>'):'';
  box.innerHTML=items.map(([id,ic,title])=>btn(id,ic,title)).join('')+filtered||`<p>${t('Žádné výsledky','No results')}</p>`;
  box.hidden=false;
}
function driveData(config=state.config){
  const pair=config!==state.config;
  const src=(pair?[config.source]:pathsBy('source')).filter(p=>!isLocalFolder(p)),dst=pair?[config.target]:pathsBy('target');
  const group=(paths,kind,label,tag)=>paths.map(path=>({
    kind,title:paths.length>1?shortPath(path):label,tag,path,disk:mount(path)
  }));
  return [
    {kind:0,title:'Home Assistant',tag:'HAOS',path:t('Systémový oddíl dat','HA data partition'),disk:state.system},
    ...group(src,1,t('Datový disk','Data drive'),t('Zdroj','Source')),
    ...group(dst,2,t('Zálohovací disk','Backup drive'),t('Cíl','Target'))
  ];
}
function meter(d,n=28){
  const used=d?(d.total-d.free)/d.total:0;
  return `<div class="segments" aria-hidden="true">${Array.from({length:n},(_,i)=>`<i class="${i<Math.round(used*n)?'used':''}"></i>`).join('')}</div>
    <div class="storage-label">${d?`<span>${bytes(d.total-d.free)} ${t('z','of')} ${bytes(d.total)}</span><strong>${Math.round(used*100)} %</strong>`:`<span>${disconnected()}</span>`}</div>`;
}
function driveCards(config=state.config){
  return `<div class="disk-cards">${driveData(config).map(({kind,title,tag,path,disk},i)=>`
    <button class="drive disk${kind}" data-go="disk${i}">
      <div class="row"><i class="led ${disk?'':'offline'}"></i><span>${tag}${disk?' · '+bytes(disk.total):''}</span>${icon('right',17)}</div>
      <div class="drive-info"><div><h3>${esc(title)}</h3><span title="${esc(path)}">${esc(path||'—')}</span></div>${diskPicture(kind)}</div>
      ${meter(disk)}
    </button>`).join('')}</div>`;
}
function nextRun(){
  return needsFileConsent()?awaitingConsent():scheduledRun(state.config);
}
function report(text,level='info'){
  return `<div class="notice ${level}">${icon('info',19)}<div>${esc(text)}</div></div>`;
}
function duration(seconds,estimate=false){
  if(!Number.isFinite(seconds)||seconds<0)return '—';
  if(estimate&&seconds<60)return '< 1 min';
  const total=estimate?Math.ceil(seconds/60)*60:Math.floor(seconds);
  const days=Math.floor(total/86400),hours=Math.floor(total/3600)%24,minutes=Math.floor(total/60)%60;
  const units=[];
  if(days)units.push(days+' d');
  if(days||hours)units.push(hours+' h');
  if(hours||minutes||days)units.push(minutes+' min');
  if(!days&&!estimate)units.push(total%60+' s');
  return units.join(' ');
}
function estimateNotice(m){
  return ({
    scanning:t('Zjišťuji celkovou velikost souborů.','Calculating the total size of the files.'),
    unknown_total:m.basis==='copy'?t('Celková velikost souborů zatím není známá.','The total size of the files is not known yet.'):t('Velikost archivu zatím není známá.','Archive size is not yet known.'),
    sampling:t('Měřím rychlost…','Measuring speed…'),
    stalled:t('Počítadlo dat se teď nemění. Odhad je pozastavený.','Byte count unchanged. Estimate paused.'),
    verifying:t('Ověřuji soubor.','Verifying file.'),
    finalizing:t('Dokončuji zpracování…','Finalizing…')
  })[m.eta_reason];
}
function phaseMetrics(item,status,key){
  const m=item.metrics;
  if(!m||status==='waiting')return '';
  const live=status==='running'&&online;
  const readback=key==='data'&&state.job.action==='rescue';
  const volume=({
    processed:t('Zpracováno','Processed'),archive:t('Zapsáno','Written'),
    verify:readback?t('Přeneseno','Copied'):t('Ověřeno','Verified'),copy:t('Přeneseno','Copied')
  })[m.basis]||t('Zpracováno','Processed');
  const rate=({
    processed:t('Rychlost zpracování','Processing rate'),archive:t('Rychlost zápisu','Write speed'),
    verify:readback?t('Rychlost čtení','Read speed'):t('Rychlost kontroly','Verification rate'),copy:t('Rychlost přenosu','Transfer rate')
  })[m.basis]||t('Rychlost','Speed');
  const wait=estimateNotice(m);
  const fact=(name,value)=>`<div><dt>${name}</dt><dd>${esc(value)}</dd></div>`;
  const timing=live&&Number.isFinite(m.eta_seconds)&&m.eta_seconds>=0&&!wait;
  const finish=timing?date(Date.parse(state.now)+m.eta_seconds*1000,{weekday:'short',hour:'2-digit',minute:'2-digit'}):'—';
  const total=Number.isFinite(m.total_bytes)?' / '+bytes(m.total_bytes):'';
  return `<dl class="phase-metrics">
    ${live?fact(rate,Number.isFinite(m.bytes_per_second)?bytes(m.bytes_per_second)+'/s':'—'):''}
    ${fact(status==='running'?t('Běží','Elapsed'):t('Doba běhu','Duration'),duration(m.elapsed_seconds))}
    ${live?fact(t('Zbývá asi','Time left'),timing?duration(m.eta_seconds,true):'—'):''}
  </dl>
  <div class="phase-detail">${Number.isFinite(m.bytes_done)?`<span>${volume} · ${bytes(m.bytes_done)}${total}</span>`:''}
  ${timing?`<span>${t('Odhad dokončení','Estimated finish')} · ${esc(finish)}</span>`:''}</div>
  ${live&&wait?`<small class="eta-note">${wait}</small>`:''}`;
}
function readFailures(){
  const j=state.job;
  return j.action==='backup'&&Array.isArray(j.read_errors)?j.read_errors.filter(r=>r&&typeof r.counts==='object'&&r.counts):[];
}
function readErrorCount(failures){
  return failures.reduce((total,r)=>total+Object.values(r.counts).reduce((sum,n)=>sum+(Number.isSafeInteger(n)&&n>0?n:0),0),0);
}
function readErrorNotice(failures,inLog=false){
  const count=readErrorCount(failures);
  const label=failures.every(r=>r.dry_run)?t('Chyby čtení při kontrole zdroje a odhadu místa','Read errors during source check and space estimate'):t('Chyby čtení','Read errors');
  return label+(count?' · '+amount(count):'')+(inLog?'':t('. Otevřete Protokol úlohy.','. See the Job log for details.'));
}
function backupPhases(inLog=false){
  const {action,phases,running,target}=state.job;
  if((action!=='backup'&&!(inLog&&action==='rescue'))||!phases?.archive||!phases.data)return '';
  const sourceNames=Array.isArray(phases.data.sources)?phases.data.sources.join(' · '):'';
  const failures=readFailures().filter(r=>r.target===target);
  function phase(key,title,detail){
    const item=phases[key];
    let status=['waiting','running','success','error'].includes(item.status)?item.status:'waiting';
    if(!running&&['waiting','running'].includes(status))status='interrupted';
    const label={waiting:t('Čeká','Waiting'),running:t('Probíhá','Running'),success:t('Hotovo','Done'),error:t('Chyba','Failed'),interrupted:t('Přerušeno','Interrupted')}[status];
    const pct=status==='running'&&Number.isFinite(item.progress)?Math.max(0,Math.min(99,Math.floor(item.progress))):null;
    const text=key==='data'&&failures.length&&['error','interrupted'].includes(status)?
      readErrorNotice(failures,inLog):status==='interrupted'?'':localized(item.message);
    return `<section class="backup-phase ${status==='error'||status==='interrupted'?'danger':''}" data-phase="${key}" data-status="${status}" aria-label="${title}">
      <div class="phase-head">${icon(key==='archive'?'server':'hdd',17)}<strong>${title}</strong>
        <b role="status">${label}${pct===null?'':' · '+pct+' %'}</b></div>
      ${detail?`<small>${esc(detail)}</small>`:''}
      ${status==='running'?`<progress aria-label="${title}" max="100" ${pct===null?'':`value="${pct}"`}></progress>`:''}
      ${phaseMetrics(item,status,key)}
      ${text?`<span>${esc(text)}</span>`:''}
    </section>`;
  }
  const finishing=action==='backup'&&running&&phases.archive.status==='success'&&phases.data.status==='success';
  return `<div class="backup-phases">
    <div class="phase-context">${target?`<span>${t('Cíl','Destination')} · ${esc(target)}</span>`:''}
      ${state.job.started?`<span>${t('Začátek','Started')} · ${date(state.job.started)}</span>`:''}
      ${(inLog||!running)&&Number.isFinite(state.job.elapsed_seconds)?`<strong>${t('Celkem','Total elapsed')} · ${duration(state.job.elapsed_seconds)}</strong>`:''}</div>
    <div class="phase-grid">${phase('archive',archiveTitle(),'')}${phase('data',t('Kopie souborů','File copy'),sourceNames)}</div>
    ${finishing?`<span role="status">${t('Dokončuji kontrolu a zápis do historie.','Finishing verification and saving backup history.')}</span>`:''}
  </div>`;
}
function liveBackupPanel(j){
  const {data,archive}=j.phases||{};
  const active=data?.status==='running'?data:archive?.status==='running'?archive:null;
  const m=active?.metrics||{},reading=m.basis==='verify'||m.eta_reason==='verifying';
  const measured=n=>Number.isFinite(n)&&n>=0;
  // During read-back the transfer counters stay fixed, only the read rate changes.
  const copying=active===data&&m.eta_reason!=='scanning'&&(
    m.basis==='copy'||measured(m.files_done)||measured(m.total_files)||measured(m.total_bytes));
  const size=copying?m.bytes_done:null,files=copying?m.files_done:null;
  const progress=copying?data.progress:null;
  const percent=measured(progress)?progress:
    measured(size)&&measured(m.total_bytes)&&m.total_bytes>0?size*100/m.total_bytes:null;
  const pct=measured(percent)?Math.min(99,Math.floor(percent)):null;
  const elapsed=measured(j.elapsed_seconds)?j.elapsed_seconds:(Date.parse(state.now)-Date.parse(j.started))/1000;
  const eta=online&&copying&&!reading&&!m.eta_reason?m.eta_seconds:null;
  const speed=online&&measured(m.bytes_per_second)?bytes(m.bytes_per_second)+'/s':'—';
  const heading=t('Zálohování…','Backing up…'),log=t('Protokol úlohy','Job log');
  const rate=reading?t('Rychlost čtení','Read speed'):t('Rychlost','Speed');
  const failures=readFailures(),failed=[data,archive].find(item=>item?.status==='error');
  let note='';
  if(failed||failures.length)note=failures.length?readErrorNotice(failures):localized(failed.message)||t('Chyba při zálohování. Otevřete protokol úlohy.','Backup error. See the job log.');
  else if(!online)note=t('Spojení přerušeno. Údaje odpovídají poslednímu měření.','Disconnected. Showing the last reading.');
  else if(data?.status==='success'&&archive?.status==='success')note=t('Dokončuji zálohování…','Finishing the backup…');
  else if(active&&active===archive)note=reading?t('Ověřuji archiv Home Assistantu.','Verifying the Home Assistant archive.'):t('Připravuji archiv Home Assistantu.','Preparing the Home Assistant archive.');
  else if(reading&&m.eta_reason!=='stalled')note=t('Ověřuji soubor.','Verifying file.');
  else if(m.eta_reason)note=estimateNotice(m);
  else if(!copying)note=t('Připravuji zálohu a čekám na první měření…','Preparing the backup and waiting for the first reading…');

  return transferPanel({m,heading,log,rate,elapsed,eta,size,files,speed,note,pct,
    warning:failed||failures.length,route:partialBackupRoute(),glyph:'clock',style:'',
    label:t('Průběh zálohy','Backup progress')});
}
function transferPanel({m,heading,log,rate,elapsed,eta,size,files,speed,note,pct,warning,route,glyph,style,label}){
  const measured=n=>Number.isFinite(n)&&n>=0;
  const left=(total,done)=>measured(total)&&measured(done)?Math.max(0,total-done):null;
  function quantities(volume,count){
    if(!measured(volume)&&!measured(count))return '';
    const unit=lang==='cs'?(count===1?'soubor':count>1&&count<5?'soubory':'souborů'):(count===1?'file':'files');
    return `<div class="rv-amount">${measured(volume)?`<strong>${bytes(volume)}</strong>`:''}${measured(count)?`<span>${amount(count)} ${unit}</span>`:''}</div>`;
  }
  const time=(key,label,value,volume,count)=>`<div class="rv-stat" data-metric="${key}"><div class="rv-time"><small>${label}</small><b>${esc(value)}</b></div>${quantities(volume,count)}</div>`;
  return `<section class="success-band running backup-live rv${style}" aria-label="${heading}">
    <div class="rv-head"><div class="rv-title"><span class="rv-glyph">${icon(glyph,24)}</span><h2>${heading}${pct===null?'':` <strong>${pct} %</strong>`}</h2></div>
      ${btn('logs',null,log,'soft')}${btn('logs','right','','narrow',log)}</div>
    ${route}
    ${note?`<small class="rv-note${warning?' danger':''}">${esc(note)}</small>`:''}
    <div class="rv-stats">
      ${time('elapsed',t('Uplynulo','Elapsed'),duration(elapsed),size,files)}
      ${time('remaining',t('Zbývá přibližně','Estimated time left'),duration(eta,true),left(m.total_bytes,size),left(m.total_files,files))}
      <div class="rv-stat rv-rate" data-metric="speed"><div class="rv-time"><small>${rate}</small><b>${speed}</b></div></div>
    </div>
    <progress aria-label="${label}" max="100"${pct===null?'':` value="${pct}"`}></progress>
  </section>`;
}
function jobProgress(){
  const j=state.job;
  const pct=Number.isFinite(j.progress)?Math.max(0,Math.min(100,Math.round(j.progress))):null;
  return `<div class="job-progress">
    <div class="row"><span>${esc(localized(j.message)||t('Příprava…','Preparing…'))}</span><b class="push">${pct===null?'':pct+' %'}</b></div>
    <progress aria-label="${t('Průběh úlohy','Job progress')}" max="100" ${pct===null?'':`value="${pct}"`}></progress>
  </div>`;
}
function jobBand(){
  const j=state.job,last=state.history[0];
  const error=j.status==='error'||!j.running&&j.action==='rescue'&&!!j.rescue;
  const live=j.running&&!error&&['backup','rescue'].includes(j.action);
  if(state.replacement||needsFileConsent()&&!j.running&&!error)return '';
  if(restorePlan())return planBand();
  if(j.action==='quick-check'||j.action==='test-restore'&&(error||j.status==='partial'||j.sample?.status==='partial'))return quickCheckBand(j);
  if(live)return liveBackupPanel(j);
  if(j.running&&['restore','check'].includes(j.action))return operationPanel(j);
  if(j.action==='check-smart'&&!j.running)return smartJobBand(j);
  const unavailable=unavailableTargets();
  if(!j.running&&!error&&j.status==='idle'&&!last&&(unavailable.length||state.warning))return '';
  const actions={rescue:rescueName(),'test-restore':t('Zkušební obnova','Restore test'),'check-smart':t('Kontrola SMART','SMART check'),manage:t('Ověřuji disky','Checking drives'),setup:t('Připravuji složky záloh','Preparing backup folders'),backup:t('Zálohování','Backup'),check:t('Kontrola záloh','Verification'),restore:t('Obnova dat','Restore'),'plan-restore':t('Kontroluji náhradní disk','Checking replacement drive')};
  const done={'test-restore':t('Zkušební obnova dokončena','Restore test complete'),manage:t('Nastavení záloh uloženo','Backup settings saved'),setup:t('Nastavení záloh dokončeno','Backup setup complete'),backup:t('Záloha dokončena','Backup complete'),check:t('Kontrola dokončena','Verification complete'),restore:t('Obnova dokončena','Restore complete')};
  const heading=j.running?actions[j.action]:changeReview()?t('Záloha čeká na potvrzení','Backup needs confirmation'):
    error&&j.action==='rescue'&&j.rescue?t('Neúplná záloha','Incomplete backup'):
    error?t('Úloha se nezdařila','Job failed'):j.status==='success'&&done[j.action]?done[j.action]:
    last?t('Uložená verze','Saved version'):t('Připraveno k první záloze','Ready for the first backup');
  let subtitle=error?esc(localized(j.message)):last?`${t('Poslední záloha','Last backup')} · ${date(last.time)} <span class="sep">·</span><span class="nobreak">${fileLabel()+' · '+bytes(last.bytes)}</span>`:t('Zatím není uložená žádná úplná záloha.','No complete backup has been saved yet.');
  // Only the most recent destination has phase cards. Earlier failures still need a visible count.
  const failures=readFailures();
  if(error&&failures.length&&(!j.phases?.data||failures.some(r=>r.target!==j.target)))
    subtitle+=`<br>${esc(readErrorNotice(failures))}`;
  if(error&&!failures.length&&!state.replacement&&targetWarningCovered(j.message,unavailable))
    subtitle=[actions[j.action],j.finished&&date(j.finished)].filter(Boolean).join(' · ');
  if(!error&&!last&&unavailable.length)subtitle=j.finished?date(j.finished):t('Historie není dostupná.','History unavailable.');
  if(j.status==='success'&&j.action==='backup'&&Number.isFinite(j.elapsed_seconds))subtitle+=' · '+t('Doba běhu','Duration')+' '+duration(j.elapsed_seconds);
  if(j.status==='success'&&['restore','test-restore'].includes(j.action))subtitle=esc(localized(j.message));
  return `<div class="success-band ${error?'danger':j.running?'running':unavailable.length?'past-job':''}"><div class="seal">${icon(error?'info':j.running?'clock':'shield',26)}</div>
    <div class="grow"><h2>${heading}</h2>${j.running?jobProgress():`<p>${subtitle}</p>${error?backupPhases():''}`}</div>
    ${btn('logs',null,t('Protokol úlohy','Job log'),'soft')}${btn('logs','right','','narrow',t('Protokol úlohy','Job log'))}</div>`;
}
function driveSection(){
  return `<div class="section-head"><h2>${t('Disky pro zálohování','Backup drives')}</h2>${btn('drives','hdd',storageName(),'plain')}</div>
    ${driveCards()}
    <button class="schedule-band" data-go="plan">${icon('calendar',22)}<span><b>${t('Další záloha','Next backup')}</b> ${nextRun()}</span><span class="push">${retention()}</span>${icon('right',17)}</button>`;
}
function recent(){
  const full=page!=='home';
  if(!full&&state.job.running&&['restore','check'].includes(state.job.action))return operationPage(state.job.action==='restore');
  if(!full&&!needsFileConsent()&&(!state.config.accepted||state.setup==='pending'))return intro();
  return `<div class="section-head primary-head"><h1>${full?historyName():t('Přehled záloh','Backup overview')}</h1>${btn('backup','cloud',backupName(),'primary','',!canBackUp())}</div>
    ${storageNotices()}
    ${!full||state.job.running||state.job.status==='error'?jobBand():''}
    ${changeReviewPanel()}
    ${rescueOffer()}${rescueResult()}
    ${!state.job.running&&['quick-check','check','test-restore'].includes(state.job.action)?rescueCheckNotice():''}
    ${full?'':driveSection()}
    ${query?`<div class="filter-line">${btn('history','close',esc(query),'soft',t('Zrušit filtr','Reset filter'))}</div>`:''}
    <div class="section-head"><h2>${full?t('Uložené verze','Saved versions'):t('Poslední zálohy','Recent backups')}</h2>
      ${btn('quick-check','verify',verifyName(),'plain','',!canQuickCheck())}</div>
    ${historyRows(full)}
    ${full||state.history.length<=3?'':`<div class="center">${btn('history','history',t('Celá historie','View full history'),'plain')}</div>`}`;
}
function unavailableTargets(){
  return pathsBy('target').filter(path=>!mount(path)?.writable);
}
function targetNotice(path){
  const usb=state.direct?.[path]?.transport==='usb';
  const title=mount(path)?t('Na cíl nelze zapisovat','Destination is read-only'):t('Cíl zálohy není dostupný','Backup destination unavailable');
  const impact=t('Drive Backup sem nemůže ukládat zálohy ani načíst historii tohoto disku.','Drive Backup cannot save backups here or load this drive’s history.');
  const next=usb?
    t('Archiv se automaticky nepřesměruje na SSD. V Nastavení → Systém → Úložiště ponechte USB disk s účelem Zálohy. Ověřte také druhé připojení téhož disku pro zápis pod uvedenou cestou.',
      'There is no automatic SSD fallback. In Settings → System → Storage, keep the USB drive assigned to Backup. Also check that the same drive has a second writable mount at the path above.'):
    t('V Nastavení → Systém → Úložiště zkontrolujte připojení původního disku a oprávnění k zápisu.','In Settings → System → Storage, check the original drive’s connection and write access.');
  return `<div class="notice danger target-notice" role="status">${icon('info',19)}
    <div><strong>${title} · <bdi>${esc(path)}</bdi></strong>${impact} ${next}</div></div>`;
}
function targetWarningCovered(message,paths){
  if(!message||!paths.length)return false;
  const text=message.replaceAll(legacyTargetError,targetError);
  return text===targetError||paths.some(path=>text===path+': '+targetError);
}
function storageNotices(){
  const paths=state.replacement?[]:unavailableTargets();
  const warning=state.warning&&!targetWarningCovered(state.warning,paths)?report(localized(state.warning),'danger'):'';
  return paths.map(targetNotice).join('')+warning+
    (!paths.length&&!warning&&!state.replacement&&state.setup==='offline'?offlineNotice():'');
}
function offlineNotice(){
  if(state.changed_sources?.length)return report(localized('Source drive changed. Check the drive assignments.')+' '+state.changed_sources.join(', '),'warn');
  if(!state.history.length&&storedRescueTargets().some(mount)&&pathsBy('source').some(path=>!mount(path)))
    return report(t('Zdrojový disk chybí. Uložené soubory můžete ověřit na zálohovacím disku.','A source drive is missing. You can still check the copied files on the backup drive.'),'warn');
  if(state.history.length&&pathsBy('source').some(path=>!mount(path)))
    return report(t('Zdrojový disk chybí. Uložené verze jsou dostupné pro obnovu.','A source drive is missing. Saved versions are available for recovery.'),'warn');
  return report(t('Úložiště není dostupné. Zkontrolujte připojení disků a jejich obsah.','Storage is unavailable. Check the drives and their contents.'),'danger');
}
function historyRows(full){
  const q=normalized(query);
  const matches=q?state.history.filter(r=>matchesBackup(r,q)):state.history;
  if(!matches.length)return `<div class="empty">${icon('history',30)}<h2>${query?t('Žádná odpovídající záloha','No matching backup'):
    unavailableTargets().length||state.warning?t('Žádné dostupné verze','No versions available'):t('Zatím zde nejsou žádné úplné zálohy','No complete backups yet')}</h2></div>`;
  return `<div class="list-rows">${(full?matches:matches.slice(0,3)).map(r=>`
    <div class="history-line">
    <button class="row-detail" data-go="open-${esc(r.id)}">
      <span class="row-calendar">${icon('layers',21)}</span>
      <span><b>${date(r.time,{day:'numeric',month:'short'})} <span class="thin">· ${date(r.time,{hour:'2-digit',minute:'2-digit'})}</span></b>
        <small>${date(r.time,{day:'numeric',month:'long',year:'numeric'})}<span class="compact-format"> · ${fileLabel()}</span></small></span>
      <span class="row-type">${fileLabel()}${pathsBy('target').length>1?`<small>${esc(shortPath(jobTarget(r)))}</small>`:''}</span>
      <span class="row-file" title="Home Assistant (.tar)">${icon('file',16)} ${bytes(r.size)}</span>
      <span class="row-added" title="${t('Velikost dat','Data size')}">${bytes(r.bytes)}</span>
    </button>
    ${btn('restore-'+esc(r.id),'restore',restoreName(),'plain restore-btn',restoreName()+' '+date(r.time),busy()||!mount(jobTarget(r)))}
    </div>`).join('')}</div>`;
}
