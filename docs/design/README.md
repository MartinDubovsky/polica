# Design

`design-system.md` is the design system generated in Google Stitch
("Forget-Me-Not"): colours (light and dark), typography (Fraunces + Nunito
Sans), spacing, radii, shadows and motion. The frontend turns it into design
tokens; never hard-code values that exist there.

Stitch also produced HTML mock-ups of these screens. They are kept outside the
repository (they load fonts and Tailwind from CDNs and contain sample names),
but the frontend follows them:

| Screen | Content |
|---|---|
| Knižnica (light, dark) | left rail navigation, filter chips, cover grid / table, right rail with details |
| Detail knihy (light, dark, narrow) | cover, metadata, copies with location, readings per person, notes and quotes |
| Mapa knižnice (light, dark) | rooms → bookcases → shelves, highlighted shelf, shelf photos |
| Návrhy | proposals from Claude grouped into change sets, add/edit/delete badges, bulk approve |
| Štatistiky | yearly reading, per person, genres, goals |
| Mobil: domov, detail, ISBN skener | bottom bar with a prominent "Scan" action |
