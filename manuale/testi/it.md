# Plane Designer
Manuale · versione 1.0.0
© 2026 Mirko Malisan · licenza GNU GPL 3.0

Plane Designer porta un aeromodello dall'idea a un'ala e a piani di coda già ottimizzati, pronti in STEP per CAD, CAM e stampi. Si parte da una procedura guidata, da un esempio o da una foto; il programma calcola prestazioni, stabilità, stallo e carichi, propone miglioramenti e fa provare il modello in un simulatore di volo.

!pre
La finestra principale: gruppi a sinistra, schede in alto, risultati sempre visibili sopra la scheda.

## Prima di usarlo
**I dati sono teorici e sperimentali.** Prestazioni, stabilità, resistenza, servi, baricentro e comportamento in volo sono stime e possono essere sbagliate. Vanno verificate con altri mezzi prima di costruire e di volare.

**La responsabilità è di chi usa il programma:** controllo dei risultati, costruzione, collaudo, volo, sicurezza di persone e cose, rispetto delle norme sul volo, sull'assicurazione e sulla registrazione. Nei limiti consentiti dalla legge l'autore non risponde di danni che derivano dal programma, dai suoi risultati o dai file esportati.

Queste condizioni compaiono al primo avvio: senza accettarle il programma non si apre.

## Installare e avviare
Servono Python tra 3.11 e 3.14 (python.org) e, solo la prima volta, internet per scaricare le librerie. Poi il programma lavora senza rete e non invia dati.

| Sistema | Come si avvia |
|---|---|
| macOS | doppio clic su avvia.command. Se il sistema lo blocca: apri il Terminale, scrivi bash e uno spazio, trascina dentro il file e premi Invio |
| Windows (sperimentale) | doppio clic su avvia.bat |
| Linux (sperimentale) | sh avvia.sh dalla cartella del programma |

Su Windows e Linux il programma non è stato provato dall'autore; radiocomando USB e suono funzionano solo su macOS.

Al primo avvio scegli la lingua e accetta le condizioni. La lingua si cambia poi dal menu **Lingua** e vale dal prossimo avvio. I progetti si aprono in qualsiasi lingua.

## Il primo modello
1. **File > Nuovo modello guidato:** scegli tipo di modello, misure e profili. Alla fine il programma ottimizza ala, coda e parti mobili e mostra il confronto con un modello tipico.
2. Guarda gli **avvisi** sopra le schede. **Risolvi** prova a correggere il difetto e dice che cosa è cambiato; se non ci riesce il progetto resta com'era.
3. Ritocca le misure a sinistra: i risultati si aggiornano da soli.
4. Prova il modello nel **Simulatore** e nelle **Prove di volo**.
5. Esporta lo **STEP** dell'ala e dei piani di coda.

!guida
Il modello guidato.

Tipi di modello: alianti da termica, RES e veloci da pendio, motoalianti, acrobatici, trainer, warbird, jet EDF, tuttala a freccia e dritti.

**File > Nuovo modello da foto o disegno** ricava invece il progetto da una vista dall'alto e, se c'è, da una di fianco. Segni due punti di distanza nota, trascini i nodi sui contorni e scegli se tenere la forma o ottimizzarla. Per un modello esistente ottieni il baricentro consigliato e quanto piombo serve.

## Le schede
| Gruppo | Schede |
|---|---|
| Modello | Vista 3D, Confronto |
| Ala | Disegno, Profili, Ottimizza, Parti mobili |
| Corpo | Fusoliera, Coda, Motore |
| Prestazioni | Polari, Virata |
| Analisi | Stallo, Galleria del vento, Stabilità, Flap interni (solo senza coda) |
| Struttura | Longherone, Carichi, Servi |
| Volo | Simulatore, Prove di volo, Radio, Taratura |

**Avanti**, in alto a destra, le percorre in ordine. ⌘1 … ⌘7 (Ctrl su Windows e Linux) aprono i gruppi. Il pulsante accanto al nome del progetto mostra o nasconde le dimensioni.

## Ala
!dis
Il disegno dell'ala.

- **Disegno:** pianta a trapezi, a curva o disegnata a mano, anche sopra un'immagine. Legge e salva i file di PlanformCreator2.
- **Profili:** oltre 2000 profili da confrontare, ottimizzare e combinare. **Cambia profilo** propone i migliori per le misure del tuo modello.
- **Ottimizza:** **Ottimizza tutto** sceglie insieme pianta, svergolo, coda e margine statico per la missione. Apertura e profilo di radice restano i tuoi. La forma nuova compare sopra quella di partenza.

!ott
L'ottimizzazione dell'intero modello.

### Parti mobili
Muovi i comandi e guarda la sezione alla cerniera: in rosso il punto in cui la parte mobile tocca quella fissa. **Ottimizza le parti mobili** cerca profondità, lunghezza e corsa di alettoni, flap, elevatore, direzionale e aerofreni, con le leve dei servi.

**Gli alettoni seguono i flap**, nel riquadro Flap e alettoni, decide se nelle fasi di volo si muove tutto il bordo d'uscita o solo i flap. In atterraggio scendono sempre solo i flap.

!mob
Parti mobili: comandi, corsa libera e sezione alla cerniera.

## Fusoliera, coda e motore
La **fusoliera** è un'indicazione aerodinamica: forme tipiche, componenti interni, baricentro e zavorra. Nel riquadro Motore il carrello può essere fisso, retrattile (fa resistenza solo da aperto) o assente.

La **coda** può essere convenzionale, a T o a V, trapezia, ellittica o a spline; ci sono anche canard e tuttala. La scheda dà misure da costruire, calettamento e punto neutro.

Il **motore** è un'elica o una ventola intubata. **Proponi un gruppo** cerca la combinazione più leggera per la spinta voluta.

## Analisi e struttura
!sta
Dove e quando comincia lo stallo.

- **Stallo:** l'ala è colorata secondo quanto è vicina allo stallo, con punto d'inizio, incidenza e velocità.
- **Galleria del vento:** filetti d'aria, forze, vortici e pressione sul profilo.
- **Stabilità:** come il modello risponde da solo a un disturbo, e cosa cambiare. Il baricentro si prova senza toccare il progetto.
- **Flap interni:** nei modelli senza coda, quanto devono essere lunghi i flap perché il muso non si muova, e le regolazioni del butterfly.
- **Longherone, Carichi, Servi:** solette, baionetta, flutter, carichi ammessi e coppia minima dei servi. Fusoliera, coda e parti mobili non sono verificate.

!gal
La galleria del vento.

## Simulatore
Serve a valutare prestazioni, stabilità, stallo ed effetto di baricentro e carico alare, con la stessa fisica delle altre schede.

!sim
Il simulatore al pendio.

| Tasto | Effetto |
|---|---|
| Spazio, R | vola o pausa, ricomincia |
| Frecce | alettoni ed elevatore (↓ tira) |
| A D | direzionale |
| W S | motore |
| F | flap |
| B | aerofreni o butterfly |
| G | carrello retrattile |
| T | sgancia il cavo |
| Q E | baricentro avanti e indietro |
| C, + − 0 | visuale e zoom |

- **Assistito** aiuta a pilotare; **Diretto** lascia il modello com'è ed è il modo giusto per giudicarlo.
- **Corse:** normali, ampie o piene (tutta quella meccanica).
- Si parte in volo, a mano, da terra, al verricello o all'elastico, in pianura o al pendio. C'è il percorso F3F cronometrato.
- **Massa in volo** e **Baricentro in volo** si cambiano mentre voli.
- **Radiocomando USB (macOS):** collegalo in modalità joystick, poi **Canali e calibrazione…**. Si assegnano anche interruttori e un potenziometro per i flap.

**Prove di volo** ripete gli stessi comandi su tre baricentri o tre carichi alari e confronta planata, stabilità, virata, stallo e rollio.

**Radio** dà corse, differenziale e fasi di volo in un foglio PDF. **Taratura** corregge il calcolo con planate e pesi misurati.

!prv
Prove di volo su tre versioni.

## Esportare
| Voce | A cosa serve |
|---|---|
| Modello in STEP | ala e coda come solidi lisci, intere o con le superfici mobili separate |
| Stampi in STEP | due semistampi in negativo per ogni superficie, con flange e fori per i perni |
| Plug in STEP | due mezzi modelli in positivo su cui laminare gli stampi, con fori passanti per i perni o senza |
| STL e DXF | parti piene; sezioni e pianta 1:1 |
| Profili .dat e polari CSV | per altri programmi, anche XFLR5 |
| AI Foam Cut | progetto per il taglio a filo caldo |

!stampo
L'esportazione degli stampi.

Prima di tagliare, stampare o fresare controlla sempre le misure del file.

## Come calcola
Le polari dei profili le calcola **NeuralFoil**. Ala e piani di coda sono calcolati con un **metodo a reticolo di vortici (VLM) proprio, sul modello di XFLR5**; il programma non contiene codice di XFLR5. La resistenza viscosa viene letta dalle polari, al Reynolds di ogni striscia dell'ala.

La pianta a curva segue il metodo di **PlanformCreator2** di jxjo.

**Limiti principali:** oltre lo stallo le forze sono stime; il reticolo non vede fusoliera e interferenze; butterfly, aerofreni e flap molto abbassati sono approssimati; le masse sono valori tipici finché non scrivi le tue. Il primo volo si fa con il baricentro prudente e in condizioni facili.

## Licenza
Plane Designer è software libero con licenza GNU GPL 3.0: puoi usarlo, studiarlo, modificarlo e ridistribuirlo. Chi lo ridistribuisce, anche modificato, mantiene la stessa licenza, il codice disponibile e il nome dell'autore. Il testo completo è nel file LICENSE; librerie e riconoscimenti sono in NOTICE.md.
