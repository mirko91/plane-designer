# Plane Designer

[English](README.md) · [Italiano](README.it.md) · **Deutsch**

Flügel und Leitwerke von Flugmodellen entwerfen, optimieren und im Flugsimulator ausprobieren.

![Modell und wichtigste Ergebnisse](manuale/immagini/de/pre.jpg)

Plane Designer ist eine Desktop-App, die ein Flugmodell von der Idee zu einem optimierten Flügel und Leitwerk führt, exportiert als saubere STEP-Dateien für CAD, CAM und Formenbau. Sie ist vor allem für Segler gedacht und beherrscht auch Motorsegler, Kunstflugmodelle, Trainer, Warbirds, EDF-Jets und Nurflügel. Die Oberfläche gibt es auf Deutsch, Englisch und Italienisch.

> [!WARNING]
> **Theoretische und experimentelle Daten.** Alle Ergebnisse sind Schätzungen und können falsch sein: Prüfe sie vor dem Bauen und Fliegen. Für die Nutzung des Programms und des Modells ist der Endnutzer verantwortlich. Soweit gesetzlich zulässig, besteht keine Gewährleistung und der Autor haftet nicht für Schäden. Diesen Bedingungen stimmst du beim ersten Start zu.

## Was es kann

- **Geführter Einstieg:** aus wenigen Maßen, aus einem Beispiel oder durch Nachzeichnen eines Fotos oder einer Dreiseitenansicht.
- **Optimierung:** Grundriss, Schränkung, Profile, Leitwerk und Ruder gemeinsam für die gewählte Aufgabe; über 2000 Profile sind dabei.
- **Analyse:** Polaren, Strömungsabriss entlang der Spannweite, Stabilität und Eigenbewegungen, Windkanal, Holm, Lasten und Flattern, Servos.
- **Flugsimulator:** Ebene, Thermik oder Hang, Winde und Gummiseil, F3F-Strecke, USB-Fernsteuerung (macOS). Er dient zum Beurteilen von Leistung, Stabilität, Schwerpunkt und Flächenbelastung.
- **Automatische Flugversuche**, die drei Schwerpunkte oder Flächenbelastungen mit gleichen Steuereingaben vergleichen.
- **Export:** STEP (Flügel, Leitwerk, Ruder, Formen und Urmodelle), STL, DXF, Profile .dat, Polaren CSV, Projekte für AI Foam Cut.

## Bildschirmfotos

| <img src="manuale/immagini/de/ott.jpg" alt="Optimierung" width="420"><br><sub>Optimierung</sub> | <img src="manuale/immagini/de/sta.jpg" alt="Analyse des Strömungsabrisses" width="420"><br><sub>Analyse des Strömungsabrisses</sub> |
|---|---|
| <img src="manuale/immagini/de/gal.jpg" alt="Windkanal" width="420"><br><sub>Windkanal</sub> | <img src="manuale/immagini/de/sim.jpg" alt="Simulator" width="420"><br><sub>Simulator</sub> |

![Formen als STEP](manuale/immagini/de/stampo.jpg)

## Erste Schritte

Nötig ist [Python](https://www.python.org/downloads/) 3.11 bis 3.14. Lade dieses Repository herunter (**Code > Download ZIP**), entpacke es und öffne die Startdatei. Der erste Start lädt die Bibliotheken und dauert einige Minuten; danach arbeitet die App offline und sendet keine Daten.

| System | Start |
|---|---|
| macOS | Doppelklick auf `avvia.command` |
| Windows | Doppelklick auf `avvia.bat` (experimentell) |
| Linux | `sh avvia.sh` (experimentell) |

Falls macOS die Datei blockiert, öffne das Terminal, gib `bash` und ein Leerzeichen ein, ziehe `avvia.command` in das Fenster und drücke die Eingabetaste. Die Startdateien für Windows und Linux hat der Autor nicht getestet; Rückmeldungen sind willkommen.

## Handbuch

[Deutsch (PDF)](manuale/Plane-Designer-de.pdf) · [English (PDF)](manuale/Plane-Designer-en.pdf) · [Italiano (PDF)](manuale/Plane-Designer-it.pdf). Technische Hinweise zu Methoden und Grenzen, auf Italienisch: [LEGGIMI.md](LEGGIMI.md).

## So wird gerechnet

Die Profilpolaren berechnet [NeuralFoil](https://github.com/peterdsharpe/NeuralFoil). Flügel und Leitwerk berechnet ein eigenes Wirbelgitterverfahren (VLM) nach dem Vorbild von XFLR5; das Programm enthält keinen Code von XFLR5. Der Kurvengrundriss folgt der Methode von [PlanformCreator2](https://github.com/jxjo/PlanformCreator2) von jxjo.

## Lizenz und Danksagungen

© 2026 Mirko Malisan. Freie Software unter der [GNU GPL 3.0](LICENSE): Du darfst sie benutzen, untersuchen, ändern und weitergeben. Wenn du sie weitergibst, auch verändert, behalte dieselbe Lizenz bei, stelle den Quellcode bereit und nenne weiterhin den Autor. Bibliotheken und Danksagungen stehen in [NOTICE.md](NOTICE.md).
