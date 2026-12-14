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

### Sicherheit
- Passwörter mit Argon2id geschützt; Schutz vor wiederholten Anmeldeversuchen.
- Schutz vor gefälschten Anfragen (CSRF) und strenge Sicherheits-Header.
- Hochgeladene Bilder werden neu kodiert und von versteckten Daten (z. B. GPS) befreit.
