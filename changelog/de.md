# Änderungsprotokoll

Versionen sind nach ihrem Veröffentlichungsdatum benannt (JJJJ.MM.TT).

## 2026.12.22.1

### Verbessert
- Bücher ohne Cover: Tippe auf der Buchseite auf das leere Cover, um ein Bild mit der Kamera, aus der Galerie oder aus deinen Dateien hinzuzufügen. Am Computer öffnet sich die Dateiauswahl.
- Bücher, die weder Google Books noch Open Library kennen, werden beim Scannen jetzt aus Obálky knih ausgefüllt: Titel, Autoren, Verlag, Jahr und Seitenzahl, nicht nur das Cover.
- Schnelles Hinzufügen per Scan: Nach dem Lesen des Codes erscheint anstelle der Kamera sofort das Buch mit Umschlag und den wichtigsten Angaben. „Hinzufügen und weiterscannen“ speichert es, und die Kamera macht ohne Wartezeit weiter. Das gewählte Regalbrett bleibt für die nächsten Bücher.
- Lässt sich der erste angebotene Umschlag nicht laden, nimmt der Scan den nächsten.

### Behoben
- Das Ergänzen aus Obálky knih bricht nicht mehr wegen eines einzigen Buches mit fehlerhaften Katalogangaben ab. Links mit Leerzeichen werden repariert, und das Ergebnis nennt Bücher, die nicht ergänzt werden konnten.
- Umschläge und Inhaltsverzeichnisse slowakischer Bücher von Obálky knih werden jetzt geladen. Ihre Dateien liegen auf einem slowakischen Server (CVTI SR), den Polica nicht kannte.
- Beim Hinzufügen nach Titel kommen von Obálky knih auch Beschreibung, Inhaltsverzeichnis und Bewertung, nicht nur der Umschlag, und zwar bei allen Treffern.
- Lässt sich das Inhaltsverzeichnis eines Buches nicht laden, gehen Umschlag und andere Angaben nicht mehr verloren.

## 2026.12.22

### Neu
- Erster Start: Anlegen des Administratorkontos, keine Standardpasswörter.
- Anmelden, Abmelden, Liste der angemeldeten Geräte und Passwortänderung.
- Bibliotheken mit den Rollen Eigentümer, Verwalter, Bearbeiter und Leser; Einladungen per Link.
- Haushaltsmitglieder (auch ohne Konto, z. B. Kinder) und Kontakte.
- Katalog: Werke, Ausgaben und Exemplare, Autoren, Reihen, Wünsche, Räume, Regale und Regalbretter.
- Zusatzangaben zu jedem Exemplar: Zustand, Autorensignatur, Widmung, Erwerb, Preis und Wert.
- Buchsuche nach ISBN oder Titel (Google Books, Open Library, Obálky knih) und Hinzufügen eines Buches in einem Schritt, samt Umschlag.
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
- Leseeinträge: wer ein Buch liest oder gelesen hat (auch gemeinsam mit Kindern, vorgelesen oder gehört), von wann bis wann – auch mit ungenauem Datum (nur Monat oder Jahr) – Seite, Eindrücke und eine Bewertung mit 1–5 Vergissmeinnicht.
- „Mit dem Lesen beginnen“ und „Fertig“ mit einem Tipp in den Buchdetails.
- Lesekalender (Monat und Jahr mit Umschlägen fertig gelesener Bücher) und eine Zeitleiste pro Person, mit Filtern.
- Kalender-Abo (iCal) für Google, Apple oder Outlook mit einem privaten Link, den du jederzeit widerrufen kannst, sowie .ics-Download.
- Ausleihen in beide Richtungen: an wen wir ein Buch verliehen und von wem wir eines geliehen haben, mit Rückgabedatum; Übersicht über aktuelle, überfällige und vergangene Ausleihen.
- Erinnerungen an bald fällige oder überfällige Ausleihen.
- Lesefilter: gelesen, angefangen und ungelesen – für alle oder eine bestimmte Person; weitere Filter auch nach Bewertung.
- Claude verbinden (claude.ai, auch in der mobilen App) als eigener Konnektor: Claude kann die Bibliothek lesen – Bücher, Regale, Leseeinträge, Ausleihen – und Buchdaten nachschlagen.
- Änderungsvorschläge von Claude: Nichts ändert sich, bis ein Eigentümer oder Verwalter sie genehmigt. Vergleich vorher → nachher, Hinweise auf Duplikate und Konflikte, Sammelgenehmigung (auch „alles über X % Sicherheit“), Bearbeiten vor der Genehmigung und ein Kommentar für Claude.
- Anzahl offener Vorschläge im Menü; genehmigte Änderungen sind im Verlauf als von Claude gekennzeichnet und lassen sich rückgängig machen.
- In den Kontoeinstellungen die Konnektor-Adresse und eine Liste verbundener Apps, die du trennen kannst.
- Regalseite: ein Schema der Bretter mit den Buchrücken in ihrer Reihenfolge und ein Wechsel zum Foto des Regals.
- Fotos von Regalen und Brettern (auch direkt mit der Handykamera): Begradigen anhand von vier Ecken, Farbausgleich und Markieren der Bretter auf dem Foto; das Original bleibt erhalten.
- Fotos zur Verarbeitung durch Claude: Claude erkennt die Bücher auf dem Foto und schlägt neue Exemplare, Umstellungen und die Reihenfolge im Brett vor, mit dem markierten Buchrücken auf dem Foto – beim Genehmigen siehst du den Ausschnitt.
- „Wo steht es?“ aus dem Buchdetail und aus dem Scan-Ergebnis: das Regal mit dem hervorgehobenen Buch im Schema und auf dem Foto.
- Ein neues Regal lässt sich gleich mit der Anzahl der Bretter anlegen; die Karte zeigt eine Vorschau des Regalfotos und wie viele Fotos auf Claude warten.
- Auf dem Handy zoomt die App nicht mehr – weder bei doppeltem Tippen noch beim Schreiben in ein Feld.
- Notizen, Zitate und Markierungen zu Büchern – mit Seite, Person, Schlagwörtern und Fotos von Seiten; private Notizen siehst nur du.
- Text aus einer fotografierten Seite (OCR auf Slowakisch, Tschechisch, Englisch, Deutsch und Spanisch): markiere einen Absatz mit dem Finger oder der Maus und der Text landet im Zitat.
- Seite „Notizen“: alle Zitate und Notizen an einem Ort, Suche ohne Rücksicht auf diakritische Zeichen, Filter nach Art, Person und Schlagwort und Download als Markdown.
- Claude kann Notizen und Zitate lesen und neue vorschlagen (z. B. die Abschrift einer fotografierten Seite) – als Vorschlag zur Freigabe.
- Statistik: was eure Bibliothek enthält (Formate, Sprachen, Genres, Autoren, Räume, Jahrzehnte, Zuwachs, Ausleihen) und wer wie viel gelesen hat – nach Jahren und Monaten, Seiten, durchschnittliche Bewertung, meistgelesene Autoren und Genres. Mit demselben Filter wie die Bibliothek eingrenzbar; Claude kann sie auch zusammenfassen.
- Export der Bücher, die du gerade siehst (mit Filter und Reihenfolge): eine CSV-Tabelle mit den gewählten Spalten für Excel oder Google Tabellen, oder eine Seite zum Drucken oder Speichern als PDF – als Liste oder Katalog mit Umschlägen. Auch die Statistik lässt sich drucken; gedruckt wird immer im hellen Design.
- Automatische tägliche Sicherungen (Datenbank und Bilder in einer ZIP-Datei, die sich auch ohne Polica öffnen lässt), rotiert auf 7 tägliche, 4 wöchentliche und 12 monatliche. Der Serveradministrator findet „Serververwaltung“ im Kontomenü: jetzt sichern, herunterladen, Wiederherstellung prüfen, löschen und eine Anleitung zur Wiederherstellung. Eine fehlgeschlagene Sicherung oder eine fehlende Festplatte wird dort angezeigt.
- Benachrichtigungen an einem Ort (die Glocke im Kopfbereich, über alle deine Bibliotheken): Ausleihen vor und nach dem Termin, Vorschläge zum Prüfen für Verwalter und Probleme mit der Sicherung für den Serveradministrator.
- E-Mail (optional, wenn der Serveradministrator SMTP einrichtet): einmal täglich eine Zusammenfassung des Neuen – alles kommt nur einmal; in den Kontoeinstellungen abschaltbar. Eine Einladung mit E-Mail-Adresse verschickt Polica direkt. Der Serveradministrator sieht die E-Mail-Einstellungen und kann eine Test-E-Mail senden.
- Export der ganzen Bibliothek in den Bibliothekseinstellungen: ein ZIP mit allen Einträgen (JSON und CSV-Tabellen) und Bildern, das sich auch ohne Polica öffnen lässt. Beim Anlegen einer neuen Bibliothek kannst du es importieren – etwa für den Umzug auf einen anderen Server; der ganze Import lässt sich im Verlauf rückgängig machen.
- Bücher aus einer CSV-Tabelle importieren (Excel, Google Tabellen, eine andere App): Spalten den Buchfeldern zuordnen (Polica schlägt eine Zuordnung anhand der Kopfzeile vor), prüfen, wie viele Bücher hinzukommen, was als Duplikat übersprungen wird und welche Zeilen Fehler haben, dann hinzufügen. Autoren, Reihen und Regalbretter werden am Namen erkannt; der ganze Import lässt sich in einem Schritt rückgängig machen.
- Buch nach Umschlag hinzufügen: Fotografiere die Vorderseite, Polica liest Titel und Autor, sucht das Buch, und dein Foto wird sein Umschlag.
- Den Umschlag kannst du mit dem Handy fotografieren, aus einer Datei wählen, hineinziehen oder mit Strg+V einfügen. Markiere nur die vier Ecken – ein schräg fotografierter Umschlag wird gerade gerichtet.
- Das Scannen der ISBN funktioniert auch auf iPhone und iPad und in Browsern ohne eigenen Strichcodeleser.
- Mehrere Bücher auswählen: Strg (am Mac Cmd) + Klick, Umschalt + Klick für einen Bereich, langes Drücken auf dem Handy; „Alle auswählen“ (Strg+A) wählt alle gefundenen Bücher, Esc hebt die Auswahl auf.
- Die Bibliothekstabelle hat weitere Spalten – Genres, Verlag, ISBN, Sprache, Seiten, Standort, gelesen von, zuletzt beendet, Bewertung und Hinzufügedatum; nach Spalten sortierbar.
- Vorschläge von Claude lassen sich nach Art des Eintrags, Quelle und Sicherheit filtern und mit der Tastatur bearbeiten: J/K nächster und voriger, X auswählen, A genehmigen, R ablehnen, E bearbeiten und genehmigen.
- Wenn auf dem Server eine neue Version von Polica läuft, zeigt die App das an und lädt mit einem Tippen neu.
- Obálky knih: Leserbewertung (getrennt von den Bewertungen des Haushalts, auch als Tabellenspalte und Sortierung), die Annotation als Beschreibung des Buchs, das Inhaltsverzeichnis (durchsuchbarer Text und PDF) und Links zur Seite des Buchs auf Obálky knih und in anderen Katalogen (z. B. Databáze knih). „Aus Obálky knih ergänzen“ beim Buch, für ausgewählte Bücher und in den Einstellungen für die ganze Bibliothek ergänzt fehlende Umschläge und Angaben mit Fortschrittsanzeige; nichts wird überschrieben und alles lässt sich rückgängig machen.
- Serververwaltung → Integrationen: Der Instanz-Administrator schaltet Obálky knih, Google Books und Open Library ein, gibt den Google-Books-Schlüssel und den Kontakt für Open Library direkt in der App ein und testet die Verbindung. Der Schlüssel wird verschlüsselt gespeichert und nie wieder vollständig angezeigt; auf dem Server gesetzte Einstellungen haben Vorrang. Änderungen gelten sofort, ohne Neustart.
- E-Books und Hörbücher: Lade EPUB, PDF, MP3 oder M4B hoch, und Polica liest Titel, Autor, Umschlag und Kapitel aus, ergänzt die Angaben aus den Katalogen und nimmt das Buch in die Bibliothek auf.
- Die Seite „Dateien“: Fortschritt beim Hochladen und Dateien, bei denen das Buch unklar ist, die beschädigt sind oder die du schon hast.
- Ein Ordner auf dem Server: Dateien, die du hineinkopierst (auch ein Calibre-Export oder ein Hörbuch auf mehreren CDs), wandern von selbst in die Bibliothek.
- Dateien liegen in lesbaren Ordnern nach Autor und Titel, mit Umschlag und einer metadata.json; die Namensvorlage lässt sich in den Bibliothekseinstellungen ändern.
- Dateien auf der Buchseite: herunterladen, weiteres Format hinzufügen, Papierkorb. Endgültig löschen können nur Eigentümer und Verwalter.
- Bücher direkt in Polica lesen: Ein EPUB oder PDF öffnest du mit **Lesen** auf der Buchseite. Du blätterst durch Tippen, Wischen oder mit den Pfeiltasten, suchst im Buch, springst über das Inhaltsverzeichnis und wählst Papier (weiß, sepia, dunkel, schwarz), Schriftgröße, Schrift, Zeilenabstand und Ränder.
- Polica merkt sich, wo du aufgehört hast, für jede Person und auf allen Geräten. Angefangene Bücher stehen auch oben auf der Seite Lesen. Beginnst du ein Buch, zu dem es noch keinen Eintrag gibt, wird es als angefangen eingetragen (lässt sich rückgängig machen), und am Ende kannst du es mit einer Bewertung abschließen.
- Im Leser kannst du Text in vier Farben markieren, eine eigene Notiz dazu schreiben und Lesezeichen setzen. Markierungen stehen bei den Notizen zum Buch, und „Im Buch öffnen“ führt zur genauen Stelle zurück.
- Hörbuch-Player: MP3 und M4B startest du mit **Hören** auf der Buchseite, und sie laufen weiter, während du dich in Polica bewegst oder liest. Mit Kapiteln, Sprung um 15 Sekunden zurück und 30 vor, Tempo von 0,75× bis 2,5×, Einschlaftimer (auch am Kapitelende), Lesezeichen und Steuerung über Sperrbildschirm und Kopfhörer. Stelle und Tempo merkt er sich für jede Person.
- Genres: Ein Buch hat ein oder mehrere Genres aus einer festen Liste mit 43 Einträgen, in deiner Sprache. Du kannst danach filtern, sie gesammelt ändern und siehst sie in Statistik und Export. Beim Hinzufügen übernimmt Polica sie aus den Katalogen, für ältere Bücher ergänzt du sie in den Bibliothekseinstellungen; den Rest kann Claude vorschlagen. Themen bleiben freie Schlagwörter.
- Polica lässt sich auf Handy und Computer als App namens „Polica“ installieren, mit neuem Symbol: ein Buch mit Gänseblümchen.

### Verbessert
- Die Buchseite hat Reiter: Übersicht, Leseeinträge, Notizen sowie Ausgaben und Exemplare (der Reiter bleibt in der Adresse). Mit den Pfeilen oder den Tasten ← → gehst du zum vorherigen und nächsten Buch in der Reihenfolge, aus der du es in der Bibliothek geöffnet hast; die Übersicht zeigt weitere Bücher der Reihe und des Autors.
- Übersichtlichere Seiten: Der Inhalt beginnt weiter oben, auf dem Handy stehen drei Umschläge nebeneinander, seltene Aktionen sind im Menü „…“ und Schaltflächen sind für Finger größer.
- Die Schaltfläche „Hinzufügen“ auf dem Handy bietet alle Wege: Strichcode scannen, Titel oder ISBN eingeben, Umschlag fotografieren, ein ganzes Regalbrett fotografieren oder von Hand ausfüllen.
- Die Buchseite zeigt sofort, wo das Buch steht, an wen es verliehen ist und wer es liest oder gelesen hat.
- Die Bibliothek wechselst du im Kontomenü oben rechts; die Suche hat auf dem Handy die ganze Zeile.
- Der vollständige Export der Bibliothek kann auch E-Books und Hörbücher enthalten.
- Das Feld „Themen“ beim Bearbeiten eines Buchs heißt jetzt „Genres und Themen“, damit klar ist, dass das Genre dorthin gehört.
- Auf großen Monitoren nutzen Bibliothek, Listen, Wünsche, Ausleihen und Notizen die ganze Breite; auf sehr breiten Bildschirmen bekommen die Notizen eines Buchs eine eigene Spalte.
- Seiten springen beim Laden nicht mehr: Buchanzahl und Filter haben ihren Platz, Platzhalter zeigen, wo Bücher erscheinen, und die Bildlaufleiste ändert die Seitenbreite nicht.
- Sanfte Übergänge zwischen Seiten und ruhigere Animationen (sie beachten „Bewegung reduzieren“).
- Auswahlkreise verdecken keine Umschläge mehr; ein ausgewähltes Buch wird leicht kleiner und bekommt einen Rahmen. Sammelaktionen sind in einer schwebenden Leiste unten.
- Einheitliche Rundungen bei Umschaltern und Menüs (innere und äußere Ecken passen zusammen).
- Der Scanner bestätigt einen gelesenen Strichcode: Der Rahmen wird grün, zeigt die ISBN und ein kurzer Ton erklingt. Den Ton kannst du mit der Schaltfläche in der Ecke der Kamera ausschalten.
- Meldungen erscheinen über der schwebenden Aktionsleiste, statt sie zu verdecken.
- Der CSV-Import von Büchern und der Import einer ganzen Bibliothek zeigen ihren Fortschritt und brechen bei großen Dateien nicht mehr wegen Zeitüberschreitung ab (auch hinter Cloudflare Tunnel).
- Schnellerer Import vieler Bücher: Der Suchindex wird einmal am Ende statt nach jedem Buch aktualisiert.
- Die App läuft auf den neuesten Versionen von Python (3.15), Debian (13) und den verwendeten Bibliotheken.
- Barrierefreiheit: Jede Ansicht besteht eine automatische Prüfung nach WCAG 2.2 AA im hellen und dunklen Aussehen, und das Wichtigste lässt sich mit der Tastatur bedienen. Dünne Buchrücken in der Regalzeichnung sind etwas breiter, damit ein Finger sie trifft.

### Behoben
- Ein Buch zu öffnen und mit den Pfeilen zu blättern geht wieder schnell: Der Wechsel zu einem anderen Buch lädt nicht mehr die ganze Bibliothek neu, die Bücher um das geöffnete werden vorab geladen und der Inhalt blendet zwischen Büchern nicht mehr über, sodass die Pfeile sofort umschalten.
- ISBN-Scan auf dem iPhone: Ein neuer Leser von Polica, der in jedem Browser funktioniert, liest den Code jetzt im Livebild und auf Fotos. Neu ist auch die Schaltfläche „Strichcode fotografieren“ – die Kamera des Handys stellt auch aus der Nähe scharf – und ein Tipp, wenn ein Code länger nicht gelesen wird.
- Die Buchsuche in Google Books funktioniert wieder. Bisher blieb jede Suche ohne Ergebnis.
- Obálky knih ist standardmäßig aus, weil der Dienst nur registrierten Bibliotheken antwortet. Die Suche wartet daher nicht mehr darauf. Ein Server mit registrierter IP-Adresse kann ihn einschalten.

### Sicherheit
- Passwörter mit Argon2id geschützt; Schutz vor wiederholten Anmeldeversuchen.
- Schutz vor gefälschten Anfragen (CSRF) und strenge Sicherheits-Header.
- Hochgeladene Bilder werden neu kodiert und von versteckten Daten (z. B. GPS) befreit.
- Umschläge aus externen Quellen werden über den Server geladen – der Browser kontaktiert keine fremden Server.
- Der Kalender-Link wird nur als Hash gespeichert und funktioniert nicht mehr, sobald du ihn widerrufst oder die Person kein Mitglied der Bibliothek mehr ist.
- Claude verbindet sich per OAuth mit einer Bestätigung in Polica: Du wählst die Bibliothek und den Zugriff (lesen, vorschlagen). Zugangsdaten werden nur als Hash gespeichert, lassen sich jederzeit widerrufen und verlieren ihre Gültigkeit, sobald du kein Mitglied der Bibliothek mehr bist.
- Für das erste Konto brauchst du einen einmaligen Code aus dem Server-Log, damit niemand Fremdes eine neue Installation übernimmt. Ein vergessenes Passwort setzt der Betreiber des Servers mit dem Befehl reset-password zurück.
- Beim Ändern des Passworts kannst du auch Claude und Kalenderlinks trennen. Persönliche Notizen gelangen nicht in Vorschläge, die andere sehen, und Einladungen von Personen, die die Bibliothek verlassen haben, gelten nicht mehr.
