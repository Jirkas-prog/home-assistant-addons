# Návod k WorkFlow Timers

[English](DOCS.md) · [Česky](DOCS.cs.md) · [Instalace](README.cs.md)

## Panel a karta v přehledu

Po načtení integrace se v postranní liště objeví **WorkFlow Timers**. Stejné plány můžete spravovat také přímo v přehledu. Další karta plány neduplikuje.

1. Pokud nevidíte zdroje přehledů, zapněte v profilu pokročilý režim.
2. V **Nastavení → Přehledy → Zdroje** přidejte modul JavaScriptu s adresou `/local/workflow-timers/workflow-timers.js?v=1.2.3`. Při aktualizaci upravte stávající zdroj.
3. Ve všech otevřených oknech Home Assistantu obnovte stránku pomocí Ctrl+F5. Pouhé přepnutí záložky může ponechat původní seznam zdrojů v paměti.
4. Pro celou šířku zvolte zobrazení **Panel (1 karta)**. Vložte ruční kartu s tímto obsahem.

```yaml
type: custom:workflow-timers-card
```

Viz také [celá záložka](examples/dashboard-view.yaml) a [běžná karta](examples/card.yaml). Pro ověření otevřete adresu přehledu v novém okně ještě před návštěvou postranního panelu. Jeho načtení totiž kartu také registruje.

## Vytvoření plánu

V režimu **Upravit přehled** zvolte **Nový časovač**, zadejte název, dny nebo datum a oba časy. Volba **Po–Pá** zahrnuje i svátky v týdnu. Východ a západ vyžadují entitu `sun.sun` a správnou polohu domácnosti. Posun je −120 až +120 minut. Rozhoduje časové pásmo Home Assistantu. Jednorázový plán po dokončení zůstane pozastavený.

Vyberte existující skupinu nebo **+ Nová skupina**. Volba **Bez skupiny** plán ze skupiny vyřadí. Podle skupin lze hledat. Seskupení nemění časy, akce ani stav ostatních plánů.

V seznamu zařízení hledejte podle názvu nebo ID bez ohledu na velikost písmen a diakritiku. Vybrané položky se připnou nahoru včetně počtu. Po odškrtnutí se vrátí na původní místo podle názvu, pokud odpovídají filtru. Uložená ID se nemění.

Volba **Vytvořit virtuální přepínač → Vytvořit a vybrat** ihned založí pomocníka `input_boolean` a ukáže jeho ID. Přepínač lze využít v automatizacích, Node-RED i dalších plánech. Zůstane zachovaný po zrušení formuláře i smazání časovače. Po restartu obnoví předchozí stav. Vytvoření vyžaduje správce a integraci `input_boolean`.

U každého zařízení vyberte zapnutí, vypnutí nebo obě akce. V obou časech musí zůstat alespoň jedna akce. Sdílené podmínky importovaných plánů se uchovají, pokud je neodškrtnete. Pro světla a ventilátory lze zadat jas či otáčky v procentech. Další parametry akce mohou obsahovat například `{"color_temp_kelvin": 2700, "transition": 3}`. Musí je podporovat příslušná služba. Cíle se vybírají v seznamu, v JSON je nelze přepsat.

Světla a přepínače používají `turn_on` a `turn_off`, rolety `open_cover` a `close_cover`. Editor nepodporuje klimatizace, libovolné skripty ani scény. Nabídky používají ovládání klávesnicí prohlížeče a vlastní vzhled tam, kde jej prohlížeč podporuje.

## Vynechání a pozastavení

- Přepínač plánu pozastaví i budoucí vypnutí. Aktuální stav zařízení se tím nezmění.
- **Dnes vynechat** přeskočí další dnešní zapnutí. Plánované vypnutí či zavření proběhne. **Obnovit dnes** vynechání zruší. Zmeškané akce se neopakují. Vynechání přežije restart a o místní půlnoci vyprší.
- Obě akce platí pro vybrané kalendářní dny. U denního plánu může být vypnutí ráno a zapnutí večer. U vybraných dnů nelze pevný interval přetáhnout přes půlnoc. Sluneční události také patří k vybraným dnům.
- Uložení či povolení plánu v naplánované minutě může spustit příslušnou akci. Po delším výpadku se celý interval zpětně nepřehrává. Pokud několik plánů míří na stejnou entitu, rozhoduje poslední provedená akce.

WorkFlow zobrazí jen vlastní označené plány. Ostatní pravidla Scheduleru spravujte v původní kartě. Nastavení z Node-RED ani pomocníků `input_datetime` se automaticky nepřenáší. Při přechodu vypněte původní plánování daného zařízení.

## Aktualizace a obnova

Před instalací nebo aktualizací udělejte úplnou zálohu Home Assistantu. Samotná záloha aplikace neobsahuje plány z `.storage/scheduler.storage`. Ponechte identifikátor `workflow_timers`. Po aktualizaci v obchodě jednou stiskněte **Spustit**, ověřte výpis, restartujte Core a upravte zdroj karty podle návodu výše. Panel načte novou adresu automaticky.

Instalátor zapisuje do `custom_components/scheduler` a `www/workflow-timers`. Zachová `configuration.yaml` i `.storage`. Přepsané soubory a seznam `files.json` zálohuje v `/data/backups`. Při chybě kopírování vrátí hotové změny. Po výpadku napájení může být nutné instalátor před restartem Core spustit znovu.

Odinstalováním instalátoru se integrace ani plány nesmažou. Pro úplný návrat obnovte zálohu Home Assistantu. Při návratu k oficiálnímu Scheduleru nejprve zrušte aktivní vynechání, obnovte původní soubory integrace, odeberte kartu a její zdroj a restartujte Core. Data Scheduleru ponechte, pokud chcete zachovat plány.

## Řešení potíží

- Pokud chybí panel, zkontrolujte výpis instalátoru, restart Core a přidání integrace Scheduler.
- Při chybě nastavení karty zkontrolujte adresu a typ zdroje a obnovte celé okno.
- Úpravy vyžadují účet správce. Nedostupnost cíle ověřte v jeho integraci a protokolech HA. Přehled ukazuje skutečný stav zařízení.
- Když po aktualizaci zmizí možnost vynechání, ověřte, zda HACS nepřepsal upravený Scheduler. V takovém případě spusťte instalátor znovu a restartujte Core.

Panel i karta využívají přihlášení do Home Assistantu. Nepotřebují samostatný token, port, Ingress ani externí zdroj JavaScriptu. [Licence](LICENSE) · [Podpora](https://github.com/Jirkas-prog/home-assistant-addons/issues)

## Zobrazení časovačů

V záhlaví vyberte časovou osu, ciferník nebo skupiny. Prohlížeč si pamatuje poslední pohled. Sledované plány, jazyk a oprávnění zůstávají stejné. Na ciferníku se zobrazuje až dvanáct intervalů včetně vybraného. Další vyberete v seznamu. Značka ≈ označuje orientační polohu podle nejbližšího slunečního jevu. Časovač nadále řídí Scheduler.

V panelu i na kartě vyberte **Upravit přehled → Způsob přepínání**. Změnu si uloží jen tento prohlížeč. V konfiguraci konkrétní karty můžete přepínač určit napevno pomocí `view_switcher`. Pak se volba v režimu úprav skryje. Podporované hodnoty jsou `tabs` (výchozí tlačítka), `menu` (nabídka), `dock` (spodní lišta) a `gallery` (náhledy).

~~~yaml
type: custom:workflow-timers-card
view_switcher: tabs
~~~

## Časová osa a úpravy

Tlačítka v záhlaví přepínají časovou osu, ciferník a skupiny. Na časové ose vidíte vždy celý den a všechny skupiny. Hledání a filtry stavů platí jen na ciferníku a ve skupinách. Po klepnutí na **Upravit přehled** se pozadí zbarví do jantarova a objeví se volba vzhledu osy. Vzhled si pamatuje každý prohlížeč zvlášť. Značka vlevo ukazuje stav zařízení. Po klepnutí uvidíte názvy, jednotlivé stavy, dny opakování i přesné nastavení podle slunce. Přepínač vpravo povoluje plán. Zařízení může být zapnuté, i když je plán pozastavený nebo právě neběží.

Editor otevřete pouze v režimu **Upravit přehled**. Pak zvolte **Upravit**, klepněte na název či interval na časové ose nebo vyberte **Nový časovač**. Editor má na počítači i telefonu dvě záložky **Časový plán** a **Zařízení**. Výchozí zobrazení akcí je **Řádky**. Tlačítkem **Dokončit úpravy** režim ukončíte.

V běžném režimu můžete klepnout na stav zařízení vlevo a v detailu každé zařízení ihned vypnout nebo zapnout. Ruční změna nemění plán ani nevynechá jeho další akci. Pravý přepínač na řádku povoluje samotný časovač.

V okně **Uspořádat** přetáhněte úchyt nebo použijte šipky. V nabídce u časovače ho přesunete do jiné skupiny. Po odebrání skupiny zůstanou její časovače v části **Bez skupiny**. Před uložením lze změny vrátit nebo zrušit. Správce ukládá pořadí na server pro všechna tři zobrazení. Pokud skupiny mezitím někdo změnil, otevřete okno znovu.

### Více intervalů a ruční ovládání

Tlačítkem **Přidat interval** vložíte další zapnutí a vypnutí. **Řádky** zobrazí každou akci samostatně, **Dvojice** ukážou oba časy vedle sebe. Přepnutí zachová rozepsané hodnoty. Všechny intervaly jednoho plánu sdílejí dny, zařízení, podmínky a parametry. Koš vedle dvojice odebere oba její časy. Pro více intervalů v jednom konkrétním datu použijte pevné časy. U pevných časů editor kontroluje překryvy. Časy podle slunce se v průběhu roku mění a mohou se překrýt.

V části **Zařízení** přepínač u každého vybraného zařízení odešle příkaz okamžitě. Zavřením editoru tento příkaz nevrátíte. Pro rolety znamená zapnutí otevření a vypnutí zavření. Časovač běží dál podle plánu. U nedostupných zařízení je přepínač neaktivní.

### Správa zařízení

Otevřete **Upravit přehled → Správa zařízení**. V seznamu jsou zpočátku cíle časovačů WorkFlow. Přes **Přidat zařízení** vyhledejte podporované entity Home Assistantu podle názvu nebo ID. Tlačítka plus a minus ukládají změnu okamžitě pro celou domácnost. V editoru se zařízení ze seznamu nabízejí hned pod zaškrtnutými. Odebrání ze seznamu zachová všechny plány, automatizace i entity.

**Časovače** udávají počet různých plánů WorkFlow včetně vypnutých. Více intervalů téhož plánu se počítá jednou. **Automatizace HA** počítají načtené automatizace, ve kterých Home Assistant eviduje přímý odkaz na entitu nebo její zařízení. Nepřímé vazby přes skripty, oblasti, šablony a Node-RED se nemusí započítat. Pomlčka znamená, že počet není k dispozici.
