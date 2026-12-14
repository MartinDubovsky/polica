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

### Bezpečnosť
- Heslá chránené algoritmom Argon2id, ochrana proti opakovaným pokusom o prihlásenie.
- Ochrana proti podvrhnutým požiadavkám (CSRF), prísne bezpečnostné hlavičky.
- Nahrané obrázky sa prekódujú a zbavia skrytých údajov (napr. GPS).
- Obálky z externých zdrojov sa načítavajú cez server – prehliadač nekontaktuje cudzie servery.
