# Plane Designer
Handbuch · Version 1.0.0
© 2026 Mirko Malisan · Lizenz GNU GPL 3.0

Plane Designer führt ein Flugmodell von der Idee zu einem optimierten Flügel und Leitwerk, fertig als STEP für CAD, CAM und Formenbau. Du beginnst mit einem Assistenten, einem Beispiel oder einem Foto; das Programm berechnet Leistung, Stabilität, Strömungsabriss und Lasten, schlägt Verbesserungen vor und lässt dich das Modell im Flugsimulator ausprobieren.

!pre
Das Hauptfenster: links die Gruppen, oben die Reiter, darüber immer die wichtigsten Ergebnisse.

## Vor der Benutzung
**Die Daten sind theoretisch und experimentell.** Leistung, Stabilität, Festigkeit, Servos, Schwerpunkt und Flugverhalten sind Schätzungen und können falsch sein. Prüfe sie vor dem Bauen und Fliegen auf anderem Weg.

**Verantwortlich ist, wer das Programm benutzt:** für die Prüfung der Ergebnisse, für Bau, Erprobung und Flug, für die Sicherheit von Personen und Sachen sowie für die Einhaltung der Flug-, Versicherungs- und Registrierungsvorschriften. Soweit gesetzlich zulässig, haftet der Autor nicht für Schäden durch das Programm, seine Ergebnisse oder die exportierten Dateien.

Diese Bedingungen erscheinen beim ersten Start: Ohne Zustimmung öffnet sich das Programm nicht.

## Installieren und starten
Nötig sind Python 3.11 bis 3.14 (python.org) und nur beim ersten Mal Internet, um die Bibliotheken zu laden. Danach arbeitet das Programm offline und sendet keine Daten.

| System | So startest du |
|---|---|
| macOS | Doppelklick auf avvia.command. Falls das System die Datei blockiert: Terminal öffnen, bash und ein Leerzeichen eingeben, die Datei hineinziehen und die Eingabetaste drücken |
| Windows (experimentell) | Doppelklick auf avvia.bat |
| Linux (experimentell) | sh avvia.sh im Programmordner |

Unter Windows und Linux hat der Autor das Programm nicht getestet; USB-Fernsteuerung und Ton funktionieren nur unter macOS.

Wähle beim ersten Start die Sprache und stimme den Bedingungen zu. Die Sprache lässt sich später im Menü **Sprache** ändern und gilt ab dem nächsten Start. Projekte lassen sich in jeder Sprache öffnen.

## Das erste Modell
1. **Datei > Neues Modell mit Assistent:** Wähle Modelltyp, Maße und Profile. Am Ende optimiert das Programm Flügel, Leitwerk und Ruder und zeigt den Vergleich mit einem typischen Modell.
2. Beachte die **Warnungen** über den Reitern. **Beheben** versucht, den Mangel zu korrigieren, und nennt die Änderungen; gelingt es nicht, bleibt das Projekt unverändert.
3. Passe links die Maße an: Die Ergebnisse aktualisieren sich von selbst.
4. Probiere das Modell im **Simulator** und in den **Flugversuchen** aus.
5. Exportiere Flügel und Leitwerk als **STEP**.

!guida
Der Assistent.

Modelltypen: Thermiksegler, RES-Segler, schnelle Hangsegler, Motorsegler, Kunstflugmodelle, Trainer, Warbirds, EDF-Jets, gepfeilte Nurflügel und Bretter.

**Datei > Neues Modell aus Foto oder Zeichnung** leitet das Projekt aus einer Draufsicht und, falls vorhanden, einer Seitenansicht ab. Du markierst zwei Punkte mit bekanntem Abstand, ziehst die Knoten auf die Umrisse und entscheidest, ob die Form bleibt oder optimiert wird. Für ein vorhandenes Modell erhältst du den empfohlenen Schwerpunkt und den nötigen Ballast.

## Die Reiter
| Gruppe | Reiter |
|---|---|
| Modell | 3D-Ansicht, Vergleich |
| Flügel | Zeichnung, Profile, Optimieren, Ruder und Klappen |
| Rumpf | Rumpf, Leitwerk, Motor |
| Leistung | Polaren, Kurve |
| Analyse | Strömungsabriss, Windkanal, Stabilität, Innenklappen (nur schwanzlos) |
| Struktur | Holm, Lasten, Servos |
| Flug | Simulator, Flugversuche, Sender, Abgleich |

**Weiter** oben rechts führt der Reihe nach hindurch. ⌘1 … ⌘7 (Strg unter Windows und Linux) öffnen die Gruppen. Die Schaltfläche neben dem Projektnamen blendet die Maße ein oder aus.

## Flügel
!dis
Die Flügelzeichnung.

- **Zeichnung:** Grundriss aus Trapezen, als Kurve oder frei gezeichnet, auch über einem Bild. Liest und speichert Dateien von PlanformCreator2.
- **Profile:** über 2000 Profile zum Vergleichen, Optimieren und Kombinieren. **Profil wechseln** schlägt die besten für die Maße deines Modells vor.
- **Optimieren:** **Alles optimieren** wählt Grundriss, Schränkung, Leitwerk und Stabilitätsmaß gemeinsam für die Aufgabe. Spannweite und Wurzelprofil bleiben. Die neue Form erscheint über der ursprünglichen.

!ott
Optimierung des ganzen Modells.

### Ruder und Klappen
Bewege die Ruder und betrachte den Schnitt am Scharnier: Rot markiert ist die Stelle, an der das bewegliche Teil das feste berührt. **Ruder und Klappen optimieren** sucht Tiefe, Länge und Ausschlag von Querruder, Klappen, Höhenruder, Seitenruder und Störklappen samt Servohebeln.

**Querruder folgen den Klappen** im Feld für Klappen und Querruder legt fest, ob sich in den Flugphasen die ganze Hinterkante oder nur die Klappen bewegen. Zur Landung gehen immer nur die Klappen nach unten.

!mob
Ruder und Klappen: Steuerung, Freigang und Schnitt am Scharnier.

## Rumpf, Leitwerk und Motor
Der **Rumpf** ist ein aerodynamischer Anhalt: typische Formen, Einbauten, Schwerpunkt und Ballast. Im Feld Motor lässt sich das Fahrwerk als fest, einziehbar (Widerstand nur ausgefahren) oder nicht vorhanden wählen.

Das **Leitwerk** kann konventionell, als T- oder V-Leitwerk ausgeführt sein, mit trapezförmigem, elliptischem oder Spline-Umriss; auch Enten und Nurflügel sind möglich. Der Reiter nennt Baumaße, Einstellwinkel und Neutralpunkt.

Der **Motor** treibt einen Propeller oder einen Impeller an. **Antrieb vorschlagen** sucht die leichteste Kombination für den gewünschten Schub.

## Analyse und Struktur
!sta
Wo und wann der Strömungsabriss beginnt.

- **Strömungsabriss:** Der Flügel ist nach seiner Nähe zum Abriss eingefärbt, mit Beginn, Anstellwinkel und Geschwindigkeit.
- **Windkanal:** Stromfäden, Kräfte, Wirbel und Druck am Profil.
- **Stabilität:** wie das Modell von selbst auf eine Störung antwortet und was zu ändern ist. Ein anderer Schwerpunkt lässt sich ohne Änderung am Projekt probieren.
- **Innenklappen:** bei schwanzlosen Modellen die Klappenlänge, bei der sich die Nase nicht bewegt, und die Butterfly-Einstellungen.
- **Holm, Lasten, Servos:** Holmgurte, Flächenverbinder, Flattern, zulässige Lasten und Mindestmoment der Servos. Rumpf, Leitwerk und Ruder werden nicht geprüft.

!gal
Der Windkanal.

## Simulator
Er dient dazu, Leistung, Stabilität, Strömungsabriss und den Einfluss von Schwerpunkt und Flächenbelastung zu beurteilen, mit derselben Physik wie die anderen Reiter.

!sim
Der Simulator am Hang.

| Taste | Wirkung |
|---|---|
| Leertaste, R | fliegen oder Pause, Neustart |
| Pfeile | Querruder und Höhenruder (↓ zieht) |
| A D | Seitenruder |
| W S | Gas |
| F | Klappen |
| B | Störklappen oder Butterfly |
| G | Einziehfahrwerk |
| T | Seil ausklinken |
| Q E | Schwerpunkt vor und zurück |
| C, + − 0 | Ansicht und Zoom |

- **Assistiert** hilft beim Steuern; **Direkt** lässt das Modell, wie es ist, und eignet sich zum Beurteilen.
- **Ausschläge:** normal, groß oder voll (der ganze mechanische Weg).
- Start im Flug, aus der Hand, vom Boden, mit Winde oder Gummiseil, in der Ebene oder am Hang. Eine F3F-Strecke mit Zeitnahme ist dabei.
- Masse und Schwerpunkt lassen sich im Flug ändern.
- **USB-Fernsteuerung (macOS):** im Joystick-Modus anschließen, dann **Kanäle und Kalibrierung…** öffnen. Auch Schalter und ein Drehregler für die Klappen lassen sich zuweisen.

**Flugversuche** wiederholt dieselben Steuereingaben mit drei Schwerpunkten oder drei Flächenbelastungen und vergleicht Gleitflug, Stabilität, Kurve, Abriss und Rollen.

**Sender** liefert Ausschläge, Differenzierung und Flugphasen als PDF-Blatt. **Abgleich** korrigiert die Berechnung mit gemessenen Gleitflügen und Massen.

!prv
Flugversuche mit drei Varianten.

## Exportieren
| Eintrag | Zweck |
|---|---|
| Modell als STEP | Flügel und Leitwerk als glatte Volumenkörper, ganz oder mit getrennten Rudern |
| Formen als STEP | zwei negative Formhälften je Fläche, mit Flanschen und Stiftbohrungen |
| Urmodelle als STEP | zwei positive Halbmodelle zum Abformen, mit durchgehenden Stiftbohrungen oder ohne |
| STL und DXF | massive Teile; Schnitte und Grundriss 1:1 |
| Profile .dat und Polaren CSV | für andere Programme, auch XFLR5 |
| AI Foam Cut | Projekt zum Schneiden mit Heißdraht |

!stampo
Export der Formen.

Prüfe vor dem Schneiden, Drucken oder Fräsen immer die Maße in der Datei.

## So wird gerechnet
Die Profilpolaren berechnet **NeuralFoil**. Flügel und Leitwerk berechnet ein **eigenes Wirbelgitterverfahren (VLM) nach dem Vorbild von XFLR5**; das Programm enthält keinen Code von XFLR5. Der Reibungswiderstand wird bei der Reynoldszahl jedes Flügelstreifens aus den Polaren gelesen.

Der Kurvengrundriss folgt der Methode von **PlanformCreator2** von jxjo.

**Wichtigste Grenzen:** Jenseits des Strömungsabrisses sind die Kräfte Schätzungen; das Gitter erfasst weder Rumpf noch Interferenz; Butterfly, Störklappen und stark gesenkte Klappen sind angenähert; die Massen sind typische Werte, bis du deine eigenen einträgst. Mache den Erstflug mit vorsichtigem Schwerpunkt und unter einfachen Bedingungen.

## Lizenz
Plane Designer ist freie Software unter der GNU GPL 3.0: Du darfst es benutzen, untersuchen, ändern und weitergeben. Wer es weitergibt, auch verändert, behält dieselbe Lizenz, den verfügbaren Quellcode und den Namen des Autors bei. Der vollständige Text steht in LICENSE, Bibliotheken und Danksagungen in NOTICE.md.
