# Plane Designer

App desktop in Python per progettare e ottimizzare ali e piani di coda di aeromodelli: alianti, motoalianti, acrobatici, trainer, warbird, jet con ventola intubata (EDF) e tuttala.
Il risultato è un file STEP pulito, pronto per CAD, CAM e stampi. La fusoliera è solo un'indicazione aerodinamica.


## Avvio

- **Mac:** doppio clic su `avvia.command`. Il primo avvio installa le librerie in
  `~/Library/Application Support/Plane Designer`. Se macOS blocca il file, apri il Terminale, scrivi `bash `, trascina
  dentro `avvia.command` e premi Invio.
- **Windows:** doppio clic su `avvia.bat`. **Linux:** `sh avvia.sh`. Sono sperimentali: non sono stati provati. Radiocomando USB e suono funzionano solo su macOS.

Serve Python tra 3.11 e 3.14. Durante il caricamento una schermata con l'icona dice a che punto è.

Al primo avvio si sceglie la lingua (italiano, inglese o tedesco) e si accettano le condizioni d'uso: senza, il programma non si apre. La lingua si cambia dal menu Lingua e vale dal
prossimo avvio; i progetti si aprono in tutte le lingue, perché i nomi salvati restano in italiano. Il manuale nelle tre lingue è in `manuale/` e si apre dal menu Aiuto.

## Come si usa

La barra a sinistra ha sette gruppi (⌘1 … ⌘7); le schede del gruppo scelto stanno in fila in alto:

| Gruppo | Schede |
|---|---|
| Modello | Vista 3D, Confronto |
| Ala | Disegno, Profili, Ottimizza, Parti mobili |
| Corpo | Fusoliera, Coda, Motore |
| Prestazioni | Polari, Virata |
| Analisi | Stallo, Galleria del vento, Stabilità, Flap interni |
| Struttura | Longherone, Carichi, Servi |
| Volo | Simulatore, Prove di volo, Radio, Taratura |

Sopra le schede compaiono gli avvisi. «Risolvi» accanto a un avviso prova a correggerlo e poi dice cosa è cambiato, baricentro compreso; «Annulla» torna indietro:

- stabilità direzionale bassa: la deriva cresce quanto basta (nella coda a V fatta a mano si alzano i pannelli);
- deriva centrale che non poggia sulla fusoliera: la fusoliera si allunga fino in fondo alla deriva;
- stallo che parte vicino alla punta: prova svergolo, punta più larga a pari superficie e, negli alianti con un solo profilo, profili adattati
  lungo l'ala. Tra le soluzioni che funzionano sceglie quella che toglie meno prestazioni. Un'ala disegnata a mano non cambia forma, solo svergolo e profili;
- elevoni troppo alzati nei modelli senza coda: prova profili più autostabili, di libreria o ritoccati su misura, e con la freccia anche più svergolo. Il margine statico non cambia,
  perché smorza il beccheggio. Il profilo nuovo vale solo se lo stallo non sale oltre il 5%, l'oscillazione lenta si spegne (o almeno non peggiora) e in una prova di volo il modello tutto cabrato
  non si rovescia. Se l'ala ha più profili li sostituisce tutti con uno.

Se l'avviso non sparisce, o se ne nascerebbe un altro, il progetto resta com'era e il programma spiega perché. Una deriva troppo grande non dà avvisi.

«Avanti», in alto a destra, apre la scheda successiva e a fine gruppo passa a quello dopo.
Ogni gruppo riapre l'ultima scheda usata; ⌘⌥← e ⌘⌥→ passano alla scheda vicina e il menu Schede le elenca tutte. Il pulsante accanto al
nome del progetto mostra o nasconde le dimensioni, separatamente per ogni gruppo: in Analisi, Struttura e Volo partono nascoste.
In alto a destra ci sono annulla, ripeti, salva ed esporta.

1. **File > Nuovo modello guidato:** tipo, misure, profili consigliati ai tuoi Reynolds, struttura. Il modello nasce già
   dimensionato sui carichi. Con «Nuovo da esempio» parti invece da un modello tipico.
   **File > Nuovo modello da foto o disegno** parte invece da un'immagine, vedi sotto.
2. Inserisci a sinistra le tue dimensioni. I risultati si aggiornano da soli. Nel disegno del modello le parti mobili hanno un
   colore proprio: alettoni o elevoni, flap (solo se una fase di volo li usa) e timoni.
   Inizio e fine di flap e alettoni si scelgono nel riquadro Flap e alettoni, in percentuale della semiala; sotto compare la lunghezza in mm.
   «Gli alettoni seguono i flap» decide se nelle fasi di volo si muove tutto il bordo d'uscita o solo i flap: vale per prestazioni, ottimizzazioni, simulatore, snap flap, smussi e scheda Radio. Si sceglie anche nella creazione guidata.
   Nei modelli di partenza l'efficienza massima non cambia; con i soli flap la velocità di stallo sale dello 0,3-4%. In atterraggio scendono comunque solo i flap.
   Con il motore si vedono anche ogiva ed elica: il diametro è quello della scheda Motore, altrimenti è stimato da spinta e giri; il passo è quello indicato. Servono al
   disegno e al simulatore, non entrano in STL e STEP.
3. **Disegno ala:** pianta a trapezi, a curva (ellittica, sovraellittica o libera) o **disegnata**: bordo d'attacco e bordo
   d'uscita sono linee e curve libere, che puoi ricalcare da una foto o da una tavola. Apre e salva i file di PlanformCreator2. Il tipo di coda, anche a V, si sceglie in alto a sinistra.
   **Ricalcare un'immagine** (ala disegnata): aprila o trascinala sul disegno, «Scala» per segnare due punti e scriverne la
   distanza vera, «Sposta» per centrarla. Trascina i nodi; doppio clic su una linea ne aggiunge uno, Canc lo toglie, le frecce
   lo spostano di 1 mm (0,1 con Maiusc). Ogni nodo può essere liscio o uno spigolo e ogni tratto curvo o dritto. Nel progetto
   si salva il percorso dell'immagine, non l'immagine: se sposti il file la forma resta e lo sfondo sparisce.
4. **Fusoliera:** otto forme tipiche con lunghezza, larghezza e altezza, più la larghezza all'altezza dell'ala e della deriva (0 = quella della forma). Se scegli la larghezza all'ala, le due semiali partono dai fianchi a quella distanza (50 mm = 50 mm tra le radici) e l'apertura totale cresce; con quella alla deriva fanno lo stesso i due lati del piano orizzontale o della coda a V, se sono attaccati alla fusoliera. Con 0 si uniscono in mezzeria. Nel calcolo la portanza dell'ala continua dentro la fusoliera, mentre per la coda contano solo le parti esposte. Le misure della fusoliera servono per resistenza, stabilità e baricentro. La scheda ha componenti interni, baricentro reale e zavorra. La lunghezza consigliata per l'apertura
   compare nel riquadro Fusoliera a sinistra; il pulsante la applica e sposta in proporzione ala e componenti.
   «Aliante in scala» ha la forma dell'ASW 28: scegliendola le misure non cambiano, il pulsante «Proporzioni dell'ASW 28» porta larghezza, altezza e trave a quelle vere per la lunghezza scelta.
   Se cambi freccia, corde o apertura dell'ala i piani di coda si spostano e la fusoliera li segue: si allunga o si accorcia
   dietro l'ala, con lo stesso braccio in mm. Se la scrivi a mano resta come la vuoi; quando non arriva alla coda, o la supera
   di molto, compare il pulsante «Allinea la fusoliera alla coda».
5. **Coda:** misure da costruire, calettamento, punto neutro e diagramma a forbice. La pianta, trapezia, ellittica o a spline (la corda segue una curva con i punti da trascinare in questa scheda, la cerniera resta dritta), si
   sceglie nel riquadro Piani di coda a sinistra, separatamente per piano orizzontale (o pannelli a V) e deriva,
   oppure al passo Misure del modello guidato. Se l'ala diventa ellittica lo diventa anche la coda, e viceversa; dopo puoi scegliere diversamente. Una coda a spline non cambia da sola.
   Con la coda a T la deriva resta trapezia, perché in punta regge lo stabilizzatore.
   Aliante RES: 2 m, senza alettoni né flap, con direzionale, elevatore e aerofreni sul dorso. Superficie, massa, lunghezza, diedro e profili stanno nel mezzo dei modelli in
   commercio (34-36,7 dm², da 370 a 440 g, 112-130 cm, diedro equivalente 11-12°, AG36 e simili); aerofreni, coda e masse dei componenti sono stime. La casella «Senza alettoni né flap»
   e le misure degli aerofreni stanno nel riquadro «Flap e alettoni» e valgono per ogni modello con la coda.
   Tuttala dritta: senza freccia, con naso lungo e deriva centrale fissa. La pianta si sceglie tra trapezia ed ellittica, con il 25% della corda dritto. Allungamento, diedro, fusoliera e deriva hanno le proporzioni del Foffo di jimyjamaica, un tuttala da pendio di 760 mm
   che vola; qui parte da 1500 mm. Il suo profilo somiglia all'HS 522; il programma propone il PW51i, che nel calcolo chiede meno elevone. Masse, elevoni e baricentro sono stime: il file originale non li dice.
   Jet EDF: «Ventola intubata», nel riquadro Motore, è il diametro della girante (0 = elica). Il disegno mostra prese d'aria e ugello, che come l'elica non entrano in STL e STEP.
   «Carrello», nello stesso riquadro e nella creazione guidata: fisso (frena sempre), retrattile (frena solo da aperto) o assente (lancio a mano, atterraggio sulla pancia).
   Nella creazione guidata la ventola si sceglie da sola (la più leggera del catalogo che da ferma spinge almeno 1,1 volte il peso) o a mano; fusoliera, ugello e batteria si adattano.
   «Deriva fissa, senza direzionale» vale per ogni modello, tranne la coda a V: toglie il direzionale da calcolo, disegno, STEP, servi e radio.
   Tuttala: con «Deriva» scegli una deriva centrale o due winglet alle estremità. La deriva
   centrale allunga la fusoliera dietro l'ala quanto basta a reggerla, con ala e componenti fermi; tornando alle winglet si riaccorcia.
6. **Motore:** motore, batteria ed elica in equilibrio a ogni velocità: spinta, corrente, salita, autonomia. «Proponi un gruppo» cerca la
   combinazione più leggera per la spinta del progetto; «Usa spinta e giri nel progetto» porta il risultato nel resto dei calcoli.
   Con la ventola si scrivono spinta, corrente e giri dichiarati dal costruttore, oppure si sceglie una taglia da 50 a 120 mm; il calcolo dà velocità del getto, resa, velocità massima e autonomia.
7. **Ottimizza:** dopo ogni ottimizzazione pianta e profilo nuovi compaiono sopra quelli di partenza, tratteggiati; la sezione del profilo si sceglie sopra il grafico. «Ottimizza tutto» sceglie insieme pianta, svergolo, coda e margine statico per la missione; negli alianti con coda anche profili e flap, nelle
   tuttala anche la freccia. Missioni: termica, tuttofare, F3F per alianti e tuttala; volo tranquillo, acrobazia, veloce per gli altri; «Volo da caccia» per i warbird, «Jet sportivo» per i jet, dove si regola anche il flap di volo lento. Restano apertura e
   profilo di radice; la massa cresce solo se cresce l'ala. Nella creazione guidata è già attivo e il riepilogo mostra il confronto col modello tipico.
   «Ottimizza ala» trova le corde migliori per l'obiettivo scelto, a parità di apertura. Le corde calano sempre dal centro alla punta,
   lo svergolamento non aumenta verso l'esterno; si scelgono il rapporto minimo punta/centro e quanto può cambiare la superficie.
8. **Cambiare profilo:** «Cambia profilo…» sta nel riquadro Ala e in quello Piani di coda a sinistra, nella scheda Profili e nel menu Modifica (Ctrl+P, su Mac ⌘P). Scegli se
   vale per tutta l'ala, una sezione o i piani di coda; l'elenco mostra i consigliati, con il voto calcolato sulle misure del modello, i migliori della libreria, tutta la
   libreria o i profili del progetto. «Cerca» trova qualsiasi nome. Accanto c'è il confronto con quello in uso. Per gli alianti con coda può anche adattarlo subito a ogni sezione.
   Nella scheda **Profili** confronta quelli in libreria (oltre 2000: UIUC, NACA a 4 e 5 cifre, lastre piane come «lastra5») o ottimizza quello della sezione scelta. Il profilo
   ottimizzato resta di forma normale: dorso senza gobbe, naso tondo, un solo massimo di spessore.
   Se l'ala ha profili diversi, «Ottimizza tutti i profili dell'ala» li migliora in una volta, ognuno nei punti di lavoro delle sue sezioni e con i pesi della
   tabella: spessore, momento e simmetria restano i suoi. Poi confronta l'ala intera prima e dopo. Vale per ogni modello.
   «Combina due profili» mescola spessore e curvatura di due profili, anche in quote diverse davanti e dietro, oppure unisce il dorso di uno al ventre
   dell'altro. Si possono fissare spessore e curvatura massimi, cambiare il raggio del naso e lisciare il contorno. Il risultato va nel confronto e si usa
   nella sezione con un clic. I due grafici a destra mostrano a scelta efficienza, fattore di potenza, momento, resistenza e transizione.
   «Adatta i profili lungo l'ala» (alianti con coda) ricava da quello di radice un profilo per ogni sezione: meno resistenza al suo Reynolds e
   circa l'8% di portanza di riserva in punta. Se non basta aggiunge fino a 2° di svergolo negativo. Nei nuovi alianti veloci è già fatto.
9. **Parti mobili:** un piccolo simulatore di flap, alettoni e timoni. Muovi i comandi, o premi «Muovi da solo», e il modello li segue. Sotto vedi la sezione
   ingrandita alla cerniera: in rosso dove la parte mobile entra in quella fissa. La tabella dice quanto ogni parte deve scendere e quanto è libera di farlo con
   il gioco e lo smusso scelti, e avvisa se la cerniera non è una retta, per esempio perché attraversa un cambio di diedro. «Effetto in volo» dà rollio, beccheggio e imbardata alla velocità scelta.
   «Ottimizza le parti mobili» cerca, per ogni tipo di modello, la parte più piccola che fa il suo lavoro con una corsa ragionevole: profondità, lunghezza e corsa di alettoni, flap, elevoni, elevatore, direzionale e
   aerofreni, con le leve dei servi. Puoi cambiare il rollio voluto, riferito a 1,3 volte lo stallo (i m/s sono scritti accanto). Vedi il confronto e i motivi; il progetto cambia solo con «Usa queste misure». Nella creazione guidata è già attivo.
10. **Confronto:** salva fino a quattro versioni del progetto, anche da altri file, e le affianca: numeri, polari e piante. «Riprendi»
   torna a una versione; quella attuale resta tra i passi da annullare. Le versioni stanno dentro il file del progetto.
11. **Virata:** il cerchio che sale di più in una termica di forza e raggio a scelta, e la virata di 180° più stretta con la quota che costa.
12. **Stallo:** ala e piani di coda colorati secondo quanto sono vicini allo stallo, con il punto dove comincia, l'incidenza e
    la velocità. Il cursore cambia l'incidenza di tutto il modello; le fasce sotto mostrano, una per superficie, come si carica
    e a quanti gradi stalla: un clic porta il cursore lì. Più in basso ci sono le portanze e il limite di ogni profilo.
13. **Stabilità:** come si comporta il modello a comandi fermi. I modi naturali (corto periodo, fugoide, rollio, rollio olandese,
    spirale) hanno tempo, smorzamento e un giudizio, con un consiglio su cosa cambiare; i grafici mostrano il moto dopo un disturbo. Si scelgono
    velocità e flap e si prova un baricentro diverso senza toccare il progetto: «Usa nel progetto» lo applica.
14. **Galleria del vento:** il modello nel vento, con filetti d'aria, forze e coefficienti al variare di velocità, incidenza, imbardata e
    comandi. «Sezione» mostra il flusso attorno a un profilo e la pressione lungo la corda: si sceglie ala o coda (o canard)
    e con il cursore ci si sposta dal centro alla punta. I vortici marginali partono dalle estremità
    di ala e coda: più la superficie porta, più sono forti e più l'elica è stretta.
15. **Longherone:** longherone, baionetta, torsione, divergenza e flutter dell'ala. L'anteprima mostra longherone e baionetta dall'alto, lungo il
    giunto e in sezione, e avvisa se la baionetta non entra tra le solette o nel tubo.
16. **Carichi:** diagramma di manovra con raffica, velocità di manovra e velocità massima; quanto lavora il longherone e quanto si torce l'ala.
17. **Servi:** momento di cerniera, leve e coppia minima di ogni servo.
18. **Simulatore:** il progetto in volo, in pianura, con le termiche o al pendio; partenza in volo, a mano o da terra (modelli
    con carrello, dando motore con W). G apre e chiude il carrello retrattile. Con «Corse» normali lo
    stick pieno porta poco oltre lo stallo, come su una radio regolata bene; piene usa tutta la corsa meccanica. Spazio fa volare, mette in pausa e a volo finito rilancia. Si pilota con le frecce o
    trascinando il mouse. Le modifiche fatte a sinistra arrivano al modello in
    aria; «Memorizza questa» conserva una versione da alternare con quella attuale.
    Si vola anche con un **radiocomando o joystick USB** (macOS): collegalo in modalità joystick, il programma lo riconosce da solo. La prima volta premi
    «Canali e calibrazione…» e segui le indicazioni; la calibrazione resta in memoria per ogni radio. Si passa a «Diretto», senza aiuti, e l'esponenziale è quello della radio.
    Nella scheda «Interruttori» della stessa finestra si assegnano fase di volo, pilotaggio, corse, aerofreni, carrello retrattile, visuale, vola/pausa e rilancia: premi «Assegna», muovi l'interruttore in tutte le posizioni, fermati due secondi e poi scegli
    che cosa fa ogni posizione. Valgono interruttori a due o più posizioni e pulsanti a molla («la seguente» passa alla voce dopo). Non serve rifare la calibrazione degli stick. Finché non si sceglie altro il primo pulsante rilancia.
    Nell'ultima riga si assegna un **potenziometro ai flap**: giralo da un estremo all'altro e lascialo dove li vuoi tutti giù, poi scegli i gradi ai due estremi (fino a 20°). A metà corsa restano i flap della fase, il resto si somma;
    l'elevatore si compensa da solo e gli alettoni seguono solo nell'intervallo delle fasi. Non ha effetto su tuttala e modelli senza flap.
    Se muovendo un interruttore la finestra non mostra alcun cambiamento, il radiocomando non lo trasmette al computer.
    **Miscele della radio** (salvate nel progetto): lo *snap flap* abbassa flap e alettoni mentre tiri, fino al massimo quando l'elevatore arriva dove l'ala stalla; il *differenziale* riduce la corsa in giù degli alettoni
    («Consigliato» usa il rapporto della scheda Radio); il *butterfly* alza gli alettoni e abbassa i flap per frenare, con l'elevatore compensato, nei modelli senza aerofreni a lama. Oltre 20° le tabelle dei profili non
    arrivano: la portanza cresce a circa un terzo e la resistenza segue la formula di Young, quindi il butterfly è una stima. In «Assistito» il limite prima dello stallo tiene conto dei flap.
    **Verricello ed elastico** (alianti, non dal pendio): il verricello ha 150 m di cavo e tira fino a 7 volte il peso da fermo, meno quando il cavo corre; l'elastico ha 100 m di cavo più la gomma tesa di 60 m e parte da 4 volte il peso.
    Il cavo si stacca da solo quando tira all'indietro o non tira più, oppure con T. Durante il traino si leggono tiro e carico dell'ala in percentuale di quello di progetto. Il cavo non ha peso né elasticità propria.
    **Percorso F3F**: dieci tratti di 100 m lungo il ciglio, con paline, avviso sonoro e tempo di ogni tratto; il tempo parte entrando da una base o 30 s dopo il lancio.
    **Voli registrati**: ogni volo oltre 5 s si registra da solo (restano gli ultimi otto, fino alla chiusura del programma). «Confronta i voli…» sovrappone velocità, quota, fattore di carico ed efficienza di due voli e mette le planate stabili
    sulla polare calcolata; la caduta è rispetto all'aria, che il simulatore conosce. Pilotare a mano porta comunque differenze da un volo all'altro: per un confronto a parità di comandi c'è la scheda Prove di volo.
    Il pilota accanto alla pista segue il modello con testa e corpo; si vede dalle visuali «In coda» e «Da fermo a fianco».
    Il suono è stereo e segue il volo: il fruscio, tenuto discreto, diventa più forte e più acuto con la velocità, soffia di più quando tiri, brontola in stallo e con gli aerofreni aperti. Il sibilo dell'ala sale con velocità e corda più stretta
    (legge di Paterson per i profili laminari; la forza è scelta a orecchio). Il motore segue giri e gas. Dalla visuale del pilota si sentono distanza, effetto Doppler, eco del prato durante i passaggi e il vento nelle orecchie.
    Zoom della visuale: tasti + e −, 0 per tornare normale, i pulsanti nel riquadro «Volo» o la rotella sul disegno. Ogni visuale ricorda il suo.
    La spunta «Variometro» aggiunge i toni di VarioS3: bip in salita, più acuti e fitti quanto più si sale, silenzio tra −2 e +0,2 m/s, tono continuo in discesa più forte. Segue la velocità
    verticale vera, come lo strumento: cabrando suona anche senza termica. Il numero sul cruscotto è la stessa velocità, dieci volte al secondo e con meno smorzamento (0,08 s contro 0,25 del tono).
    «rollio» è la velocità di rollio in gradi al secondo, positiva a destra.
    Al pendio il vento è quello misurato sul ciglio: si parte lungo il ciglio, con il muso un po' verso il vento. L'assetto è per la massima
    efficienza, o più veloce se il vento è forte. La portanza migliore sta davanti al ciglio: si vira sempre contro vento.
    «Massa in volo» cambia il peso mentre voli, da metà a due volte e mezza quello del progetto, e scrive come cambiano stallo, caduta minima ed efficienza. In più è zavorra sul baricentro:
    il modello vola più veloce con lo stesso trim e l'ala si piega di più. In meno è una struttura più leggera. «Usa nel progetto» lo conserva.
    «Baricentro in volo» sposta il baricentro mentre voli, con il cursore o con i tasti Q (avanti) ed E (indietro), anche oltre il punto neutro. Con «Ricompensa l'elevatore»
    il trim segue e si sente solo la stabilità; senza, il muso va giù o su come nel modello vero. Si nota soprattutto in pilotaggio «Diretto». «Usa nel progetto» lo conserva. Se cambi
    le misure torna quello del progetto. Il carrello resta dov'è; le inerzie sono quelle del progetto.
    Terreno e modello li disegna la scheda grafica (OpenGL 3.3), come il modello 3D nelle altre schede e i filetti della galleria del vento; se manca, l'app passa da sola al processore. Per forzare il processore avviala con `PLANE_DESIGNER_GPU=0`.
19. **Prove di volo:** il programma fa volare da solo tre versioni del modello, con baricentri o carichi alari diversi, sempre con gli stessi comandi: planata, colpo di elevatore, colpo di
    direzionale, virata lasciata libera, stallo e rollio. Una tabella e sei grafici sovrapposti mostrano che cosa si guadagna e che cosa si perde. Dicono anche in che punto della
    semiala comincia lo stallo in volo, accanto a quello calcolato senza volare: più è verso la punta, più l'ala cade. Usa la fisica del simulatore in «Diretto», ad aria
    ferma e a motore spento: lì gli aiuti di pilotaggio nasconderebbero la stabilità. Dura una decina di secondi.
20. **Radio:** corse in gradi e millimetri, differenziale, miscela col direzionale, fasi di volo; si salva in un foglio PDF.
21. **Flap interni** (gruppo Analisi, compare solo nei modelli senza coda): dice se un flap davanti agli elevoni alza o abbassa il muso secondo dove finisce, e segna la lunghezza neutra. Il cursore prova ogni lunghezza senza toccare
    il progetto. Propone poi i flap delle fasi di volo, il butterfly equilibrato (flap in giù, elevoni in su) e quanto è delicato mezzo grado di elevoni. Con «Usa questi settaggi» finiscono nel progetto, nel simulatore e nella
    scheda Radio. Nel simulatore nessuno compensa il butterfly di una tuttala: se gli elevoni sono sbagliati, il muso si muove.
22. **Taratura:** planate misurate (a mano o da un CSV con tempo, quota e velocità) e pesi veri correggono resistenza extra, massa e densità.
23. **Esporta:** STEP di ala e piani di coda (vedi sotto), progetto per AI Foam Cut, STL, DXF 1:1 di sezioni e pianta, profili .dat (si aprono in XFLR5), polari CSV.

### Da una foto o da un disegno

**File > Nuovo modello da foto o disegno** (o «Da foto o disegno» nel riquadro Modello) ricava il progetto da una vista dall'alto e, se c'è, da una di fianco. Vanno bene trittici e foto.

1. **Modello:** tipo, apertura, massa, tipo di coda. I contorni partono già dalla forma tipica, in scala.
2. **Pianta e fianco:** apri l'immagine e trascina «naso» e «coda» alle estremità della fusoliera; l'immagine può essere girata in qualsiasi verso. In pianta segna due punti A e B di distanza nota, per esempio le
   punte dell'ala. Per una foto spunta «togli la prospettiva» e segna i quattro spigoli di un rettangolo di misure note. Senza vista di fianco, altezza della fusoliera e deriva restano quelle tipiche.
3. **Ala, fusoliera, piano orizzontale, deriva:** trascina i nodi sull'immagine. Doppio clic su una linea aggiunge un nodo, che può essere tondo o ad angolo.
   Il contorno ha il naso dalla stessa parte dell'immagine; «Inverti» lo gira, e per ala e piano orizzontale c'è il pulsante per passare all'altra metà del disegno. I nodi di radice vanno dove il pezzo incontra la fusoliera: il tratto nascosto lo prolunga il programma, in linea retta.
4. **Dati:** profili, svergolo, diedro e, se il modello esiste, baricentro misurato e peso della batteria.
5. **Risultato:** con «Tieni la forma» il modello resta com'è e leggi baricentro consigliato, posizione per il primo volo e limite indietro. Se hai misurato il tuo, vedi quanto è stabile adesso e quanto piombo mettere, o di quanto
   spostare la batteria. Scegliendo una missione il programma ottimizza ala, coda e parti mobili partendo da lì; la forma ricalcata resta tra le versioni della scheda Confronto.

Immagini e contorni restano nel progetto: riaprendo la procedura puoi riprenderli. La stessa correzione del baricentro è nella scheda Taratura, per ogni modello.

### Il file STEP

Dorso, ventre e bordo d'uscita di ogni pannello sono tre facce distinte, lisce, con la curvatura continua anche sul naso: si sfaccettano, si svuotano
e si offrono al CAM senza rattoppi. Un'ala ellittica intera è un solido di otto facce; un'ala a trapezi ne ha tre per pannello più le estremità. Un'ala a curva è una superficie sola
da centro a punta, interrotta solo dove cambia il diedro o dove hai disegnato uno spigolo.

- **Lati:** un solo solido da punta a punta, due metà, o solo la destra. La sinistra è lo specchio esatto.
- **Superfici mobili:** ala e coda intere; con le superfici mobili come solidi a parte, con gioco e fronte smussato; oppure solo le parti fisse.
- **Bordo d'uscita:** lo spessore minimo vale per i profili appuntiti. Se nel progetto ne hai scelto uno, resta costante lungo l'apertura.
- **Precisione:** la finestra misura lo scarto massimo dalla forma di progetto, di solito 0,02 mm. Con profili diversi su un'ala a curva può salire a 0,1-0,2 mm
  dove cambia il profilo, perché la superficie smussa quello spigolo.
- Fusoliera (indicativa), longherone, baricentro e linee di cerniera si aggiungono con una spunta.

## Come calcola

| Cosa | Metodo |
|---|---|
| Polari dei profili | NeuralFoil, modello «large» |
| Post-stallo ±180° | estensione di AeroSandbox |
| Flap dell'ala | profilo con cerniera raccordata, ricalcolato con NeuralFoil. Nelle fasi di volo flap e alettoni si muovono insieme, oppure solo i flap se togli «Gli alettoni seguono i flap»; il tratto fermo al centro e alle estremità resta neutro |
| Bordo d'uscita | «Spessore bordo d'uscita» in mm, uno per l'ala e uno per i piani di coda, costante dalla radice all'estremità (0 = quello del profilo). Il profilo si raccorda dietro, sopra e sotto in parti uguali; resistenza e portanza massima vengono da NeuralFoil. Vale anche per STL, STEP e AI Foam Cut; i profili .dat diventano uno per sezione. Dove la corda è di pochi mm, sulle punte tonde, non supera il 90% dello spessore del profilo |
| Ala e coda in 3D | reticolo di vortici lineare, resistenza indotta nel piano di Trefftz |
| Resistenza viscosa dell'ala | polare 2D letta al cl e al Reynolds di ogni striscia, come in XFLR5 |
| Stallo | prima striscia che raggiunge il clmax del suo profilo |
| Pianta a curva | Bézier + linea di riferimento, come PlanformCreator2; il calcolo usa sezioni fitte e profili interpolati |
| Consigli sui profili | NeuralFoil al Reynolds di ogni velocità, con la resistenza del resto dell'aereo; voto pesato per categoria. Nel modello guidato la ricerca su tutta la libreria esclude i profili con spessore, curvatura o momento inadatti e quelli con confidenza NeuralFoil sotto 0,85 |
| Coda ellittica | ellisse troncata dove la corda è il 10% di quella di radice, a pari superficie e allungamento; cerniera dritta (25% della corda se il piano è tutto mobile) |
| Coda a V | la superficie cresce in automatico finché stabilizza quanto la coda convenzionale (cos² e sin² del diedro). Le sole aree proiettate del PDF darebbero circa un terzo di stabilità direzionale in meno |
| Volumi di coda, forbici, fusoliera | formule e tabelle del PDF «Tail surface design» |
| Cerniere dell'ala | una sola retta in pianta per flap e alettoni (o elevoni) insieme, la più vicina a «Corda flap e alettoni»; solo se il bordo d'uscita ha un gomito forte ogni parte ha la sua retta; dove il contorno curva la percentuale vera cambia, di norma tra 0,7 e 1,6 volte quella chiesta. Flap e alettone si toccano dove si incontrano. In altezza la cerniera segue il dorso |
| Smussi delle parti mobili | cerniera sul dorso; il fronte è inclinato della corsa della scheda Servi (per gli alettoni quella del progetto più l'abbassamento con i flap) più 4°, al massimo metà della corda mobile. Vale per lo STEP con superfici separate e per la scheda Parti mobili |
| Corsa libera | sezioni vere girate attorno alla cerniera, a passi, finché parte mobile e parte fissa si sovrappongono (Shapely); cerniera dritta se si scosta da una retta meno di 1,5 mm o dello 0,2% della sua lunghezza |
| Servi | momento di cerniera con la teoria dei profili sottili, prudente rispetto alle pressioni di NeuralFoil |
| Lunghezza consigliata della fusoliera | percentuale dell'apertura per categoria: alianti 60% a 2 m, che cala con l'apertura (46% a 4 m); trainer 75%, acrobatici 95%, canard 83% (l'elica spingente gira dietro la deriva), delta 74%, tuttala dritta 45%, tuttala a freccia 27% con le winglet e 45% con la deriva centrale, jet 110%. Alianti, trainer e jet confrontati con modelli in commercio, gli altri regola pratica |
| Forme tipo della fusoliera | «Warbird» ha proporzioni medie dei caccia a elica, non di uno preciso. F3F e acrobatica ricavate a occhio dalle foto dei modelli RCRCM ed Extreme Flight: proporzioni tipiche, non copie quotate. Aliante in scala misurato sul tre viste dell'ASW 28 nel pieghevole Schleicher (circa 5 mm veri per punto); dietro ala, ruota e deriva i contorni sono raccordati. La capottina è solo un rialzo del dorso |
| Fusoliera | una superellisse per sezione; attrito turbolento sull'area bagnata |
| Masse | strutture stimate dalle superfici + componenti; zavorra dall'equilibrio dei momenti |
| Longherone e baionetta | trave incastrata, carico dal reticolo al fattore di carico scelto |
| Torsione | cella chiusa di Bredt + nucleo + tubo |
| Divergenza e flutter | elementi finiti + strisce con funzione di Theodorsen, metodo p-k |
| STEP | ogni sezione è una B-spline cubica con parametro √(x/c), che rende esatto il naso tondo; nodi aggiunti solo dove servono, entro 0,0001 corde dal profilo. Stessi nodi in tutte le sezioni; lungo l'apertura tratti dritti tra due sezioni di un trapezio, cubica nelle piante a curva. Solidi OpenCascade (libreria OCP) cuciti e controllati uno per uno; dopo ogni taglio i volumi devono tornare. Schema AP214 |
| Rollio | forze a strisce a comando pieno, con la resa della parte mobile alla sua deflessione, ridotte al 75%: lo stesso calcolo nel riquadro in alto, in Confronto, nel simulatore e in Parti mobili. Il riquadro è alla massima efficienza (a motore almeno 1,8 volte lo stallo), il rollio voluto a 1,3 volte lo stallo. Gli ottimizzatori usano la stima più veloce del solo reticolo |
| Spinta | lineare dalla spinta statica fino a zero alla velocità di passo |
| Stabilità dinamica | forze del modello a strisce linearizzate attorno all'assetto, autovalori dei moti longitudinale e laterale; ritardo della deflessione sulla coda e aria trascinata inclusi. Confrontata con il simulatore. Smorzamenti minimi dalla MIL-F-8785C, nata per aerei veri |
| Stallo, galleria e simulatore | reticolo con riduzione d'incidenza per striscia, così la portanza segue la polare anche oltre lo stallo (`volo.py`) |
| Filetti d'aria | vortici del reticolo più la scia; attorno al profilo pannelli di Hess-Smith. Illustrano il flusso, non sono una CFD |
| Volo simulato | sei gradi di libertà a 200 passi al secondo, con inerzie stimate dalle masse. L'aria trascinata pesa solo quando cambia la velocità vista dal modello, non quando la traiettoria curva |
| Rotazione del modello | incidenza letta al 75% della corda e momento da profilo incurvato (profili sottili in moto quasi stazionario); confrontata con il reticolo |
| Ala flessibile nel simulatore | primo modo di flessione di ogni semiala e torsione statica, dalle rigidezze della scheda Struttura; l'ala piegata ha più diedro, quella torta toglie effetto agli alettoni |
| «Assistito» a fondo corsa | fino a tre quarti di stick l'elettronica tiene l'assetto ed evita lo stallo; oltre, tirando, lascia cabrare e stallare come in «Diretto». Lasciando lo stick il modello si rimette da solo |
| Velocità in «Assistito» | l'elettronica compensa l'elevatore con la velocità (incidenza che regge il peso, dalla portanza alla velocità di volo). Stick tutto avanti: picchiata a 45°. A stick fermo la velocità in più fa risalire il modello, fino a 35°, e torna quota; se rallenta il muso scende un po' |
| Efficacia delle parti mobili in volo | dalle polari del profilo deflesso, per angolo e Reynolds (come le tabelle di Selig per FS One): 0,6-0,9 di quella teorica, meno se la deflessione è grande; oltre 30° ogni grado in più rende un settimo |
| Stick pieno | l'elevatore arriva poco oltre lo stallo in volo lento e conta anche lo smorzamento della coda in richiamata: di più in acrobatici e trainer, che si regolano per looping stretti. In «Stabilizzato» e «Assistito» il giroscopio toglie solo la rotazione non chiesta: a stick pieno il rollio cresce con la velocità dell'aria. In «Assistito» anche gli alettoni a fondo corsa lasciano il posto a chi pilota |
| Assetto dei modelli a motore | acrobatici, trainer, warbird, jet, delta e canard si regolano in volo livellato al 65% della velocità massima (tra 1,35 e 2,6 volte lo stallo), con elevatore, alettoni, direzionale e gas che annullano forze e momenti, coppia e soffio dell'elica compresi (`crociera.py`). Nella fase lenta al 75% di quella velocità, in quella veloce al 120%. Alianti e motoalianti restano regolati in planata, e così le Prove di volo |
| Corsa normale a motore | porta l'ala al 75% dell'incidenza tra crociera e stallo, a regime e alla velocità di crociera: un colpo di stick la supera, e più in là in velocità il modello parte in un tonneau di scatto. «Piene» usa tutta la corsa meccanica |
| Elica come giroscopio e linea di spinta | inerzia da un'elica in plastica (45 g per 13 pollici) più la campana del motore. Motore inclinato di 2° a destra e 1° in giù, 3° nei trainer: valori di montaggio consueti |
| Ingresso in stallo | il flusso staccato si riattacca solo 0,5-2° sotto l'incidenza di stallo, secondo lo spessore (isteresi: valori stimati, non misurati profilo per profilo). In «Assistito» la protezione cede tirando da metà all'80% della corsa, e ad ala stallata il giroscopio non regge il muso né la semiala che cadono |
| Modello appeso in verticale | a stick neutro l'F3F di partenza prosegue nel looping se entra a 30 m/s; a 22 m/s, o a 30 m/s con il baricentro 10 mm più indietro, resta in verticale: sotto i 4 m/s per circa 0,8 s, scivola di coda per circa 1 s e si ribalta. Un calcolo separato con sola gravità e momento della galleria dà gli stessi tempi |
| Risalita dopo una picchiata | l'F3F di partenza a 30 m/s risale di circa 36 m sui 46 teorici con le corse «Normali». Con le «Ampie» (elevatore al 40% in più, circa 6,5°) tira più stretto, risale quasi uguale e non stalla nemmeno a stick a fondo. Con le «Piene» e lo stick oltre metà l'elevatore (18°) fa stallare l'ala anche a 30 m/s: l'energia si perde in resistenza e, se lo stick resta indietro, il modello entra in vite (300-500°/s). «Assistito» non toglie la salita ripida finché c'è velocità |
| Aiuti senza alettoni | in «Assistito» il direzionale guarda derapata, rollio, imbardata e inclinazione, con guadagni ottimi (regolatore lineare quadratico) calcolati sui moti di lato del modello; in «Stabilizzato» un giroscopio smorza l'imbardata; in «Diretto» nessun aiuto |
| Oltre lo stallo | resistenza di piatto secondo l'allungamento (Viterna: 1,11 + 0,018 volte l'allungamento), forza perpendicolare alla corda a ogni angolo (Lindenburg: senza risucchio al bordo d'attacco), portanza che ritorna con l'aria da dietro (scivolata di coda), centro di pressione che arretra verso metà corda e abbassa il muso, smorzamento della lastra che gira |
| Caduta di portanza allo stallo | da 3° (profili dal 7 al 10%, che ai Reynolds dei modelli stallano di colpo) a 6° (lastre e profili spessi): regola pratica, non un calcolo della bolla laminare. Le parti mobili continuano a deviare l'aria anche col flusso staccato, per la loro fetta di corda |
| Semiali diverse | nel simulatore una semiala raggiunge meno portanza massima e l'altra di più, come per piccoli errori di costruzione: niente alla radice, 6% a metà semiala, 12% in punta (stima, non misura). Chi stalla in punta cade d'ala molto più di chi stalla alla radice: nel trainer 64° contro 32° dopo un secondo. Il lato cambia a ogni lancio; nelle Prove di volo le semiali sono uguali |
| Smorzamento del beccheggio | oltre a coda e curvatura apparente, l'aria trascinata che resiste a metà corda quando cambia l'incidenza (Theodorsen): conta soprattutto senza coda |
| Beccheggio lento senza coda | a comandi fermi una tuttala può cabrare e picchiare sempre di più fino allo stallo. Alla fine dell'ottimizzazione margine statico, svergolo, freccia e posizione dell'ala si regolano a piccoli passi finché, a 1,4 volte lo stallo, l'oscillazione si spegne; si sceglie ogni volta la mossa che costa meno in prestazioni e zavorra |
| Tuttala dritta di partenza | trapezio rastremato a 0,55, o ellisse un po' più piena in punta (quella esatta stalla prima in punta), che l'ottimizzazione non rende più piena; elevoni dal 25% della semiala con 12° di corsa, perché con parti più lunghe o più corsa il modello tutto cabrato si avvita; deriva una volta e mezza e muso più corto con piombo in punta: con le misure originali scodinzolava e il beccheggio lento (circa 5 s) non si smorzava. Resta poco smorzato: in «Diretto» dopo una picchiata va accompagnata |
| Ritardi del flusso | portanza in ritardo secondo l'allungamento di ogni superficie (Jones: una deriva corta risponde quasi subito, un'ala lunga tende a Wagner), deflessione che raggiunge la coda dopo il braccio, stallo che si sviluppa in circa tre corde e si riattacca in sei |
| Ventola intubata | quantità di moto: da ferma spinta = densità x area spazzata x getto², quindi il getto si ricava dalla spinta dichiarata; in volo la spinta cala in linea retta fino a zero alla velocità del getto. Area spazzata = 76% del cerchio della girante (da un dato 4-Max per una 70 mm). Giri con il gas, potenza con il cubo |
| Carrello | resistenza di ruote (cd 0,5) e gambe cilindriche (cd 1,1) di misura tipica, in proporzione alla radice cubica della massa. Quello fisso è nella polare, quello retrattile solo nel simulatore: esce in 1,8 s, da chiuso non tocca terra |
| Ventola ferma | frena come un condotto con perdite: 0,45 sulla sua area. La scheda Motore mostra planata e caduta in questa condizione |
| Ventola nel simulatore | la stessa spinta, applicata all'ugello; sale di giri in circa 0,35 s e cala in 0,55 s; aria raddrizzata alle prese quando il modello vola di traverso; giroscopio. Niente soffio sulla coda e niente coppia, tolta dalle palette del condotto. Carrello triciclo |
| Jet di partenza | 1 m, 70 mm, circa 90 g/dm²: allungamento, carico alare e lunghezza tra quelli dichiarati per FMS Futura 64, XFly Sirius 80 e FMS Avanti 90. NACA 2412, punta larga e 2,5° di svergolo perché con profili del 9% la richiamata a fondo corsa diventava un tonneau di scatto |
| Warbird di partenza | 1,4 m, 2,3 kg, 68 g/dm²: allungamento e rastremazione dei caccia a elica, profili NACA 2414-2412 con 2,5° di svergolo. Volumi di coda più grandi che sul vero. Masse, profili e corse sono stime, non misure di un modello |
| Motore ed elica nel simulatore | giri dall'equilibrio tra coppia del motore elettrico e dell'elica: in volo salgono, a gas chiuso l'elica fa da mulinello; diametro ricavato da spinta e giri; inerzia, coppia, soffio con rotazione, giroscopio e spinta asimmetrica |
| Virata | dalla polare diritta: velocità con la radice del carico, caduta con la potenza 1,5; termica a campana |
| Diagramma di manovra | limite dello stallo, margine di longherone e baionetta, raffica con l'attenuazione di Pratt, velocità di flutter e divergenza |
| Motore ed elica | motore a tre costanti (Kv, resistenza, corrente a vuoto); coefficienti dell'elica tipici in funzione di passo/diametro |
| Prove di volo | simulatore a passi di 1/100 s; colpo di elevatore tarato per alzare il muso di circa 5° e uguale in gradi per tutte le versioni; periodo e smorzamento dai massimi e minimi dello scarto; stallo quando il 10% dell'ala è staccato, riportato a 1 g; planata in equilibrio a undici velocità (`prove.py`) |
| Flap interni | momento a portanza uguale dalle forze a strisce, partendo dal volo equilibrato; elevoni del butterfly cercati fino a momento nullo a 1,3 volte lo stallo |
| Parti mobili ottimizzate | rollio, stallo con il baricentro avanti del 5% della corda, imbardata degli alettoni e scivolata misurati a 1,3 volte lo stallo con le forze a strisce; sull'ala decide anche la resistenza della missione |
| Radio | differenziale e miscela dal rollio stabile a 1,25 volte lo stallo, elevatore dalla corsa che porta allo stallo |
| Taratura | minimi quadrati sulla resistenza extra; le planate con un'altra massa si riportano a quella del progetto |
| Ricalco di foto e disegni | omografia dai quattro spigoli del rettangolo, scala e verso da naso, coda e distanza A-B; piani di coda ridotti a trapezio con freccia, o a spline se il contorno è curvo, a parità di superficie e di 25% della corda media |
| Correzione del baricentro | margine statico con il baricentro misurato; piombo dal momento rispetto al punto voluto, batteria a massa costante; primo volo 4 punti di margine più avanti |
| Vortici marginali | circolazione massima della semiala (Kutta-Joukowski), nucleo di Lamb-Oseen; l'asse segue la velocità del reticolo, la rapidità con cui la scia si arrotola è una legge tipica |
| Aria nel simulatore | profilo logaritmico del vento, turbolenza di Dryden, ondate di 10-20 secondi in forza e direzione, termiche con profilo di Lenschow, che scorrono con l'aria e si ripetono ogni 600 m, ed effetto suolo; dentro la termica le raffiche sono più forti. Al pendio (40 m, ciglio a est) flusso potenziale che segue il terreno, frenato dall'attrito lungo le linee di corrente; aria lenta e rotori dietro il ciglio |
| Servi e terreno nel simulatore | 25 ms di trasmissione, circa 60° in 0,13 s; contatto elastico con attrito e soglia d'impatto |

XFLR5 è stato usato solo come riferimento per il metodo: non contiene codice suo (è GPL).

## PlanformCreator2

La scheda Disegno ala apre e salva file `.pc2` di [PlanformCreator2](https://github.com/jxjo/PlanformCreator2) (licenza MIT, © jxjo),
da cui viene il metodo per disegnare la pianta. Provato nei due versi con la versione 5.1. Accanto al file salvato c'è una
cartella con i profili: tienili insieme.


## AI Foam Cut

`Esporta > Progetto per AI Foam Cut` scrive un file che [AI Foam Cut](https://github.com/aifoamcut/ai-foam-cut) apre come
progetto suo: ala e piani di coda per nuclei in polistirolo, centine, stampi e G-code. I due programmi si scambiano solo
file. AI Foam Cut è GPL-3.0 e qui non c'è codice suo. Provato con la versione 2.17.

Tra due centine il filo caldo sta dritto, quindi ogni tratto è un trapezio e un'ala ellittica si può solo approssimare. I tratti li sceglie il programma:

- **Scarto massimo dalla curva** (0,3 mm all'inizio): usa il minor numero di tratti che resta entro questa distanza, misurata su bordo d'attacco, bordo d'uscita, dorso e ventre.
  I tratti sono lunghi verso la radice e corti verso la punta. I giunti stanno poco fuori dalla curva, così l'errore si divide tra dentro e fuori.
- **Tratto più corto** (10 mm): sotto questa lunghezza non taglia. Una punta tonda non si può seguire con tratti dritti: l'ultimo resta abbondante e va sagomato a mano. La finestra dice
  da dove e di quanto.
- C'è sempre un giunto dove cambia il diedro. Le cerniere restano dritte. Le ali a sezioni sono già fatte di trapezi e passano come sono.
- Esempio, aliante da pendio da 2,1 m: 14 tratti con 0,27 mm di scarto, più gli ultimi 20 mm da sagomare. Le 14 sezioni di prima arrivavano a 3,8 mm.

- **Riscala il modello** (menu Modifica): scrivi la nuova apertura e ala, coda e fusoliera cambiano in proporzione. Componenti, longherone e motore restano gli
  stessi e vanno ricontrollati; la massa segue le superfici.

Le istruzioni complete e le linee guida per tipo di modello sono in `Manuale.pdf` (menu Aiuto).

## Limiti da conoscere

- Sotto Re 40.000 le polari sono poco affidabili. Vale soprattutto per le estremità strette.
- Le efficienze sono stime da progetto: un modello reale rende di solito un po' meno. Alza «Resistenza extra» se hai
  misure tue.
- Il baricentro calcolato va provato partendo da più avanti.
- Ricalco: la prospettiva si corregge solo sul piano del rettangolo. Quello che sta più in alto o più in basso esce più grande o più piccolo: metti il rettangolo all'altezza dell'ala, fotografa da lontano con lo zoom e prendi A e B sul
  modello. Profili, svergolo e diedro non si leggono dalle immagini. Un errore del 2% sulla corda sposta il baricentro consigliato di circa il 2%.
- La struttura è una verifica di massima con proprietà tipiche dei materiali: prova sempre l'ala a terra. Non comprende il
  flutter delle superfici mobili né gli urti.
- Nelle ali a curva l'ultimo 5% della semiala non decide lo stallo: lì il calcolo per profili non vale.
- Canard ellittico: le punte lavorano a Reynolds bassissimi e l'ultimo 10% dell'apertura non decide lo stallo. La velocità di
  stallo è incerta di circa 1 m/s e l'efficienza risulta un po' pessimista.
- Per i delta non si conta la portanza dei vortici: lo stallo indicato è prudente.
- Longherone e baionetta: dall'alto stanno sullo stesso asse, una linea sola perpendicolare alla mezzeria. Se dalla «Posizione» scelta la linea uscirebbe dal profilo, il programma usa la più
  vicina che la contiene; nelle ali molto curve può finire prima della punta, dopo almeno l'85% della semiala. Con ali a freccia vera (tuttala, delta, canard) non è possibile: è dritto e
  inclinato in ogni semiala. La nota sotto l'anteprima dice quale caso vale. Il calcolo della flessione non conta l'inclinazione.
  Visto da davanti segue diedro e spessore del profilo.
- **Stampi di ala e coda in STEP** (menu Esporta): due semistampi in negativo per ogni superficie (ala, stabilizzatore, deriva, coda a V, canard, winglet), ognuna con le sue misure e il suo file, con fondo piano parallelo al banco. La semiala è coricata: radice e punta stanno alla stessa quota e il diedro alla
  radice sparisce; con più diedri restano le pieghe tra i pannelli. Si scelgono spessore sotto la cavità (almeno 5 mm), flangia, labbro da carteggiare al bordo d'attacco, canale per la resina tangente
  al bordo d'uscita, fori di chiusura, sedi parallele per tubi tondi o rettangolari e divisione per la stampa in pezzi uguali o a misura fissa. Senza svergolo e con un solo diedro le flange sono una faccia piana sola. Il labbro sporge su tutti e due: va portato a filo della flangia prima di chiudere.
  Radice «Aperta»: la cavità prosegue e il laminato si rifila. «Chiusa»: finisce con la faccia di radice vera e il pezzo esce finito; la faccia è inclinata quanto il diedro, quindi si sforma dalla punta.
  Alle estremità chiuse i due semistampi si toccano su un piano, a filo delle flange laterali: la divisione va dal bordo d'attacco al centro del bordo d'uscita.
  Nella coda a T lo stabilizzatore è un pezzo solo: lo stampo è unico, da punta a punta, con i fianchi paralleli.
  La deriva si corica su un fianco: le due metà sono i lati destro e sinistro, o esterno e interno se le derive sono due.
  La cavità è la superficie esterna del pezzo intero: niente ritiro della resina, sedi dei servi o tagli delle parti mobili. Le misure restano nel progetto.
- **Plug di ala e coda in STEP** (menu Esporta): due mezzi modelli in positivo per ogni superficie, su cui laminare gli stampi. La superficie di contatto è la stessa degli stampi in STEP, con il materiale dall'altra parte: la mezza ala
  è in rilievo, il canale della resina è un cordone, il labbro è un solco; i fori di chiusura sono passanti, per spine e viti cerate, oppure non ci sono. Le misure sono in comune con gli stampi, tranne la base. Ogni plug ha la base piana sul
  banco, con dentro le sedi dei tubi che allineano i pezzi stampati. Estremità chiuse e fianchi sono verticali, senza angolo di sformo: vanno lucidati e cerati bene. La pelle è quella vera: vernice e fondo sul plug la ingrossano.
- Gli STL e i solidi dello STEP sono pieni, senza sedi per servi, longheroni o cerniere. Con le superfici mobili separate e un'ala a curva l'esportazione dura qualche secondo: la finestra mostra la percentuale e si può interrompere.
- Parti mobili: le sezioni si controllano una per una, senza flessioni né giochi delle cerniere vere. Rollio e accelerazioni sono stime, come nel simulatore.
- Fusoliera: è una forma tipica, non un progetto da costruire. Quella dello STEP serve solo da riferimento.
- Delta e canard non sono più proposti, ma i progetti già salvati si aprono e si calcolano.

- Motore: le taglie proposte e i coefficienti dell'elica sono valori tipici. Controlla la corrente con un wattmetro prima di volare.
- Modelli a motore: la fisica è stata corretta per confronto con valori tipici (rollio, richiamata, direzionale), non con un volo misurato. Con le corse «Piene» un jet tirato a fondo in velocità
  si avvita ancora: è lo stallo in velocità, da evitare con le corse «Normali». I progetti salvati prima tengono corse e deriva di allora: ripassali da Ala > Parti mobili; la deriva dei jet era 0,06 di Vvt, ora 0,085.
- Jet EDF: spinte e correnti delle ventole da 70 mm in su vengono dai venditori, quelle da 50 e 64 mm sono valori tipici. Montata nel modello una ventola spinge meno che al banco, per prese e condotto: la velocità
  massima calcolata (circa 55 m/s per il jet di partenza) è quindi un limite alto. Per una stima prudente togli il 10-15% dalla spinta. Le perdite di prese e condotto, la resistenza del carrello, il freno
  della ventola ferma, i tempi con cui la ventola prende giri e le masse dei componenti sono stime.
- Virata: non conta la resistenza dei comandi tenuti in virata.
- Carichi: riguarda la sola ala, non fusoliera e piani di coda.
- Nel polistirolo la cerniera la taglia AI Foam Cut.
- Radio: esponenziale e freno sono valori tipici, non calcolati. Nei modelli senza coda il freno lo calcola la scheda Flap interni.
- Parti mobili ottimizzate: rollio voluto, scivolata da tenere, profondità minime e planata con gli aerofreni sono valori tipici per categoria, non calcolati. Vite, frulli e volo a coltello non entrano nel conto: per questo gli
  acrobatici tengono timoni profondi. La resistenza cambia poco (0-1% sui modelli di partenza): il guadagno sta in servi e corse. La posizione degli aerofreni non tiene conto della loro scia sulla coda.
- Flap interni: fino a 20° contano reticolo e polari al Reynolds di ogni striscia, oltre il flusso è staccato e forze e momento sono una stima. Contro AeroSandbox il momento di 10° di flap torna entro 0,003 di Cm e la
  lunghezza neutra entro circa il 5% della semiala. Non c'è ancora il confronto con un modello vero. Polari, Stallo e Stabilità di una tuttala restano calcolate con i flap a zero.
- Ottimizzazione per missione: i pesi dei criteri sono scelte ragionate, non regole. Il guadagno è calcolato, tipicamente 2-10%, e non misurato in volo. Acrobatici e trainer
  tipici sono già vicini al meglio per la loro missione: se il guadagno è sotto lo 0,5% il modello resta com'è.
- Profili adattati lungo l'ala: clmax e resistenze sono previsti da NeuralFoil, non misurati. Sotto Re 60k circa sono incerti e servono prove in volo.
- Classe RES: il programma avvisa se l'apertura supera 2000 mm, se tra aerofreni e bordo d'uscita restano meno di 50 mm e se il diedro è poco per virare con il direzionale. I 50 mm e il
  lancio (elastico di 15 m più 100 m di cavo, 4 kg di trazione, da cui il fattore di carico 10) vengono da una traduzione del 2019 del regolamento tedesco: prima di una gara controlla il testo FAI in vigore. I materiali
  ammessi non si controllano.
- Aerofreni: portanza tolta e resistenza aggiunta sono stime da lastra piana. Si vedono nella pianta (Ala > Disegno), nella vista 3D, in Parti mobili (anche in sezione) e nel simulatore, dove si aprono con B.
  Lo spessore della lama (2 mm) serve solo al disegno. Lo STEP non li contiene.
- Fisica del volo: l'integrazione è del secondo ordine, a 200 passi al secondo; in un tonneau cabrato la traiettoria si scosta di circa 20-30 cm in 4 secondi da quella calcolata con passi otto volte
  più fitti. La fusoliera di traverso è divisa in dieci tratti, vicino a terra la coda riceve meno aria deviata dall'ala, le termiche richiamano aria in basso e la spingono fuori in alto.
- Simulatore: serve a confrontare versioni del progetto e a capire il comportamento, non a prevedere un modello preciso.
  Inerzie, elica, servi e soglie d'impatto sono stime tipiche. Vite e post-stallo profondo sono indicativi; l'ala flette ma il
  flutter non è simulato, fusoliera e coda sono rigide. Il butterfly è una stima; gli aerofreni a lama sono simulati (tasto B, o stick del motore tutto indietro). La planata simulata ripete l'efficienza calcolata; non è stata confrontata con voli reali.

## Test

`python -m pip install pytest`, poi `python -m pytest test`. Tra le altre cose, i test riproducono l'esempio del Boeing 747
del PDF, confrontano il reticolo con quello di AeroSandbox, ritrovano flutter e divergenza dell'ala di Goland e rileggono
i file STEP controllando solidi, volumi, scarto dal progetto e continuità della curvatura.
