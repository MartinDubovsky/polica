# Zoznam zmien

Verzie sú označené dátumom vydania (RRRR.MM.DD).

## Pripravuje sa

### Nové
- Prvé spustenie: vytvorenie účtu správcu bez predvolených hesiel.
- Prihlásenie, odhlásenie, zoznam prihlásených zariadení a zmena hesla.
- Knižnice s rolami vlastník, správca, editor a čitateľ; pozvánky odkazom.
- Osoby domácnosti (aj bez účtu, napr. deti) a kontakty.
- Katalóg: diela, vydania a exempláre, autori, série, želania, miestnosti, regály a police.
- Doplnkové údaje o exemplári: stav, podpis, venovanie, nadobudnutie, cena a hodnota.
- Vyhľadanie údajov o knihe podľa ISBN alebo názvu (Google Books, Open Library, Obálky knih) a pridanie knihy jedným krokom vrátane obálky.
- „Už to máme?“ – kontrola podľa ISBN a upozornenie na možné duplicity.
- História zmien s možnosťou vrátiť celú operáciu a kôš s obnovením.
- Webové rozhranie pre mobil aj počítač v slovenčine, angličtine, nemčine a španielčine, so svetlým a tmavým vzhľadom.
- Knižnica ako mriežka obálok alebo tabuľka s voliteľnými stĺpcami; filtre podľa formátu, miestnosti a police, triedenie a hľadanie bez ohľadu na diakritiku.
- Pridanie knihy skenovaním ISBN kamerou, vyhľadaním podľa názvu alebo ručne.
- Detail knihy s vydaniami a exemplármi, úpravy a presun do koša s možnosťou vrátiť späť.
- Mapa knižnice: miestnosti, regály a police s počtom kníh.
- Želania „Chcem čítať“ a „Chcem kúpiť“ s prioritou.
- Nastavenia knižnice (členovia, pozvánky, osoby) a účtu (jazyk, vzhľad, heslo, prihlásené zariadenia).
- Stránka „O aplikácii“ so zoznamom zmien.
- Ďalšie filtre: ľubovoľné podmienky nad všetkými poľami, skupiny „všetky“ (A) / „aspoň jedna“ (ALEBO) a „nie je“ (NIE).
- Rýchle filtre podľa autora, žánru a zoznamov (vo všetkých / v ktoromkoľvek, vylúčiť zoznam).
- Zoznamy kníh – spoločné pre knižnicu alebo osobné, s poradím; pridanie z detailu knihy aj hromadne.
- Pohľady: ulož si filtre, triedenie, zobrazenie a stĺpce a vráť sa k nim jedným ťuknutím.
- Rýchle hľadanie (Ctrl+K): knihy, autori, série, police a zoznamy rovno pri písaní.
- Hromadné úpravy vybraných kníh: presun na policu, pridanie do zoznamu alebo odobratie, zmena údajov a kôš – všetko s možnosťou vrátiť späť.

### Bezpečnosť
- Heslá chránené algoritmom Argon2id, ochrana proti opakovaným pokusom o prihlásenie.
- Ochrana proti podvrhnutým požiadavkám (CSRF), prísne bezpečnostné hlavičky.
- Nahrané obrázky sa prekódujú a zbavia skrytých údajov (napr. GPS).
- Obálky z externých zdrojov sa načítavajú cez server – prehliadač nekontaktuje cudzie servery.
