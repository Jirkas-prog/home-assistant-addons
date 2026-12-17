# WorkFlow Timers

[English](README.md) · [Česky](README.cs.md) · [Jirkas-prog](https://github.com/Jirkas-prog)

**Home Assistant** · `aarch64` · `amd64` · experimentální verze 1.2.3

[Všechny aplikace](../README.md) · [Návod](DOCS.cs.md) · [Historie změn](CHANGELOG.md) · [Konfigurace](config.yaml)

[![Přidat repozitář do Home Assistantu](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Otevřít WorkFlow Timers v Home Assistantu](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_workflow_timers&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Repozitář přidejte jen jednou. Pokud jste dříve přidali adresu s koncovkou `.git`, použijte [odkaz pro původní zdroj](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_workflow_timers&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git).

[![Přehled časovačů s ukázkovými daty](../docs/catalog/images/workflow_timers.png)](../docs/catalog/images/workflow_timers.png)

Panel i karta zobrazují stejné plány na časové ose, na ciferníku nebo ve skupinách. V nabídce **Upravit přehled → Způsob přepínání** si zvolíte tlačítka v záhlaví, rozbalovací nabídku, plovoucí lištu nebo výběr z náhledů. Prohlížeč si zapamatuje poslední pohled i způsob přepínání.

Vyberete zařízení, čas zapnutí a vypnutí, dny nebo jedno datum. Časy lze navázat na východ či západ slunce s posunem až dvě hodiny oběma směry. Plány běží v Home Assistant Core i po zavření prohlížeče.

- Světla, přepínače, ventilátory, rolety i vlastní virtuální přepínače můžete ovládat společně.
- V nabídce **Upravit přehled → Správa zařízení** uvidíte názvy, ID a samostatné počty časovačů i automatizací HA. Přidání nebo odebrání položky v seznamu nemění zařízení ani jejich plány.
- Zařízení vyhledáte podle názvu i ID. Vybraná zařízení a jejich počet zůstanou nahoře.
- Každému cíli lze nastavit vlastní akce, jas, otáčky nebo parametry ve formátu JSON.
- Související plány seskupíte pod společný název. V přehledu uvidíte skutečný stav zařízení.
- Plán můžete pozastavit nebo vynechat dnešní zapnutí a ponechat naplánované vypnutí.

## Instalace

1. Zálohujte Home Assistant. V obchodě s aplikacemi přidejte zdroj `https://github.com/Jirkas-prog/home-assistant-addons`.
2. Nainstalujte **WorkFlow Timers** a jednou stiskněte **Spustit**.
3. Zkontrolujte výpis instalátoru. Po zkopírování souborů se sám zastaví.
4. Restartujte **Home Assistant Core**. V **Nastavení → Zařízení a služby → Přidat integraci** vyhledejte **Scheduler**. Pokud už integraci máte, ponechte ji.
5. V postranní liště otevřete **WorkFlow Timers → Upravit přehled → Nový časovač**. Kartu do přehledu přidáte podle [návodu](DOCS.cs.md).

Instalátor standardně odmítne přepsat oficiální [Scheduler](https://github.com/nielsfaber/scheduler-component). Pokud na WorkFlow přecházíte z této integrace, nejprve vytvořte úplnou zálohu a zakažte aktualizace Scheduleru v HACS. Teprve potom povolte **Nahradit stávající instalaci Scheduleru** (`replace_existing_scheduler`) a znovu spusťte instalátor. Obě verze sdílejí stejnou doménu.

## Jazyk a aktualizace

Výchozí jazyk odpovídá profilu Home Assistantu. Volbu **CZ** nebo **EN** v horní liště si prohlížeč zapamatuje. Změna jazyka profilu počká na zavření editoru či potvrzovacího okna. Názvy, skupiny a parametry zůstávají beze změny. Přepnutí jazyka nespouští žádnou akci.

Po aktualizaci v obchodě spusťte instalátor jednou a restartujte Core. U stávajícího zdroje karty nastavte `/local/workflow-timers/workflow-timers.js?v=1.2.3` a obnovte stránku pomocí Ctrl+F5. [Návod](DOCS.cs.md) popisuje také obnovení zálohy.

## Ukázka a ověření

Příkaz `python preview/serve.py` vypíše místní adresu ukázky. Používá smyšlené entity a ukládá změny jen do prohlížeče. Parametr `?panel=1` zobrazí panel, `?many=1` přidá 400 zařízení. [Příkazy pro testy](README.md#preview-and-checks) platí pro oba jazyky.

Verzi 1.2.3 jsme ověřili v izolovaném Home Assistant Core 2026.12.2 s Pythonem 3.14. Instalátor používá Python 3.13. Testy s ukázkovými zařízeními nepokrývají všechny instalace Supervisoru ani fyzická zařízení.

Platí [licence GPL-3.0](LICENSE). Podrobnosti najdete v [přehledu původu kódu](THIRD_PARTY.md). Problémy můžete [nahlásit na GitHubu](https://github.com/Jirkas-prog/home-assistant-addons/issues).
