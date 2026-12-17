# Czech This View Publisher

[English](README.md) · [Česky](README.cs.md) · [Další projekty](https://github.com/Jirkas-prog)

<!-- app-directory:start -->
<img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins-icon.svg" width="28" alt="" align="middle"> &nbsp; **Home Assistant** · `aarch64` · `amd64`

[Všechny aplikace](https://github.com/Jirkas-prog/home-assistant-addons#readme) · [Návod](DOCS.cs.md) · [Změny](CHANGELOG.md) · [Manifest](config.yaml)

[![Přidat repozitář do My Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Otevřít Czech This View Publisher v My Home Assistant](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Repozitář přidejte jednou, potom otevřete aplikaci a potvrďte instalaci v Home Assistantu. [Používáte již adresu s .git?](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git) Tuto původní adresu zachovejte a aktualizujte existující instalaci.

Nová instalace začíná s pozastaveným publikováním. Před zapnutím zkontrolujte kalendář a frontu fotografií.

<a href="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins.png"><img src="https://raw.githubusercontent.com/Jirkas-prog/home-assistant-addons/main/docs/catalog/images/reality_twins.png" width="780" alt="Náhled aplikace Czech This View Publisher s ukázkovými daty"></a><br><sub>Náhled aplikace s ukázkovými daty. Kliknutím jej zvětšíte.</sub>
<!-- app-directory:end -->

Aplikace pro Home Assistant spravuje číslovanou frontu příspěvků na Instagram. Na začátku časované události ve vybraném kalendáři zveřejní další příspěvek. Přetažením karty změníte pořadí; obrázek a odpovídající popisek se přejmenují společně, například `0001__example.jpg` a `0001__example.txt`.

- Rozhraní přes Home Assistant Ingress s uloženou volbou češtiny nebo angličtiny.
- Skenování složky, kontrola dvojic obrázek/TXT, náhledy celých fotografií, úprava popisků a změna pořadí i klávesnicí.
- Existující kalendáře Home Assistantu a volitelný samostatný plánovač.
- Okamžité zveřejnění dalšího příspěvku nad rámec plánu, beze změny kalendáře a zapnutí plánovače.
- Přihlášení na skutečné stránce Instagramu v prohlížeči aplikace, místní nahrávání fotek a zachovaná soukromá relace po restartu. Veřejná doména není potřeba.
- Volitelná importní složka: stabilní dvojice fotografie/TXT se jednou zkopírují do fronty, zdroje zůstanou beze změny.
- Volitelné oficiální Instagram API pro účty Creator a Business.
- Trvalá historie publikování, zotavení po pádu a ruční kontrola nejasných výsledků.
- Doprovodné Stories s celým náhledem příspěvku, přechodovým pozadím, upravitelnými anglickými texty a náhledem bez publikování.
- `/nostory` v poznámce události vynechá její Story, samotný příspěvek se publikuje normálně.
- Chybějící Story lze z Historie výslovně doplnit k již publikovanému příspěvku; má vlastní výsledek a neopakuje publikování do feedu.

Nainstalujte **Czech This View Publisher** z [repozitáře Jirkas-prog/home-assistant-addons](https://github.com/Jirkas-prog/home-assistant-addons). Aplikace začíná prázdná a s pozastaveným publikováním.

V **Nastavení → Instagram** otevřete přihlášení, dokončete skutečnou stránku Instagramu a ověřte zobrazený účet. Prohlížeč běží uvnitř aplikace, takže se stejná soukromá relace použije i pro plánované příspěvky. Rozhraní i přihlašovací panel zůstávají za Home Assistant Ingress. Instagram může požadovat další ověření nebo změnit své rozhraní. Podrobnosti najdete v [návodu k nastavení, kalendáři a obnově](DOCS.cs.md).

Tmavě modré až tyrkysové rozhraní podporuje počítače i úzké obrazovky. **Publikovat další nyní** přidá jeden mimořádný příspěvek a neposouvá události. Doprovodné Stories mají samostatný výsledek v Historii. Funkční přímé/API připojení zůstává pokročilou alternativou pro feed. Technický slug, kalendář, fronta a datové cesty `reality_twins` se nemění.

Jazyk přepnete tlačítky **CS / EN** v záhlaví. Volba se ukládá v tomto prohlížeči a načítá ji i přihlašovací panel. Popisky, názvy souborů ani vlastní stránka Instagramu se nepřekládají. Viz [jazyky](DOCS.cs.md#jazyk-rozhraní) a [aktualizace, zálohy a odinstalace](DOCS.cs.md#zálohy-aktualizace-a-odinstalace).

Automatické testy ověřují frontu, plánování, autorizaci a simulované publikování. Nedokládají skutečné přihlášení ani publikaci na Instagramu.
