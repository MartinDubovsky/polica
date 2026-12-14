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

### Bezpečnosť
- Heslá chránené algoritmom Argon2id, ochrana proti opakovaným pokusom o prihlásenie.
- Ochrana proti podvrhnutým požiadavkám (CSRF), prísne bezpečnostné hlavičky.
- Nahrané obrázky sa prekódujú a zbavia skrytých údajov (napr. GPS).
