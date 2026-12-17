# Zephyr Lab

[English](README.md) · [Jirkas-prog na GitHubu](https://github.com/Jirkas-prog)

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab-icon.svg" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64`

[Všechny aplikace](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Návod v angličtině](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/DOCS.md) · [Historie verzí](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/CHANGELOG.md) · [Konfigurace](https://github.com/Jirkas-prog/home-assistant-addons/blob/main/zephyr_lab/config.yaml)

[![Přidat repozitář do Home Assistantu](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Otevřít Zephyr Lab v Home Assistantu](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_zephyr_lab&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Přidej repozitář, otevři doplněk a potvrď instalaci v Home Assistantu. [Otevřít již přidaný zdroj s koncovkou .git](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_zephyr_lab&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git)

Doplněk vyžaduje 64bitové Raspberry Pi s Home Assistant OS. První cvičení můžeš přeložit a spustit v QEMU.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/zephyr_lab.png" width="780" alt="Ilustrace rozhraní Zephyr Lab s ukázkovými daty"></a><br><sub>Ilustrace s ukázkovými daty. Klepnutím ji zvětšíš.</sub>
<!-- app-directory:end -->

## První sestavení

Instalace stahuje editor, nástroje Zephyru a emulátor a potřebuje několik GB volného místa. Po spuštění otevři webové rozhraní doplňku. V Průzkumníku otevři složku `zephyr-os-labs/hello`, vyvolej její místní nabídku a zvol **Sestavit a spustit**. Vyber desku `qemu_cortex_m3`. Po překladu uvidíš v terminálu zprávu programu. QEMU ukončíš kombinací **Ctrl+A** a pak **X**.

V paletě příkazů vyhledej **Configure Display Language**, zvol **Čeština** nebo **English** a znovu načti editor. Výběr se zachová při dalším otevření ve stejném profilu prohlížeče. Nabídky projektu, zprávy o průběhu úloh a čtečka Markdownu používají jazyk editoru. Výstup kompilátoru a programu má vlastní jazyk.

V otevřeném souboru Markdown klepni ve stavové liště na **Náhled** a zpět se vrať tlačítkem **Kód**. Na telefonu otevře strom projektu tlačítko **Soubory**. Na tabletu je strom vedle editoru.

## Data a aktualizace

Projekty jsou v konfiguračním svazku doplňku v `/config/workspace` a předvolby editoru a sestavené projekty v `/data/student`. Před aktualizací vytvoř zálohu doplňku v Home Assistantu. Pro návrat k uložené verzi obnov tuto zálohu. Před odinstalací si exportuj projekty, které chceš zachovat.

Zdrojové kódy kurzu a nástroje třetích stran mají vlastní licence a oznámení. [Školní repozitář Zephyr OS Labs](https://github.com/lenkakt/zephyr-os-labs).
