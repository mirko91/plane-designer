# Plane Designer

[English](README.md) · **Italiano** · [Deutsch](README.de.md)

Progetta e ottimizza ali e piani di coda di aeromodelli, poi provali in un simulatore di volo.

![Modello e risultati principali](manuale/immagini/it/pre.jpg)

Plane Designer è un'app desktop che porta un aeromodello dall'idea a un'ala e a piani di coda ottimizzati, esportati in file STEP puliti per CAD, CAM e stampi. Nasce per gli alianti e gestisce anche motoalianti, acrobatici, trainer, warbird, jet EDF e tuttala. L'interfaccia è in italiano, inglese e tedesco.

> [!WARNING]
> **Dati teorici e sperimentali.** Tutti i risultati sono stime e possono essere sbagliati: verificali prima di costruire e di volare. La responsabilità dell'uso del programma e del modello è dell'utilizzatore finale. Nei limiti consentiti dalla legge non c'è garanzia e l'autore non risponde dei danni. Queste condizioni si accettano al primo avvio.

## Che cosa fa

- **Partenza guidata:** da poche misure, da un esempio o ricalcando una foto o un trittico.
- **Ottimizzazione:** pianta, svergolo, profili, coda e parti mobili insieme, per la missione scelta; oltre 2000 profili compresi.
- **Analisi:** polari, stallo lungo l'ala, stabilità e modi naturali, galleria del vento, longherone, carichi e flutter, servi.
- **Simulatore di volo:** pianura, termiche o pendio, verricello ed elastico, percorso F3F, radiocomando USB (macOS). Serve a valutare prestazioni, stabilità, baricentro e carico alare.
- **Prove di volo automatiche** che confrontano tre baricentri o carichi alari con gli stessi comandi.
- **Esportazione:** STEP (ala, coda, superfici mobili, stampi e plug), STL, DXF, profili .dat, polari CSV, progetti per AI Foam Cut.

## Schermate

| <img src="manuale/immagini/it/ott.jpg" alt="Ottimizzazione" width="420"><br><sub>Ottimizzazione</sub> | <img src="manuale/immagini/it/sta.jpg" alt="Analisi dello stallo" width="420"><br><sub>Analisi dello stallo</sub> |
|---|---|
| <img src="manuale/immagini/it/gal.jpg" alt="Galleria del vento" width="420"><br><sub>Galleria del vento</sub> | <img src="manuale/immagini/it/sim.jpg" alt="Simulatore" width="420"><br><sub>Simulatore</sub> |

![Stampi in STEP](manuale/immagini/it/stampo.jpg)

## Per iniziare

Serve [Python](https://www.python.org/downloads/) tra 3.11 e 3.14. Scarica questo repository (**Code > Download ZIP**), estrailo e apri il file di avvio. Il primo avvio scarica le librerie e richiede qualche minuto; poi l'app lavora senza rete e non invia dati.

| Sistema | Avvio |
|---|---|
| macOS | doppio clic su `avvia.command` |
| Windows | doppio clic su `avvia.bat` (sperimentale) |
| Linux | `sh avvia.sh` (sperimentale) |

Se macOS blocca il file, apri il Terminale, scrivi `bash` seguito da uno spazio, trascina `avvia.command` nella finestra e premi Invio. I file di avvio per Windows e Linux non sono stati provati dall'autore: le segnalazioni sono benvenute.

## Manuale

[Italiano (PDF)](manuale/Plane-Designer-it.pdf) · [English (PDF)](manuale/Plane-Designer-en.pdf) · [Deutsch (PDF)](manuale/Plane-Designer-de.pdf). Note tecniche su metodi e limiti: [LEGGIMI.md](LEGGIMI.md).

## Come calcola

Le polari dei profili le calcola [NeuralFoil](https://github.com/peterdsharpe/NeuralFoil). Ala e piani di coda sono calcolati con un metodo a reticolo di vortici (VLM) proprio, sul modello di XFLR5; non contiene codice di XFLR5. La pianta a curva segue il metodo di [PlanformCreator2](https://github.com/jxjo/PlanformCreator2) di jxjo.

## Licenza e riconoscimenti

© 2026 Mirko Malisan. Software libero con licenza [GNU GPL 3.0](LICENSE): puoi usarlo, studiarlo, modificarlo e condividerlo. Se lo distribuisci, anche modificato, mantieni la stessa licenza, rendi disponibile il codice e conserva il nome dell'autore. Librerie e riconoscimenti sono in [NOTICE.md](NOTICE.md).
