# Czech This View Publisher

[English](DOCS.md) · [Česky](DOCS.cs.md) · [Přehled](README.cs.md) · [Další projekty](https://github.com/Jirkas-prog)

Aplikace publikuje jeden připravený fotografický příspěvek na začátku každé časované události ve vybraném kalendáři Home Assistantu. Přetažením karet změníte pořadí fronty; obrázek i odpovídající popisek se přejmenují společně.

Nová instalace začíná pozastavená. Výchozí metodou je přihlášení v prohlížeči a plánování podle Home Assistantu. Kalendář, importní složka ani instagramový účet se nevybírají automaticky.

## Instalace v Home Assistant OS

Balíček deklaruje architektury `aarch64` a `amd64`. Raspberry Pi 5 s 64bitovým Home Assistant OS používá `aarch64`.

1. Otevřete **Nastavení → Aplikace → Nainstalovat aplikaci**, případně **Nastavení → Doplňky → Obchod s doplňky** ve starších verzích.
2. V nabídce obchodu zvolte **Repozitáře** a přidejte `https://github.com/Jirkas-prog/home-assistant-addons`, pokud jej ještě nemáte.
3. Obnovte seznam a nainstalujte **Czech This View Publisher**. První sestavení potřebuje internet pro základní obraz Pythonu a závislosti.
4. Ponechte `queue_dir` jako `/share/reality_twins/PLANNED` a `timezone` jako `Europe/Prague`, nebo zvolte jinou zapisovatelnou sdílenou složku a časové pásmo IANA. Disková cesta hostitelského počítače není cestou uvnitř kontejneru.
5. Spusťte aplikaci, otevřete její webové rozhraní a případně zapněte položku v postranním panelu.

[![Přidat repozitář](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons) [![Otevřít aplikaci](https://my.home-assistant.io/badges/supervisor_app.svg)](https://my.home-assistant.io/redirect/supervisor_app/?app=2d715885_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons)

Pokud už používáte adresu končící `.git`, zachovejte ji a aktualizujte existující instalaci. [Odkaz pro původní instalaci s .git](https://my.home-assistant.io/redirect/supervisor_app/?app=6eaa486a_reality_twins&repository_url=https%3A%2F%2Fgithub.com%2FJirkas-prog%2Fhome-assistant-addons.git) otevře její identitu. Přidání druhé adresy nevytvoří migraci, ale samostatnou aplikaci.

Název se změnil ve verzi 0.2.0. Repozitář, technický slug `reality_twins` i datové cesty zůstaly zachované. Aktualizujte stávající aplikaci, aby zůstala její fronta, nastavení a historie.

Správa používá Ingress na portu 8099. Oprávnění `homeassistant_api` umožňuje čtení kalendářů přes Supervisor proxy; token zůstává na serveru. Přihlášení v prohlížeči nepotřebuje veřejný port, doménu ani reverzní proxy. Ochranný režim může zůstat zapnutý.

Pro místní vývoj lze celou složku `reality_twins` zkopírovat například do `/addons/reality_twins` a obnovit obchod. Použitá Samba nebo SSH aplikace musí mít do složky přístup. Nejde o adresář `/config/custom_components`.

## Volby Supervisoru a jazyk

Karta Konfigurace v Home Assistantu nabízí následující volby. Kalendář, účet, import a Stories se nastavují uvnitř aplikace.

| Volba | Výchozí hodnota | Význam |
| --- | --- | --- |
| `queue_dir` | `/share/reality_twins/PLANNED` | Zapisovatelná složka s kopiemi hotových obrázků a popisků. Změna cesty nepřesune existující soubory. |
| `timezone` | `Europe/Prague` | Časové pásmo IANA pro první nastavení. Již uložená nastavení mají přednost; časové pásmo ověřte uvnitř aplikace. |
| `8098/tcp` | Vypnuto | Volitelný port pro média a OAuth při oficiálním API připojení. Nezpřístupňuje správu a není potřeba pro přihlášení v prohlížeči. |

### Jazyk rozhraní

V záhlaví zvolte **CS / EN**. Volba se ukládá do místního úložiště tohoto prohlížeče a obnoví se po načtení stránky i restartu prohlížeče. Stejnou uloženou volbu čte přihlašovací panel aplikace. Každý prohlížeč a zařízení má vlastní nastavení. Při nedostupném nebo smazaném místním úložišti aplikace začne česky; přepínání je nadále možné pro aktuální stránku.

Popisy voleb Supervisoru se řídí jazykem Home Assistantu. Externí stránka Instagramu má vlastní jazyk. Přepnutí nepřekládá popisky, názvy souborů, účtů či událostí ani jiná uživatelská data. Nemění ani požadovaný jazyk připraveného instagramového obsahu.

## Samostatný Docker

Home Assistant Container neobsahuje obchod Supervisoru. V kořeni tohoto repozitáře sestavte aplikaci a spusťte ji s trvalými svazky:

~~~console
docker build -t czech-this-view:local reality_twins
docker run -d --name czech-this-view --restart unless-stopped -e RT_STANDALONE=1 -p 127.0.0.1:8099:8099 -p 127.0.0.1:8098:8098 -v czech-this-view-data:/data -v czech-this-view-share:/share czech-this-view:local
docker logs --tail=100 czech-this-view
~~~

Na počítači s Dockerem otevřete [http://localhost:8099](http://localhost:8099). Soukromá data jsou ve svazku `czech-this-view-data`, sdílené soubory ve `czech-this-view-share`. Oba porty poslouchají jen na `127.0.0.1`. Pro vzdálenou správu použijte SSH tunel nebo ověřovanou vnitřní proxy. Rozhraní správy nikdy nevystavujte veřejně. Dvojice obrázek/TXT nahrajte v rozhraní, případně záměrně připojte připravenou importní složku pouze pro čtení pod `/media`.

Připojení ke kalendáři využívá token Supervisoru dodaný Home Assistant OS. Samostatný Docker může používat výslovně zvolený interní plánovač; automaticky nečte kalendář vzdáleného Home Assistantu.

Po změně zdrojů pozastavte publikování, zálohujte oba svazky, znovu sestavte obraz a vytvořte znovu pouze kontejner se stejnými názvy svazků a volbami. Svazky nemažte. Pouhý restart kontejneru jeho obraz neaktualizuje. Před obnovením ověřte účet, frontu a plán. Soukromá data a fronta nepatří do veřejných repozitářů ani balíčků.

## Příprava fronty

Do složky PLANNED vložte kopie finálních JPEG/PNG a popisky, nebo je nahrajte v rozhraní. Popisek je text UTF-8. Každý obrázek potřebuje jednoznačný protějšek: stejný základ názvu a `.txt`, případně `__caption.txt`.

~~~text
0001__church__WORLD-CZECHIA.jpg
0001__church__WORLD-CZECHIA__caption.txt
0002__butterfly__AI-SLOP-REALITY.png
0002__butterfly__AI-SLOP-REALITY.txt
~~~

Aplikace soubory hledá průběžně i ručním skenem. Přetažení karty změní číselný začátek názvu, například `0001__`, u obrázku i popisku. Popisná část zůstane. Během změny pořadí soubory současně nepřejmenovávejte ani nepřepisujte jiným programem.

Kliknutím na fotografii otevřete celý náhled a popisek. **Upravit text** zobrazí fotografii vedle editoru. Pro změnu pořadí na telefonu nebo klávesnicí slouží také tlačítka nahoru a dolů.

Fotografii a TXT nahrávejte společně. Fotografie bez TXT může být přidána, ale výsledek importu upozorní na chybějící popisek; doplňte jej přes **Upravit text**. Samostatný TXT nahraný později je odmítnut, protože spravovaná fotografie už byla přejmenována. Nejednoznačné dvojice, nepodporované rozměry a neplatný text se odmítnou před zápisem dávky. Výsledek importu uvede počet přidaných položek.

Originály a katalogizované výstupy jiných aplikací držte mimo spravovanou frontu. Změna pořadí skutečně přejmenovává soubory, proto používejte vyhrazenou složku kopií.

Instagram dostane samostatnou JPEG kopii. Příprava kontroluje velikost a poměr stran a vytváří sRGB data. Nevymýšlí popisek ani nemění scénu. Přijímá poměry stran od 4:5 do 1,91:1, šířku alespoň 320 pixelů a připravený JPEG menší než 8 MB.

## Mimořádný příspěvek ihned

Ve **Frontě** zvolte **Publikovat další nyní**. Zkontrolujte první fotografii, popisek a připojený účet a potvrďte publikování. Odešle se jeden příspěvek navíc, nezávisle na kalendáři. Žádná událost se nemaže ani neposouvá a plánovač se nezapíná ani nepozastavuje. Funkce je dostupná i při pozastaveném plánování.

Po potvrzeném odeslání se příspěvek přesune do Historie a fronta se přečísluje. Další termín použije novou první položku. Pokud se fronta během náhledu změní, náhled znovu otevřete. Duplicitní požadavek téže ruční akce nepublikuje další příspěvek.

Účet musí být připojený a první příspěvek připravený. Nejdříve vyřešte probíhající publikaci nebo nejasný výsledek. Síťová chyba či chybějící potvrzení neprokazují, že se nic neodeslalo: před opakováním zkontrolujte Historii a instagramový profil.

## Automatická importní složka

V **Nastavení → Automatický import** vyberte existující adresář pod `/share` nebo `/media`, zapněte import a uložte. Výběr nabízí složky připojené do Home Assistantu včetně síťového úložiště. Disk `D:` jiného počítače uvnitř aplikace přímo dostupný není; nejprve soubory zkopírujte nebo úložiště připojte do Home Assistantu.

Použijte samostatnou složku, například `/share/instagram-import`, odlišnou od PLANNED, PUBLISHED i soukromých dat. Kontrola probíhá přibližně každých 30 sekund i při pozastaveném publikování. Fotografie musí mít právě jeden odpovídající UTF-8 TXT se stejným základem nebo `__caption.txt`. Oba soubory musí zůstat stejné při dvou kontrolách vzdálených alespoň deset sekund. Právě kopírované soubory počkají.

Připravené dvojice se kopírují abecedně na konec fronty. Originály se nepřejmenovávají, nepřesouvají ani nemažou. Obrazové hashe v databázi brání opakovanému importu i po restartu, přejmenování zdroje a úspěšné publikaci. Samotný nový popisek nevytvoří druhý příspěvek se stejným obrázkem; upravte text ve frontě. Podsložky se neprocházejí rekurzivně. Stav ukazuje importované, čekající a duplicitní položky i konkrétní chyby. Ruční sken kontroluje uloženou složku také při vypnutém automatickém importu a dodržuje čekání na stabilní soubory.

## Přihlášení v prohlížeči aplikace

1. V **Nastavení → Instagram** otevřete přihlašovací prohlížeč.
2. Panel zobrazí skutečnou stránku `instagram.com` běžící uvnitř aplikace. Tam zadejte přihlášení a dokončete podporované ověření Instagramu.
3. Zvolte dokončení a ověření. Potvrďte, že zobrazený účet odpovídá záměru; publikování zapněte teprve s připravenou frontou a kalendářem.

Prohlížeč aplikace a běžný prohlížeč počítače mají oddělené relace. Přihlášení v jiné kartě aplikaci nepřipojí. Vlastní profil Chromium zůstává v soukromé složce `/data/instagram-browser` a používá se po restartu. Ukládání hesel je vypnuté; přihlášená relace přesto představuje citlivá data. Rozhraní nezpřístupňuje cookies ani ladicí port a Chromium nedostává token Supervisoru.

Otevření přihlášení pozastaví publikování. Interaktivní panel vyprší po patnácti minutách bez vstupu; před obnovením plánovače jej dokončete nebo zavřete. Stejná relace otevře editor příspěvku, připraví fotografii se zachováním proporcí, vloží popisek a jednou odešle sdílení. Změní-li Instagram rozhraní nebo neposkytne ověřitelné potvrzení, aplikace oznámí chybu místo předpokladu úspěchu či slepého opakování. Přihlášení nelze považovat za hotové bez ověření cílového účtu.

Při chybě přípravy před odesláním Historie uvede neúspěšný krok. Bezprostřední otevření prohlížeče zachová editor pro kontrolu. Než vrátíte položku do fronty, panel zavřete. Nejasný výsledek nejprve ověřte na profilu. Po zavření diagnostického panelu obnovte plán, pokud byl dříve zapnutý.

Nové instalace a odpojené přímé připojení bez relace používají prohlížeč. Funkční přímé a oficiální API připojení se při aktualizaci zachovává. **Odpojit** odstraní soukromý profil prohlížeče aplikace a pozastaví publikování.

## Volitelné přímé připojení

V nastavení Instagramu vyberte přímou metodu, zadejte účet a heslo a spusťte přihlášení. Případný dvoufaktorový kód zadejte do deseti minut; po vypršení začněte znovu. Vyžadovaný checkpoint dokončete v oficiální aplikaci nebo webu Instagramu a zde se znovu připojte. Před zapnutím plánu zkontrolujte účet, frontu a termín.

Tato metoda nahrává obrázek přímo a nepotřebuje veřejnou doménu, Meta aplikaci ani účet Creator/Business. Používá [neoficiálního klienta instagrapi](https://github.com/subzeroid/instagrapi); Instagram může vyžadovat nové ověření nebo omezit automatický přístup.

Heslo zůstává jen v paměti během přihlášení a případného čekání na kód, na disk se neukládá. Ověřená relace je v soukromých datech a obnovuje se po restartu. Vypršelá nebo odmítnutá relace vyžaduje nové přihlášení. Chyby se zobrazují v rozhraní; neřeší se slepým opakováním přihlášení nebo publikace.

## Volitelné oficiální Instagram API

Pokročilé oficiální připojení je oddělené od přihlášení v prohlížeči i přímého klienta. Potřebuje účet Instagram **Creator nebo Business**, Meta aplikaci a veřejné HTTPS pro média a OAuth návrat. Instagram Login nevyžaduje propojenou Facebook Page. Heslo zadávejte jen na autorizační stránce Instagramu.

1. V [Meta for Developers](https://developers.facebook.com/) vytvořte aplikaci s produktem Instagram a Instagram Login. Přidejte spravovaný účet jako uživatele/testera a přijměte případnou pozvánku.
2. Nastavte veřejné HTTPS podle následující části. V Meta zaregistrujte přesnou návratovou adresu: veřejná základní URL následovaná `/oauth/callback`.
3. Vyberte oficiální metodu a zadejte veřejnou základní adresu médií, Instagram App ID a App Secret. Tajemství ponechte na zařízení, ne v Gitu či snímcích.
4. Spusťte připojení, přihlaste správný účet a povolte `instagram_business_basic` a `instagram_business_content_publish`.
5. Po návratu ověřte účet a před zapnutím plánovače zkontrolujte frontu a kalendář.

Pro účty vlastníka/správce aplikace přidané v Meta lze používat Standard Access. Přístup k účtům jiných lidí vyžaduje odpovídající Advanced Access a kontrolu Meta.

Ruční připojení přijímá platný dlouhodobý **Instagram User access token** pro tentýž Instagram Login. Tokeny Facebook Page ani starého Basic Display nejsou zaměnitelné. Dlouhodobý token potřebuje obnovu před vypršením; odvolaná oprávnění nebo vypršení vyžadují nové připojení. Pro publikaci i obnovování tokenů musí aplikace běžet.

### Veřejné HTTPS pro oficiální metodu

Meta stahuje každou fotografii z URL. Místní cesta, soukromá síťová adresa ani přihlášený Home Assistant Ingress download neposkytnou. Pro přihlášení v prohlížeči a přímého klienta tato část není potřeba.

| Port | Účel | Přístup |
| --- | --- | --- |
| 8099 | Fronta, kalendář a nastavení | Home Assistant Ingress nebo místní správa |
| 8098 | Dočasné odkazy médií, OAuth návrat a kontrola identity endpointu | Veřejná HTTPS reverzní proxy |

V Home Assistantu přiřaďte volitelný `8098/tcp` volnému portu hostitele a namiřte na něj existující HTTPS proxy. Mapování je výchozí vypnuté. Port 8099 nepřesměrovávejte do internetu.

Výše uvedený samostatný Docker příkaz váže 8098 jen na loopback hostitele. Proxy v jiném kontejneru potřebuje sdílenou Docker síť nebo jinou vhodnou cestu. Následující příklad platí pouze pro Caddy běžící přímo na stejném hostiteli:

~~~caddyfile
ig-media.example.com {
    reverse_proxy 127.0.0.1:8098
}
~~~

Nahraďte ukázku vlastní doménou, DNS a veřejným HTTPS. Základní URL aplikace je například `https://your-domain.example` a návratová adresa registrovaná v Meta `https://your-domain.example/oauth/callback`. Nepoužívejte adresu `/api/hassio_ingress/`.

Veřejný port poskytuje jen omezenou kontrolu identity, OAuth návrat a neuhodnutelné dočasné odkazy obrázků. Nezpřístupňuje frontu, nastavení účtu ani výpis složek. OAuth vyžaduje platný jednorázový stav přihlášení. Meta musí média stáhnout bez dalšího přihlášení k proxy.

Před zapnutím oficiální publikace aplikace kontroluje, zda HTTPS adresa vede na port médií této instalace. První skutečnou publikací ověřte download Meta a oprávnění účtu.

## Existující kalendář Home Assistantu

Jako zdroj plánu vyberte **Home Assistant** a určete kalendář určený k publikaci. Entity se načítají přes Supervisor.

Pokud kalendář chybí, přidejte integraci **Místní kalendář** v **Nastavení → Zařízení a služby → Přidat integraci**, pojmenujte jej a obnovte seznam v aplikaci. Viz [návod Home Assistant Local calendar](https://www.home-assistant.io/integrations/local_calendar/).

Pro jeden příspěvek denně v 16:00 vytvořte **časovanou událost s denním opakováním** a začátkem v 16:00 v požadovaném pásmu, například `Europe/Prague`. Každý začátek odebere jednu položku ze začátku fronty. Celodenní události se ignorují. Názvy událostí slouží k orientaci a nevybírají konkrétní fotografii.

Časy a opakování upravujte v Home Assistantu nebo u původního poskytovatele kalendáře; aplikace je pouze čte. Použijte samostatný publikační kalendář, aby běžné schůzky nebyly pokynem k odeslání.

Týdenní ovládání načítá přímo vybraných sedm dní, ne pouze čtrnáct nejbližších termínů. Selhání čtení se zobrazí jako chyba, nikoli prázdný plán. Odkaz na kalendář Home Assistantu je dostupný uvnitř Home Assistantu. Toto zobrazení události nevytváří ani nemění.

Před zapnutím publikování ověřte budoucí události, pásmo, účet a frontu. Při nedostupném kalendáři aplikace nesmí tiše přejít na interní plán. Plánovač kontroluje krátké okno kolem termínu a po dlouhém výpadku nedohání celodenní frontu zmeškaných událostí. Před přidáním náhradních událostí zkontrolujte Historii.

## Doprovodné Stories

Při **přihlášení v prohlížeči** zapněte v nastavení Stories k příspěvkům. Po každé potvrzené publikaci do feedu se vytvoří jedna doprovodná Story. Karta používá přechodovou šablonu 1080 × 1920, zachovává celý příspěvek a nabízí upravitelnou značku, nadpis i patičku. Náhled čte uložené nastavení a nikdy nepublikuje. Stories používají mobilní pohled stejné soukromé relace Chromium; publikace do feedu obnovuje desktopový pohled.

Mobilní editor používá poměr 9:16 stejně jako exportovaná karta. Aplikace před odesláním kontroluje natažené náhledy a nesprávný poměr plátna. Celý příspěvek se v šabloně zmenšuje rovnoměrně, včetně čtvercových a širokých fotografií. Tyto kontroly nejsou samy o sobě ověřením výsledného přehrávání na Instagramu.

Do **popisu/poznámky** události dejte `/nostory` na samostatný řádek nebo jako samostatné slovo oddělené mezerami. Velikost písmen nerozhoduje. Název události ani například `/nostory_extra` Stories nevypínají. Feed a termíny zůstanou stejné. Popis opakované události platí pro výskyty vrácené Home Assistantem; pro jednorázovou výjimku upravte konkrétní výskyt.

Náhled **Publikovat další nyní** nabízí také zaškrtnutí Story, jehož hodnota se při odeslání uzamkne. Selhání Story neopakuje, nemaže ani nevrací její feed příspěvek do fronty. Story má vlastní stav v Historii. Opakujte jen potvrzené selhání před odesláním; nejasný výsledek nejprve ověřte na Instagramu. Stories běžně vyprší, proto neplatný odkaz neprokazuje, že nikdy nebyla odeslána.

Historie se zpětně nedoplňuje automaticky. V **Historii** můžete výslovně přidat chybějící Story: zkontrolujte archivovaný příspěvek a cílový účet a potvrďte jedinou Story. Funguje i při vypnutých automatických Stories, nevytváří nový feed příspěvek a opakování stejného požadavku nevytvoří druhou Story. Přímé/API připojení tento prohlížečový postup pro Stories neposkytuje.

Karta odkazuje diváka slovně na profil. Jde o obrázkové oznámení, nikoli nativní prokliknutelný sticker sdíleného příspěvku. Za potvrzenou Story se považuje až její vlastní ověřený výsledek; náhled ani úspěšný feed nejsou důkazem odeslané Story.

## Volitelný interní plán

Interní týdenní a jednorázový plánovač je výslovně volená alternativa. Použijte jej, chcete-li řídit termíny přímo v aplikaci. Počáteční pravidlo je denně v 16:00 v `Europe/Prague`; při zvoleném Home Assistantu nejde o druhý souběžný plán.

Týdenní časy používají pásmo IANA. Neexistující místní čas při jarní změně se vynechá; při podzimním opakování hodiny se použije první výskyt. Pravidlo 16:00 tak zachovává stejný místní čas přes sezónní změny.

## Výsledky publikace a zotavení

Pokus se zapíše před odesláním. Potvrzený úspěšný příspěvek zmizí z aktivní fronty a zůstane v Historii s archivovanými soubory. Nejasná odpověď blokuje automatické opakování.

Pokud výsledek vyžaduje kontrolu, prohlédněte instagramový profil. Zaznamenejte ověřenou URL příspěvku, nebo potvrzení, že publikován nebyl, než jej vrátíte do fronty. Síťová chyba neprokazuje neúspěšné odeslání. Chybějící soubory, neplatné popisky, odmítnutá relace či chyba zpracování Instagramu mohou frontu zablokovat; vyřešte uvedený problém před pokračováním.

## Zálohy, aktualizace a odinstalace

Před aktualizací pozastavte publikování a vyčkejte na konec probíhajícího pokusu. Vytvořte zálohu Home Assistantu zahrnující soukromá data aplikace i sdílené soubory fronty a archivu. Samostatně připojené úložiště potřebuje vlastní zálohu; samotná záloha aplikace nemusí obsahovat `/share` ani `/media`. Soukromá data zahrnují přihlášené relace, proto zálohu chraňte jako přístup k účtu.

Aktualizujte existující aplikaci z jejího původního zdroje. Zachovejte slug, `queue_dir` a připojená úložiště. Kvůli změně URL s `.git` a bez ní neinstalujte druhou kopii. Po restartu ověřte nastavení, účet, frontu, Historii a další termín, než obnovíte publikování. Jazyk je uložený v klientském prohlížeči, odděleně od záloh aplikace.

Při návratu ke starší verzi zastavte publikování a obnovte odpovídající zálohu soukromých dat i spravovaných souborů. Starší záloha může vrátit do fronty příspěvky zveřejněné po jejím vytvoření. Před zapnutím plánovače porovnejte Instagram a Historii; nejasný pokus nikdy slepě neopakujte.

Před odinstalací pozastavte publikování, vyřešte běžící pokusy a zazálohujte soubory, které chcete zachovat. **Odpojit** před odinstalací odstraní uloženou relaci prohlížeče. Počítejte s odstraněním soukromých dat aplikace. Sdílená fronta, archiv a importní soubory mohou na úložišti zůstat; zkontrolujte je zvlášť a nepředpokládejte, že je odinstalace vymazala. Originální fotografie mají vždy zůstat mimo spravovanou frontu.

## Použití a podpora

Jde o experimentální nezávislou aplikaci, nikoli produkt Instagramu nebo Meta. Používejte jen účty a média, ke kterým máte oprávnění. Instagram může vyžadovat další ověření nebo změnit rozhraní; přihlášení a publikaci je potřeba ověřit na zamýšleném účtu.

Reprodukovatelné problémy hlaste přes [GitHub issues](https://github.com/Jirkas-prog/home-assistant-addons/issues). Uveďte verzi, metodu připojení a anonymizovanou chybu. Nepřikládejte hesla, přihlášené profily, přístupové tokeny ani soukromé fotografie. Repozitář pro tuto aplikaci neuvádí licenci; před převzetím nebo redistribucí zdrojů kontaktujte [správce](https://github.com/Jirkas-prog).

## Rozsah ověření

Automatické kontroly pokrývají frontu, plánování, autorizaci požadavků a simulované publikování. Neověřují skutečné přihlášení ani příspěvek na Instagramu. Na cílové instalaci ověřte zamýšlený účet a první povolenou publikaci.

## Technické zdroje

- [Místní aplikace a repozitáře Home Assistantu](https://contributors.home-assistant.io/apps/how-apps-work/)
- [Konfigurace aplikací](https://contributors.home-assistant.io/apps/reference/configuration/)
- [Překlady konfigurace](https://contributors.home-assistant.io/apps/guides/presentation/#translations)
- [Home Assistant Ingress](https://contributors.home-assistant.io/apps/guides/ingress/)
- [Komunikace se Supervisorem](https://contributors.home-assistant.io/apps/guides/communication/)
- [REST API kalendářů](https://contributors.home-assistant.io/core/internals/rest-api/)
- [instagrapi a ukládání relace](https://github.com/subzeroid/instagrapi)
- [Instagram Login a tokeny](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-instagram-login/business-login)
- [Publikování obsahu Instagramu](https://developers.facebook.com/documentation/instagram-platform/content-publishing)
- [Parametry fotografií Instagramu](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media)
- [Stav kontejneru Instagramu](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-container)
- [Odpovědi na publikaci Instagramu](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/media_publish)
