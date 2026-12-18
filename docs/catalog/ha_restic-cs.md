# Restic Backup pro Home Assistant

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/ha_restic/icon.png" width="28" alt="" align="middle"> &nbsp; **Home Assistant OS** · `aarch64` · `amd64` · **Beta** · v0.3.0

[Všechny doplňky](../../README.cs.md) · [Návod](../../ha_restic/DOCS.md) · [Přehled změn](../../ha_restic/CHANGELOG.md) · [Manifest](../../ha_restic/config.yaml) · [English](../../ha_restic/README.md)

Na každý cílový disk se uloží plný archiv Home Assistantu a jeden snímek všech aktivních zdrojů, které jste k tomuto cíli přiřadili. Home Assistant i jednotlivé datové disky můžete obnovit samostatně.

[![Přidat tento repozitář do My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Otevřít Restic Backup v My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Přidejte repozitář, otevřete Restic Backup a potvrďte instalaci v Home Assistantu. Pokud už máte repozitář s koncovkou `.git`, ponechte ho a použijte [odkaz pro stávající instalaci](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_ha_restic&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/ha_restic.png" width="780" alt="Přehled disků a historie záloh v aplikaci Restic Backup"></a><br><sub>Rozhraní s ukázkovými daty. Kliknutím náhled zvětšíte.</sub>
<!-- app-directory:end -->

## První záloha

Potřebujete Home Assistant OS s Home Assistantem 2026.11 nebo novějším. Sestavení doplňku vyžaduje připojení k internetu. Automaticky stáhne Restic 0.20.0 a ověří jeho kontrolní součet SHA-256. Restic pracuje s připojenými soubory uvnitř doplňku. Na hostitelský systém nemusíte nic instalovat.

1. V **Nastavení → Systém → Úložiště** připojte každý místní zdroj jako **Média** nebo **Sdílení**. Pro zálohy použijte fyzicky oddělené disky a připojte je jako zapisovatelné **Sdílení**. Volba **Zálohy** slouží Supervisoru. Vyhněte se FAT32. Limit 4 GiB na soubor může zabránit uložení většího archivu.
2. Spusťte doplněk a otevřete jeho webové rozhraní. V průvodci **První nastavení** vyberte disky, zkontrolujte plán a potvrďte bezpečnostní upozornění. Doporučený plán spouští zálohu denně v **01:00** místního času Home Assistantu a ponechává **50 GB** volného místa.
3. Tlačítkem **Nastavit Restic** vytvoříte nebo ověříte repozitář. Po úspěšném nastavení zvolte **Spustit první zálohu** nebo počkejte na nejbližší naplánovaný termín.

**Chraňte každý zálohovací disk a omezte přístup přes síť.** Kdo může číst disk, získá přístup k nešifrovanému archivu Home Assistantu, který může obsahovat hesla a přístupové tokeny. Klíč `recovery.key` leží na stejném disku jako šifrovaný repozitář Restic, takže při obnově nemusíte zadávat heslo k záloze. Uchovávejte celou složku `ResticBackup/` pohromadě.

## Správa disků a historie

Ve **Správci disků** můžete přiřadit více zdrojů jednomu cíli nebo jeden zdroj zálohovat na několik disků. Zdroj můžete uložit i bez cíle. Zálohování začne až po přiřazení cíle a zapnutí dvojice. Pozastavením ani odebráním dvojice nesmažete uložené soubory.

Doplněk uchovává nejnovější úspěšnou zálohu za každý z posledních sedmi dnů a čtyř týdnů, v nichž záloha vznikla. Denní a týdenní zálohy se mohou překrývat. Při nedostatku místa může doplněk odebrat starší zálohy ještě před dokončením nové. Začíná nejstarší zálohou a poslední úspěšnou vždy zachová.

## Vyzkoušení obnovy

Udržujte si nezávislou kopii a před nasazením této beta verze vyzkoušejte oba postupy obnovy. Volba **Zkontrolovat zálohy** přečte data v repozitáři Restic a ověří archivy Home Assistantu. U velkých disků počítejte s delší kontrolou.

- **Datový disk.** V části **Historie záloh** zvolte **Obnovit** a vyberte zdroj. Obnovte soubory do nové složky na jiném zapisovatelném disku připojeném jako **Sdílení** a porovnejte je s originály. Pro přímou obnovu do kořene potřebujete prázdný náhradní disk. Nejprve zastavte ostatní zápisy.
- **Home Assistant.** V uvítacím průvodci na zkušební instalaci Home Assistant OS nahrajte archiv `.tar` ze složky `ResticBackup/HA/`. Přihlaste se původním účtem a ověřte aplikace i jejich data. Archiv obnoví Home Assistant na čerstvé instalaci systému. Neobsahuje spouštěcí obraz disku. Externí databáze zálohujte samostatně.

Postup obnovy bez funkčního serveru najdete na zálohovacím disku v souboru `ResticBackup/RECOVERY.txt`.

## Sestavení a testy

Doplněk používá [Restic 0.20.0](https://github.com/restic/restic/releases/tag/v0.20.0) s [licencí BSD 2-Clause](../../ha_restic/licenses/restic.txt). Při sestavení ověří kontrolní součet pro danou architekturu.

Na Linuxu s Dockerem spusťte z kořene repozitáře `python3 ha_restic/scripts/test_docker.py amd64`. Pro aarch64 použijte `arm64`. Skript sestaví obraz a na dočasných discích bez sítě ověří zálohování, uchovávání verzí, kontrolu a obnovu. Testy simulují exporty Supervisoru a používají skutečný Restic. [Automatické testy](../../.github/workflows/ha-restic.yml) zahrnují i rozhraní Ingress. Úplnou obnovu systému vyzkoušejte na náhradním zařízení.

## Aktualizace a místní instalace

Před aktualizací zálohujte doplněk a uchovejte si nezávislou kopii složek se zálohami. Ponechte stávající adresu repozitáře a na stránce doplňku zvolte **Aktualizovat**.

Pokud přecházíte z `local_ha_restic`, vypněte plán i automatické spouštění a poté místní doplněk zastavte. Instalace z repozitáře má vlastní nastavení. Nejdříve připojte původní zálohovací disk, vyberte stejné cesty a ověřte stávající repozitář i historii. Chybí-li klíč nebo historie, přerušte nastavení a zkontrolujte disk. Místní instalaci ponechte až do ověření obnovy. Plán zapněte pouze v jedné instalaci.
