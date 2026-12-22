# Polica – plánovací dokument

> Stav: **návrh na schválenie** · posledná úprava: 2026-12-14
>
> Tento dokument je jediný zdroj pravdy o tom, čo a ako staviame. Pri každom
> rozhodnutí, ktoré ho mení, sa aktualizuje (vrátane tabuľky rozhodnutí v kapitole 2).

## Obsah

1. [Vízia a princípy](#1-vízia-a-princípy)
2. [Rozhodnutia](#2-rozhodnutia)
3. [Architektúra a technológie](#3-architektúra-a-technológie)
4. [Doménový model](#4-doménový-model)
5. [Funkcie](#5-funkcie)
6. [MCP – prístup pre Claude](#6-mcp--prístup-pre-claude)
7. [Návrhy zmien a schvaľovanie](#7-návrhy-zmien-a-schvaľovanie)
8. [Mapa knižnice a fotky polic](#8-mapa-knižnice-a-fotky-polic)
9. [Údaje o knihách z externých zdrojov](#9-údaje-o-knihách-z-externých-zdrojov)
10. [Úložisko na disku](#10-úložisko-na-disku)
11. [Import, export a zálohy](#11-import-export-a-zálohy)
12. [Bezpečnosť](#12-bezpečnosť)
13. [Dizajn a používateľský zážitok](#13-dizajn-a-používateľský-zážitok)
14. [Verzie, changelog, logovanie](#14-verzie-changelog-logovanie)
15. [Testovanie a kvalita](#15-testovanie-a-kvalita)
16. [Nasadenie](#16-nasadenie)
17. [Etapy a míľniky](#17-etapy-a-míľniky)
18. [Zásobník nápadov (neskôr)](#18-zásobník-nápadov-neskôr)
19. [Otvorené otázky](#19-otvorené-otázky)

---

## 1. Vízia a princípy

**Polica** je aplikácia na kompletnú správu domácej knižnice: papierových kníh,
iných tlačených materiálov (časopisy, komiksy, fotoknihy, katalógy…), e-kníh
a audiokníh. Eviduje, čo máme, kde to je, kto čo čítal, komu sme čo požičali
a čo sme si požičali my.

Princípy:

- **Prehľadná pre kohokoľvek.** Funkcií môže byť veľa, ale základné úkony musia
  byť zrejmé aj bez návodu. Pokročilé veci sú o krok hlbšie („Ďalšie filtre“).
- **Pekná a rýchla.** Pastelová modrá, jemné animácie, plynulá aj pri desiatkach
  tisíc položiek.
- **Mobil aj desktop plnohodnotne.** Mobil pre prácu „v teréne“ (skenovanie,
  rýchle pridanie, kde je kniha), desktop pre hromadnú správu. Všetko sa dá
  urobiť na oboch.
- **Claude ako pomocník, človek má kontrolu.** Claude pristupuje cez MCP; čítať
  môže priamo, každá zmena od neho je len návrh, ktorý schváli správca.
- **Dáta patria používateľovi.** Súbory na disku v čitateľnej štruktúre, úplný
  export a automatické zálohy, žiadna závislosť na cudzích službách pri behu.
- **Pripravená na zverejnenie.** Viac knižníc a používateľov, štyri jazyky,
  bezpečnosť ako pri verejnej službe – hoci zatiaľ beží len doma.
- **Všeobecná, nie rodinne špecifická.** Do aplikácie nepatria parsery a importy
  šité na mieru jednej domácnosti; jednorazové migrácie robí Claude cez MCP.

## 2. Rozhodnutia

| Dátum | Rozhodnutie | Dôvod |
|---|---|---|
| 2026-12-13 | Backend **Python (FastAPI)**, frontend **TypeScript** zostavený do statických súborov | Menší strom závislostí na serveri (menšie riziko útokov cez balíčky), Pydantic validácia, OpenAPI → typovaný klient; na serveri nebeží Node |
| 2026-12-13 | Claude pristupuje cez **vlastný MCP server** v aplikácii, pripojený ako **custom connector v claude.ai** | Funguje aj v mobilnej aplikácii Claude; dáta ostávajú na serveri |
| 2026-12-13 | Server je dostupný cez **Cloudflare Tunnel** | Bez otvárania portov; MCP endpoint musí byť dostupný pre servery Anthropic |
| 2026-12-13 | Import priamo v aplikácii cez Claude API **zatiaľ nie** | Náklady a zložitosť; fronta fotiek je pripravená na neskoršie doplnenie |
| 2026-12-13 | Zmeny z MCP (pridanie, úprava, vymazanie, presun) idú **cez schválenie** | Kontrola nad obsahom knižnice |
| 2026-12-13 | Zmeny od členov v UI sa **uplatnia hneď**, ale sú v histórii s možnosťou vrátenia | Pohodlie pri bežnej práci |
| 2026-12-13 | Schvaľuje rola **Správca**; hromadné označenie a schválenie | |
| 2026-12-13 | Spracovanie fotiek polic spúšťa používateľ **ručne jednou vetou** v claude.ai | Bez nákladov navyše; dá sa neskôr automatizovať |
| 2026-12-13 | Zdroje údajov o knihách: **Google Books, Open Library, Obálky knih**; knižničné katalógy neskôr | Najlepšie bezplatné pokrytie vrátane CZ/SK |
| 2026-12-14 | Model **Dielo → Vydanie → Exemplár** | Jedna kniha v papieri, e-knihe aj audioknihe; čítanie sa viaže na dielo |
| 2026-12-14 | Uložené filtre sa volajú **Pohľady** | Nepletie sa so Zoznamami ani Policami |
| 2026-12-14 | Jazyky rozhrania **SK (predvolený), EN, DE, ES** | |
| 2026-12-14 | Lokálne účty; **prihlásenie cez Google neskôr**; SMTP konfigurovateľné, voliteľné | |
| 2026-12-14 | Požičiavatelia sú **kontakty**, nie používatelia | |
| 2026-12-14 | Offline režim **netreba** | |
| 2026-12-14 | Server **x86_64**; zálohy na **iný disk alebo NAS** (pripojený adresár) | |
| 2026-12-14 | **GitHub Actions** na testy a zostavenie obrazu do GitHub Container Registry | |
| 2026-12-14 | Etapa 1 = evidencia a všetko okolo; **etapa 2 = e-knihy, audioknihy, čítačka, prehrávač, drop-in** | Najväčší samostatný celok ide neskôr; dátový model je pripravený hneď |
| 2026-12-14 | Jednorazové importy existujúcich rodinných dát **cez MCP, nie kódom v aplikácii** | Aplikácia ostáva všeobecná |
| 2026-12-14 | **Changelog v štyroch jazykoch** (SK, EN, DE, ES) – `changelog/<jazyk>.md` | Zobrazuje sa v aplikácii v jazyku používateľa; test kontroluje, že všetky jazyky majú rovnaké verzie |
| 2026-12-14 | Dizajn z Google Stitch: dizajnový systém „Forget-Me-Not“ (Fraunces + Nunito Sans, pastelová modrá) | Podklady v `docs/design/` |
| 2026-12-14 | Frontend na **SvelteKit 3 / Svelte 5 / Vite 8**, ikony **Lucide**, písma priamo v aplikácii (bez CDN) | Aktuálne verzie bez známych zraniteľností; žiadne požiadavky na cudzie servery |
| 2026-12-14 | Prehliadanie cez jeden endpoint `/browse` – filtrovanie, triedenie a stránkovanie na serveri; hľadanie bez diakritiky (od M3 cez FTS5) | Plynulé aj pri desiatkach tisíc kníh |
| 2026-12-14 | Náhľady obálok z externých zdrojov idú **cez server** (prekódované do WebP) | Prísne CSP nepovolí obrázky z cudzích domén; prehliadač nekontaktuje tretie strany |
| 2026-12-14 | CSP pre SPA s **hashmi inline skriptov** (bez `unsafe-inline` pre skripty) | |
| 2026-12-14 | Rozhranie **tyká** (SK „ty“, DE „du“, ES „tú“) | Domáca aplikácia; jednotný tón |
| 2026-12-14 | Fulltext **SQLite FTS5** (`works_fts`) s textom bez diakritiky, aktualizovaný automaticky pri každom zápise; pri štarte sa skontroluje a v prípade potreby prestavia | Rýchle hľadanie aj pri desiatkach tisíc kníh bez ďalšej služby |
| 2026-12-14 | **Filter = strom** (JSON): skupiny `and`/`or`, ľubovoľný uzol `negate`; podmienka platí pri zhode s ktoroukoľvek hodnotou, prázdne hodnoty = „vyplnené“; max. hĺbka 5, 100 podmienok | Jeden model pre knižnicu, pohľady a neskôr kalendár, štatistiky aj export |
| 2026-12-14 | Rýchle filtre v URL a „Ďalšie filtre“ sa pre API a pohľady **skladajú do jedného stromu**; pri otvorení pohľadu sa strom znovu rozloží na rýchle filtre | Zdieľateľné odkazy, pohľady sa dajú upravovať rovnako ako ručné filtre |
| 2026-12-14 | **Osobné záznamy** (osobné zoznamy a pohľady): vidí ich len autor – aj v histórii; zapisovať do vlastných môže aj čitateľ, spoločné vyžadujú editora | Súkromie v rámci domácnosti |
| 2026-12-14 | Zoznam ukladá diela **s poradím** ako súčasť zoznamu (jedna zmena v histórii) | Vrátenie zmeny vráti celé poradie |
| 2026-12-14 | **Hromadné úpravy** sú jedna operácia v histórii – dajú sa vrátiť naraz | |
| 2026-12-14 | Nepresný dátum čítania sa ukladá ako **prvý deň mesiaca/roka + presnosť** (`day`/`month`/`year`/`unknown`) | Jednoduché triedenie a porovnávanie; zobrazenie podľa presnosti |
| 2026-12-14 | Rozčítané čítanie trvá „do dnes“ – v kalendári, časovej osi aj filtroch | Prirodzené pre prebiehajúce čítanie |
| 2026-12-14 | Exemplár môže mať **najviac jednu otvorenú výpožičku**; dátumy výpožičky nesmú byť pred dňom požičania | Konzistentný stav „kde je kniha“ |
| 2026-12-14 | Zápis čítaní a výpožičiek vyžaduje rolu **editor** (čitateľ len prezerá) | Rovnaké pravidlá ako katalóg |
| 2026-12-14 | **iCal odber**: jeden tajný odkaz na používateľa a knižnicu, v DB len hash; pri každom stiahnutí sa overí členstvo; nový odkaz zruší starý. Obsah: dočítané čítania s presným dňom za posledné 3 roky a termíny otvorených výpožičiek | Kalendárové aplikácie nevedia posielať prihlásenie; odkaz sa dá kedykoľvek zneplatniť |
| 2026-12-14 | **Pripomienky** výpožičiek sa počítajú pri zobrazení (7 dní pred termínom a po ňom), bez uložených notifikácií; e-mailom až s notifikáciami v M8 | Žiadna fronta úloh navyše |
| 2026-12-14 | Filtre podľa čítania: `read_status`, `read_by`, `reading_by`, `reader` (osoby) a `rating` (rozsah) v strome filtra; rýchly filter „Čítanie“ v URL (`rs`, `rp`) | Rovnaký strom pre knižnicu, pohľady aj kalendár |
| 2026-12-14 | MCP server cez oficiálne **MCP Python SDK 2.x** (Streamable HTTP v bezstavovom režime s JSON odpoveďami) na `/mcp`, OAuth endpointy (`/register`, `/authorize`, `/token`, `/revoke`, metadata v `/.well-known/…`) zo SDK s vlastným poskytovateľom nad DB | Štandard, ktorý claude.ai podporuje; menej vlastného kódu v citlivej časti |
| 2026-12-14 | MCP je zapnuté, len ak `POLICA_PUBLIC_URL` používa **https** (výnimka localhost); povolený je len host a pôvod z verejnej adresy | OAuth bez HTTPS nie je bezpečný; ochrana proti DNS rebinding |
| 2026-12-14 | **Pripojenie (grant) = aplikácia + používateľ + knižnica**; rozsahy `library:read` (vždy) a `library:propose` (len pri role aspoň editor). Navrhovať môže editor, schvaľuje správca/vlastník | Prístup sa dá obmedziť na jednu knižnicu a odvolať samostatne |
| 2026-12-14 | Prístupový token 60 min, obnovovací 30 dní s **rotáciou**; v DB len hashe; odvolanie tokenu odvolá celé pripojenie; pri každom volaní sa overí členstvo v knižnici; limit 120 volaní za minútu na pripojenie | Uniknutý token má krátku platnosť; odchodom z knižnice prístup končí |
| 2026-12-14 | Registrácia klientov (DCR) otvorená, max. 1 000 klientov; každý klient dostane naše rozsahy | claude.ai sa registruje sám; prístup aj tak vyžaduje prihlásenie a súhlas používateľa |
| 2026-12-14 | Návrhy: dočasné odkazy `$ref:<meno>` v rámci sady, **skúšobné uplatnenie** (savepoint, vždy vrátené) pri navrhnutí, kontrola verzie (`stale`), idempotencia cez kľúč volania; max. 100 zmien na volanie a 1 000 v sade | Chyby sa ukážu hneď Claudovi, nie až správcovi |
| 2026-12-14 | Schválenie viacerých zmien = **jedna skupina v histórii** so zdrojom `mcp` (vrátiteľná naraz); zmenený záznam → konflikt, schváliť sa dá „aj tak“ (force) alebo s úpravou; zmena so závislosťou vyžaduje schválenie závislosti (UI ju vyberie automaticky) | Rovnaký model ako hromadné úpravy |
| 2026-12-14 | Návrh starší ako 30 dní sa označí, po 90 dňoch (`POLICA_PROPOSAL_EXPIRE_DAYS`) expiruje | |
| 2026-12-14 | Odložené z M5: nástroje a prompt pre **fotky polic** (M6), `get_statistics` (M8), poznámky v návrhoch (M7), filter zoznamu sád a klávesové skratky na schvaľovanie (M9) | Závisia od neskorších častí |
| 2026-12-14 | Narovnanie fotiek cez **Pillow** (perspektívna transformácia, koeficienty z 4 bodov), vyváženie farieb „gray world“ + automatický kontrast; **bez OpenCV** a bez automatickej detekcie rohov – rohy posunie používateľ | Žiadna veľká natívna závislosť; ručné rohy sú spoľahlivejšie ako detekcia hrán pri plných regáloch |
| 2026-12-14 | Fotky polic: druh médií `shelf` (4000 / 1600 / 400 px), originál sa uchová. Fotka patrí regálu (voliteľne jednej polici); ako fotka regála sa zobrazuje najnovšia fotka celého regála. Fotky idú do koša spolu s regálom | |
| 2026-12-14 | **Rámček chrbta** sa ukladá na exemplári (`spine_box`) ako zlomky celej fotky; Claude ho môže zadať voči výrezu police (`shelf_id`) – pri zápise sa prepočíta. Výrez police dostane Claude s okrajom 2 % | Claude číta úzky výrez presnejšie; uložené súradnice sú jednotné |
| 2026-12-14 | MCP: `list_shelf_photos`, `get_shelf_photo` (obrázok max. 1568 px, JPEG), `set_shelf_photo_status` (jediný priamy zápis cez MCP) a prompt `process_shelf_photos` | |
| 2026-12-14 | Na mobile je **zoomovanie vypnuté** (viewport `maximum-scale=1, user-scalable=no`, bez dvojklepnutia), polia formulárov majú na dotykových zariadeniach 16 px | Na želanie vlastníka: aplikácia sa správa ako natívna a pri ťuknutí do poľa sa nezväčší. Odchýlka od WCAG 1.4.4 (zväčšenie textu ostáva cez nastavenia písma v systéme); Safari na iPhone zväčšenie prstami povolí vždy |
| 2026-12-14 | **Šetrenie minút GitHub Actions**: CI beží pri pull requeste, pushi do `main` a ručne (nie pri každom pushi do pracovnej vetvy), nie pri zmenách len v dokumentácii; audit závislostí a sken tajomstiev v jednom jobe; Dependabot mesačne. Runtime image dostáva bezpečnostné aktualizácie Debianu a nemá pip | Súkromný repozitár má obmedzené minúty; kontroly sa pred pushom spúšťajú lokálne |
| 2026-12-14 | **Obálky knih predvolene vypnuté** (`POLICA_OBALKY_KNIH_ENABLED`); zapnúť len s IP adresou registrovanou v Obálkach knih. Keď sú zapnuté: /api/books s parametrom `multi`, pri hľadaní podľa názvu jedna dávka pre výsledky s ISBN; prázdny priehľadný obrázok sa neponúkne ako obálka | API aj obrázky obálok vydávajú len registrovaným knižniciam (IP adresa alebo adresa katalógu); ostatní dostanú 404 |
| 2026-12-14 | **Poznámky** (`Note`): druh poznámka / citát / zvýraznenie, dielo (+ voliteľne vydanie), strana ako text („72“, „xii“), osoba, štítky, prílohy = fotky strán s výrezom (zlomky). Pridať môže každý člen vrátane čitateľa ako **súkromnú** (vidí ju len autor); spoločnú pridá editor a vyššie. S dielom idú do koša | Citáty si zapisuje aj čitateľ; súkromné poznámky ostanú súkromné aj pred správcom |
| 2026-12-14 | **OCR: Tesseract** ako podproces s pevnými argumentmi (obrázok cez stdin, text cez stdout), jazyky len zo zoznamu (sk, cs, en, de, es), max. 2 naraz, limit 60 s; text sa upraví (spojenie riadkov a rozdelených slov). Beží synchrónne pri žiadosti, nie cez frontu úloh. Ak Tesseract chýba, prepis sa v UI nezobrazí | Odsek trvá pár sekúnd; používateľ čaká na výsledok pri úprave citátu |
| 2026-12-14 | Fotky strán: druh médií `page` (3000 / 1600 / 400 px, WebP kvalita 90), nahrať môže aj čitateľ | Text musí ostať čitateľný pre OCR aj pre človeka |
| 2026-12-14 | Hľadanie v poznámkach cez `LIKE` nad zloženým textom bez diakritiky (`search_key`), nie FTS5; export **Markdown** zoskupený podľa diel. MCP: `list_notes`, poznámky v `get_work` a v návrhoch (len spoločné, súkromné sa navrhnúť nedajú) | Poznámok je rádovo menej ako kníh; Markdown sa dá otvoriť kdekoľvek |
| 2026-12-14 | **Štatistiky** počíta server (SQL agregácie pre knižnicu, čítania v Pythone kvôli presnosti dátumov: čítanie známe len rokom sa počíta do roka, nie do mesiaca); rovnaký filter ako knižnica; MCP `get_statistics`. Grafy sú **vlastné SVG komponenty** (stĺpce, pruhy, popis pri prejdení, tabuľka) namiesto LayerChart; farby radov sú tokeny `--c-chart-1…8` overené pre farbosleposť; farba patrí osobe, nie poradiu | Žiadna nová závislosť pre pár jednoduchých grafov |
| 2026-12-14 | **Export vybraných kníh**: CSV (UTF-8 s BOM, voliteľné stĺpce, bodkočiarka s desatinnou čiarkou alebo čiarka, bunky začínajúce `= + - @` dostanú apostrof proti vkladaniu vzorcov) a **PDF cez tlačovú stránku v prehliadači** (zoznam alebo katalóg s obálkami, najviac 5 000 kníh) namiesto WeasyPrint; tlač vždy vo svetlom vzhľade, tlačiť sa dajú aj štatistiky | WeasyPrint by pridal veľké natívne závislosti do obrazu; prehliadač vie „Uložiť ako PDF“ všade |
| 2026-12-14 | **Zálohy**: jeden ZIP (manifest, snímka SQLite cez online backup, `media/`, voliteľne `library/`) – čitateľný bez aplikácie; plánovač v procese aplikácie (asyncio, denne o `POLICA_BACKUP_TIME` v `POLICA_TIMEZONE`, po štarte dobehne zmeškanú); po každej automatickej zálohe overenie (CRC všetkých súborov, kontrolný súčet a `PRAGMA integrity_check` databázy rozbalenej do dočasného adresára) a rotácia 7/4/12; ručné zálohy sa automaticky nemažú, kópie pred migráciou sa držia posledných 5; stav (posledný úspech, chyba, overenia) v `/data/backup-status.json`, aby bol dostupný aj pri nepripojenom cieli; obnova je zdokumentovaný ručný postup (nie tlačidlo v aplikácii) | Bez novej závislosti a bez fronty úloh; obnova cez UI by prepisovala bežiacu databázu – ručný postup je bezpečnejší |
| 2026-12-14 | **Upozornenia** sa počítajú pri zobrazení naprieč knižnicami používateľa (výpožičky do 7 dní a po termíne – všetci členovia; návrhy – správca a vlastník; zlyhaná záloha alebo nedostupný cieľ – správca inštancie); v aplikácii sa neukladajú ani neoznačujú ako prečítané, zmiznú, keď sa vec vyrieši | Nič navyše na údržbu; rovnaké pravidlá ako doterajšie pripomienky |
| 2026-12-14 | **E-mail**: SMTP len z premenných prostredia (heslo zo súboru so secretom), nie z databázy ani UI – správca vidí stav a pošle skúšobný e-mail; denný súhrn o `POLICA_NOTIFY_TIME` s položkami, ktoré ešte neodišli (kľúče v `notifications_sent`, výpožička raz pred termínom a raz po ňom), výpožičky e-mailom len editorom a vyšším; zlyhaná záloha ide správcom hneď; pozvánka s e-mailom sa pošle automaticky; používateľ môže e-maily vypnúť | Heslo nikdy v DB ani v API; bez fronty úloh |
| 2026-12-14 | **Migrácie bežia s vypnutými cudzími kľúčmi** a končia `PRAGMA foreign_key_check`; stĺpec s predvolenou hodnotou sa pridáva obyčajným `ADD COLUMN`, nie v batch režime | SQLite pri úprave tabuľku prebuduje (DROP + RENAME) a so zapnutými kľúčmi by `ON DELETE CASCADE` zmazal závislé riadky (členstvá, relácie…); zachytené pri vývoji, test `test_migrations.py` |
| 2026-12-14 | **Kompletný export/import**: ZIP formátu `polica-library` v1 (JSON + CSV + obrázky); import len ako nová knižnica, záznamy cez servisnú vrstvu v poradí závislostí, odkazy sa premapujú, záznam s chybou sa preskočí a nahlási; osoba exportujúceho sa zlúči s osobou importujúceho; limit nahrávania `POLICA_IMPORT_MAX_MB` (predvolene 2 048 MB, Cloudflare Tunnel však prepustí najviac 100 MB – väčší export treba importovať priamo cez LAN) | Jedna cesta zápisu, nič sa neprepisuje; import do existujúcej knižnice by vyžadoval zlučovanie a riešenie konfliktov |
| 2026-12-14 | **CSV import** je bezstavový: súbor sa posiela pri náhľade, kontrole aj importe (najviac 20 MB a 20 000 riadkov); duplicita = rovnaké ISBN alebo rovnaký názov a autor (bez diakritiky); neplatné hodnoty (ISBN, jazyk, strany, dátum) sa vynechajú, nie sú chybou; neznáma polica nechá exemplár bez miesta; chyby riadkov ako kód + polia, nie surové hlásenia | Bez dočasných súborov na serveri; import nepadne na drobnostiach |
| 2026-12-14 | **Rozloženie na širokých monitoroch**: zbierky (knižnica, zoznamy, želania, výpožičky, poznámky, mapa, štatistiky, čítanie) vyplnia celú šírku (mriežky `auto-fill`); formuláre a texty (pridanie, nastavenia, história, návrhy, kôš) ostávajú úzke a zarovnané vľavo; detail knihy od 112rem dostane stĺpec s poznámkami; `scrollbar-gutter: stable`, vyhradené miesto pre počet a filtre, kostra namiesto spinnera | Majiteľ chce využiť veľké monitory bez skákania rozhrania; dlhé riadky textu sa zle čítajú |
| 2026-12-14 | **Výber kníh**: Ctrl/Cmd+klik a krúžok pod obálkou prepínajú, Shift+klik vyberie rozsah, dlhé podržanie na dotykovej obrazovke začne výber, kým je niečo vybrané, obyčajný klik vyberá; „Vybrať všetko“ (Ctrl+A) berie všetky knihy filtra cez `GET /browse/ids` (najviac `MAX_WORKS` = 10 000, toľko zvládne jedna hromadná úprava); Esc výber zruší; panel hromadných úprav pláva dole | Vzor zo správcov súborov; krúžky neprekrývajú obálku; výber nepohne stránkou |
| 2026-12-14 | **Stĺpce tabuľky** z rovnakých údajov ako CSV export (`browse?details=true` len keď je zapnutý taký stĺpec); výber stĺpcov v `localStorage` a v uložených pohľadoch | Jeden zdroj údajov, bez záťaže pri bežnom prehliadaní |
| 2026-12-14 | **Sústredné zaoblenia**: vnútorný polomer = vonkajší − odsadenie (menu 12 − 4 → `rounded-inset` 8 px, prepínač a plávajúci panel `rounded-full`); spoločné utility `menu`/`menu-item` a komponent `Segmented` | Nesediace polomery (pripomienka majiteľa k prepínaču v štatistikách) |
| 2026-12-14 | **Čítačka čiarových kódov na iPhone**: `BarcodeDetector` prehliadača sa použije (Android), no keď ~2 s nič nenájde, pridá sa ZXing; kde prehliadač `BarcodeDetector` nemá (Safari na iPhone), číta ZXing hneď. ZXing v čistom JavaScripte (`@zxing/library`, Apache-2.0, načíta sa až pri skenovaní zo servera Polica), nie vo WebAssembly: `zxing-wasm` na iPhone nečítal ani živé video, ani fotky, kým čistý JavaScript tam spoľahlivo funguje; CSP preto nepotrebuje `'wasm-unsafe-eval'`. Kamera beží v predvolenom rozlíšení telefónu. Tlačidlo „Odfotiť čiarový kód“ (fotoaparát telefónu zaostrí zblízka) číta kód z fotky aj otočenej. Načítaný kód sa potvrdí zeleným rámčekom s ISBN a krátkym tónom z Web Audio (bez zvukového súboru; zvuk sa dá vypnúť, voľba sa pamätá v prehliadači; na iPhone sa zvuk pripraví ťuknutím na „Skenovať“) | Skenovanie je hlavná akcia na mobile; overený prístup namiesto vlastného dekodéra; nič sa nenačítava z CDN |
| 2026-12-14 | **Obálka z fotky**: nahrávanie médií berie voliteľné `corners` (4 rohy ako podiel obrázka) a obálku vyreže a narovná na serveri (rovnaká perspektívna transformácia ako pri fotkách polic); fotka z mobilu sa pred odoslaním zmenší na 2 400 px; obrázok sa dá aj pretiahnuť alebo vložiť (Ctrl+V); `AddBook.cover_id` prednostne pred `cover_url`. **Pridanie podľa obálky**: OCR (Tesseract, sk/cs/en/de) prečíta text obálky a predvyplní vyhľadávanie | Knihy bez ISBN (staršie) sa dajú pridať rýchlo; obálka je skutočná podoba nášho exemplára |
| 2026-12-14 | **Prechody stránok**: View Transitions API, len pri zmene cesty (nie filtrov), obsah sa prelína 120/220 ms, hlavička a bočný panel stoja; pri „obmedziť pohyb“ bez animácie | Plynulé, prirodzené animácie bez knižnice |
| 2026-12-15 | **Filtre a skratky v návrhoch**: zoznam sád sa filtruje podľa typu záznamu, zdroja (MCP klient) a istoty (všetky zmeny ≥ 90 % / niektorá pod 90 % alebo bez istoty); filtre sú v adrese. V sade klávesy J/K (presun), X (označiť), A (schváliť so závislosťami), R (zamietnuť), E (upraviť a schváliť); po rozhodnutí sa prejde na ďalšiu čakajúcu zmenu. Oznámenia sa zobrazujú nad plávajúcim panelom akcií | Rýchle vybavovanie veľkých sád (fotky polic); nič sa neprekrýva |
| 2026-12-15 | **Výkon a dlhé importy**: test výkonu s vygenerovanou knižnicou 20 000 kníh a 2 000 čítaní (`pytest -m perf -s`, mimo bežných testov) s limitmi pre prehliadanie, výbery autora a žánru, štatistiky a miesta; import CSV a import knižnice posielajú priebeh cez Server-Sent Events (`Accept: text/event-stream`, práca v samostatnom vlákne s vlastnou reláciou, udržiavací komentár každých 10 s), bez toho ich Cloudflare Tunnel po 100 s preruší; index vyhľadávania sa prepočíta až pri vonkajšom commite (nie pri každom savepointe) | Veľké knižnice ostávajú rýchle; import 20 000 kníh nespadne na časovom limite proxy |
| 2026-12-15 | **Oznámenie o novej verzii**: SvelteKit porovná zostavu otvorenej stránky s `/_app/version.json` na serveri (pri návrate na kartu a každých 5 minút); keď sa líšia, ukáže sa oznámenie s číslom verzie z `/api/v1/version`, tlačidlom „Obnoviť“ (načíta stránku znova) a „Neskôr“. `version.json` sa vždy overuje na serveri (`Cache-Control: no-cache`). Nič sa neposiela mimo server; o nových vydaniach na GitHube aplikácia nevie | Po aktualizácii kontajnera otvorené karty nezostanú na starej verzii; bez telemetrie a odchádzajúcich požiadaviek |
| 2026-12-15 | **Aktualizácia nástrojov a závislostí**: Python 3.15 (obraz `python:3.15-slim-trixie`, Debian 13), Node 26 LTS na zostavenie (obraz `node:26-trixie-slim`, CI; minimum Node 24 kvôli ZXing 0.23), uv 0.13, všetky balíčky Python a npm na najnovšie verzie. TypeScript ostáva na 6.0, lebo svelte-check podporuje TypeScript 7 až od 7.1. Kód používa syntax Pythonu 3.14+ (odložené anotácie, `except A, B:`). E2E testy vedia použiť iný Chromium cez `POLICA_E2E_CHROMIUM` | Aktuálne opravy a podpora; Node beží len pri zostavení, nie na serveri |
| 2026-12-15 | **Obálky knih – hodnotenia, anotácie, obsahy**: vydanie má `community_rating` (0–5), `community_rating_count`, `community_rating_source`, `toc_text` a `toc_url`; hodnotenie čitateľov sa zobrazuje oddelene od hodnotení domácnosti (nezábudky), dá sa podľa neho triediť a je stĺpcom tabuľky a CSV (berie sa vydanie s najviac hodnoteniami). Text obsahu je v indexe FTS5 ako stĺpec `contents` s váhou 0,2. Anotácia z Obálok knih má prednosť pred Google Books a Open Library. Hromadné doplnenie (`services/enrich.py`, `POST …/enrich/obalky-knih`, pre vybrané diela alebo celú knižnicu, po 10 ISBN, priebeh cez SSE) nikdy neprepíše vyplnené polia (obálka, popis, obsah), hodnotenie len obnoví, odkaz na stránku knihy a odkazy do ďalších katalógov (`ext_link`, len https) pridá k odkazom diela; priemer hodnotenia sa počíta zo súčtu hodnotení 0–100 (`rating_sum / rating_count / 20`), lebo `rating_avg5` je zaokrúhlený na desatiny; celý beh je jedna skupina v histórii, ktorú možno vrátiť. Vyžaduje rolu editor | Viac údajov o knihách bez ručného prepisovania; vlastné úpravy ostanú nedotknuté |
| 2026-12-17 | **Detail knihy so záložkami a listovaním** (inšpirované BookOrbitom, kód neprevzatý – AGPL s doplnkovými podmienkami): záložky Prehľad, Čítania, Poznámky, Vydania a exempláre, aktívna v parametri `tab`; šípky a klávesy ← → idú po knihách v poradí zoznamu, z ktorého bola kniha otvorená (dopyt a pozícia v `sessionStorage`, susedia sa dotiahnu z `browse` s `limit=3`; keď sa zoznam medzitým zmení, šípky sa skryjú), listovanie nahrádza záznam v histórii, takže Späť vedie do knižnice; v prehľade riadky Ďalšie zo série a Ďalšie od autora | Prehľadnejší detail, rýchle prechádzanie kníh |
| 2026-12-17 | **Integrácie v UI** pre správcu inštancie: Obálky knih, Google Books (kľúč), Open Library (kontakt) sa nastavia v Správe servera, tabuľka `instance_settings`. Premenné prostredia majú prednosť (pole sa v UI zamkne ako „nastavené na serveri“). Kľúče sa ukladajú šifrované (AES-GCM, kľúč `/data/config/secret.key` 0600, vytvorí sa pri prvom použití; zálohy ho neobsahujú, po obnove na inom serveri treba kľúč zadať znova alebo preniesť súbor), späť sa vracajú len posledné 4 znaky. Zmena prebuduje službu katalógov hneď. Tlačidlo „Vyskúšať spojenie“ hľadá známu knihu. **SMTP ostáva celé v konfigurácii**. Nová priama závislosť `cryptography` (už bola v zámku cez MCP) | Kľúče bez úpravy compose a reštartu, a pritom nie v čitateľnej podobe v databáze ani v zálohách |
| 2026-12-17 | **Návrh: kníhkupectvá a čítačka PocketBook** (len návrh, oddiel 18.1): kníhkupectvá cez odkazy na vyhľadávanie podľa ISBN (bez sťahovania stránok) a neskôr cez oficiálne partnerské XML feedy, nákupy do knižnice cez Clauda (MCP návrhy z potvrdení objednávok) alebo všeobecný CSV import; na čítačku cez katalóg OPDS s tokenom a „Poslať na čítačku“ e-mailom (Send-to-PocketBook, funguje aj pre Kindle), spätne pozícia cez synchronizačný server kompatibilný s KOReaderom. Zamietnuté: scraping obchodov, ukladanie hesiel k obchodom a k PocketBook Cloud, neoficiálne API | Pohodlný presun kníh na čítačku a prepojenie s obchodmi bez krehkých a právne neistých riešení |
| 2026-12-17 | **Okamžité listovanie knihami**: prehliadač drží v pamäti okno 60 id zoznamu (posúva sa vopred) a načíta vopred detail troch kníh v smere listovania a jednej za sebou (aj s obálkou); detail z pamäte sa ukáže bez požiadavky, platí 60 s, úprava knihy ho zahodí a pri odchode z detailu sa zahodí celá pamäť. Koreňové rozloženie po prihlásení nesleduje adresu (inak by každý prechod znova načítal knižnice), prelínanie obsahu je len medzi rôznymi obrazovkami | Šípky prepínajú knihy okamžite aj cez Cloudflare tunel |
| 2026-12-22 | **Rozloženie obrazoviek**: v spodnej lište je „Pridať“ (skenovanie, názov/ISBN, obálka, celá polica, ručne) namiesto „Skenovať“; prepínač knižnice je v menu účtu; jednoriadkové hlavičky, menu „…“ a filtre v paneli na mobile | Miesto patrí tomu, čo sa používa denne; knižnica sa mení zriedka a skenovanie je len jeden zo spôsobov pridania |
| 2026-12-22 | **M10 – M12 pred zvyškom M9** (rozhodnutie vlastníka). Vydanie 1.0 (prístupnosť, kontrola prekladov, bezpečnostný audit, dokumentácia) nasleduje po nich |
| 2026-12-22 | **Súbory (M10)**: istá zhoda (ISBN, alebo rovnaký názov a autor) sa pridá sama, ostatné čaká „na kontrolu“; automatika sa dá v knižnici vypnúť. Jeden import je jedna vratná operácia v histórii. Nahráva sa po 8 MB častiach (Cloudflare povolí najviac 100 MB na požiadavku) a po výpadku pokračuje. Cesta k súboru sa neukladá do histórie, súbory sa po zmene názvu či autora samy premenujú; cudzie súbory v priečinku ostávajú nedotknuté |
| 2026-12-22 | **Drop-in patrí jednej knižnici**, ktorú vyberie správca servera (predvolene jeho najstaršia); ostatné knižnice nahrávajú v aplikácii. Prvá knižnica má súbory priamo v `/library`, ďalšie vo vlastnom priečinku |
| 2026-12-22 | **Čítanie súborov**: EPUB, MP3 a M4B číta vlastný kód nad štandardnou knižnicou (mutagen je GPL), PDF knižnica pypdfium2 (Apache/BSD) v oddelenom procese s limitom pamäte a času. Súbory s DRM a podozrivé archívy sa odmietnu |
| 2026-12-22 | Čítačka: EPUB kreslí **foliate-js** (MIT), PDF **pdf.js** (Apache 2.0). Vlastné zalamovanie EPUB a kreslenie PDF by bolo na mesiace práce. Obe knižnice sa načítajú až pri otvorení knihy. Skripty v knihe blokuje CSP a kapitoly sa ešte čistia; pre knihu CSP povoľuje len `blob:` rámce, štýly a písma. WebAssembly ostáva zakázaný, pdf.js používa náhradu v JavaScripte. |
| 2026-12-22 | Miesto v knihe patrí používateľovi a súboru, nie knižnici: ukladá sa bez histórie a bez verzie, percentá sa premietajú do otvoreného čítania. Prvý skutočný pokrok (1 %) zapíše nové čítanie, ak kniha žiadne nemá; zahodené čítanie sa znova nezapíše. |
| 2026-12-22 | Zvýraznenie v čítačke je bežná poznámka druhu `highlight` s miestom v súbore a farbou; predvolene súkromná. Záložky sú osobné a mimo histórie. |
| 2026-12-22 | Prehrávač je jeden pre celú appku (`<audio>` bez knižnice) a hrá ďalej pri prechode medzi stránkami. Audiokniha z viacerých súborov má jedno miesto (súbor + sekundy), percentá počíta server z dĺžok častí. Na iPhone sú na zamknutej obrazovke skoky namiesto kapitol, lebo oboje naraz nezobrazí. |
| 2026-12-22 | **Žánre**: pevný zoznam 43 kódov (`genres.py`, preklady v appke), dielo ich má niekoľko (`work_genres`); voľné témy ostávajú v `subjects`. Témy z katalógov sa na žánre prevádzajú pravidlami, pôvodné neznáme texty ostanú témami. Hromadné doplnenie nič neprepisuje a dá sa vrátiť; zvyšok navrhuje Claude (prompt „Assign genres“) | Filter podľa žánru je použiteľný len s jednotným zoznamom; voľné témy z katalógov sú v rôznych jazykoch a podrobnosti |
| 2026-12-22 | **Bezpečnostný audit pred zverejnením**: jednorazový kód na prvý účet (v logu), limit veľkosti požiadaviek pred ich spracovaním a nahrávanie len po prihlásení, adresa návštevníka z hlavičky proxy len po zapnutí (`POLICA_CLIENT_IP_HEADER`), osobné poznámky sa cez návrhy nedajú čítať ani meniť, rozpočet pamäte pri importe knižnice, OAuth len na `https` alebo vlastný počítač, opakované použitie obnovovacieho tokenu ukončí pripojenie, základné obrazy pripnuté podľa odtlačku, CodeQL | Nálezy auditu; každý má regresný test v `test_security.py` |
| 2026-12-22 | **Zverejnenie**: licencia MIT, verejný repozitár, obraz na ghcr.io, web a dokumentácia na GitHub Pages (en, sk, de, es) so snímkami z vymyslených údajov. Predvolený port 8080 (`POLICA_PORT`). Cookies len cez HTTPS sa zapnú podľa `POLICA_PUBLIC_URL` | Nech sa Polica šíri a poslúži aj iným |
| 2026-12-22 | Povolený server **obalky.cvtisr.sk** (CVTI SR, slovenský partner Obálok knih): súbory slovenských kníh sú na ňom. Hľadanie podľa názvu preberá z Obálok knih všetky údaje, nielen obálku. | Bez neho slovenské knihy nemali obálku ani naskenovaný obsah |
| 2026-12-22 | **Skenovanie za sebou**: po načítaní kódu kameru vystrieda karta knihy (obálka, základné údaje, polica) s tlačidlami „Zrušiť“ a „Pridať a skenovať ďalšiu“; celý formulár je pod „Upraviť údaje“. Kamera beží skrytá ďalej, zvolená polica ostáva. | Rýchle pridávanie mnohých kníh; opätovné spúšťanie kamery je na telefóne pomalé a môže znova pýtať povolenie |
| 2026-12-22 | **Vývojový obraz `:dev`**: vzniká z každého pushu do `main` bez čakania na testy v CI; vydania (`latest`, dátum) idú ďalej cez tag | Čakanie na CI a vydanie (spolu asi 7 minút) zdržovalo skúšanie zmien |
| 2026-12-22 | **Základné údaje z Obálok knih**: názov, autori, vydavateľ, rok a počet strán z `bib_*` a z citácie ČSN ISO 690 (`metadata/citation.py`), až keď ich nemá Google Books ani Open Library. | Časť slovenských kníh inde nie je, pridala sa len obálka bez názvu |

## 3. Architektúra a technológie

```
 Prehliadač (mobil / desktop)          Claude (claude.ai, mobilná app, Claude Code)
        │  HTTPS                                   │  HTTPS + OAuth
        ▼                                          ▼
 ┌──────────────────────── Cloudflare Tunnel ────────────────────────┐
 └───────────────────────────────┬───────────────────────────────────┘
                                 ▼
 ┌────────────────────── Docker kontajner „polica“ ──────────────────┐
 │  FastAPI (uvicorn)                                                │
 │   ├── /            statický frontend (SvelteKit build)            │
 │   ├── /api/v1      REST API (OpenAPI)                             │
 │   ├── /mcp         MCP server (Streamable HTTP)                   │
 │   ├── /oauth       autorizačný server pre MCP                     │
 │   └── /ics/...     kalendárové odbery (tajný token v URL)         │
 │                                                                   │
 │  Servisná vrstva  ← jediná cesta k zápisu dát (UI, MCP, importy)  │
 │  Úlohy na pozadí  (metadáta, obálky, náhľady, OCR, zálohy, …)     │
 │  SQLite (WAL) + FTS5                                              │
 └──────┬──────────────┬───────────────┬──────────────┬──────────────┘
        ▼              ▼               ▼              ▼
     /data          /library        /backups        /dropin       (adresáre mimo kontajnera)
```

### Backend

| Oblasť | Voľba | Poznámka |
|---|---|---|
| Jazyk | Python 3.15 | |
| Web framework | FastAPI + uvicorn | OpenAPI automaticky |
| Validácia | Pydantic v2 | Všetky vstupy API aj MCP |
| ORM a migrácie | SQLAlchemy 2 + Alembic | Žiadne ručné zmeny schémy |
| Databáza | SQLite (WAL) | Pripravené na PostgreSQL (žiadne SQLite-only konštrukcie mimo vyhľadávania) |
| Fulltext | SQLite FTS5, `unicode61 remove_diacritics` | „kniznica“ nájde „knižnica“ |
| MCP | oficiálne MCP Python SDK, Streamable HTTP | V tom istom procese ako API |
| Správa závislostí | `uv` s lockfile a hashmi | |
| Úlohy na pozadí | vlastná fronta v databáze + asyncio worker + plánovač | Bez Redis, jeden kontajner |
| Obrázky | Pillow | Náhľady WebP, narovnanie fotiek (perspektívna transformácia v Pillow) |
| OCR | Tesseract (slk, ces, eng, deu, spa) | Lokálne, zadarmo |
| PDF export | tlačová stránka v prehliadači („Uložiť ako PDF“) | Žiadna závislosť, rovnaký vzhľad ako aplikácia |
| E-mail | `smtplib` zo štandardnej knižnice (vo vlákne) | Len ak je nastavené SMTP; žiadna závislosť |
| Živé aktualizácie | Server-Sent Events | Počet návrhov, priebeh úloh |
| Etapa 2 | ebooklib/OPF parsing, mutagen, ffprobe | Metadáta súborov, kapitoly M4B |

### Frontend

| Oblasť | Voľba | Poznámka |
|---|---|---|
| Framework | SvelteKit (TypeScript), adapter-static (SPA) | Malé balíky, vstavané prechody a animácie |
| Štýly | Tailwind CSS + vlastné dizajnové tokeny | Tokeny z návrhu dizajnu |
| Komponenty | headless knižnica (Bits UI) + vlastné | Prístupnosť (klávesnica, ARIA) |
| API klient | generovaný z OpenAPI (openapi-typescript + openapi-fetch) | Typy zdieľané s backendom |
| Dlhé zoznamy | virtualizácia (TanStack Virtual) | |
| Preklady | Paraglide JS | Typovo bezpečné, SK/EN/DE/ES |
| Grafy | vlastné SVG komponenty | Bez závislosti (rozhodnutie M8) |
| Skenovanie ISBN | BarcodeDetector API, záloha ZXing (`@zxing/library`) | Bez kamery sa ISBN zadá ručne |
| Ikony | Lucide (`@lucide/svelte`) | Importujú sa jednotlivo |
| E2E testy | Playwright proti reálnemu backendu | Desktop aj mobil |
| Etapa 2 | foliate-js (EPUB), pdf.js (PDF), HTML5 audio + Media Session API | |

## 4. Doménový model

Všetky entity majú `id` (UUIDv7), `created_at`, `updated_at`, `version`
(optimistická kontrola súbežnosti) a – okrem globálnych – `library_id`.
Mazanie je mäkké (`deleted_at`) → kôš.

### 4.1 Ľudia a prístup

- **Používateľ** (User) – účet na prihlásenie. Globálny, môže byť vo viacerých
  knižniciach. Jazyk rozhrania, téma, časové pásmo.
- **Správca inštancie** – prvý vytvorený účet; spravuje systémové nastavenia
  (SMTP, API kľúče, zálohy, registrácie). Nie je to rola v knižnici.
- **Knižnica** (Library) – najvyšší objekt; napr. všetko v jednej domácnosti.
- **Členstvo** (Membership) – používateľ v knižnici s rolou:

  | Rola | Čítať | Zapisovať | Schvaľovať návrhy, spravovať členov a nastavenia |
  |---|---|---|---|
  | Vlastník | ✔ | ✔ | ✔ (+ zmazanie knižnice, prevod vlastníctva) |
  | Správca | ✔ | ✔ | ✔ |
  | Editor | ✔ | ✔ | – |
  | Čitateľ | ✔ | – | – |

- **Osoba** (Person) – človek v rámci knižnice, ku ktorému sa viažu čítania,
  výpožičky a želania. Druhy: `člen domácnosti` (môže, ale nemusí mať účet –
  napr. malé deti) a `kontakt` (komu požičiavame, od koho máme darček;
  aj inštitúcia, napr. mestská knižnica).

### 4.2 Katalóg

- **Dielo** (Work) – text ako taký: názov, pôvodný názov, podtitul, prispievatelia
  (autor, spoluautor, ilustrátor, prekladateľ – s rolou a poradím), séria a číslo
  dielu, žánre (z pevného zoznamu, viac naraz), témy (voľné štítky), cieľová skupina (deti, mládež, dospelí), pôvodný jazyk,
  rok prvého vydania, anotácia, externé odkazy a identifikátory (Open Library,
  Wikidata, ľubovoľné URL).
- **Vydanie** (Edition) – konkrétne vydanie: druh (tlačená kniha, e-kniha,
  audiokniha, časopis, komiks, iné tlačivo), ISBN-10/13, ďalšie identifikátory
  (ISSN, EAN), vydavateľ, rok, jazyk, prekladateľ, rozprávač (audio), počet strán
  alebo dĺžka, väzba, rozmery, obálka, zdroj údajov a čas stiahnutia.
  Vydanie môže obsahovať viac diel (súborné vydania, antológie) – väzba M:N.
- **Exemplár** (Item) – konkrétny kus, ktorý knižnica eviduje:
  - typ: fyzický / digitálny (súbor) ;
  - vzťah: vlastný, požičaný od niekoho, požičaný z knižnice, darovaný ďalej,
    predaný, stratený;
  - umiestnenie: polica + poradie na polici (+ voliteľne poloha na fotke);
  - **doplnkové údaje**: fyzický stav, podpis autora, venovanie (text, od koho),
    prvé vydanie, dátum a miesto nadobudnutia, cena a mena, odhadovaná hodnota,
    darček od (osoba), vlastné fotky, poznámka.
  - digitálny exemplár má **súbory** (cesta, formát, veľkosť, hash).
- **Séria** (Series) – názov, poradie diel; aplikácia ukáže chýbajúce diely.
- **Želanie** (Wish) – dielo/vydanie + osoba + typ (chcem čítať / chcem kúpiť)
  + priorita a poznámka.

### 4.3 Čítanie a výpožičky

- **Čítanie** (Reading) – jedno prečítanie diela:
  - účastníci (osoby) s rolou: číta / počúva / číta nahlas / spolu – pokrýva aj
    čítanie s deťmi;
  - čo sa čítalo (voliteľne konkrétne vydanie alebo exemplár – aj taký, ktorý
    knižnica nevlastní, napr. z mestskej knižnice);
  - stav: rozčítané / dočítané / nedočítané (odložené);
  - začiatok, koniec a **presnosť dátumu** (deň / mesiac / rok / neznáma) – staré
    záznamy často nemajú presný dátum;
  - priebeh: strana, percento, alebo pozícia (etapa 2: pozícia v e-knihe/audio);
  - hodnotenie 1–5 alebo bez hodnotenia, krátka recenzia.
- **Stav knihy pre osobu** sa odvodzuje: neprečítaná (žiadne čítanie), rozčítaná
  (otvorené čítanie), prečítaná (aspoň jedno dočítané). Opakované čítanie = nový
  záznam.
- **Výpožička** (Loan) – exemplár, smer (von / k nám), protistrana (osoba/kontakt),
  od, do kedy vrátiť, vrátené dňa, poznámka, pripomienky.

### 4.4 Organizácia

- **Zoznam** (List) – vlastné zoskupenie diel (voliteľne konkrétnych vydaní),
  zdieľaný v knižnici alebo osobný, s poradím.
- **Pohľad** (View) – uložený filter + triedenie + režim zobrazenia (karty /
  tabuľka) + vybrané stĺpce; osobný alebo zdieľaný.
- **Filter** – stromová štruktúra podmienok so skupinami `A` / `ALEBO` / `NIE`;
  rovnaký model používajú knižnica, kalendár, časová os, štatistiky aj export.

### 4.5 Poznámky

- **Poznámka** (Note) – typ: poznámka / citát / zvýraznenie; dielo (a voliteľne
  vydanie), osoba, text, strana alebo pozícia (etapa 2: pozícia v e-knihe),
  prílohy (fotky strán, výrezy), text rozpoznaný OCR, viditeľnosť (súkromná /
  pre knižnicu), štítky.

### 4.6 Priestor

- **Miestnosť → Regál → Polica.** Regál má rozmer (počet políc, šírky), fotky
  (originál, narovnaná verzia, transformácia) a pre každú policu jej oblasť na
  fotke. Exemplár má na polici poradie a voliteľne rámček chrbta na fotke.
- **Fotka police na spracovanie** (ShelfPhoto) – fotka regála alebo jednej police
  + originál, rohy a vyváženie + oblasti políc + stav (`none` nespracovaná /
  `queued` čaká na Clauda / `done` spracovaná / `problem`) + odkaz na sadu návrhov.
  Rámček chrbta je na exemplári (`spine_box`: fotka, x, y, šírka, výška ako zlomky).

### 4.7 Systém

- **Sada návrhov** a **návrh zmeny** – viď kapitola 7.
- **História zmien** – každá uplatnená zmena: kto, kedy, odkiaľ (UI, MCP, import),
  pred/po; umožňuje vrátenie.
- **Úloha na pozadí** (Job), **záloha** (Backup), **notifikácia**, **API tokeny
  a OAuth klienti**, **nastavenia** (knižnica, používateľ, systém).

## 5. Funkcie

Značky: **E1** = etapa 1, **E2** = etapa 2.

### 5.1 Knižnice, používatelia, prístup (E1)

- Registrácia/prihlásenie lokálnym účtom; prvý účet = správca inštancie;
  ďalšie registrácie len pozvánkou (zverejnenie neskôr konfigurovateľné).
- Vytvorenie knižnice, pozvanie členov odkazom (alebo e-mailom, ak je SMTP),
  roly podľa 4.1, prepínanie medzi knižnicami.
- Osoby domácnosti bez účtu (deti) a kontakty.
- Zmena hesla, odhlásenie zo všetkých zariadení, zoznam aktívnych relácií.
- Pripravené na: prihlásenie cez Google (OIDC), passkeys/dvojfaktor.

### 5.2 Pridávanie a katalóg (E1)

- **Skenovanie ISBN kamerou** (mobil) → údaje sa doplnia automaticky.
- Hľadanie podľa názvu/autora v externých zdrojoch → výber správneho vydania.
- Ručné pridanie a úprava všetkých polí.
- Pridanie z fotky police cez Claude (kapitola 8).
- **„Už to máme?“** – sken alebo hľadanie ukáže, či dielo máme, v akých
  formátoch a kde.
- Upozornenie na možné duplicity pri pridávaní.
- Série: poradie dielov, chýbajúce diely.
- Želania: chcem čítať / chcem kúpiť.
- Doplnkové údaje o exemplári (4.2), vlastné fotky exemplára.

### 5.3 Prehliadanie a vyhľadávanie (E1)

- **Karty** (obálky) aj **tabuľka** s výberom a poradím stĺpcov.
- Hlavné filtre na úvodnej obrazovke (formát, stav čítania, autor, žáner,
  miestnosť, zoznam); **„Ďalšie filtre“** otvorí kompletnú sadu nad všetkými
  poľami.
- Filter podľa zoznamov: predvolene **A** (vo všetkých), prepnúť na **ALEBO**,
  jednotlivé zoznamy vylúčiť (**NIE**).
- **Pohľady**: uloženie filtra, triedenia, režimu a stĺpcov; rýchly prístup ako
  „pilulky“ nad zoznamom.
- **Globálne vyhľadávanie** (Ctrl+K / lupa): diela, autori, série, police,
  zoznamy, poznámky; bez ohľadu na diakritiku.
- **Hromadná úprava** (desktop): označiť viac položiek → presun, pridanie do
  zoznamu, zmena polí, vymazanie.
- Detail diela: vydania a exempláre, čítania jednotlivých osôb, poznámky,
  výpožičky, história zmien, poloha na mape.

### 5.4 Čítanie (E1)

- Stav pre každú osobu: neprečítaná / rozčítaná (voliteľne strana) / prečítaná
  (kto, odkedy, dokedy); nedočítaná.
- História čítaní, opakované čítania, čítanie spolu (napr. s deťmi).
- Hodnotenie 1–5 (zobrazené ako nezábudky) alebo bez hodnotenia.
- **Kalendár čítaní** (mesiac/rok, obálky v dňoch dočítania) a **časová os**
  (pruhy od začiatku po koniec, po osobách); oboje s plným filtrom.
- **Odber kalendára (iCal)** – prečítané knihy a termíny výpožičiek v Google/Apple
  kalendári; tajný odkaz, dá sa zneplatniť; aj jednorazový export `.ics`.

### 5.5 Výpožičky (E1)

- Oba smery: požičali sme (komu, od kedy, do kedy) / požičali sme si (od koho –
  osoba alebo knižnica, od kedy, do kedy vrátiť).
- Prehľad aktívnych, po termíne, história.
- **Pripomienky** pred termínom a po ňom – v aplikácii; e-mailom, ak je SMTP.
- Kniha požičaná z mestskej knižnice sa dá evidovať aj bez toho, aby ju knižnica
  vlastnila (exemplár so vzťahom „požičaný z knižnice“).

### 5.6 Poznámky, citáty, zvýraznenia (E1)

- K dielu (a strane): poznámka, citát, zvýraznenie.
- **Fotka strany** → výber oblasti → **OCR** → upraviteľný text → citát.
- Prílohy: celé fotky strán aj výrezy.
- Prehľad všetkých poznámok s filtrom a fulltextom; export.
- Cez MCP môže Claude navrhnúť poznámky (napr. prepis odfotenej strany) – ako návrh.

### 5.7 Mapa knižnice (E1)

- Vlastná štruktúra miestnosť → regál → polica.
- Fotky regálov, ich narovnanie a schematické zobrazenie (kapitola 8).
- Pri každom exemplári **„Kde je?“** – schéma aj fotka so zvýrazneným chrbtom.

### 5.8 Návrhy a história (E1)

- Schránka návrhov od Claude (kapitola 7).
- História všetkých zmien s možnosťou **vrátenia**; po akcii v UI krátka
  ponuka „Vrátiť“.
- **Kôš** – obnovenie vymazaných položiek, automatické vysypanie po nastaviteľnej
  dobe.

### 5.9 Štatistiky (E1)

- Knižnica: počty podľa formátu, žánru, jazyka, autora, miestnosti; pribúdanie
  v čase; výpožičky.
- Čitatelia: prečítané knihy a strany za mesiac/rok, hodiny počúvania (E2),
  priemerné hodnotenie, najčítanejší autori a žánre, porovnanie členov.
- Všetko filtrovateľné rovnakým filtrom ako knižnica.

### 5.10 Export, import, zálohy (E1)

- Export vybraných položiek (podľa filtra/pohľadu) do **CSV** a **PDF**
  (katalóg, zoznam, štatistika).
- Kompletný export/import a automatické zálohy – kapitola 11.

### 5.11 Notifikácie a nastavenia (E1)

- Centrum notifikácií v aplikácii (výpožičky, nové návrhy, dokončené úlohy).
- E-mail voliteľne: konfigurácia SMTP v systémových nastaveniach + test odoslania.
- Nastavenia používateľa: jazyk (SK/EN/DE/ES), svetlý/tmavý režim, predvolené
  zobrazenie.

### 5.12 E-knihy a audioknihy (E2)

- Podporované formáty: **EPUB, PDF, MP3, M4B** (rozšíriteľné). Súbory s DRM
  podporované nebudú.
- **Drop-in priečinok**: súbory vložené do `/dropin` (alebo nahraté v UI) sa
  presunú do knižnice v čitateľnej štruktúre (kapitola 10), aplikácia z nich
  vytiahne metadáta (OPF, PDF info, ID3/MP4 tagy, ISBN v texte), doplní ich
  z externých zdrojov, rozpozná duplicity (hash, ISBN) a pridá ich do
  nastaveného zoznamu. Neisté párovanie označí „na kontrolu“.
- **Čítačka**: stránkovanie/posúvanie, písmo a veľkosť, motívy, obsah, hľadanie,
  záložky, zvýraznenia (prepojené s poznámkami), pamätanie pozície na serveri.
- **Prehrávač**: kapitoly, rýchlosť, preskakovanie, časovač vypnutia, ovládanie
  zo zamknutej obrazovky (Media Session), pamätanie pozície.
- Viac rozčítaných kníh naraz, pozícia pre každého používateľa zvlášť;
  priebeh sa premieta do čítania (4.3).

### 5.13 Spoločné (E1)

- Responzívne rozhranie, inštalovateľné na mobil ako PWA (bez offline režimu).
- Štyri jazyky, tmavý režim, prístupnosť.
- Číslo verzie a changelog v aplikácii (kapitola 14).

## 6. MCP – prístup pre Claude

### 6.1 Pripojenie

- Endpoint `https://<doména>/mcp`, transport Streamable HTTP.
- Autorizácia **OAuth 2.1** podľa MCP špecifikácie (metadata autorizačného
  servera, Authorization Code + PKCE, registrácia klienta). Prihlásenie a súhlas
  prebehnú v Polica; token je viazaný na používateľa a knižnicu, má rozsah
  (čítanie / návrhy), expiruje a dá sa odvolať v nastaveniach.
  Klient sa registruje sám (DCR); súhlas je stránka `/oauth/consent`.
- Pred `/mcp` nesmie stáť nič, čo zablokuje servery Anthropic (napr. Cloudflare
  Access bez výnimky). Limit požiadaviek na token.

### 6.2 Nástroje

Názvy nástrojov sú anglické (lepšie im rozumie model), popisy podrobné.
Každý nástroj má MCP anotácie (`readOnlyHint`, `destructiveHint`).

**Čítanie (priamo):**

| Nástroj | Účel |
|---|---|
| `search_library` | Hľadanie/filtrovanie diel a exemplárov (rovnaký filtrový model ako UI) |
| `get_work` / `get_item` | Detail vrátane vydaní, exemplárov, čítaní, polohy |
| `list_locations` / `get_shelf` | Štruktúra miestností a regálov, obsah police v poradí |
| `list_people` / `list_lists` / `list_series` | Osoby, zoznamy, série |
| `list_readings` / `list_loans` | Čítania a výpožičky s filtrom |
| `get_statistics` | Súhrnné štatistiky |
| `lookup_book_metadata` | Vyhľadanie v externých zdrojoch (rovnaké ako v aplikácii) |
| `list_shelf_photos` / `get_shelf_photo` | Fronta fotiek; fotku vráti ako obrázok |
| `list_change_sets` / `get_change_set` | Čakajúce, schválené aj zamietnuté návrhy vrátane komentárov |

**Návrhy (nič nemenia, kým ich správca neschváli):**

| Nástroj | Účel |
|---|---|
| `propose_changes` | Vytvorí sadu návrhov alebo do existujúcej pridá zmeny (max. 100 na volanie, max. 1 000 v sade). Operácie: `create`, `update`, `delete`, `move` nad dielami, vydaniami, exemplármi, čítaniami, výpožičkami, poznámkami, zoznamami, osobami, umiestneniami. Podporuje dočasné odkazy v rámci sady. |
| `withdraw_changes` | Stiahne vlastné ešte neschválené návrhy |

**Priamo povolené (nemenia obsah knižnice):**

| Nástroj | Účel |
|---|---|
| `set_shelf_photo_status` | Označí fotku ako spracovanú (s odkazom na sadu) alebo „problém“ s dôvodom |

**MCP prompty (hotové pokyny v claude.ai):** „Spracuj nové fotky polic“,
„Skontroluj duplicity“, „Doplň chýbajúce údaje“.

### 6.3 Správanie

- Odpoveď na návrh jasne hovorí: *vytvorené ako návrh, čaká na schválenie*,
  s odkazom do UI.
- Každá zmena nesie zdôvodnenie, mieru istoty (0–1) a zdroj (fotka, súbor, text).
- Server kontroluje duplicity aj v návrhoch (vrátane čakajúcich) a pridá
  upozornenie.
- Idempotencia: volanie môže niesť kľúč; opakované volanie nevytvorí duplicitu.
- Všetky zmeny idú cez servisnú vrstvu; MCP nemá priamy prístup k databáze.

## 7. Návrhy zmien a schvaľovanie

### 7.1 Model

- **Sada návrhov**: názov, zhrnutie, zdroj (MCP + používateľ, v mene ktorého
  Claude koná), voliteľne fotka police, stav (čaká / čiastočne vybavená /
  vybavená), počty.
- **Návrh zmeny**: typ (➕ pridanie / ✏️ úprava / 🗑️ vymazanie / 📦 presun),
  cieľová entita (alebo dočasný odkaz), snímka pôvodného stavu, navrhované
  hodnoty (pri úprave len zmenené polia), verzia záznamu, zdôvodnenie, istota,
  stav (čaká / schválená / schválená s úpravou / zamietnutá / v konflikte /
  stiahnutá / expirovaná), kto a kedy rozhodol, komentár.

### 7.2 Pravidlá

- Schvaľuje **Správca** (a Vlastník).
- **Konflikt**: ak sa záznam od návrhu zmenil (iná `version`), návrh prejde do
  stavu „v konflikte“ a UI ukáže pôvodný / aktuálny / navrhovaný stav.
- **Závislosti**: zmena odkazujúca na iný návrh (dočasný odkaz) sa nedá schváliť
  bez neho; pri zamietnutí UI ponúkne náhradu.
- **Uplatnenie** v jednej transakcii cez servisnú vrstvu, s validáciou a kontrolou
  duplicít v čase schválenia.
- Vymazanie = presun do koša. Návrh vymazania ukáže celý záznam a dôsledky
  (výpožičky, exempláre, čítania).
- Návrhy staršie ako 30 dní (nastaviteľné) sa zvýraznia, po ďalšej lehote
  expirujú.
- Dátový model je pripravený na pravidlá automatického schválenia (zatiaľ vypnuté).

### 7.3 UI

- Schránka s počtom čakajúcich v menu; zoznam sád, filter podľa typu, stavu,
  zdroja, istoty.
- Typ zmeny: ikona + farba + text (nie iba farba).
- Porovnanie pred → po po poliach; zmenené zvýraznené, nezmenené zbalené;
  obálky vedľa seba.
- Pri importe z fotky: **fotka police vedľa zoznamu**, zvýraznený chrbát
  vybranej knihy.
- Hromadné akcie: označiť viac / celú sadu, schváliť / zamietnuť, „schváliť
  všetko nad X % istoty“; **upraviť a schváliť**.
- Klávesové skratky (J/K, A, R, E), plná funkčnosť na mobile.

## 8. Mapa knižnice a fotky polic

### 8.1 Postup pri regáli

1. Používateľ vytvorí miestnosť a regál, zadá počet políc (voliteľne šírky).
   Aplikácia hneď vykreslí **vektorovú schému** – tá je základ zobrazenia.
2. Odfotí regál. Používateľ posunie 4 rohy na rohy regála (myšou, prstom aj
   klávesnicou) → **narovnanie perspektívy, orez, vyváženie farieb a jasu**.
   Lokálne (Pillow), bez AI. Originál sa uchová, úprava sa dá kedykoľvek zopakovať.
3. Na narovnanej fotke posunie hranice políc (predvolene rovnomerne).
4. Zobrazenie „Schéma / Fotka“ sa dá prepínať.

Generatívne úpravy fotiek (dokresľovanie, odstraňovanie okolia) sa nepoužívajú –
narovnanie a orez dávajú spoľahlivejší výsledok bez ďalších služieb.

### 8.2 Návrhy kníh z fotky police

1. Používateľ nahrá fotku(-y) a vyberie regál/policu → fronta fotiek.
2. V claude.ai napíše „spracuj nové fotky“ (alebo vyberie MCP prompt).
3. Claude načíta fotky (`get_shelf_photo`), rozpozná chrbty, vyhľadá údaje
   (`lookup_book_metadata`), porovná s knižnicou a vytvorí sadu návrhov:
   nové exempláre, presuny, poradie na polici a **rámček chrbta na fotke**.
4. Fotku označí ako spracovanú alebo „problém“ (napr. rozmazaná).
5. Správca návrhy prejde vedľa fotky a schváli.

Tento postup je pripravený aj pre neskoršie spúšťanie naplánovanou úlohou alebo
cez Claude API.

### 8.3 „Kde je kniha?“

Schéma regálu so zvýraznenou pozíciou; ak je fotka a rámček, aj fotka so
zvýrazneným chrbtom. Na mobile priamo z detailu a z výsledku skenovania.

## 9. Údaje o knihách z externých zdrojov

- **Poskytovatelia** (rozhranie pre doplnenie ďalších): Google Books (API kľúč
  v nastaveniach), Open Library (identifikácia aplikácie v User-Agent
  s kontaktom z nastavení), Obálky knih (len podľa ISBN: obálky, hodnotenia,
  anotácie, obsahy a základné údaje o vydaní; predvolene vypnuté, fungujú len s IP adresou registrovanou v Obálkach knih).
- **Podľa ISBN**: všetci poskytovatelia paralelne, výsledky sa zlúčia (pravidlá
  priority po poliach; obálka v najlepšej kvalite).
- **Podľa názvu/autora**: kandidáti z Google Books a Open Library, používateľ
  vyberie vydanie.
- Výsledky sa ukladajú do vyrovnávacej pamäte; **obálky sa stiahnu a uložia
  lokálne** v niekoľkých veľkostiach.
- Dodržiavanie limitov (fronta a obmedzenie rýchlosti na poskytovateľa).
- Odchádzajúce spojenia len na povolené domény poskytovateľov (ochrana pred SSRF).
- Pri zverejnení aplikácie preveriť licencie (obálky, podmienky Google Books).
- Neskôr: knižničné katalógy (NKP, SNK) cez Z39.50/SRU pre staré knihy bez ISBN.

## 10. Úložisko na disku

Adresáre mimo kontajnera (Docker volumes / bind mounts):

```
/data            databáza, konfigurácia, médiá aplikácie
  polica.db
  config/
  media/
    covers/      obálky (náhľady v rôznych veľkostiach)
    photos/      fotky regálov, exemplárov, strán
  logs/          (ak nie je zvlášť)
/library         súbory e-kníh a audiokníh (E2) – čitateľná štruktúra
/backups         automatické zálohy (iný disk alebo NAS)
/dropin          drop-in priečinok (E2)
/logs            logy (voliteľne samostatne)
```

Štruktúra knižnice súborov (šablóna nastaviteľná):

```
/library/
  Antoine de Saint-Exupéry/
    Malý princ (1943)/
      Malý princ - Antoine de Saint-Exupéry.epub
      Malý princ - Antoine de Saint-Exupéry.m4b
      cover.jpg
      metadata.json
```

- Rozpracované súbory čakajú v `/library/.incoming/` (na tom istom disku, takže
  presun je okamžitý); nedokončené sa po čase upracú.
- `metadata.json` obsahuje údaje o diele a vydaní, aby zostali čitateľné aj
  bez aplikácie.
- Názvy súborov sa čistia (nepovolené znaky, dĺžka), kolízie sa riešia
  príponou.
- Aplikácia nikdy nezapisuje mimo svojich adresárov; kontrola proti
  „path traversal“.

## 11. Import, export a zálohy

### 11.1 Export

- **Vybrané položky** (podľa filtra/pohľadu): CSV (konfigurovateľné stĺpce),
  PDF (katalóg s obálkami, zoznam, štatistika).
- **Kompletný export** knižnice: ZIP s `manifest.json` (formát
  `polica-library`, verzia 1), `data/<entita>.json` (záznamy tak, ako ich vidí
  servisná vrstva), `csv/<entita>.csv` a obrázky `media/<id>.webp`. Obsahuje
  spoločné záznamy a osobné záznamy exportujúceho, nie osobné záznamy ostatných,
  históriu, návrhy, členov ani odkazy na kalendár. Súbory e-kníh/audiokníh nie sú
  v exporte – ležia čitateľne v `/library` a sú v zálohe (voliteľne).

### 11.2 Import

- Kompletný import z exportu Polica (obnova alebo presun knižnice) vždy ako
  **nová knižnica** importujúceho; všetko cez `entities.create` (validácia,
  odkazy, jedna skupina histórie), nové ID, obrázky sa prekódujú ako pri
  nahrávaní; obrana proti ZIP bombám (limity počtu, veľkosti a pomeru kompresie).
- Všeobecný **CSV import** so sprievodcom: náhľad (kódovanie UTF-8/Windows-1250/
  1252 a oddeľovač sa zistia samé), mapovanie stĺpcov (návrh podľa hlavičiek),
  skúšobný beh so súhrnom a import cez `books.add_book` v jednej skupine histórie.
- **Jednorazové, rodinne špecifické importy** (napr. história čítania
  z exportov kalendára) sa v aplikácii **neimplementujú** – robí ich Claude
  cez MCP ako sady návrhov. Aplikácia na to potrebuje len všeobecné schopnosti:
  hromadné návrhy, čítania diel, ktoré knižnica nevlastní, účastníkov čítania,
  presnosť dátumu, externé odkazy a deduplikáciu.

### 11.3 Zálohy

- **Automatické** podľa plánu (predvolene denne) do `/backups` (pripojený iný
  disk alebo NAS), s rotáciou (napr. 7 denných, 4 týždenné, 12 mesačných).
- Konzistentná snímka databázy (SQLite online backup) + médiá; súbory knižnice
  voliteľne (veľké – odporúčané zálohovať aj samostatne na úrovni disku).
- Ručná záloha na požiadanie, stiahnutie zálohy, **overenie zálohy** (test
  obnovy do dočasného adresára) a zdokumentovaný postup obnovy.
- Formát: `polica-RRRRMMDDTHHMMSSZ-auto|manual.zip` s `manifest.json`,
  `polica.db` a `media/`. Obnova: zastaviť kontajner, odložiť `/data/polica.db`
  a `/data/media`, rozbaliť zo ZIP do `/data`, spustiť (staršia schéma sa sama
  zmigruje). Postup je aj v aplikácii na stránke Správa servera.
- Upozornenie, ak záloha zlyhá alebo je cieľ nedostupný.

## 12. Bezpečnosť

Aplikácia nesmie obsahovať bezpečnostné slabiny ani zadné vrátka. Konkrétne:

**Prihlasovanie a relácie**
- Heslá Argon2id; žiadne predvolené účty ani heslá – prvý účet vznikne pri
  prvom spustení s jednorazovým kódom z logu servera.
- Zabudnuté heslo: `docker compose exec polica python -m polica reset-password <e-mail>`.
- Relačné cookies `HttpOnly`, `Secure`, `SameSite=Lax`; ochrana CSRF.
- Obmedzenie pokusov o prihlásenie, dočasné zablokovanie, záznam pokusov. Adresa
  návštevníka sa berie z hlavičky proxy len po zapnutí `POLICA_CLIENT_IP_HEADER`.
- Pri zmene hesla sa ukončia ostatné prihlásenia, voliteľne aj Claude a kalendáre.
- Pripravené na passkeys/dvojfaktor a Google OIDC.

**Autorizácia**
- Každá operácia overená v servisnej vrstve (rola + príslušnosť ku knižnici);
  automatické testy na prístup k cudzím dátam (IDOR) pre každý endpoint
  a MCP nástroj.
- MCP tokeny s rozsahom, expiráciou a odvolaním.

**Vstupy a súbory**
- Veľkosť požiadavky sa kontroluje pred jej spracovaním; veľké nahrávky len po
  prihlásení (`api/body_limit.py`).
- Validácia všetkých vstupov (Pydantic), parametrizované dotazy (ORM).
- Nahrávanie: kontrola typu podľa obsahu, limity veľkosti, obrázky sa
  prekódujú (odstránenie EXIF/GPS), ochrana pred „zip bombami“ v EPUB/ZIP.
- Žiadne spúšťanie shellu s používateľským vstupom; externé nástroje
  (Tesseract, ffprobe) len s pevnými argumentmi.
- Odchádzajúce HTTP len na povolené domény (SSRF).

**Prehliadač**
- Prísna Content-Security-Policy, bezpečnostné hlavičky, žiadny inline skript.
- Obsah e-kníh (E2) v izolovanom ráme bez prístupu k aplikácii.

**Prevádzka**
- Tajomstvá cez premenné prostredia alebo Docker secrets, nikdy v repozitári
  ani v logoch.
- Kontajner beží ako neprivilegovaný používateľ, súborový systém len na čítanie
  okrem dátových adresárov, bez zbytočných capabilities.
- Žiadna telemetria; všetky odchádzajúce spojenia sú zdokumentované a dajú sa
  vypnúť.
- Závislosti uzamknuté s hashmi; v CI: audit závislostí (pip-audit, npm audit),
  sken obrazu (Trivy), statická analýza (CodeQL, Bandit/ruff), detekcia tajomstiev.
- Dependabot/Renovate pre aktualizácie.
- Pred každým vydaním bezpečnostná kontrola zmien.

## 13. Dizajn a používateľský zážitok

- **Vizuálny štýl**: pastelová modrá (nie presýtená), svetlé pozadie, tmavomodrý
  text pre kontrast; drobný akcent maslovej žltej. Ozdobné **nezábudky** (logo,
  prázdne stavy, hlavička), **hodnotenie nezábudkami**. Serif na nadpisy,
  zaoblený sans na rozhranie. Návrh vzniká v Google Stitch → prevedie sa do
  dizajnových tokenov (farby, písmo, medzery, tiene, zaoblenia).
- **Navigácia**: mobil – spodná lišta Knižnica, Čítanie, **Pridať** (uprostred),
  Želania, Viac; „Viac“ otvorí ostatné obrazovky ako veľké dlaždice. Desktop –
  bočný panel s tlačidlom „Pridať knihu“ hore a údržbou (história, kôš,
  nastavenia) dole. Knižnica sa prepína v menu účtu, lebo sa mení zriedka;
  horná lišta patrí hľadaniu.
- **Pridať** ponúkne: naskenovať čiarový kód, zadať názov alebo ISBN, odfotiť
  obálku, odfotiť celú policu (výber regála → nahratie fotky), vyplniť ručne.
- **Miesto na obrazovke**: hlavička stránky má jeden riadok (nadpis, počet,
  akcie), obsah začína hneď pod ňou. Zriedkavé akcie sú v menu „…“, vysvetlenia
  v prázdnom stave. Filtre: na desktope riadok čipov, na mobile panel zdola.
  Mriežka má na mobile tri obálky vedľa seba.
- **Detail knihy**: pri obálke je hneď názov, autor, miesto (odkaz na regál),
  výpožička a kto knihu číta alebo čítal.
- **Dotyk**: na dotykových displejoch majú tlačidlá a polia aspoň 44 px, čipy 40 px.
- **Animácie**: plynulé prechody (Svelte transitions), krátke (150–250 ms),
  rešpektujú `prefers-reduced-motion`.
- **Výkon**: odozva interakcie do 100 ms; plynulé posúvanie pri 20 000+
  exemplároch (virtualizácia, stránkovanie na serveri, indexy, náhľady obálok
  s dlhou cache).
- **Prístupnosť**: WCAG 2.2 AA – kontrast, ovládanie klávesnicou, čítačky
  obrazovky.
- **Jazyky**: SK, EN, DE, ES; žiadny text natvrdo v kóde; formáty dátumov
  a čísel podľa jazyka.
- **Tmavý režim** s pastelovými akcentmi.

## 14. Verzie, changelog, logovanie

- **Verzia = dátum vydania**: `RRRR.MM.DD`, pri viacerých vydaniach v jeden deň
  `RRRR.MM.DD.N`. Zobrazená v aplikácii (pätička / O aplikácii) a v API.
- **Changelog** (`changelog/sk.md`, `en.md`, `de.md`, `es.md`): ľudsky
  čitateľný, zoskupený podľa verzií (Nové / Zlepšené / Opravené / Bezpečnosť),
  písaný pre používateľa, nie pre programátora. V aplikácii sa zobrazí v jazyku
  používateľa.
- **Logovanie do súboru**: štruktúrované (JSON lines) s rotáciou a nastaviteľnou
  úrovňou, súčasne na stdout; ID požiadavky pre dohľadanie; bez hesiel, tokenov
  a citlivých údajov. Auditné udalosti (prihlásenia, zmeny oprávnení, schválenia)
  aj v databáze.

## 15. Testovanie a kvalita

- Backend: pytest (jednotkové + integračné nad reálnou SQLite), testy migrácií,
  testy autorizácie pre každý endpoint a MCP nástroj, testy MCP nástrojov
  cez MCP klienta.
- Frontend: svelte-check; **Playwright** E2E na desktopovom aj mobilnom zobrazení,
  vrátane kontroly prístupnosti (axe) všetkých obrazoviek.
- Výkonový test s vygenerovanou knižnicou (20 000 exemplárov).
- Kvalita kódu: ruff, mypy (striktne), prettier.
- CI na každý push a PR; vydanie len so zelenými testami.

## 16. Nasadenie

- Jeden Docker obraz (viacfázové zostavenie: frontend v Node → statické súbory;
  runtime Python slim s Tesseractom), platforma
  `linux/amd64`.
- `docker/compose.example.yml` ako príklad (port 8080) a doplnok
  `docker/compose.cloudflare.example.yml` s `cloudflared`;
  dátové adresáre ako bind mounts mimo kontajnera; healthcheck.
- Konfigurácia: premenné prostredia + konfiguračný súbor v `/data/config`;
  systémové nastavenia (SMTP, API kľúče, zálohy) aj v UI pre správcu inštancie.
- GitHub Actions: testy → zostavenie → sken → publikovanie do GitHub Container
  Registry (`ghcr.io/martindubovsky/polica`) so značkou verzie a `latest`.
- Aktualizácia na serveri: `docker compose pull && docker compose up -d`;
  migrácie databázy sa spustia automaticky so zálohou pred migráciou.

- Web: `website/` (statické stránky v 4 jazykoch, `build.py` bez závislostí,
  snímky z vymyslenej knižnice cez `npm run screenshots`) → GitHub Pages.
- Dokumentácia pre používateľov: `docs/*.md` po anglicky.

## 17. Etapy a míľniky

Dátový model a API sa navrhnú pre obe etapy hneď; implementácia ide postupne,
aby sa aplikácia dala používať čo najskôr.

### Etapa 1

| Míľnik | Obsah |
|---|---|
| **M0 Základ** ✅ | Repozitár, štruktúra, CI, Docker, konfigurácia, logovanie, verzia + changelog, kostra frontendu s dizajnovými tokenmi a prekladmi |
| **M1 Účty a knižnice** ✅ | Používatelia, prihlásenie, knižnice, členstvá a roly, osoby a kontakty, pozvánky |
| **M2 Katalóg** ✅ | Dielo/vydanie/exemplár, séria, doplnkové údaje, externé zdroje, obálky, skenovanie ISBN, „Už to máme?“, duplicity, želania |
| **M3 Prehliadanie** ✅ | Karty/tabuľka, stĺpce, filtre (A/ALEBO/NIE), pohľady, zoznamy, globálne hľadanie, hromadná úprava, detail diela |
| **M4 Čítanie a výpožičky** ✅ | Čítania a stavy, hodnotenie, kalendár, časová os, iCal odber, výpožičky oboma smermi, pripomienky |
| **M5 MCP a návrhy** ✅ | OAuth, MCP nástroje a prompty, sady návrhov, schvaľovanie, konflikty, história a vrátenie, kôš. *Po M5 je možný jednorazový import histórie čítania cez Claude.* |
| **M6 Mapa a fotky** ✅ | Miestnosti/regály/police, narovnanie fotiek, schéma, „Kde je?“, fronta fotiek, návrhy z fotiek s rámčekmi chrbtov |
| **M7 Poznámky** ✅ | Poznámky, citáty, zvýraznenia, fotky strán, OCR |
| **M8 Dáta a prehľady** ✅ | Štatistiky, export CSV/PDF, kompletný export/import, CSV import, automatické zálohy, notifikácie, SMTP |
| **M9 Doladenie** ✅ | Dizajn a rozloženie obrazoviek (pred prístupnosťou a prekladmi, lebo menia to, čo sa v nich kontroluje), animácie, výkon, prístupnosť, preklady EN/DE/ES, bezpečnostný audit, dokumentácia → verejné vydanie s webom a dokumentáciou |

### Etapa 2

| Míľnik | Obsah |
|---|---|
| **M10 Súbory** | Úložisko knižnice, drop-in priečinok, extrakcia metadát, duplicity, cieľový zoznam |
| **M11 Čítačka** | EPUB a PDF, pozícia, záložky, zvýraznenia → poznámky |
| **M12 Prehrávač** | MP3/M4B, kapitoly, rýchlosť, časovač, Media Session, pozícia |

## 18. Zásobník nápadov (neskôr)

- Inventúra police (porovnanie fotky s evidenciou)
- QR štítky na regály
- Čitateľské ciele a výzvy
- Rodinná aktivita a odporúčania
- OPDS katalóg a synchronizácia pozície s e-čítačkami (KOReader), návrh v 18.1
- Import z Calibre a Goodreads
- „Čo čítať ďalej?“
- Prihlásenie cez Google, passkeys, dvojfaktor
- Import z fotky priamo v aplikácii cez Claude API; naplánované spracovanie fotiek
- Knižničné katalógy (Z39.50/SRU) pre staré knihy bez ISBN
- Pravidlá automatického schválenia návrhov
- PostgreSQL pre verejnú inštanciu
- Komiksy (CBZ) a ďalšie formáty


### 18.1 Návrh: kníhkupectvá a čítačka PocketBook

Stav: návrh, nič z toho nie je implementované. Fakty o obchodoch a PocketBooku
sú overené len čiastočne (označené *overiť*): pred implementáciou ich treba
vyskúšať na skutočnom účte a zariadení.

**Kníhkupectvá (Martinus, Artforum, Lacné knihy)**

Verejné API na katalóg, ceny ani objednávky žiaden z obchodov neponúka
(*overiť*). Martinus má partnerský program (partner.martinus.sk), pri ostatných
treba zistiť. Riešenia od najjednoduchšieho:

1. **Odkazy „Nájsť v obchode“** (odporúčané ako prvé): pri želaní (chcem kúpiť)
   a v detaile knihy tlačidlá s odkazom na vyhľadávanie v obchode podľa ISBN,
   inak názvu a autora. Šablóny URL (`{isbn}`, `{query}`) nastaví správca
   inštancie v Integráciách. Pre tri obchody budú predvolené šablóny, ručne
   overené (*overiť* tvar URL). Voliteľne vlastné partnerské ID. Server nikam
   nevolá, otvára sa prehliadač používateľa. Bez rizika s podmienkami obchodov.
2. **Ceny a dostupnosť želaní** (len s oficiálnym prístupom): ak obchod
   poskytne partnerský XML/CSV feed (ISBN, cena, dostupnosť, URL), denná úloha
   ho stiahne z povolenej adresy (nastavenie v Integráciách), spracuje ho
   prúdovo a uloží len položky, ktorých ISBN je v želaniach. V želaniach sa
   zobrazí najnižšia cena a obchod. Notifikácia „kniha zo želaní zlacnela“.
   Bez feedu sa to nerobí: sťahovanie stránok obchodov (scraping) je zamietnuté.
3. **Nákupy do knižnice**: obchody nemajú export objednávok (*overiť*), preto:
   - **cez Clauda**: používateľ mu pošle potvrdenia objednávok alebo faktúry
     a Claude navrhne diela, vydania a exempláre s dátumom kúpy, obchodom
     a cenou (`acquired_on`, `acquired_from`, `price` už v modeli sú). Ide to
     cez schvaľovanie a bez parsera konkrétneho obchodu v aplikácii.
   - **všeobecný CSV import**, ktorý už existuje, ak si obchod dovolí export.
   - Zamietnuté: čítanie e-mailovej schránky (IMAP) s parsermi obchodov
     a ukladanie hesiel k účtom v obchodoch.
4. **E-knihy z obchodov**: súbory bez DRM (so sociálnym DRM, vodoznakom)
   si používateľ stiahne z účtu v obchode a vloží ich do `/dropin` alebo nahrá
   v UI. Ďalej sa s nimi pracuje ako s inými e-knihami. Knihy s Adobe DRM
   (Martinus ich predáva aspoň časť, *overiť* podiel) Polica nečíta ani
   neposiela. Eviduje len exemplár „e-kniha, DRM, v Adobe Digital Editions/
   v čítačke“ bez súboru. DRM sa neodstraňuje.

**Čítačka PocketBook**

PocketBook Cloud nemá zdokumentované API. Neoficiálne API (s heslom
k účtu) je zamietnuté. Oficiálne a všeobecné cesty:

1. **Katalóg OPDS** (`/opds`, hlavná cesta): katalóg len na čítanie, ktorý
   ponúka e-knihy so súbormi (EPUB, PDF):
   - zoznamy (aj zoznam „Na čítačku“), rozčítané, novinky, autori, série;
   - hľadanie (OpenSearch);
   - obálky.
   Prihlásenie: osobný token v URL ako pri kalendári, odvolateľný, len na
   čítanie, s limitom požiadaviek. Prihlásenie menom a heslom (basic auth)
   vstavané klienty čítačiek nepodporujú spoľahlivo. Funguje s KOReaderom
   (dá sa nainštalovať aj na PocketBook), s aplikáciami PocketBook a s ďalšími
   čítačkami a aplikáciami. Vstavaná sieťová knižnica PocketBooku závisí od
   modelu a firmvéru (*overiť* na zariadení).
2. **„Poslať na čítačku“ e-mailom**: tlačidlo pri súbore e-knihy pošle súbor
   cez SMTP z konfigurácie na adresu čítačky uloženú v profile používateľa.
   Pri PocketBooku je to adresa `…@pbsync.com` zo Send-to-PocketBook; pri
   Kindli je to adresa Send to Kindle. Používateľ musí raz povoliť adresu
   odosielateľa. Posiela sa len EPUB/PDF bez DRM, v úlohe na pozadí, s limitom
   veľkosti (*overiť* limity služby). Odoslanie sa zaznamená pri exemplári.
3. **Stiahnutie a USB**: tlačidlo Stiahnuť už existuje, nič nové.
4. **Spätný tok z čítačky**:
   - **pozícia**: server synchronizácie kompatibilný s KOReaderom (kosync).
     Pozícia sa premietne do rozčítania (5.12) a čítania (4.3). Funguje len
     s KOReaderom. Natívny PocketBook pozíciu navonok neposkytuje.
   - **zvýraznenia a poznámky**: export poznámok z PocketBooku (HTML)
     a z KOReadera (JSON/Markdown) najprv cez Clauda ako návrhy poznámok.
     Ak sa to ujme, neskôr pribudne všeobecný importér týchto formátov (formát
     zariadenia, nie rodinný).
5. **Správa kníh na čítačke**: zdrojom pravdy je Polica. Zoznam „Na čítačku“
   určuje, čo ponúka OPDS (pri KOReaderi aj synchronizácia priečinka).
   Mazanie kníh v čítačke ostáva ručné: na diaľku to žiadna oficiálna cesta
   nedovoľuje.

**Odporúčané poradie**: odkazy do obchodov, potom OPDS s tokenom, potom
„Poslať na čítačku“ e-mailom, potom kosync, nakoniec feedy cien, ak obchody
dajú prístup. Pred začatím zistiť:
- model a firmvér čítačky (je v nej sieťová knižnica OPDS?);
- či sa používa KOReader;
- či sú partnerské účty v obchodoch;
- ktoré obchody predávajú e-knihy bez Adobe DRM.

## 19. Otvorené otázky

- Obálky slovenských kníh bez registrácie v Obálkach knih: hľadať iný zdroj.
