# Änderungsprotokoll

Versionen sind nach ihrem Veröffentlichungsdatum benannt (JJJJ.MM.TT).

## Demnächst

### Neu
- Erster Start: Anlegen des Administratorkontos, keine Standardpasswörter.
- Anmelden, Abmelden, Liste der angemeldeten Geräte und Passwortänderung.
- Bibliotheken mit den Rollen Eigentümer, Verwalter, Bearbeiter und Leser; Einladungen per Link.
- Haushaltsmitglieder (auch ohne Konto, z. B. Kinder) und Kontakte.
- Katalog: Werke, Ausgaben und Exemplare, Autoren, Reihen, Wünsche, Räume, Regale und Regalböden.
- Zusatzangaben zu jedem Exemplar: Zustand, Signatur, Widmung, Erwerb, Preis und Wert.
- Buchsuche nach ISBN oder Titel (Google Books, Open Library, Obálky knih) und Hinzufügen eines Buches in einem Schritt, samt Cover.
- „Haben wir das schon?“ – Prüfung per ISBN und Hinweise auf mögliche Duplikate.
- Änderungsverlauf mit Rückgängigmachen einer ganzen Aktion und Papierkorb mit Wiederherstellen.
- Weboberfläche für Handy und Computer auf Slowakisch, Englisch, Deutsch und Spanisch, mit hellem und dunklem Erscheinungsbild.
- Bibliothek als Raster von Umschlägen oder als Tabelle mit wählbaren Spalten; Filter nach Format, Raum und Regalbrett, Sortierung und Suche ohne Rücksicht auf diakritische Zeichen.
- Buch hinzufügen per ISBN-Scan mit der Kamera, per Titelsuche oder manuell.
- Buchseite mit Ausgaben und Exemplaren, Bearbeitung und Verschieben in den Papierkorb mit Rückgängig.
- Bibliothekskarte: Räume, Regale und Regalbretter mit der Anzahl der Bücher.
- Wünsche „Möchte ich lesen“ und „Möchte ich kaufen“ mit Priorität.
- Bibliothekseinstellungen (Mitglieder, Einladungen, Personen) und Kontoeinstellungen (Sprache, Erscheinungsbild, Passwort, angemeldete Geräte).
- Seite „Über“ mit dieser Liste der Änderungen.
- Weitere Filter: beliebige Bedingungen über alle Felder, Gruppen „alle“ (UND) / „mindestens eine“ (ODER) und „ist nicht“ (NICHT).
- Schnellfilter nach Autor, Genre und Listen (in allen / in einer, Liste ausschließen).
- Bücherlisten – für die Bibliothek oder persönlich, in eigener Reihenfolge; Bücher von der Buchseite oder gesammelt hinzufügen.
- Ansichten: Filter, Sortierung, Darstellung und Spalten speichern und mit einem Tippen wieder aufrufen.
- Schnellsuche (Strg+K): Bücher, Autoren, Reihen, Regalbretter und Listen schon beim Tippen.
- Sammelaktionen für ausgewählte Bücher: auf ein Regalbrett verschieben, zu einer Liste hinzufügen oder entfernen, Angaben ändern und in den Papierkorb – alles rückgängig machbar.

### Sicherheit
- Passwörter mit Argon2id geschützt; Schutz vor wiederholten Anmeldeversuchen.
- Schutz vor gefälschten Anfragen (CSRF) und strenge Sicherheits-Header.
- Hochgeladene Bilder werden neu kodiert und von versteckten Daten (z. B. GPS) befreit.
- Umschläge aus externen Quellen werden über den Server geladen – der Browser kontaktiert keine fremden Server.
