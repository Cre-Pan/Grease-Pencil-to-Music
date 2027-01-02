# Changelog

## Web app (iPad)

Allineata all'add-on 0.2.0.

- **Visualizzatori: Scala.** Ogni visualizzatore ha *Scala*, da ×0,20 a ×3, che si può anche guidare con un cavo o registrare. Sotto 1
  l'immagine si guarda da più lontano, più piccola e con più cose dentro: più linee, più ritagli, altre nuvole, la figura della
  Sabbia che continua ai lati. Prende il posto di *Zoom* e *Dimensione*, che restano nei progetti che li usano già.
- **Visualizzatori nitidi sugli schermi 4K.** Uno *Sfondo* ridisegna il visualizzatore grande come lo schermo e con la sua forma,
  invece di ingrandire l'immagine del nodo: niente sgranature, e non è più tagliato. Lo stesso nei nodi guardati da vicino e nei
  video (Sabbia compresa). Se il computer non ce la fa, i pixel calano da soli.
- **Ogni Trama è un visualizzatore a sé:** Nuvole (prima Nebbia), Nastro, Tessuto, Sfumature, Linee, Scacchi e Ritagli sono sette voci di *Immagini
  dalla musica*, senza il menu Stile. I progetti salvati ritrovano la loro. Nell'add-on lo stesso con Nuvole, Nastro e Tessuto.
- **Un tasto tenuto suona finché lo tieni premuto:** archi, tremolo, fiati, organi, pad e ambienti si fermavano dopo 10 secondi
  (4 nell'add-on). Ora girano senza stacchi e senza ondate di volume, finché lasci il tasto o il Sostenuto. Lo stesso per
  l'anteprima lunga di uno strumento e per Ripeti nota. Piano, corde pizzicate e percussioni si spengono da soli come prima.
- **Una sola anteprima alla volta:** passando al suono seguente, quello di prima tace subito, anche se è un gong o un ride.
- **Oltre cento suoni nuovi, molti registrati dal vero.** Batterie jazz, rock e funk, con due colpi diversi che si alternano e,
  dove serve, una registrazione forte e una leggera; lo-fi, 808 e 909. Piano Rhodes, basso elettrico, contrabbasso jazz, sax
  soprano, violoncello solo, erhu, steel drum, bicchieri di vetro, organo pieno. Per il rock: chitarra distorta, stoppata, solista e
  power chord, basso distorto, organo. Per il cinema: braam, drone, pad e synth analogici, e i **Colpi da cinema** (taiko, impatti,
  accenti d'orchestra, whoosh, piatti al contrario, fruscii, battito del cuore, orologio). Gli stessi suoni sono nell'add-on.
- **Beat: Batteria e ritmi per genere.** Nei Modificatori del Beat, *Batteria* cambia tutto il kit e lascia il ritmo com'è. Fra
  i Template ci sono jazz (anche con le spazzole), bebop, blues, rock, hard rock, metal, punk, funk, disco, pop, reggae, lo-fi,
  boom bap, 808, techno, drum and bass, synthwave e tre ritmi da cinema: ognuno arriva con la sua batteria e una chiusura
  alla quarta battuta. Nell'add-on gli stessi sono in *Ritmi pronti* e *Batteria*, nella Composizione Ritmica.
- **Generatore: Motore, Fruscio e Accento.** Motore fa il rombo di V8, auto sportiva, moto, camion, aereo a elica e
  astronave: Giri e Gas si animano o si collegano a una curva. Fruscio è stoffa o foglie che si muovono, Accento un colpo da cinema.
- **Corretto:** un Beat con percussioni aggiunte (bonghi, batteria acustica…) arrivava in Blender senza quelle tracce.
- **Meno ritardo fra il tasto e il suono.** Su Windows l'app chiede alla scheda audio i blocchi più piccoli che sa fare invece
  dei 10 ms fissi; se così il suono si rompe, torna da sola a quelli di prima. Tasti, pad e anteprime non passano più dal
  compressore, che tratteneva ogni suono 6 ms, e partono senza margini.
- **Mentre registri, una nota non aspetta più la precedente:** il loop si ricalcola a piccoli pezzi, e solo per quello che è
  cambiato. Nei progetti lunghi prima la pagina si fermava dopo ogni nota, e il tasto seguente suonava tardi.
- **Le note registrate vanno dove le hai sentite:** REC (tastiera, MIDI, pad, disegno dal vivo) toglie il ritardo dell'uscita
  audio, anche quello grande delle cuffie Bluetooth. Il cursore del tempo sta su quello che si sente, il metronomo cade
  insieme al loop, e una modifica mentre suona non fa più slittare il loop di qualche millesimo.
- **Molti tasti insieme non gracchiano:** il volume si abbassa da solo invece di tagliare il suono.
- **Quattro stili nuovi in Trama:** Sfumature (pieghe di colore a grana grossa che salgono con bassi, medi e alti), Linee (un
  campo di righe dove ogni suono passa come un'onda), Scacchi (una scacchiera che si stringe e si colora a tempo) e Ritagli
  (forme di carta: una a ogni attacco, grande per i bassi e piccola per gli alti). Hanno la Dimensione, che si anima come gli altri
  valori, e i colori e le texture si scelgono o si collegano come prima. Passando da Blender lo stile resta nel file.
- **In video esce ogni immagine della Scrivania:** il Video di Nebbia, Fluido e Tastiera, e l'uscita di Dithering, Pixel, Rumore,
  Sfocatura a grana, Mix, Texture e Gradiente, si collega a Esporta come già Sabbia, Trama, Spettro, Fase e Livello.
- **Nebbia, Fluido e Tastiera sentono i cavi:** con un cavo collegato reagivano appena. Ora si muovono come con lo Speaker.
- **Blender dal vivo** (Doodle.exe e il browser del computer): modifichi in Doodle e Blender, aperto sullo stesso computer,
  si aggiorna subito, senza passare da un file; quello che cambi in Blender torna qui, con il suo Annulla. Vale per tratti,
  tracce, volumi, Beat, nodi e cavi, effetti, automazioni, BPM, registrazioni e tracce audio. Si accende in File ›
  **Blender dal vivo…**, e **Porta questo progetto in Blender** lo apre di là; sotto ci sono le composizioni di Blender da
  aprire qui. Cambiando la stessa composizione da tutte e due le parti restano entrambe le modifiche, anche se uno dei due
  era chiuso. Sull'iPad non c'è: una pagina web non può raggiungere il computer.
- **Corretto: una traccia muta per colpa di un Teletrasporto.** Con più cavi nello stesso Teletrasporto, se uno non
  usciva da nessuna parte potevano tacere anche gli altri.
- **Niente si perde riaprendo un progetto:** tutti gli appunti a penna della Scrivania (oltre 600 tratti gli ultimi
  sparivano, e un tratto molto lungo si accorciava), i Beat dopo il sedicesimo, gli Appunti molto lunghi e le automazioni
  dei nodi, che tornavano schiacciate fra -1 e 1,5 (il ritardo di Trasla, le note di Filtro note, la velocità di un Oscillatore).
- **Le fascette tengono ogni cavo:** anche quelli di note, valori, immagini e strumenti ci passano dentro, e restano lì
  riaprendo. Il coltello su questi cavi li toglie interi.
- **Annulla mentre scrivi un nome** (Cornice): il nome resta come passo a sé. Prima si perdeva, con tutti i passi da rifare.
- **Chiusure animate:** finestre, menu, avvisi, libreria e aiuto svaniscono invece di sparire di colpo; un nodo nuovo
  cresce al suo posto e uno eliminato sfuma. Con Riduci movimento tutto resta immediato.
- **Passare da una sezione all'altra è più fluido**, soprattutto con molti nodi: la tastiera che sale non ridisegna più
  tutta la Scrivania a ogni fotogramma.
- **Doodle Music per Windows 11:** un solo file, `Doodle.exe`: aprendolo si mette al suo posto, con l'icona sul desktop e nel
  menu Start, senza domande (si toglie da Impostazioni › App, i progetti restano). Si apre dal computer, anche senza
  rete, con tutti gli strumenti dentro. Ogni progetto è un file .doodle in Documenti › Doodle Music (o nella
  cartella che scegli in Preferenze › Progetti) e un doppio clic su un .doodle lo apre. Le esportazioni chiedono dove
  salvare, F11 è lo schermo intero, tastiere MIDI e microfono funzionano. Si aggiorna da sola, compreso `Doodle.exe`:
  la versione nuova si scarica in sottofondo e si apre al prossimo avvio.
- **La tastiera del portatile mostra i tasti da usare** (Doodle.exe, Lenovo Legion con le luci tasto per tasto): con la
  tastiera del computer accesa le note hanno il colore dello strumento, i numeri e Z / X delle ottave sono azzurri e
  Spazio (sustain) giallo; R è REC, rosso, e lampeggia finché aspetta. Sono accese anche le scorciatoie della sezione
  aperta, e tenendo Ctrl le sue. Passando a un altro programma tornano le luci di prima. Si spegne in Preferenze.
- **Più tasti da suonare:** con la tastiera del computer accesa anche à, + e ù suonano (Fa, Fa♯ e Sol dopo il Mi di ò).
- **Il beat sul tastierino numerico:** in Beat 1 è il primo pad, 0 il decimo, poi + - * / e la virgola. Ogni pad mostra il suo
  tasto e la tastiera luminosa lo accende del colore del pad.
- **Nodo Tastiera** (Scrivania › Aggiungi › Uscite): quello che ci arriva, o tutto se non ha cavi, muove le luci della
  tastiera in ogni sezione di Doodle.exe. Cinque effetti (Pulsazione, Spettro, Onde, Note, Scintille), con i colori delle
  tracce o quelli scelti; il nodo ne mostra l'anteprima ovunque e il suo Video va dove vanno le immagini.
- **REC registra nel beat anche dalla Griglia**, mentre suoni i pad dal tastierino numerico: prima funzionava solo nella pagina
  Pad. Ogni colpo va nella battuta in cui lo suoni, anche se il beat è più corto del loop, e si vede subito. Un colpo appena
  prima della fine del conteggio vale come il primo.
- **Beat e traccia insieme:** selezionandoli entrambi (Maiusc+clic, anche in Tracce) il tastierino numerico suona i pad e le
  lettere le note, con le luci di tutti e due; sullo schermo c'è l'ultimo scelto. REC li registra insieme.
- **Tasto Q: tastiera musicale accesa o spenta** (Scrivania, Tracce, Modifica MIDI), come il pulsante con la nota.
- **La tastiera suona quello che hai scelto.** Selezionando una Traccia o uno Strumento sulla Scrivania, una traccia o una
  clip in Tracce, o aprendo Modifica MIDI, i tasti suonano e registrano con quello strumento. Collegando uno Strumento a
  una Traccia suonata con la tastiera, le sue note passano a quello: prima restavano al suono generico.
- **Il beat scelto si suona ovunque:** selezionato sulla Scrivania o in Tracce, al posto dei tasti ci sono i suoi pad, anche sul
  tastierino numerico (e su A S D F G H J K con la tastiera del computer accesa). REC li scrive nel pattern.
- **REC segue i BPM:** il tasto R lampeggia a ogni battito finché aspetta e pulsa mentre registri; anche il pulsante.
- **Maiusc+Spazio tiene il Sostenuto**, di nuovo lo lascia (Modifica MIDI, Tracce, Scrivania).
- **Esporta:** l'onda resta dentro la sua cornice anche quando il mix è forte, e dentro l'isola rimpicciolendo la finestra.
- **Le Scrivanie di Blender si aprono in ordine.** I nodi di un file .doodle fatto in Blender si aprono a
  ventaglio davanti al Mixer, ogni Strumento accanto al suo livello, senza coprirsi e senza cavi intrecciati.
  Se in Blender li hai disposti a mano, la disposizione resta la tua: si allarga quanto basta e i cavi entrano
  nell'ordine dei nodi. **Riordina** (Tab tenuto sulla Scrivania, senza nodi scelti) fa il ventaglio in ogni progetto.
- **Un cavo mostra l'ingresso che avrà.** Portandolo su Mixer, Speaker, Esporta, un effetto o una Traccia
  (con uno Strumento) il nodo cresce con una riga in più, con il nome di ciò che arriva, e gli altri cavi restano
  sulle loro prese. Lasciandolo, va lì. Staccato e lasciato sul posto, un cavo torna dov'era.
- **Con G si sposta e basta:** il clic che appoggia i nodi (o il tasto destro che li rimette a posto) non tocca
  più pulsanti, slider, muti e tendine che ci sono sotto. Con Taglia, Fascetta e Cornice i controlli dei nodi sono spenti.

- **I progetti nell'app File (app iPad):** ogni progetto è un file .doodle in Su iPad › Doodle Music, con le
  cartelle dei Progetti, salvato da solo quando torni ai Progetti o esci dall'app. In Preferenze › Progetti si
  sceglie una cartella di iCloud Drive: resta anche se l'app viene eliminata, e sceglierla di nuovo riporta
  tutto. I file rinominati, spostati o aggiunti in File cambiano anche nell'app. Serve la nuova .ipa.
- **Salva tutti i progetti** (Preferenze › Progetti, anche nel browser e nelle app già installate): tutta la
  libreria in un file .zip, che Importa riapre.
- **Il passaggio da Blender è completo.** Un .doodle fatto in Blender suona con i synth dell'add-on: timbro e volumi
  sono quelli di Blender, e in Preferenze › Audio si sceglie "Come nell'app" o "Come in Blender". Le composizioni
  nate nell'app non cambiano. Arrivano anche le **sezioni**: una dopo l'altra sulla tavola, con una riga
  tratteggiata a ogni inizio, le note tagliate dove tagliano in Blender e la griglia che riparte (si spengono in
  Preferenze). Gli **effetti con keyframe** si muovono come in Blender finché non tocchi il loro slider.
- **Corretto:** Annulla rimette a posto anche le impostazioni che prima della modifica non c'erano.
- **Le composizioni fatte in Blender suonano come là.** L'app ha i synth semplici dell'add-on (Flauto,
  Ocarina, Archi e Marimba "synth"), le sue **Percussioni** e gli **Ambienti** (rumori, pioggia, vento, mare,
  fuoco, vinile, riser). In Preferenze > Tavola ci sono **Swing** e **Forza griglia**, in Preferenze > Audio
  **Ambiente**: tutte le tracce un po' nella stessa stanza. I campioni con Ripeti di Blender tengono la nota, i tempi
  possono avere i decimali, e i colpi disegnati in Blender seguono lo spessore di tutto il tratto. Quello che
  esiste solo in Blender resta nel progetto e torna com'era.

- **Aggancio Libero davvero libero:** in Modifica MIDI, con Aggancio su Libero, le note suonate, scritte,
  spostate o allungate restano dove le hai messe; prima, poco dopo, tornavano sulla griglia ritmica della
  composizione. Cambiando Aggancio con delle note scelte, vale anche per loro: così si liberano le
  registrazioni già fatte. Libero è ora la scelta di partenza.
- **Tastiera del computer con il suo pulsante** (accanto a quello della tastiera): accesa, A W S E D...
  suonano in Modifica MIDI, Tracce e sulla Scrivania, ogni tasto mostra la sua lettera, Spazio tenuto è il
  sustain (Invio fa partire il play), 1-7 scelgono l'ottava (si parte dalla 4) e Z / X la cambiano di una;
  spenta, le lettere sono scorciatoie. **X elimina** le note scelte (e la clip scelta in Tracce) in tutti e due i casi.
- **Aggiornamenti nella Libreria:** una versione nuova si annuncia con un popup prima di entrare in un
  progetto, con la versione di prima, quella nuova e due tasti: "Remind Me Later" (lo richiede dopo 4 ore)
  e "Update Now". Non compare più sopra la composizione. La web app ha ora un numero di versione.
- **App iPad più pronta e senza rete:** si apre subito dalla copia sull'iPad, senza aspettare il sito, e
  offline ritrova la libreria e i progetti (prima, senza rete, la libreria era vuota). Strumenti, stanze,
  Voce, MP3 e video si leggono dall'app e non più dalla rete. Una versione nuova del sito si scarica da
  sola e la Libreria la propone. Video ed esportazioni lunghe, e i file aperti
  con l'app, passano a pezzi: molta meno memoria. Serve la nuova .ipa.
- **Scrivania più leggera mentre suona:** griglia e fili si ridisegnano solo quando qualcosa si muove.
- **Composizioni grandi al sicuro:** con molte immagini sulla scrivania (oltre circa 2,5 MB su iPad) la copia
  di avvio non si aggiornava più, e riaprendo l'app tornava una versione vecchia che copriva quella buona in
  Progetti. Ora la composizione si riapre da Progetti.
- **Correzioni:** dopo un po' in sottofondo iPadOS può chiudere l'archivio dei progetti: si riapre da solo; la
  frequenza dei medi dell'Equalizzatore non torna a 1000 Hz riaprendo il progetto; una foto molto dettagliata
  non sparisce più alla riapertura; staccando una tastiera MIDI le note tenute si fermano; annulla usa molta
  meno memoria quando ci sono immagini; nell'app iPad un avviso con la condivisione aperta non la blocca, e la
  copertina in File appare anche per i .doodle con video.

- **Una Traccia suona solo con uno Strumento collegato.** Ogni Strumento collegato è un livello e ogni
  livello ha il suo Strumento: scollegandolo il livello sparisce e i suoi tratti restano disegnati ma
  muti; disegnando con uno strumento nuovo compaiono livello e nodo Strumento già collegati. Uno
  Strumento collegato a una traccia muta ne fa suonare i tratti. I progetti di prima si aprono con gli
  Strumenti già collegati e suonano come prima.

- **Nodi nuovi per le note:** **Probabilità** (ogni nota suona o no, sempre uguale a ogni giro),
  **Filtro note** (solo le note tra Min e Max, o le altre), **Eco note** (ripetizioni, tempo, coda e
  semitoni), **Lunghezza** (per un fattore, tutte uguali o legate fino alla successiva), **Forza**
  (più forte o più piano, e un po' a caso). Anche nell'add-on.
- **Nodi nuovi per i valori:** **Mappa** (Min, Max, Curva e Gradini, come il Map Range di Blender) e
  **Liscia** (la media degli ultimi battiti: un gradino diventa una rampa).
- **Correzioni:** le curve registrate su Generatore, Trama, colori, texture ed effetti immagine non
  si perdono più riaprendo il progetto; una Nebbia o un Fluido eliminati non restano ad ascoltare
  l'audio; il colore medio di un'immagine dal vivo non blocca più la scheda video a ogni frame; al
  primo avvio in verticale i nodi non finiscono sotto la colonna degli strumenti; la scacchiera sotto
  le immagini trasparenti è grigia nel tema scuro (le texture scure si vedono); il Teletrasporto
  parla la lingua scelta.

- **Nodo Video** (Aggiungi › Ingressi › Video…, o trascinando un video sulla scrivania): un video
  dentro il progetto, muto, che segue il play come le finestre video. La sua uscita rosa va nello
  Sfondo, in un Mix, in una Texture o negli effetti immagine.
- **Sfondo con Scala e Posizione X/Y** (automatizzabili) per spostare e ingrandire il backdrop, come in
  Blender. Immagine e Video si collegano allo Sfondo e si vedono subito.
- **Mix A/B anche tra immagini:** collegando un video, un'immagine, una texture o un gradiente in A e B
  il Mix diventa un nodo immagine, con anteprima, **Fattore** e **Fusione** (Normale = dissolvenza,
  Moltiplica, Scherma, Sovrapponi...). La sua uscita va nello Sfondo o in altri nodi.
- **Teletrasporto a più ingressi:** ogni filo che entra prende un numero (1, 2, 3...) e ogni
  Teletrasporto dello stesso canale lo fa uscire dalla sua uscita con lo stesso numero, separato dagli
  altri, mai mischiato. I fili possono essere misti: audio, valori, note, immagini e video. I progetti
  vecchi passano ognuno dei loro fili in un numero suo.
- **Numero › Inverti › slider** (e ogni valore che guida altri numeri) si aggiorna mentre lo muovi,
  anche a play fermo.

- **Menu più puliti:** nei menu solo i nomi (restano le scorciatoie come X o Maiusc+D), niente più
  descrizioni accavallate. Ogni menu si sposta trascinandolo dall'intestazione in alto.
- **Dal filo di un video** (o di un'immagine) il menu Aggiungi propone prima **Esporta** e **Sfondo**,
  poi gli effetti immagine, i visualizzatori, Texture e Gradiente.
- **Trama, Sabbia, Nebbia e Fluido** non sono più tra le Uscite: hanno la loro sezione *Immagini dalla
  musica* in Aggiungi.
- **Un ingresso, un filo:** trascinare da un ingresso già collegato (anche il pallino grigio di un
  numero) stacca il suo filo per portarlo altrove; lasciato nel vuoto il filo sparisce, come in
  Blender, senza aprire Aggiungi. Un valore portato su un numero già guidato prende il posto del vecchio.
- **Selettore colori nuovo:** la ruota in alto a sinistra apre il selettore di qualsiasi colore
  (quadrato di saturazione e luminosità, barra della tinta, codice da scrivere, contagocce) nello
  stesso menu arrotondato, e ora si apre anche su iPad. Accanto: il **contagocce** (tocca un punto
  dello schermo per prenderne il colore) e **Automatico** con la sua icona. Tra i colori ci sono anche
  **Bianco, Grigio e Nero**, su due righe senza scorrere. Ogni colore scelto vale per tracce, nodi e
  cavi e resta salvato.
- **Box colorati senza codice:** le barre colore dei nodi mostrano solo il colore.
- **Allineamenti:** la pillola Scrivania ha lo stesso margine su tutti i lati; nei nodi le tendine
  partono tutte dalla stessa posizione e sono alte come gli slider.
- **Sfondo animato della scrivania:** in **Preferenze › Interfaccia › Sfondo della scrivania** la
  musica diventa immagine dietro i nodi, in ogni stile e tema: **Nebbia** (nuvole morbide, una per
  registro, che si gonfiano e vagano con la musica), **Fluido** (inchiostro nell'acqua: ogni colpo di
  cassa lancia una goccia del colore di una traccia, i medi la rimescolano), **Sabbia** (la piastra di
  Chladni del nodo Sabbia, grande come la scrivania). Ascolta quello che esce dagli altoparlanti, con i
  colori delle tracce sotto una grana forte; **Intensità** dice quanto si muove. Fermo con Animazioni ›
  Nessuna o Riduci movimento.
- **Nebbia e Fluido, nodi a sé** (Aggiungi › Uscite, accanto a Sabbia): la musica come immagine in
  movimento, con Intensità, Sensibilità, Dimensione, Velocità, Grana (automatizzabili) e, in *Colori e
  texture*, il Fondo e quattro colori (quelli delle tracce finché non li scegli, o un colore collegato).
  Con dei cavi audio seguono solo le tracce collegate, senza ascoltano gli altoparlanti. Uscita **Video**.
- **Nodo Sfondo, un'uscita** come il Backdrop di Blender (Aggiungi › Uscite): l'immagine che arriva nel
  suo ingresso *Immagine* (Nebbia, Fluido, Sabbia, una texture, un'immagine, con gli effetti in mezzo) è
  lo sfondo della scrivania, con la sua Opacità. Doppio tocco sull'anteprima: solo lo sfondo.
  Le regolazioni veloci restano in Preferenze › Interfaccia › Sfondo della scrivania.
- **Barre colore:** l'etichetta sta fuori, a sinistra, e il riquadro del colore col suo codice di lato;
  gli ingressi Immagine e Texture sono solo ingressi, senza riquadro; un Gradiente collegato a un colore
  si vede come gradiente.
- **Cavi al centro dei pallini:** quando un nodo cresce dopo essere stato disegnato (un'anteprima, un'immagine
  caricata) i suoi pallini si rimisurano, e i cavi arrivano giusti. Più cavi nello stesso punto (un gruppo
  chiuso, la barra del Gradiente) entrano in un **pallino allungato** con le punte tonde, distanziati, come in
  Blender. I cavi rosa hanno tutti lo stesso colore, anche quelli che escono da Colore e Gradiente.
- **Scalare un nodo** ridisegna solo quel nodo: le anteprime degli altri non sfarfallano più e i tasti
  delle sezioni in alto restano al loro posto.
- **Effetti immagine, un nodo ciascuno** (Aggiungi › Effetti immagine, o dal capo libero di un cavo rosa):
  **Dithering** (retino Bayer o a caso, fino a quattro colori, e ogni colore può essere un'immagine o una
  texture), **Pixel**, **Rumore** (grigio o a colori), **Sfocatura a grana**. Prendono qualunque
  immagine (Immagine, Texture, Gradiente, il Video di un visualizzatore o dello Sfondo, un altro effetto)
  e la mandano avanti; in fila prima dello Sfondo sono quello che si vede sulla scrivania. Muto: lasciano
  passare l'immagine com'è. Dimensioni in pixel di un'immagine alta 720, così l'anteprima è uguale alla scrivania.
- **Stile Giocoso:** in **Preferenze › Interfaccia › Stile** accanto a *Vetro* c'è *Giocoso*, un'interfaccia
  piatta e sperimentale alla Fortunato Depero: carta con una grana forte e nuvole leggere di colore,
  tasti pieni a supercerchio (ogni isola con i colori della tavolozza, il tasto scelto in inchiostro),
  nodi con la testata a colore pieno, animazioni più elastiche, niente vetro. Cinque **tavolozze**
  (Bottega, Carosello, Balli plastici, Notturno, Tascabile), chiare e scure: tracce, strumenti, cavi e
  nodi prendono il colore più vicino della tavolozza, e i cavi di tipo diverso restano distinti.
- **Motore: affidabilità, velocità, effetti nuovi:**
  - **Voce più veloce:** quello che la Voce ha cantato resta sul dispositivo. Riaprire una
    composizione con la Voce (o riavviare l'app) non la fa cantare di nuovo: il progetto di prova è
    pronto in 4,5 s invece di 20.
  - **App iPad più affidabile:** dopo una telefonata, Siri, una sveglia o le cuffie staccate l'audio
    riparte da solo (prima restava muto fino alla chiusura dell'app); se iPadOS chiude la pagina per
    memoria, l'app la riapre con la composizione com'era; con poca memoria le cache si riducono
    invece di far chiudere l'app.
  - **Effetti nuovi** (nel pannello Effetti e come nodi Effetto, anche nell'add-on): **EQ** a tre
    bande (bassi, medi con frequenza, alti), **Compressore** (soglia, rapporto, attacco, rilascio,
    quantità per la compressione parallela) nel nuovo gruppo *Dinamica*, e **Stereo** (larghezza e
    autopan a tempo) in *Spazio*. Web app e add-on suonano uguale e il .json li porta in tutte e due
    le direzioni.
  - **Visualizzatore Fase:** il goniometro stereo dei mixer (Aggiungi › Uscite › Fase): mono, largo
    o in controfase, con correlazione e larghezza.
  - **Trama** (Aggiungi › Uscite): la musica come immagine stampata, dalle reference di Ale.
    *Nebbia*: nuvole di colore per bassi, medi e alti sotto una grana forte, con una linea sottile
    del volume; *Nastro*: un nastro spesso che vaga, più veloce quando il suono è forte, a pezzi di
    colore; *Tessuto*: un intreccio, una striscia per passo del loop e una trama per registro.
    Sfondo carta crema o nero, Grana regolabile.
  - **Colori e texture** (Aggiungi › Colori e texture), su cavi rosa "immagine": **Colore** come in
    Blender (quadrato, barra della tinta, Saturazione, Alpha, Luminosità, o qualsiasi colore),
    **Gradiente** (Color Ramp: fino a 8 colori, Lineare/Radiale/Conica, Angolo, Scorri) e
    **Texture** (Grana, Righe, Scacchi, Puntini, Tratteggio, Onde, Carta; Scala, Spessore, Angolo,
    Movimento). Anche **Immagine** ha un'uscita. Ogni visualizzatore ha "Colori e texture": ogni suo
    colore e il suo Sfondo prendono un colore, una sfumatura, una texture, un'immagine o un video;
    gli ingressi Texture si sovrappongono con Fusione e Opacità. Ogni visualizzatore ha un'uscita
    **Video**, verso Esporta o dentro un altro nodo. Ogni numero è animabile (Rec o un Oscillatore).
  - **Generatori** (Aggiungi › Generatori): suoni che nessuno suona, per il cinema e il sound
    design, in loop con il brano: **Onda** (un'onda all'infinito, da sinusoide a quadra, senza
    click dove il loop ricomincia), **Woosh**, **Salita**, **Pale** (ventilatore, elicottero),
    **Ronzio** (corrente, neon) e **Vento**. Ogni numero si registra o si collega a un Oscillatore.
  - **Progressione** (Aggiungi › Note): accordi che seguono le note che entrano (una nota tenuta o
    una sequenza disegnata o registrata in una Traccia), nella scala del brano; senza note suona un
    giro (Pop, Canone, Jazz, Blues, Minore, Andalusa, Pedale). Triadi, settime o none vicine tra
    loro come le suona un pianista, col basso, tenute o a ritmo. Aggiunta da sola crea la Traccia
    *Accordi* che la suona; davanti a un Arpeggiatore diventa un arpeggio.
- **Colori per tipo di dato:** un colore ora è un tipo di dato (Audio, Note, Strumento, Valori,
  Video e immagini). Un cavo ha il colore di quello che porta, un nodo quello di ciò che produce
  (Traccia e Beat sono Note, Mixer, Effetti e Speaker sono Audio, Esporta è neutro); il colore della
  traccia resta come pallino nel titolo. L'audio di più tracce non è più rosso ma dello stesso
  verde, più scuro. In **Preferenze › Interfaccia** c'è la **Tavolozza** (Sistema, Ocra, Corallo, Girasole,
  Crepuscolo) e un colore a mano per ogni tipo.
- **iPhone, interfaccia compatta:** sul telefono (in orizzontale e in verticale) le isole si
  riducono a icone che aprono il resto. **File** sta nel menu ☰; un tocco sulla posizione (1.1)
  mostra tempo e battute, tenendola premuta scegli battute o secondi; gli strumenti in basso a
  sinistra si raccolgono in quello scelto: un tocco li mostra tutti, tenerlo premuto apre le sue
  impostazioni. Sulla Scrivania il percorso sta al centro in alto e *Inquadra* in alto a destra.
- **Logo = libreria:** il logo in alto a sinistra torna alla libreria (l'icona dei progetti non
  c'è più); le informazioni sull'app si aprono toccando il logo dentro la libreria.
- **Now Playing:** nel Centro di controllo e sulla schermata di blocco compaiono il nome del
  progetto e la sua copertina (o l'icona dell'app) invece dell'indirizzo del sito, con Play e Pausa.
- **Nodi:** il cavo dello **Strumento** è arancio come il suo tipo di dato, non più del colore dello
  strumento (che resta nel pallino); i cavi video sono rosa come Immagine. Più spazio tra le sezioni
  dei nodi; *Ripeti nota* ha una sezione sua sotto i livelli. Un progetto nuovo con tante tracce le
  mette su due colonne, senza nodi sovrapposti. L'icona **Cornice** è un quadrato intero con la riga
  del titolo, e nell'esportazione dei nodi la Cornice si vede (fondo e bordo).

- **Interfaccia, passata di coerenza:** i menu **File** e **Menu** sono ora come tutti gli altri
  menu dell'app: niente righe tra le voci, un'icona davanti alle azioni principali (Progetti, Nuova,
  Apri, Salva, Importa/Esporta MIDI, Importa immagine, Preferenze, Aiuto), le altre allineate col
  nome, un separatore solo dove cambia argomento; le spiegazioni (col mouse o la Pencil sospesa)
  stanno sotto il nome. Quando la finestra cambia misura (Stage Manager, Split View) le isole
  scivolano al loro nuovo posto invece di saltare.
- **Stile iPadOS 27 (Liquid Glass):** il vetro delle isole diffonde di più quello che c'è sotto, ha
  un bordo scuro sottile tutto intorno e una luce più viva sul bordo in alto. In **Preferenze ›
  Interfaccia › Vetro** scegli da trasparente a colorato (la scrivania cambia mentre lo muovi). Con
  **Riduci trasparenza** il vetro è pieno, con **Aumenta contrasto** il bordo è netto (nell'app iPad
  li legge dalle Impostazioni). Scorrendo la libreria le schede sfumano sotto la ricerca. Nelle
  Preferenze gli slider e le scelte occupano tutta la riga.
- **Nodi rifatti (giro 13):**
  - **Traccia:** Disegna e MIDI sono un nodo solo, *Traccia*, con un interruttore Disegno / MIDI per
    l'anteprima. Dentro ha i **livelli**, uno per strumento, come le righe del Mixer: ognuno ha
    muto, volume e un ingresso **Strumento**. Il nodo **Strumento** sceglie strumento e colore del
    livello (in Disegna e in Modifica MIDI). Le note suonate dalla Scrivania non danno più
    «fuori dalla tavola»: la tavola si allarga fino ai tasti di un pianoforte, e l'anteprima MIDI si
    aggiorna mentre suoni.
  - **Valori › Inverti e Trasla:** Inverti capovolge un valore (un Oscillatore al contrario), Trasla
    lo sposta più tardi (anche di sedicesimi di battuta, per un eco tra due tracce) o più in alto.
  - **Ingressi ovunque:** ogni cursore che può avere un ingresso ora ha il suo pallino grigio
    (Oscillatore, Passi, Casuale, Inviluppo, Inverti, Trasla, Quantizza, Trasponi, Umano, Arpeggio,
    Sabbia).
  - **Sabbia:** uscita **Video** da collegare a Esporta, un colore per ogni ingresso, sfondo,
    zoom, luce e numero di grani; i pulsanti ora funzionano col dito su iPad.
  - **Voce:** Canto / Parlato è la prima scelta e cambia i comandi; il testo diventa una fila di
    **blocchi** da toccare e scrivere uno alla volta (Invio passa al successivo, la tastiera resta
    aperta); l'anteprima mostra le note senza lettere; i pallini di Pan e Volume restano allineati.
    In Modifica MIDI le sillabe sono scritte sulle note e un doppio tocco le modifica.
  - **Penna MIDI:** trascinando allunga la nota da cui sei partito, senza dipingere altre note
    quando cambi riga.
  - **Esporta** non ha più il menu Audio / Video / Immagine. Nuovo export **Nodi**: l'albero dei
    nodi come immagine PNG o video con la musica, su sfondo trasparente, della scrivania o
    un'immagine.
  - Il doppio tocco del dito sul vuoto della Scrivania non cambia più strumento (quello della
    Pencil sì).
  - Add-on: legge i livelli (muto e volume) e tavole fino a 8 ottave.
- **Scrivania, giro 13 (gesti, menu, preferenze):** in **Preferenze › Interfaccia** ci sono ora i
  cavi (spessore, forma, movimento, colore per tipo) e i nodi (larghezza, animazioni fluide /
  ridotte / nessuna, colore per famiglia): la scrivania cambia mentre li tocchi; il secondo tocco su
  Taglia o Fascetta apre lì. I **cavi** hanno la stessa forma e lo stesso spessore a ogni zoom. Gli
  **slider dei nodi** non si muovono più per sbaglio: da lontano sono bloccati al dito e alla Pencil,
  col dito si muovono solo quelli del nodo scelto (il primo tocco lo sceglie) e un secondo dito ne
  fa uno zoom, rimettendo il valore com'era. **Menu tutti uguali:** icona davanti alle azioni
  principali, un separatore solo dove cambia argomento, niente Apri nella libreria e niente
  Rinomina su filtri ed effetti. **Maiusc+A:** Ingressi e Uscite in cima, poi le famiglie con le
  loro icone, poi Teletrasporto e Appunti. **Cornice** è uno strumento (accanto a Taglia e
  Fascetta): trascina un riquadro; un tocco sul nome la rinomina lì, il pallino in alto a destra ne
  cambia il colore, l'archetto è fuori dall'angolo. Le **Note** sono ora **Appunti** in Markdown
  (titoli, grassetto, elenchi, caselle da spuntare); un tocco su un appunto scelto lo scrive. L'**archetto**
  che ridimensiona è più spesso, più staccato e segue l'angolo a supercerchio. Scegliendo un nodo,
  le **sezioni** (Disegna, Beat, Tracce, Esporta) escono come icone dal tasto Scrivania. Un cavo
  portato sopra Mixer, Speaker o un effetto **fa spazio** dove andrà. L'orologio in secondi non
  mostra più `0:010.0`.
- **App iPad:** lo squeeze lasciato senza mirare chiude la torta di Tab; il tempo dello squeeze
  tenuto si sceglie in Preferenze › Pennello e Pencil. Il tocco a tre dita non apre più la barra di
  sistema Taglia / Copia / Annulla.
- **Mixing e audio live:** una traccia collegata a più strade (diretta nel Mixer e anche dentro un
  effetto, o in due Mixer) ora si sente su **tutte**: prima suonava solo la prima strada trovata, e
  con tante tracce effetti, strumenti e audio sparivano (nel progetto di prova la Voce passava solo
  dal Varispeed al 4% e due rami di «Via Carlo 2» erano muti). Gli **slider di volume e pan** (tracce
  e righe del Mixer) si sentono **subito mentre li trascini**, anche con Rec: le tracce sotto lo
  slider suonano a parte, in sincrono, e al rilascio il loop si ricalcola. Gli strumenti registrati
  in arrivo non fanno più ricalcolare tutto (la Voce restava ferma 15 s): si ricalcola solo chi li
  usa; quelli del progetto si caricano all'apertura e il primo Play li aspetta un attimo.
- **Ripeti nota (sustain)**, nel nodo Strumento e nelle tracce con chitarre, arpe…: **spento di
  default** (la nota tenuta suona una volta, come registrata); acceso scegli ogni quanto (1/32…1/2) e
  **Sfuma**. Anche nell'add-on (Lettura del livello), e passa tra web e Blender.
- **Sustain:** le righe illuminate in Disegna e Modifica MIDI si dissolvono come i tasti a schermo,
  invece di accumularsi.
- **Metronomo:** il tasto apre acceso/spento, **volume** e **suono** (Click, Legno, Campanaccio,
  Charleston, Bip), anche per il conteggio.
- **Aggiungi › Audio:** **Registra** dal microfono (col loop che suona, la ripresa va a tempo, al
  netto della latenza) oppure Importa file. Da Memo Vocali: Condividi › Doodle Music.
- **App iPad:** strumenti, stanze e dizionario della Voce letti dall'interno dell'app (niente
  download), e cache dei suoni molto più grande: un progetto lungo non si ricalcola a ogni modifica.
- **File .doodle:** un progetto è ora un file solo, `.doodle` (uno zip): dentro il progetto
  (`project.json`, lo stesso dei vecchi .json), la copertina (`cover.jpg`, l'ultima schermata in cui
  eri), i tuoi suoni (`sounds/`, WAV), le tracce audio (`audio/`, WAV), le immagini e i video della
  tavola (`media/`) e le immagini dei nodi Immagine (`images/`). File › Salva e Condividi nella
  libreria danno un .doodle; una cartella diventa uno .zip di .doodle. I vecchi .json si aprono
  ancora. Si apre anche nell'add-on per Blender, e l'add-on salva .doodle che si aprono sull'iPad.
- **Libreria:** il logo in alto a sinistra (un tocco: torna a Progetti); la prima scheda è sempre
  **+** (nuova composizione; tenuta premuta: nuova cartella); in alto a destra restano Seleziona e
  Importa. **Un tocco** illumina una scheda e, dopo un attimo, ne fa partire la musica; **due
  tocchi** la aprono (una cartella: ci entra); un tocco sul vuoto spegne. La **copertina** di ogni
  composizione è l'ultima schermata in cui eri. **Preferenze** anche qui, col tondo in basso a destra.
- **Trascina dentro:** progetti (.doodle, .json), .zip (di progetti: arrivano in una cartella con le
  sue sottocartelle; di file: si aprono), audio, video, immagini e MIDI, sia sulla libreria (i file
  che non sono progetti fanno una composizione nuova, con loro sulla Scrivania) sia sulla Scrivania
  (immagini = nodi Immagine dove le lasci, video = finestra, audio = tracce, MIDI = importazione,
  progetti = in libreria).
- **Avvio:** il logo al centro si ingrandisce appena e vola al suo posto in alto a sinistra mentre
  appare la libreria; nell'app iPad la schermata di avvio ha lo stesso logo nello stesso punto.
- **App iPad:** i .doodle si aprono con Doodle Music da File, Mail, AirDrop (e audio, video,
  immagini, MIDI, zip con «Apri con»); in File il .doodle ha la sua copertina come icona;
  Preferenze › Interfaccia › **Icona dell'app**: Bianca o Nera (un'immagine tua iPadOS non la permette).

- **Scrivania, giro 12:** i tasti bianchi accanto a Disegna e Modifica MIDI suonano anche nella
  metà sotto un nero; due tocchi veloci nello stesso punto non annullano più (due dita sì); il dito
  non scrive gli appunti, sposta la scrivania; un **archetto** fuori dall'angolo in basso a destra
  (al passaggio o col nodo selezionato) scala tracce, valori, Spettro, Sabbia, Livelli, Immagini,
  Note e Mixer; doppio tap della Pencil o del dito sul vuoto: Seleziona ↔ Fascetta. Le **fascette**
  tengono i cavi paralleli anche in curva, il taglio tra due fascette toglie solo quel pezzo (i capi
  restano appesi e si riprendono trascinando la fascetta), le fascette vuote spariscono. Un nodo
  lasciato su un cavo fa spazio spostando gli altri; un cavo lasciato tra due ingressi di Mixer,
  Speaker o Esporta si mette lì. **Cavi** (secondo tocco su Taglia o Fascetta): spessore, colore per
  tipo, curvi / dritti / a griglia, pallini discreti / frecce / animati / niente.
- **Apple Pencil nell'app iPad:** squeeze veloce = Play / Pausa; **squeeze tenuto** apre la torta
  di Tab sotto la Pencil, con una vibrazione nella Pencil Pro: muovi la Pencil sopra lo schermo per
  mirare e lascia per scegliere (se non miri resta aperta, un tocco sceglie). **Doppio tap** cambia
  strumento come dice Impostazioni › Apple Pencil (gomma e ritorno, oppure lo strumento di prima),
  in Disegna, Modifica MIDI, Beat, Tracce e sulla Scrivania. **Triplo tap** = Maiusc+A: il menu
  Aggiungi della Scrivania sotto la Pencil.
- **Tre dita sulle timeline, come Procreate Dreams:** in Disegna, Modifica MIDI, Beat e Tracce tre
  dita che scorrono a destra mostrano meno tempo (più vicino), a sinistra di più; in su ingrandiscono
  righe e note, in giù le rimpiccioliscono. Tracce ora si può allargare e scorrere di lato. Lì le tre
  dita in giù non aprono più Tab (sulla Scrivania sì).
- **Giro 11, fine della roadmap a nodi:**
  - **Aggiungi › Modificatori › Fade, Array, Simmetria:** un modificatore diventa un nodo sul cavo.
    Cambia i tratti delle tracce che lo attraversano (sulla tavola, nel suono e nell'esportazione),
    dopo i modificatori del livello. Un nodo solo può prendere più tracce (modificatore condiviso) e,
    messo dopo il Mixer, vale per tutte. L'altoparlante nella testata (o M) lo spegne senza staccare
    i cavi. L'add-on di Blender lo legge aprendo il progetto.
  - **Ingressi › Strumento:** una traccia che suona le note che le arrivano dai cavi indaco con lo
    strumento scelto nel nodo, anche i tuoi suoni registrati e le onde disegnate. Si aggiunge anche
    lasciando un cavo Note nel vuoto.
  - **Valori › Casuale:** un valore a caso a ogni passo (da 1/16 a 1/1), sempre lo stesso a ogni
    giro finché non premi Altro caso; Scivola lo fa scorrere verso il successivo.
  - **Un nodo lasciato sopra un cavo si inserisce da solo**, come in Blender: trascinando un
    effetto, un modificatore, un nodo Note, un Mixer o un Teletrasporto ancora scollegato, il cavo
    sotto si illumina. Il cavo verso il nodo di prima tiene volume e pan (la riga del Mixer resta).
  - **F** inquadra i nodi selezionati (Home tutti).
- **Uscite › Sabbia:** la sabbia su una piastra che vibra con la musica (figure di Chladni).
  Le due note più forti che arrivano al nodo scelgono le figure: le note basse fanno forme semplici,
  quelle alte forme fitte, un accordo le sovrappone. 12.000 granelli saltano dove la piastra si muove
  e si fermano sulle linee immobili; a musica ferma la sabbia resta com'è. Agitazione, Spargi di
  nuovo, A tutto schermo (anche doppio tocco; un tocco o Esc chiude) ed **Esporta video**: un
  video quadrato 1080×1080 della sabbia con la musica, da In a Out, come Esporta › Video.
- **Giro 10, nuovi nodi:**
  - **Note › Trasponi** (semitoni e ottave), **Umanizza** (un po' di tempo e di forza a caso,
    sempre uguale a ogni giro) e **Scala** (porta ogni nota sulla scala del brano o su una scelta).
  - **Valori › Passi:** una fila di 2-16 valori da disegnare col dito, suonati uno dopo l'altro
    (passo da 1/16 a 1/1, con Scivola). Collegato ai pallini grigi muove volume, pan, filtri...
  - **Ingressi › Ingresso MIDI:** sceglie una tastiera MIDI (o tutte) e un canale; con i cavi
    indaco alle Note delle tracce suona con il loro Strumento e, con Rec, registra lì e non nella
    traccia attiva. Senza nodo la tastiera MIDI fa come prima.
  - **Organizza › Immagine:** uno schizzo, uno spartito o un'idea sulla Scrivania (anche
    trascinando il file sopra; i suoni trascinati diventano tracce audio, i .mid tracce MIDI).
  - **Telefono:** gli strumenti della Scrivania stanno su due colonne e non finiscono più sotto la
    barra in alto; Inquadra lascia libero lo spazio delle isole.
- **Giro 9:**
  - **Disegna e Modifica MIDI vanno avanti all'infinito verso destra**, come il Beat: dopo la fine
    del loop la griglia continua più chiara, e disegnare lì allunga il loop fino a quella battuta
    (la scala resta la stessa). Il bordo destro luminoso per aggiungere battute non serve più; in
    verticale il limite resta la tastiera.
  - **I tasti di Blender in tutti gli editor:** Spazio tenuto + mouse sposta la vista
    (Ctrl+Spazio ingrandisce), il tasto centrale trascina, Home o il punto del tastierino
    inquadrano tutto, Invio fa Play, A / Alt+A / X / Maiusc+D scelgono tutto, niente, eliminano e
    duplicano; Ctrl + rotella scorre di lato. Un tocco di Spazio fa ancora Play.
  - **Tre dita verso il basso sull'iPad = Tab:** alzate subito entrano nel nodo (o tornano alla
    Scrivania), tenute aprono il menu a torta e alzandole si sceglie la fetta indicata.
  - **Appunti con i pennelli di Disegna:** la penna della Scrivania usa Liscio, Inchiostro
    ruvido, Matita, Pennarello, Aerografo, Puntini e Pieno, con lo spessore e la pressione della
    Pencil; la gomma cancella il tratto intero o solo i punti. Toccando di nuovo la penna o la gomma
    si sceglie il pennello, lo spessore o il tipo di gomma. Il cerchio del pennello segue il cursore.
  - **Nodo Note** (Aggiungi › Organizza › Note): un foglietto giallo dove scrivere idee e
    promemoria sulla Scrivania.
  - **Menu a torta più largo**, con le voci ben distanziate. Tenendo Tab i pulsanti, la tastiera e
    la timeline scivolano fuori verso il bordo più vicino e rientrano da lì, senza lampeggiare.
  - **Cavi di nuovo attaccati alle prese:** riaprendo un progetto sull'iPad i cavi potevano restare
    staccati dai nodi (le prese venivano misurate mentre la Scrivania era ancora in animazione).
  - **Menu a torta più snello:** via Muto, Inquadra, Esporta e Comprimi. Con niente di scelto il
    menu offre Penna, Gomma, Nascondi/Mostra appunti, Elimina appunti, Seleziona e Aggiungi.
  - **Colori per gli appunti** come nelle Note di Apple: toccando di nuovo la penna compaiono i
    colori base sopra i pennelli.
- **Scrivania, giro 8:**
  - **Tab tenuto apre un menu a torta** dove c'è il mouse: Disegna, Modifica MIDI, Tracce, Esporta,
    Muto, Comprimi, Inquadra o Scrivania, secondo il nodo scelto. Si sceglie lasciando Tab sopra
    una fetta (o con un clic). Mentre Tab è tenuto tastiera, timeline e barre spariscono, e tornano
    animate quando lo lasci. Un tocco di Tab fa come prima: entra nel nodo o torna alla Scrivania.
  - **Aggiungi in sezioni come Blender** (Ingressi, Uscite, Mixer, Effetti, Note, Valori,
    Organizza): ogni sezione apre il suo menu al passaggio del mouse o della Pencil, o al tocco.
  - **Nodo Voce:** Aggiungi › Ingressi › Voce crea una traccia che canta. Il nodo mostra le parti
    (i tratti con le parole che cantano), l'onda della voce cantata, il testo da scrivere,
    Canto/Parlato, la lingua e il Timbro (Donna, Bambino, Vibrato). La Voce non è più fra gli
    strumenti: i livelli che cantavano soltanto diventano tracce Voce.
  - **Penna e gomma per gli appunti** (D, E): si scrive sopra la scrivania e sopra i nodi, con
    annulla; gli appunti si salvano col progetto.
  - **V = Selezione a riquadro** con l'icona di Trasforma: sui nodi sposta, sul vuoto riquadra.
  - Taglia i cavi traccia una linea rossa, la Fascetta una bianca. + (Aggiungi) è in basso a
    sinistra accanto agli strumenti, Inquadra tutto in alto a destra; sulla Scrivania non c'è più
    il selettore del colore. Su schermi stretti gli strumenti stanno in colonna, come in Blender.
  - **Animazioni:** entrando in un nodo la Scrivania si tuffa dentro, uscendo riemerge; la tastiera
    scivola su e giù.
  - **Correzioni:** suonare o trascinare sulla tastiera della Scrivania non sposta più la vista né
    fa riquadri; entrando in Disegna con la tastiera aperta la griglia occupa tutta l'altezza; il
    percorso in alto non copre più il titolo.
- **La Scrivania: il progetto diventa un insieme di nodi** su uno sfondo nero, come il Node
  Editor di Blender. Ogni traccia (livello di Disegna, beat, audio) è un nodo con l'anteprima viva
  (disegno, passi, forma d'onda) e un cavo verso il Mixer, il Mixer va a Esporta. Durante il Play
  una luce corre lungo i cavi che suonano. In alto, al posto delle schede, c'è il percorso
  «Scrivania › nome del nodo»: dal nome si passa a un altro nodo, o da Disegno a Note (MIDI).
  - **Entrare e uscire:** doppio tocco su un nodo (o pizzico allargando sopra il nodo) apre il suo
    editor, che cresce dal nodo; «Scrivania» o Tab riportano fuori. Un progetto si apre sulla
    sua Scrivania.
  - **Dita e Pencil:** un dito sposta la vista, due dita ingrandiscono (tocco a due e tre dita:
    annulla e ripeti, come sulla tavola). La testata di un nodo si trascina; la Pencil sul vuoto
    fa un riquadro di selezione. Tenendo premuto: menu del nodo, o Aggiungi sul vuoto.
  - **Mouse e tastiera, come Blender:** rotellina = zoom (Ctrl: in orizzontale, Maiusc: in
    verticale), tasto centrale o Spazio tenuto + mouse = sposta, Ctrl+Spazio + mouse = zoom
    (un tocco di Spazio, o Invio, fa ancora Play). Home inquadra tutto, il punto del tastierino
    i selezionati; A, Alt+A, Ctrl+I selezionano; trascinare sul vuoto fa un riquadro (Maiusc
    aggiunge, Ctrl toglie); G sposta, Maiusc+D duplica, X o Canc elimina, M muto, H comprimi,
    F2 rinomina, Maiusc+A o clic destro sul vuoto aggiunge un nodo, Tab entra ed esce.
  - Le posizioni dei nodi si salvano nel progetto (e si annullano); i progetti vecchi si
    dispongono da soli. L'add-on di Blender non cambia.
- **Cavi veri tra i nodi.** Ogni nodo ha le sue prese: a destra le uscite, a sinistra gli
  ingressi. Si trascina da una presa all'altra per collegare; tirando un ingresso il cavo si
  stacca; lasciando il cavo sul vuoto si apre Aggiungi, e il nodo nuovo nasce già collegato. Il
  colore di prese, cavi e testate segue quello che passa: il colore della traccia, rosso dopo il
  Mixer, verde acqua dopo uno Speaker.
  - **Speaker (verde acqua) ed Esporta (verde):** si sente quello che arriva a uno Speaker non
    muto; ogni Esporta esporta quello che arriva a lui, con una tendina per scegliere Audio,
    Video, Immagine o MIDI. Si possono avere più Speaker ed Esporta (Maiusc+D). Uno Speaker ha
    ingressi senza limite e un'uscita verso Esporta o altri nodi; mettendolo in muto si spengono i
    cavi e i nodi che lo alimentano e quelli che ne escono (comodo dal vivo).
  - **Mixer (rosso):** una riga per ingresso con muto, volume e pan sotto una tendina, e
    un'uscita per ogni riga oltre al Mix. Tutto quello che non arriva a uno Speaker o a un
    Esporta resta in grigio.
  - **Le tracce** (anche il Beat) non hanno più l'etichetta del tipo; volume e pan stanno sotto
    una tendina nel nodo.
  - **Numeri come in Blender:** si trascina a destra o a sinistra per cambiarli (Maiusc: fine),
    un tocco apre un tastierino per scriverli.
  - **Strumenti in basso a sinistra:** Seleziona (V), Selezione a riquadro (B, anche con le
    dita), Taglia i cavi (K, o Ctrl + tasto destro trascinato) e Fascetta (J, o Maiusc + tasto
    destro): una linea sopra più cavi li lega, e da lì corrono paralleli. La fascetta si sposta
    come un nodo.
  - Nuova icona della Scrivania (due nodi che si uniscono in uno) e il pulsante della tastiera
    anche qui. Sulla Scrivania i tasti del computer restano ai comandi di Blender.
  - **Colori per tipo di segnale:** un cavo con una traccia sola è verde, con più tracce (dopo
    un Mixer) è rosso; le prese hanno il colore del cavo che ne esce.
  - **Effetti come nodi (viola):** Filtro, Riverbero e tutti gli effetti dei livelli (Eco,
    Lo-fi, Distorsione, Modulazione, Grani, Freeze, Gate, Ripetitore...) si aggiungono da
    Aggiungi › Effetti e si mettono su un cavo: ogni traccia che passa ne esce trattata. Le
    impostazioni stanno nel nodo; doppio tocco lo comprime.
  - **Rec registra i movimenti:** con Rec e Play, volume e pan di tracce e righe del Mixer mossi
    a mano si scrivono nel loop e si risentono a ogni giro (anche nell'export). Un numero
    automatizzato ha un pallino arancione e segue il Play; trascinato senza Rec sposta tutta la
    curva; tenuto premuto (o clic destro): Cancella automazione. Una ripresa = un annulla.
    Si registrano anche il Filtro (frequenza, risonanza, mix) e il mix degli altri effetti.
  - **Il nodo Filtro ha la griglia XY** del pannello del livello (X = frequenza, Y = risonanza),
    il tipo e i preset: registrata, la pallina si muove da sola durante il Play.
  - **Nodi di valore (grigi):** Oscillatore (cicli a battuta, ampiezza, caso, da liscio a
    zigzag, con l'anteprima dell'onda) e Numero (un valore per tanti numeri). Ogni numero dei
    nodi ha un pallino grigio a sinistra: un cavo grigio da un nodo di valore lo muove (il pan
    che oscilla da sinistra a destra, il filtro che si apre...). Anche nell'export.
  - **Teletrasporto (oro):** quello che entra in uno esce da tutti i Teletrasporti dello stesso
    canale (1-8), per portare i cavi lontano senza attraversare la scrivania.
  - **Visualizzatore:** due barre a tacche (L e R), come accanto alla timeline di un montaggio
    video: salgono e scendono con quello che suona, verdi, gialle da -6 dB, rosse sopra 0 dB, con
    la tacca più alta che resta un momento; sotto, il picco del loop in rosso se satura.
  - **Spettro:** le frequenze di quello che arriva, a tacche, dal grave all'acuto, mentre suona.
  - **Cornice:** un riquadro dietro i nodi con titolo e colore (Rinomina, Colore), si allarga
    dall'angolo e si porta dietro i nodi che contiene. Ctrl+J la crea attorno ai nodi scelti. Le
    fascette lasciate sul suo bordo ci si agganciano e la seguono: i cavi entrano ed escono in
    ordine.
  - **Mix A/B (arancio):** come il nodo Mix di Blender, due ingressi A e B e il Fattore tra i due;
    il Fattore si registra con Rec (la dissolvenza fatta a mano) e un nodo di valore può muoverlo.
  - **Inviluppo (grigio):** il volume di quello che gli arriva diventa un valore per i pallini
    grigi. Con Quantità sotto lo zero abbassa: il beat nell'Inviluppo e l'Inviluppo sul volume del
    basso fanno il sidechain. Rilascio regola quanto in fretta torna su.
  - **Nodi delle note (indaco):** tra una traccia disegnata e la sua uscita cambiano le note prima
    che suonino, anche nell'export MIDI. Arpeggiatore (ordine su, giù, su e giù, caso; passo;
    ottave; durata), Accordi (nella scala del progetto, maggiore, minore, sospeso, settima, quinta,
    ottava), Quantizza (griglia e forza).
  - **Timeline agganciata in basso** sulla Scrivania: le battute e il cursore del tempo (un tocco o
    un trascinamento lo spostano, anche mentre suona). Scegliendo un nodo, sotto compaiono le sue
    curve registrate (volume e pan di una traccia, i numeri di effetti, Mix A/B e Numero, i volumi
    del Mixer): col dito o la Pencil si ridisegnano, tenendo premuto si cancellano.
  - **Note da una traccia all'altra:** ogni traccia disegnata ha una riga Note (indaco), con
    l'ingresso a sinistra e l'uscita a destra. Un cavo indaco porta le sue note in un'altra traccia
    (anche passando da Arpeggiatore, Accordi, Quantizza), che le suona con il suo Strumento; anche
    nell'export MIDI. I nodi delle tracce che crescono fanno spazio a quelli sotto.
  - **Timeline e tastiera, una o l'altra:** la Timeline ha il suo pulsante accanto a quello della
    tastiera; aprendo l'una si chiude l'altra. Sulla Scrivania stanno in fondo e le isole in basso
    salgono sopra di loro.
  - **Rifinitura:** raggi concentrici nei nodi (e angoli a super cerchio dove il browser li
    disegna), bordi e ombre più fini, etichette più staccate dai pallini. La Scrivania si inquadra
    bene anche mentre la vista entra. Con tanti cavi intrecciati (anche ad anello) la Scrivania non
    si blocca più: ogni strada si percorre una volta sola.
  - L'Oscillatore ha più aria tra i cursori; in tutti i nodi quello che si modifica (numeri,
    tendine) è più chiaro di quello che si guarda soltanto (anteprime, misuratori).
  - Ritocchi: lo Speaker ha un'icona da cassa (non si confonde più con il muto), gli ingressi
    liberi hanno il pallino grigio pieno, il Mixer non ripete il pallino prima del nome, il
    Filtro ha Tipo e Preset in due tendine, Esporta non si mette in muto.
  - Le tracce nuove entrano da sole nel primo Mixer. I progetti vecchi ricevono Mixer › Speaker
    › Esporta con tutte le tracce collegate, quindi suonano come prima.

- **La tastiera sale dal basso a ogni cambio di scheda** (anche tornando su Tracce, dove prima
  compariva già ferma) e scende insieme alla pagina quando passi a Disegna, Beat o Esporta.
- **Tirata fino in cima, la tastiera lascia sempre il righello e almeno una traccia** (in Modifica
  MIDI lo stesso spazio di note). Prima poteva coprire tutto e, soprattutto su due righe, uscire
  dalla finestra: ora non supera mai lo spazio disponibile e si riduce se la finestra si
  rimpicciolisce.
- **Il pulsante della tastiera è un'isola in basso**, accanto a Tempo e Durata (sui telefoni
  accanto al metronomo), ed è blu quando la tastiera è su. Tocco: mostra o nasconde; tenuto
  premuto: impostazioni.
- **Barre di scorrimento sottili** con mouse e trackpad (Windows, Chrome): stanno dentro gli
  angoli arrotondati di Preferenze, menu e pannelli invece di uscirne.
- Pulizia: tolti stili e funzioni non più usati (vecchia testata del Beat, griglie e pulsanti
  rimasti dalle versioni precedenti).
- **Più veloce con progetti lunghi e pieni**: dopo un tratto si sente subito anche con tante
  tracce e molte battute. Prima, oltre poche tracce lunghe, ogni modifica faceva ricalcolare il
  suono di tutti i livelli (in un progetto di prova da 16 battute e 10 livelli: 16,6 s dopo
  un tratto, ora 2,3 s; con meno tratti solo quello nuovo). I tratti si calcolano tre alla volta
  e i livelli semplici non tengono più in memoria un buffer lungo quanto il loop.
- **Salvataggio e avvio più leggeri**: la composizione è trasformata in testo una volta sola per
  salvataggio (prima due) e letta una volta sola all'apertura (prima due).
- Il cursore del pennello sopra la tavola non ricalcola più gli stili della pagina a ogni
  fotogramma; i suoni salvati per l'uso offline ignorano le risposte parziali.

- **Finestre come nell'add-on**: in tema scuro le finestre hanno i colori della tavola di
  Blender (fondo #181818 con bordo #252525, griglie #2D2D2D con contorno #323232, righe dei tasti
  neri più scure, linee scure), la tastiera è un pianoforte chiaro come quella dell'add-on e il
  cursore è blu (#407FB7). Angoli della tavola più stondati.
- **Modifica MIDI come Disegna**: niente più scheda attorno al rullo; tastiera e griglia sono due
  pannelli stondati sul fondo, con il contorno grigio e le battute sopra la griglia, come la tavola
  di Disegna.
- **Tastiera laterale di Disegna regolabile**: un grip tra tastiera e griglia la allarga o la
  restringe; trascinato tutto a sinistra la nasconde (il grip resta per riaprirla), doppio tocco
  per la larghezza di sempre.
- **Grip della tastiera laterale anche in Modifica MIDI**, uguale a Disegna: stessa larghezza
  in tutte e due le viste.
- **Tasto tastiera**: un tasto tondo fluttuante in basso a destra, sopra la tastiera. Un tocco
  la fa scendere o salire con un'animazione fluida (la pagina sopra la segue), tenuto premuto (o
  clic destro) apre le impostazioni. La stessa animazione quando si collega una tastiera MIDI e
  quando si cambia pagina. Sopra la tastiera resta solo la barretta del grip, vicina al bordo.
- **Tasto Sostenuto** del colore della griglia (ombra più scura), senza scritta, con i quattro angoli a supercerchio concentrici al
  bordo della tastiera. Nuova icona a calamita a U per l'aggancio.
- **Tastiera**: i tasti seguono la finestra, con lo stesso margine sopra, sotto, ai lati e negli
  angoli stondati; la barretta per alzarla e abbassarla è staccata dal bordo. La finestra delle
  impostazioni è più larga, una riga per impostazione (nome a sinistra, scelte accanto) senza
  separatori, e si apre sopra il pulsante senza uscire dallo schermo. Gli slider hanno sempre gli
  estremi stondati.
- **Tastiera laterale come nell'add-on** (*Disegna* e *Modifica MIDI*): un pannello a parte, stondato,
  con i tasti di un pianoforte vero, i neri dal lato della griglia e un pallino sui Do; in *Modifica
  MIDI* si suona (anche scorrendo). Le righe delle note che suonano si illuminano, da qualsiasi
  tastiera (sul vetro, MIDI, del computer).
- **Tastiera sul vetro senza la riga sopra**: il *Sostenuto* è un tasto a parte (spento, a sinistra o
  a destra, dalle impostazioni), dove ora si sceglie anche l'ottava da cui parte; le impostazioni si
  aprono dall'ingranaggio subito a destra della barretta. I tasti sono dritti in alto e stondati in basso.
  La tastiera è un pannello che sale da sotto: tirando giù la barretta sparisce, il pulsante
  *Tastiera* in basso la richiama.
- **Modifica MIDI, barra in alto**: il pulsante del beat è solo un'icona e resta spento se non c'è
  un beat; l'aggancio (1/4, 1/8, 1/16, Libero) è un solo pulsante con la calamita che apre le scelte
  spiegate.
- **Modifica MIDI**: niente più maniglie sui bordi della griglia; come in *Disegna* il bordo si
  illumina di blu sotto il puntatore e si trascina per aggiungere o togliere ottave e battute.
- **Altre rifiniture**: in *Disegna* la riga evidenziata sotto il puntatore resta dentro gli
  angoli stondati; in *Beat* le celle oltre il bordo destro sfumano invece di essere tagliate; sul
  telefono il metronomo non finisce più sotto BPM e battute.
- **Tastiera e Modifica MIDI, round 5**: con il Sostenuto i tasti illuminati tornano normali
  piano piano; il pulsante *Tastiera* (impostazioni) sta a destra ed è un pulsante normale; in
  automatico la tastiera va su due righe solo se supera metà dello schermo. Spostando le note su
  e giù le senti (anche tante insieme, come accordo). Sul telefono una traccia MIDI nuova mostra
  un'ottava e i primi 3-4 secondi; collegando una tastiera MIDI quella sul vetro scivola giù e la
  griglia mostra più ottave.
- **Correzioni e test automatici**: l'aggancio scelto in *Tracce* resta dopo aver chiuso l'app;
  in *Modifica MIDI* le note scritte su una traccia appena eliminata (o tolta con Annulla) non
  finiscono più nel nulla ma nella traccia attiva; un file con un livello vuoto non viene più
  rifiutato del tutto. Nuovi test nel browser (tests/web, Playwright, iPad 11" orizzontale e
  verticale): sezioni, disegno, Annulla/Ripeti, gesti con le dita, Play, registrazione dalla
  tastiera, salvataggio, file rovinati, export WAV/PNG/MP4 e centinaia di tocchi a caso; girano su
  GitHub a ogni PR, che controlla anche che docs/app sia stato ricostruito.
  Una registrazione (tastiera o tratti dal vivo) si annulla tutta in un colpo e Ripeti la rimette.
- **Hover (mouse e Apple Pencil Pro) e tasto destro**: appoggiando il puntatore su uno strumento
  (anche suoni registrati, onde disegnate, strumenti del beat) lo senti dopo un attimo, senza
  toccarlo. Col pennello sulla tavola il cerchio prende il colore dello strumento, la riga della
  nota si illumina con il suo nome accanto, e se resti fermo la nota suona; in *Modifica MIDI* una
  nota fantasma mostra dove la scrive un tocco. Passando su una nota o su una clip compaiono le
  maniglie, con quella che allungheresti più accesa. Sulle icone appare un'etichetta col nome, la
  scorciatoia e la spiegazione. Sul PC il tasto destro fa quello che su iPad fa tenere premuto:
  menu di livelli, tracce, clip e note, *solo* su occhio e altoparlante, impostazioni dei suoni
  del beat, ascolto lungo di uno strumento, contagocce su un tratto.
- **Tracce e Modifica MIDI, quarta passata**: tutte le tracce (MIDI, Beat, audio) hanno gli stessi
  controlli: muto, cuffie, volume e pan (anche il beat ora ha il pan), colore, duplica, elimina.
  Scorrere un'intestazione a destra fa scivolare tutte le tracce e mostra il mixer a sinistra, come
  in GarageBand (a sinistra lo richiude). In basso a sinistra in *Tracce*: *Selezione*, *Matita*
  (trascina su una riga per una clip vuota, sotto le tracce per una traccia nuova) e *Taglierino*
  (tocca per dividere una clip, riquadra per tagliare tutte le clip ai bordi del riquadro). Tre dita
  ripetono anche se un dito cade sulle intestazioni o sotto le tracce. In *Modifica MIDI*: gomma a
  riquadro, taglierino per le note, pinch per lo zoom (tempo e note separati, come in *Disegna*;
  anche rotella e Ctrl/Alt), con *Solo Pencil* le dita spostano la tavola invece di scrivere; aprire
  una clip la inquadra. Tastiera: tasto impostazioni in alto a sinistra (larghezza dei tasti, righe,
  nomi, scala evidenziata o solo la scala), la scritta sulle tastiere MIDI compare solo con una
  tastiera collegata, *Sostenuto* si accende con un tocco o resta acceso solo mentre lo tieni premuto.
- **Livelli del Beat, gesti**: come i livelli di *Disegna*, scorri un beat verso sinistra per
  mostrare *Elimina* (fino in fondo lo elimina subito, due dita annullano); tieni premuto e
  trascina su o giù per cambiarne l'ordine (anche in *Tracce*).
- **Tracce e Modifica MIDI, terza passata**: niente più tasto della tastiera: si trascina la
  maniglia fino a quasi tutto lo schermo (oltre i 240 px va su due righe, ottave intere, le più
  alte sopra) o giù fino a farla sparire. In *Tracce* due dita annullano e tre ripetono. La tavola
  di *Modifica MIDI* ha la misura della composizione, con le maniglie sui bordi per allargarla come
  in *Disegna*; il beat è nascosto (chip *Beat* per vederlo); le note registrate non spariscono più
  quando lasci il tasto. Intestazioni delle tracce: doppio tocco rinomina, tenere premuto apre un
  menu a icone (MIDI, colore, Disegna, incolla, duplica, cestino), scorrere a destra mostra volume
  e pan, trascinarle su e giù (o subito dal pallino) le riordina, anche i beat. Il colore si sceglie
  da quadratini vicino al dito. Ogni traccia, beat compresi, ha le cuffie per sentirla da sola; i
  beat si eliminano dal menu. *+ Traccia* chiede MIDI, Disegna, Beat, Importa MIDI o audio. Via la
  riga Importa audio / Dividi / Duplica / Elimina (sono nel menu della clip) e i testi d'aiuto;
  l'aggancio è sopra le intestazioni.
- **Beat, seconda passata**: i *Livelli* del Beat sono ora beat diversi (ognuno una traccia anche
  in *Tracce*, con nome, volume, swing, rinomina con doppio tocco, duplica, elimina, + per
  aggiungerne). La griglia mostra il loop e 8 celle che sfumano: disegnandoci sopra si allunga.
  Sull'etichetta di una riga: doppio tocco cambia strumento, trascinandola a destra compare
  *Elimina*. *Pennello* e *Gomma* in basso a sinistra come in *Disegna*. L'anteprima degli
  strumenti del beat aspetta il campione vero invece del suono di riserva. L'add-on importa ogni
  beat come un livello.
- **Modifica MIDI, più strumenti**: *Aggancio* delle note a 1/4, 1/8, 1/16 o *Libero*;
  col *Pennello* si scrive trascinando: andando a destra la nota si allunga, passando su un'altra
  riga ne parte una nuova (le righe solo attraversate non fanno note). *Copia*, *Taglia* e
  *Incolla* (tenendo premuto una nota o uno spazio vuoto: *Incolla qui*, *Seleziona tutto*;
  con la tastiera ⌘/Ctrl C X V A e Canc). In Tracce si copia una clip e si incolla su una
  traccia al cursore del tempo. *+ Traccia* (anche dal nome della traccia in Modifica MIDI)
  apre subito la traccia nuova col pennello.
- Il piano roll non resta più senza suono se è molto basso (iPhone): un errore di disegno
  faceva credere a un suono non riuscito. Il beat occupa al massimo un quarto del roll.
- **MIDI dentro Tracce, come GarageBand**: il tab MIDI non c'è più. Ogni livello di Disegna è
  una traccia e i suoi gruppi di note sono clip MIDI. Tieni premuta una clip (o doppio tocco)
  per **Modifica MIDI**: le note di quella traccia, le altre sbiadite dietro, con gli strumenti
  di Disegna in basso a sinistra: *Cursore* (tocca o riquadra le note, trascinale, allungale dalle
  maniglie ai bordi, tieni premuto per Duplica / Specchia / Elimina), *Pennello* (tocca o
  trascina per una nota) e *Gomma*. *‹ Tracce* torna alla linea del tempo.
- **Tastiera**: un pulsante accanto a *Registra* la mostra o la nasconde, in Tracce e in
  Modifica MIDI; in Tracce suona e registra nella traccia toccata (in blu).
- **Tracce**: colore per traccia, cuffia per sentire solo quella traccia, *+ Traccia*, menu
  tenendo premuta una traccia (Modifica MIDI, Rinomina, Colore, Duplica, Elimina) o una clip;
  le maniglie ai bordi delle clip compaiono avvicinandosi e allungano o accorciano anche le
  clip disegnate.
- **Beat rifatto**: a tutto schermo come *Disegna*. In alto a destra Griglia/Pad, i
  *Modificatori* del beat (acceso, volume, swing, template, *Cancella tutti i colpi*), i *Livelli*
  (uno per strumento, con volume, swing e intonazione propri, muto, + per aggiungerne) e il colore
  dello strumento scelto. La griglia è lunga quanto vuoi: il loop arriva alla battuta dell'ultimo
  colpo e le battute dopo mostrano le ripetizioni (disegnandoci sopra diventano vere, anche oltre
  la fine, che si allunga). Celle sempre della stessa misura; due dita (o Ctrl/Alt e rotella) le
  allargano e scorrono. Trascinando un nome o un pad gli altri fanno posto; trascinato fuori a
  destra o a sinistra viene tolto. In *Pad* i pad stanno tutti nello schermo e *+ Strumento*
  funziona anche su iPad. Pattern A/B e la sequenza dei progetti vecchi diventano un unico
  pattern lungo. Il beat si ricalcola anche quando arrivano i campioni o si ricarica l'audio
  (prima poteva restare muto). L'add-on legge i loop più lunghi e lo swing per traccia.
- **Il suono si aggiorna mentre suona**: dopo *Play* le modifiche (note registrate, tratti,
  livelli) restavano mute e invisibili nel MIDI fino a un tocco su ↻; ora si sentono e si
  vedono subito. Registrando dalla tastiera la nota tenuta cresce sul piano roll.
- **MIDI**: doppio tocco con due dita annulla, con tre ripristina, anche sul piano roll; il
  pulsante dei *Modificatori* c'è anche qui; *Registra* sta accanto a *Play*; lo strumento si
  sceglie dal pallino in alto a destra; *Importa MIDI* resta solo nel menu File.
- **Conto alla rovescia**: *Registra* (MIDI e pad del beat) a trasporto fermo conta una battuta
  (4 3 2 1, con i clic) prima di partire. Un secondo tocco su *Registra*, o *Stop*, lo annulla.
- **Anteprima degli strumenti**: toccando uno strumento campionato non ancora scaricato si
  sentiva il suono di riserva (uguale per molti strumenti); ora l'anteprima aspetta i campioni
  e suona solo l'ultimo strumento toccato.
- **Livelli più snelli**: nome, lettura e volume sempre visibili; *Suono* (pan, riverbero,
  armonia), *Voce* e *Filtro* in tendine con un riassunto; l'interruttore del filtro sta sulla
  testata. Gli **effetti** sono nella finestra *Modificatori*, sotto i modificatori di ogni livello
  selezionato, con tutti gli interruttori in primo piano in una griglia compatta; nei Livelli la
  riga *Effetti* dice quali sono accesi e apre i Modificatori.
- Interfaccia: barre in alto e in basso su iPhone e iPad mini, pannelli che non escono dallo
  schermo, griglia del beat che si adatta alla larghezza.
- **Semitoni**: una composizione nuova parte con la scala *Cromatica*, come l'add-on, così
  il disegno legge anche le righe dei tasti neri. Le note suonate sulla tastiera o col
  controller MIDI restano sul tasto premuto qualunque sia la scala (prima, con *Maggiore*,
  i tasti neri cadevano sulla nota bianca vicina e si sentiva due volte la stessa nota).
- **Tasti Play, Stop e Registra del controller**: molte tastiere li mandano come MIDI Machine
  Control (SysEx) o come Start / Stop, che prima venivano ignorati, così non si potevano
  imparare. Ora funzionano anche senza impararli e si possono imparare su qualsiasi comando.
- **Sostenuto** nella barra MIDI (e come comando del controller): le note continuano anche dopo
  aver lasciato il tasto, come col pedale premuto, per suonare senza pedale.
- **Effetti del livello** (*Livello → Effetti*), gli stessi 15 dell'add-on, in gruppi
  richiudibili: *Spazio* (**Eco**), *Colore* (**Lo-fi**, **Intonazione**, **Distorsione**,
  **Voce**, **Modulazione**), *Nuvole* (**Grani**, **Freeze**), *Ritmo* (**Ripetitore**,
  **Gate / Tremolo**, **Stop disco**, **Varispeed**) e **Canone**. Stessi parametri e stesso
  suono dell'add-on (verificati campione per campione), calcolati in un worker per non
  bloccare la tavola. Valgono per l'ascolto e per tutti gli export.
- **Voce** (strumento *Voce*, famiglia *Voci e pad*): il motore Chimera dell'add-on canta o
  parla il **Testo** del livello, una sillaba per nota, con **Lingua**, **Donna**, **Bambino**
  e **Vibrato**. Le parole compaiono come sottotitoli in fondo alla tavola. Serve la web app
  installata o aperta dal sito: dove non può cantare (anteprima su claude.ai) le sue note le
  canta il **Coro**.
- **Stem MIDI**: l'export delle tracce aggiunge un .mid per livello accanto al suo audio,
  nella cartella *tracce/*.
- Effetti e Voce passano all'add-on col file .json del progetto, e ritorno.
- Add-on: l'italiano non perde più l'ultima vocale di *ci*, *gi*, *sci*, *gli* (*baci* diceva
  «ba») e la *s* finale di *autobus* non diventa sonora.
- Non portati: *Dal vivo* e la grandezza del riverbero (il riverbero resta la mandata del livello).

- **Cambi di tonalità** (*Preferenze → Tavola → Cambi di tonalità*, con la sua spunta), come
  nell'add-on 0.0.62: una lista di cambi, ognuno con **Battuta** (anche 2,5 = metà della seconda),
  **Tonica** e **Scala**. Da quella battuta il disegno cade sulla nuova scala: la stessa riga
  suona Do sotto Do maggiore e Do♯ sotto Mi maggiore. Valgono per Quantizzata, Legato, Gesto, le
  forme piene, l'**Armonia** (la terza sopra è minore sotto un accordo minore) e il suono che
  senti mentre disegni; l'Ottica resta continua. Sulla tavola il nome di ogni cambio (*Lam*,
  *Sol7*, *Re dorica*) sta accanto al numero della battuta, con una linea viola dove cambia.
- **Accordi come scale**: *Accordo maggiore*, *Accordo minore* e *Accordo di settima*, anche come
  scala di tutta la composizione: una linea diventa un arpeggio.
- **Giro di accordi…**: *Pop (I–V–vi–IV)*, *Canone*, *Jazz (ii–V–I)*, *Blues in 12 battute*,
  *Cadenza andalusa* e *Modulazioni per quinte*, sulla tonica della composizione, un accordo
  ogni mezza battuta, battuta o due battute. Sostituisce i cambi; se il loop è troppo corto te
  lo dice.
- I cambi passano all'add-on col file .json del progetto, e ritorno (*Apri progetto web…* /
  *Salva per la web app*).
- **Premi per il vibrato** (*Preferenze → Pennello e Pencil*), come *Volume + vibrato premendo*
  dell'add-on: lo spessore resta il volume, e dove il tratto si allarga rispetto al suo
  spessore abituale (premi di più la Pencil) la nota prende vibrato, fino alla **Profondità del
  vibrato** scelta. Vale per l'ascolto e per gli export audio.
- **Controller MIDI** (*Preferenze → Controller MIDI*, Chrome ed Edge), come nell'add-on: ogni
  comando ha il suo **Impara**: premilo e muovi una manopola, un fader o un pad. Manopole e
  fader: **Cutoff**, **Risonanza** e **Mix** del filtro DJ (il pad XY segue), **Volume**, **Pan**
  e **Riverbero** del livello attivo. Pad e pulsanti: **Play / Stop**, **Registra**, tipo di
  filtro successivo, livello precedente / successivo. Un controllo fa un solo comando, la ✕ lo
  dimentica; le note non imparate suonano lo strumento e il pedale resta il pedale. *Ascolta il
  controller* tiene aperta la porta anche fuori dalla sezione MIDI.
- Traduzioni: i nomi della batteria acustica e jazz (0.0.58) ora sono tradotti anche in inglese,
  francese, spagnolo, cinese e russo.

- **Filtro da DJ** in ogni livello (*Livelli → dettagli del livello*), come la modalità DJ (FX) di
  GarageBand: Spento, Passa basso, Passa alto o Passa banda, e un **pad XY** disegnato dove X è il
  Cutoff (da 20 Hz a 20 kHz) e Y la Risonanza. Trascinando sul pad il suono cambia mentre ti
  muovi. Sotto c'è il Mix (quanto suono filtrato) e i preset *Sott'acqua*, *Telefono*, *Radio
  lontana* e *Fischio*. Si salva nel progetto e passa all'add-on (e ritorno).

- Ottica legata e Quantizzata legata: due tratti dello stesso strumento sovrapposti nel tempo
  (per esempio una nota molto alta sopra una molto bassa) suonano tutti e due. Prima si univano in
  una sola voce e quello iniziato dopo interrompeva l'altro.
- Isola delle sezioni più fluida: cambiando sezione, o quando i nomi si chiudono mentre disegni,
  i nomi e la pillola si muovono insieme sulla stessa curva (prima i nomi scattavano e la pillola li
  rincorreva). Le isole in alto hanno tutte la stessa altezza; quelle che arrivano con una sezione
  (Livelli, colore, trasporto) crescono al loro posto.
- Switch come in iOS 26: toccato, il pallino diventa una lente di vetro sopra la levetta; si può
  trascinare e lasciarlo dal lato voluto. Anche il pallino dei cursori diventa una lente mentre lo tieni.
- Supercerchi ovunque: schede, gruppi, isole di Esporta, campi, pulsanti, anteprime e menu hanno gli
  angoli a supercerchio, gli stessi in tutta l'app. Su Safari (che non ha ancora `corner-shape`)
  la stessa curva è disegnata con `clip-path: shape()`.
- Esporta: le scelte (Formato, Risoluzione, Codifica...) occupano tutta la riga. Ascoltando da In a
  Out l'onda non viene più ridisegnata a ogni fotogramma: resta pronta e si aggiunge solo la testina.
- Disegnando con la Pencil il suggerimento in basso non viene più riscritto a ogni campione.
- Esporta video: dove il browser ha WebCodecs (Safari recente, Chrome, Edge) il video è codificato
  fotogramma per fotogramma con [Mediabunny](https://github.com/Vanilagy/mediabunny) invece di essere
  registrato in tempo reale: è più veloce della durata del brano, non perde fotogrammi se l'iPad
  rallenta e l'audio è esattamente a tempo. Dove non si può, resta la registrazione di prima.
- Strumenti: nuovi strumenti registrati dalla [Versilian Community Sample Library](https://github.com/sgossner/VCSL)
  (CC0): Pianoforte a coda (Steinway B), Clavicembalo, Organo a canne, Xilofono, Campane tubolari,
  Kalimba, Flauto dolce, Armonica, Darbuka e Cajón. Marimba, Vibrafono, Ocarina, Sassofono (tenore)
  e Conga, che erano sintetizzati, ora sono registrati. Anche l'import MIDI li usa (clavicembalo,
  xilofono, campane, organo a canne, armonica, flauto dolce, kalimba).
- Riverbero: in *Preferenze → Audio* si sceglie l'ambiente di tutta la composizione: Sala (il
  riverbero sintetico di prima), Stanza, Auditorium o Chiesa, dalle risposte all'impulso del
  database di HybridReverb2 (Ruhr-Universität Bochum, CC BY-SA 4.0). Si salva con la composizione
  e vale anche per gli export.
- **Importa MIDI** ora apre una finestra con le tracce del file: le scegli una per una (con lo
  strumento che suoneranno), poi decidi se farne una nuova composizione o nuovi livelli in
  quella aperta, se quantizzare (1/4, 1/8, 1/16), se usare il tempo del file e se allargare
  battute e ottave perché ci stia tutto. Anche da *File → Importa MIDI…* o trascinando il .mid
  nella sezione MIDI (o in Tracce).
- Lettura dei MIDI più fedele: pedale di risonanza (CC 64), note ripetute sulla stessa nota,
  note senza fine, cambi di strumento a metà traccia (diventano livelli separati), file di tipo 0
  divisi per canale, metro e numero di cambi di tempo mostrati. Aggiungendo a una composizione,
  la batteria va sulle sue righe invece che tutta su una.
- **Esporta MIDI**: un canale per livello e strumento, con volume (CC 7) e pan (CC 10) del
  livello, e il titolo della composizione nel file.
- Tastiera MIDI (Chrome, Edge): il pedale di risonanza tiene le note (e le registra lunghe);
  i pad di batteria sul canale 10 suonano il Beat e, in Pad, registrano nel pattern.
- Nuova sezione **Tracce** (tasto 4), come la linea del tempo di un programma di montaggio: una
  riga per livello, il beat e le tracce audio, con volume e muto a sinistra. I tratti vicini di un
  livello formano una clip: trascinala per spostarla nel tempo o su un altro livello (doppio
  tocco: la apre nel Disegna). Aggancio a battuta, battito o libero.
- **Importa audio** (o trascina i file nella sezione): WAV, MP3, M4A diventano una traccia con la
  forma d'onda, dal cursore del tempo; se il file è più lungo del loop la durata si allunga (fino
  a 32 battute). Le clip audio si spostano, si accorciano dai bordi, si dividono sul cursore, si
  duplicano e si eliminano. Le tracce audio suonano nel loop, finiscono nell'export (anche nelle
  tracce separate) e nel file .json del progetto; sul dispositivo stanno in IndexedDB.
- Onda non è più una sezione: disegnare la forma d'onda è il modo di creare uno strumento, quindi
  si fa in una finestra che si apre da *Strumento → Crea strumento* (o da *Onde disegnate → Disegna
  un'onda*, o tenendo premuta un'onda → Modifica). *Disegna con questa onda* chiude la finestra e
  sceglie lo strumento; *Fine*, Esc o un tocco fuori la chiudono. Le sezioni in alto sono quattro
  (tasti 1–4); il link #onda apre la finestra.
- Progetti: una galleria con tutte le composizioni salvate sul dispositivo, con le anteprime del
  disegno, le cartelle (anche una dentro l'altra) e la ricerca. Si apre dal tasto accanto a File
  o da *File → Progetti…*. Tocca un progetto per aprirlo, una cartella per entrarci; tieni premuto
  per il menu (Rinomina, Duplica, Sposta in…, Esporta .json, Elimina) o tieni premuto e trascina
  su una cartella (o sul percorso in alto) per spostarlo. *Seleziona* lavora su più elementi.
  Ogni modifica si salva da sola. *File → Nuova* ora crea una nuova composizione (la precedente
  resta nei Progetti) e *File → Apri…* aggiunge il file ai Progetti; la composizione che avevi
  diventa il primo progetto.
- Galleria: tieni premuto e trascina per riordinare i progetti (ordine *Personale*); un progetto
  lasciato sopra un altro crea una cartella con entrambi. Tolto *Chiudi* in alto a destra.
- Galleria: tocca il nome di un progetto o di una cartella per rinominarlo; scorri a sinistra su
  una card per Condividi (un .json, o un .zip per una cartella) ed Elimina.
- L'app si apre sulla galleria, come Procreate: titolo Doodle Music, comandi in una capsula e +
  tondo a destra. Un link a una sezione (#disegna, #beat…) apre ancora la sezione.
- Cursore e icona di Trasforma: la freccia di iPad, piena e con gli angoli tondi.
- Selezione: l'isola mostra il colore dello strumento (toccalo per cambiare lo strumento dei
  tratti selezionati), Specchia (nel tempo o in altezza), Duplica ed Elimina. Niente più Fine né
  conteggio dei tratti: per uscire basta toccare altrove.
- Lazo come in Blender: l'interno si illumina e il bordo è tratteggiato bianco su nero.
- Il tasto CTRL della barra non torna più al centro con il doppio clic.
- iPad: tenendo premuto CTRL con un dito, la Pencil (o un altro dito) usa davvero la gomma; il dito
  sul tasto non conta più come tocco a due dita né come palmo. Il doppio tocco non fa più zoomare
  Safari.
- Modificatori: il tasto, ora una stella a sei punte, sta a sinistra di Livelli. Trascinandone
  uno su o giù gli altri si spostano per mostrare dove andrà; trascinato a sinistra si elimina.
- Livelli: con il mouse o la Pencil si riordinano trascinandoli su o giù (con il dito: tieni
  premuto e trascina), e gli altri fanno spazio.
- MIDI: Seleziona note, Registra e Ricarica l'audio sono in basso a sinistra. La tastiera,
  abbassata fino al limite, si chiude del tutto (resta la maniglia: un tocco o un trascinamento
  verso l'alto la riapre).
- Selezione: l'isola con i comandi sta sotto il riquadro della selezione e lo segue quando lo
  sposti (sopra, se sotto non c'è spazio). Duplica ed Elimina sono solo icone.
- Barra a sinistra: il tasto tra opacità e spessore fa da CTRL. Tenuto premuto passa alla gomma
  finché lo tieni (dal pennello); con la gomma diventa una gomma a lazo che cancella tutto quello
  che il lazo racchiude. Per spostare la barra si trascina il tasto verso il centro e poi su o giù.
- Rec, Pennello e Gomma ora sono in basso a sinistra, accanto a Lazo e Trasforma.
- Cursore e icona di Trasforma come la freccia di iPad: un triangolo pieno con gli angoli tondi.
- Strumenti: la finestra ha le famiglie a sinistra e i suoni della famiglia scelta a destra, in
  righe tutte uguali (in MIDI la finestra è larga e i suoni stanno su tre colonne).
- Lazo: l'area interna si illumina leggermente mentre la disegni (rossa con la gomma a lazo).
- Bordi: il tratto cresce in modo più graduale vicino al cursore, arriva anche sopra e sotto la
  tastiera a sinistra e si ferma appena dopo la curva dell'angolo.
- MIDI: le note spostate con il lazo restano dove le lasci, senza tornare per un attimo al posto di
  prima mentre il disegno viene riletto.
- Barra a sinistra: via Annulla e Ripeti (due e tre dita, ⌘Z); il trattino in mezzo la sposta su
  o giù (doppio clic: torna al centro).
- Modificatori: si riordinano trascinandoli per il titolo, spenti si chiudono, Copia e Incolla
  (con le impostazioni, anche verso un altro livello o i globali). La chiave inglese ha un'isola
  sua, come il metronomo.
- Bordi della tavola: niente più + e − né maniglia sul righello. Uno swipe sul bordo cambia
  l'estensione (in basso giù/su: un'ottava sotto in più o in meno; in alto il contrario; a destra
  destra/sinistra: una battuta in più o in meno). Il bordo si illumina seguendo gli angoli
  arrotondati, sottile ai lati e più spesso vicino al cursore.
- Tocco sulla posizione (1.1): battute e battiti o secondi.
- Cursore: il cerchio solo per Pennello e Gomma; Lazo e Trasforma hanno il loro puntatore.
- Tastiera laterale: i Do in evidenza con l'ottava ("Do 4"), le altre note più tenui e senza numero.
- Menu ≡: Tema sulla stessa riga del testo.
- Beat: "+ Strumento" aggiunge qualunque percussione (fino a 16); il nome in Griglia si trascina
  per cambiare ordine, in Pad si tiene premuto un pad e lo si sposta; dal menu della traccia
  Cambia strumento (il ritmo resta) o Rimuovi.
- MIDI: via la riga con i tasti A W S E D F…; la scelta dello strumento è una finestra larga, con
  le famiglie affiancate. I tuoi suoni: via la descrizione.
- Tastiera MIDI: la barra del MIDI dice sempre cosa succede (collegata, nessuna tastiera, accesso
  negato). Su iPad dice che Safari non supporta le tastiere MIDI, perché iPadOS non ha Web MIDI.
  Le note partono subito, il motore audio è pronto prima del primo tasto e, se l'uscita audio ha
  molto ritardo (Bluetooth, alcuni driver), lo indica.
- Livelli: la scritta della lettura ("Quantizzata"...) non compare più passando sopra con la
  Pencil o il mouse; la sigla (Q, QL...) resta.
- **Trasforma** (in basso a sinistra, accanto al Lazo): un riquadro attorno alla selezione, o a
  tutti i tratti dei livelli selezionati se non hai lazzato niente, come in Procreate. Gli angoli
  scalano mantenendo le proporzioni, i perni sui lati allungano solo il tempo o solo l'altezza, il
  pallino in alto ruota (con uno scatto a 0°, 45°, 90°), dentro sposti. Con la Pencil, il mouse o
  un dito; ogni gesto è un passo di annulla.
- Strumenti come in Procreate: Pennello e Gomma in alto vicino a Livelli, Live in un'isola a sé;
  Lazo, Trasforma e Modificatori in un'isola in basso a sinistra, per la mano libera.
- **Modificatori** in una finestra mobile (la chiave inglese in basso a sinistra), fuori da
  Livelli: quelli dei livelli selezionati (con "Aggiungi a tutti") o quelli globali. Resta aperta
  mentre disegni e si sposta trascinando il titolo.
- I livelli selezionati scorrendo a destra diventano azzurri (non più verdi) e restano selezionati
  anche chiudendo Livelli: il Lazo e Trasforma lavorano su tutti.
- **Modificatori** come in Blender, per livello (nelle impostazioni del livello) o per tutto il
  file (sotto i livelli): Fade, Array, Simmetria, Trasponi e Umanizza. Non distruttivi, dal vivo
  anche mentre disegni (anche il suono sotto la Pencil), con interruttore, ordine nella pila,
  Duplica, Applica ed Elimina; valgono per tavola, suono, MIDI, video e miniature.
- Esporta: Immagine e Video con l'anteprima a sinistra e le impostazioni a destra; il video
  sceglie codifica (MP4 o WebM), sfondo (tema, bianco, nero), tavola sì/no, cursore, pallini,
  titolo e cornice, barra di avanzamento, nome dell'app e autore. Audio anche in MP3 (128, 192
  o 320 kbps, con lamejs). Il MIDI da solo è in File › Esporta MIDI.
- Esporta ridisegnata: la durata a destra del titolo, i numeri in piccole isole; una linea del
  tempo con due maniglie gialle (a passi di un battito, doppio tocco per tornare a tutto) per esportare solo una parte, con
  ascolto da In a Out; un'isola Immagine / Audio / Video / MIDI mostra un pannello alla volta e
  il grande pulsante Esporta resta sempre in basso. Audio, video e MIDI rispettano In e Out.
- Prima versione web: Disegna, Beat, MIDI, Esporta, in stile Apple (tema chiaro e scuro).
- Apple Pencil: lo spessore segue la pressione (anche dove il browser la passa solo come
  forza del tocco), indicatore della pressione in basso a destra.
- Livelli come in Procreate: tocca per scegliere, tocca di nuovo per le impostazioni; occhio
  (nascondi) e altoparlante (muto) separati; tieni premuto per vedere o sentire solo quel
  livello; miniature, Duplica, Su, Giù.
- Gesti: due dita annulla, tre ripeti, quattro play/stop.
- Installabile sulla schermata Home e utilizzabile offline (`docs/app`, GitHub Pages).
- Livelli: scorri a sinistra per eliminare (fino in fondo elimina subito), a destra per
  selezionarne più di uno e poi Unisci, Silenzia o Elimina.
- Tocco a due dita più affidabile (anche con le dita che non toccano insieme); un tocco col
  dito suona solo quando diventa davvero un tratto.
- Beat: pad quadrati.
- I tuoi suoni: registra con il microfono o importa un file audio (anche da GarageBand); la
  nota base viene riconosciuta, il suono diventa uno strumento ed entra nel progetto .json.
- Export per GarageBand: tracce separate (un WAV per livello e per il beat), WAV e MIDI
  singoli fuori da claude.ai. Import MIDI fino a 32 battute, salta le battute vuote iniziali
  e aggiunge livelli alla composizione se c'è già musica.
- Template dell'icona (`tools/icon_template.py`) e icona personalizzata da `web/icon.png`.
- Tavola: pinch per ingrandire (fino all'800%) e spostarsi con due dita, come in Procreate;
  rotella o trackpad sul Mac; da vicino compaiono i nomi di tutte le note e la griglia
  ritmica; un tocco sulla percentuale torna al 100%.
- Contagocce: tieni premuto su un tratto per prenderne strumento e opacità.
- Righello: tocca i numeri di battuta (o il piano roll in MIDI) per scegliere da dove parte il
  play; durante il play salta lì.
- Livelli: tieni premuto e trascina per cambiarne l'ordine.
- Beat: tieni premuto il nome di una traccia per volume e intonazione.
- Pennelli: Liscio, Inchiostro ruvido (rumore su posizione e spessore, come Ink Rough di
  Blender), Matita, Pennarello, Aerografo, Puntini, Pieno. Ogni pennello cambia anche il suono
  (vibrato, timbro più scuro, volume fermo, attacco lento, arpeggio, cluster).
- Lazo: seleziona i tratti del livello attivo, spostali con aggancio a griglia e semitoni,
  duplica, elimina o cambia strumento.
- Beat: pattern A e B per traccia, sequenza per battuta (A, B o pausa); i preset hanno un fill
  in B.
- Nuova sezione **Onda**: disegna un ciclo della forma d'onda (bordo sopra = sinistra, bordo
  sotto = destra, Tratto o Pieno, Simmetrico) e usala come strumento.
- Il disegno si salva subito quando l'app va in secondo piano.
- Avviso *Nuova versione pronta* quando l'app installata si aggiorna.
- Strumenti e livelli in due isole separate; le sezioni in alto diventano icone mentre disegni.
- Spessore più sensibile alla pressione (curva e spessore minimo regolabili); il cursore
  dello spessore resta dentro la barra; i pulsanti tondi non diventano ovali.
- Tratti senza buchi nelle curve strette (anche con l'Inchiostro ruvido, ora senza rumore
  all'indietro nel tempo).
- Gomma con tre modi: Tratto intero, Punti, Fino agli incroci.
- Lazo: prende ogni tratto con almeno un punto nel giro.
- Livelli: menu a pressione lunga (Duplica, Unisci sotto, Cancella, Elimina livello), via Su e
  Giù; con un solo livello Elimina diventa Cancella.
- Lettura Ottica: piano, marimba, campana e chitarra tengono il suono e scivolano.
- Beat: interruttore accanto al titolo, template nel menu ≡, pattern A/B attivabili, pallino
  sul pattern che suona; Svuota in rosso.
- Solo Pencil (automatico, sempre, mai): con la Pencil le dita scorrono e fanno i gesti.
- Onda: Tratto/Pieno cambia il disegno già fatto, gesti a due e tre dita, *Come funziona?*.
- Impostazioni in un pannello grande con categorie (Tavola, Pennello e Pencil, Audio,
  Interfaccia, Info).
- Registrazione **Live**: il tempo scorre da solo, la Pencil dà altezza e intensità.
- Audio più robusto: una nota che non si può calcolare non blocca più tutto il loop, l'audio
  riparte dopo che l'iPad lo ha interrotto, cache più leggera; pulsante ↻ *Ricarica l'audio*.
- In alto: isole separate (strumenti, Livelli con il nome, colore); **?** con l'aiuto della
  schermata; nome della composizione modificabile; menu ⋯ con Salva, Apri, Importa video ed
  Esempi; le sezioni si riducono a icone (con il nome di quella attiva) quando manca spazio.
- Gesti uguali per M, altoparlante e occhio: tocco, tieni premuto (solo questo), trascina
  (tutti come il primo). Menu vicino al dito per livelli, suoni e onde.
- Beat: modalità **Pad** per suonare la batteria dal vivo e registrarla nel pattern; con
  Solo Pencil le dita scorrono la griglia.
- MIDI: selezione e spostamento delle note, Registra e Ricarica in alto, Livelli e strumento.
- **Video** in una finestra mobile sincronizzata con il play.
- Immagini e video in finestre mobili (più di una) e come **sfondo della tavola** da ricalcare
  (opacità, Riempi / Intero / Allunga; segue zoom e play).
- Esporta **video** della tavola con la linea del tempo che scorre e la musica; **PNG** con la
  tavola o trasparente, un PNG per livello, risoluzione fino a 3×.
- Annulla nei messaggi dopo un'eliminazione; il play mostra quando l'audio si sta preparando.
- Correzioni (revisione del codice): annulla e ripeti ora riportano anche tempo, scala,
  battute e suoni; Live col dito non blocca più i gesti; i palmi non interrompono più un tratto
  della Pencil; la gomma a vuoto non cancella più Ripeti; velocity MIDI sempre valide; metronomo
  senza consumo di memoria; audio che riparte dopo telefonate e Siri, e anche con il silenzioso
  (Safari 16.4+); registrazione del microfono avviata una sola volta; esportazioni protette da
  errori e doppi tocchi; un suono eliminato torna con Annulla; disegnare sull'esempio lo rende
  tuo (l'import MIDI non lo sostituisce più); nomi dei file nello .zip in UTF-8; avviso se il
  salvataggio sul dispositivo non riesce.
- Cinque letture per livello, con icona e sigla nella riga del livello (come i metodi di fusione
  di Procreate): **Q** quantizzata, **QL** quantizzata legata, **O** ottica, **OL** ottica legata
  (nuova), **G** gesto. Legata = i tratti vicini (meno di un battito) diventano una sola voce che
  scivola, senza riattacco. Si scelgono in una riga che si scorre in su e in giù.
- **Video**: formati Tavola, 16:9, 1:1 e 9:16; inquadratura *Segue il tempo* (la tavola
  scorre sotto il cursore, le ripetizioni una dopo l'altra, la tastiera ferma a sinistra);
  **pallini sul cursore** dove la musica viene letta, con un anello dove comincia un tratto;
  titolo, tempo e barra di avanzamento; anteprima nella scheda Esporta. I pallini compaiono
  anche sulla tavola durante il play. Nel video che segue il tempo il lato destro della tavola
  è stondato come sullo schermo e le giunzioni tra i loop sono continue (ora si vedono anche i
  numeri delle battute).
- **Correzione: il disegno nuovo a volte non suonava.** Se un render dell'audio non finiva
  (succede su iPadOS: memoria, interruzioni), bloccava tutti i successivi fino al ricaricamento
  della pagina; ora ogni render ha un tempo massimo, uno bloccato viene abbandonato e rifatto,
  e dopo tre errori di fila compare l'invito a toccare ↻. Ogni render finito entra subito nel
  play (prima, disegnando di continuo, si sentiva solo quando ti fermavi). Ogni tratto ora
  viene generato da solo e tenuto da parte: un tratto nuovo costa un render breve invece di
  tutto il livello (circa la metà del tempo in un disegno con molti tratti).
- **Interfaccia più essenziale**: via i testi fissi (riga in basso a destra, «di N battute»,
  spiegazioni nei livelli, nel Beat, nell'Onda, in Esporta e nelle Preferenze). Le spiegazioni
  compaiono solo dove appoggi il mouse o la Apple Pencil sospesa sopra lo schermo; col solo
  tocco l'interfaccia resta minimale e il **?** spiega tutto.
- **Hover** (mouse o Pencil sospesa, iPad Pro / Air): i nomi delle sezioni tornano quando ci
  passi sopra; **File**, **Livelli** e lo strumento si aprono da soli dopo un attimo e si
  richiudono quando ti allontani (toccarli li tiene aperti); il tasto della tastiera sotto la
  penna si illumina.
- **Menu File** al posto di ⋯ e dell'icona delle impostazioni: Nuova, Apri, Salva, Importa
  immagine o video, Sfondo della tavola, **Rimuovi lo sfondo**, **Preferenze…** (anche ⌘,),
  Carica l'esempio.
- **La tastiera a sinistra della tavola suona**: tocca un tasto per sentire la nota con lo
  strumento scelto, scorri per un glissando; non disegna niente (anche con un dito in modalità
  Solo Pencil).
- **Doodle Music**: il progetto, l'app e l'add-on cambiano nome (prima *Grease Pencil to Music*);
  i disegni salvati restano. Icona del logo su sfondo bianco anche nella scheda del browser
  quando l'app è aperta da sola.
- Mentre disegni, la nota si risente solo quando il tratto passa a un'altra nota (prima la
  chitarra e gli altri strumenti pizzicati si ripetevano anche su un tratto dritto).
- Durante il play resta solo il pallino sul cursore (l'anello che si allarga è solo nel video).
- Il pulsante del logo resta un cerchio in ogni formato della finestra.
- Squeeze della Pencil = play/pausa, doppio tocco = pennello ↔ gomma, per quando la web app
  gira dentro un'app che li inoltra (Safari non li passa alle pagine).
- Toccando il logo: *Open-source project made by Alessandro Pannoli* con il link a
  Instagram [@cre.pan](https://www.instagram.com/cre.pan/).
- **Icone nuove**: app (il logo con i trattini colorati), favicon del browser e del sito (il
  logo da solo), logo nero/bianco in alto a sinistra che segue il tema.
- **Lingue**: italiano, inglese, francese, spagnolo, cinese e russo (Impostazioni →
  Interfaccia → Lingua); al primo avvio segue la lingua del dispositivo. I nomi che scrivi
  (livelli, composizione, suoni, onde) non vengono tradotti.
- **Gesti a due e tre dita sistemati**: dopo aver suonato la tastiera a sinistra con un dito
  quel dito restava contato per sempre e i tocchi a due (annulla) e tre dita (ripeti) non
  funzionavano più; ora i tocchi si leggono dagli eventi touch, che su iPad contano ogni dito,
  e c'è un po' più di tempo per alzare le dita.
- **Durata del loop dalla tavola**: − e + accanto ai BPM aggiungono o tolgono battute
  (tenendo premuto scorrono), oppure trascina la maniglia alla fine del righello. Accorciando,
  i tratti oltre la fine restano: riallunga e tornano.
- Niente lente d'ingrandimento, selezione del testo o menu tenendo premuto su tastiere,
  tavola, pad, cursori e pulsanti.
- **Tastiera della tavola**: il tasto suonato illumina tutta la riga, che resta accesa un
  attimo dopo aver alzato il dito, così sai dove disegnare quella nota.
- Play: il cursore non compare più per un istante alla fine della timeline prima di partire.
- Il cursore del tempo si trascina: sul righello della tavola e su tutto il piano roll MIDI
  (durante il play la musica riparte da dove lo lasci).
- MIDI: una linea molto trasparente segue il mouse o la Pencil sospesa.
- Bordi della tavola (mouse o Pencil sospesa): sopra e sotto compaiono − e + per togliere o
  aggiungere un'ottava da quel lato, a destra per togliere o aggiungere una battuta.
- Livelli: via il testo di spiegazione al passaggio e quelli dentro le impostazioni del
  livello; toccando la lettura (Quantizzata, Ottica…) si apre la tendina con tutte, le frecce
  vanno a quella prima o dopo; Armonia è una tendina.
- Cursori: tocca a destra o a sinistra della manopola per un passo preciso (Pan 10, volumi 5);
  il Pan si aggancia al centro con più forza e lì la manopola mostra un pallino pieno.
- Il cerchio del pennello si vede solo sulla tavola e svanisce piano quando la Pencil si
  allontana.
- Le sezioni in alto non si allargano più passandoci sopra col puntatore (si spostavano
  sotto il cursore e, in MIDI, la bolla traballava): i nomi sono nei suggerimenti, e un tocco
  sulla sezione attiva li mostra tutti.
- Nuovo menu ≡ accanto a File con Preferenze, Tema e Aiuto (il pulsante ? è sparito); il
  titolo del brano sta fuori dall'isola, alla sua destra.
- Gomma: lo spessore si regola col cursore a sinistra quando hai in mano la gomma (non più
  nella tendina); nuova gomma **Morbida** che assottiglia il tratto (e quindi il volume)
  prima di toglierlo, per dissolvenze.
- Il cerchio del pennello sotto la Pencil sospesa si vede di nuovo.
- Pennarello opaco al 100%; con un'opacità più bassa non si scurisce dove si incrocia, nemmeno
  con un altro tratto a pennarello dello stesso colore sul livello.
- Palm rejection: un contatto largo (il palmo), un tocco nella fascia del bordo dalla parte
  della mano che disegna (Preferenze → Pennello e Pencil → Mano che disegna) dopo aver usato
  la Pencil, o un tocco appena la Pencil si alza non disegnano e non fanno annulla/ripeti.
- Palm rejection più leggera: i tocchi con due e tre dita tornano a funzionare. Conta come
  palmo solo un contatto molto largo, un tocco nei 300 ms dopo che la Pencil si alza, o la
  fascia del bordo dalla parte della mano mentre la Pencil è in uso (negli ultimi 2 secondi).
- Preferenze: in *Mano che disegna* Sinistra è a sinistra e Destra a destra.
- Lazo: con una selezione, un dito la sposta da qualunque punto della tavola (come in
  Procreate); ingrandendo l'aggancio diventa più fine (metà griglia dal 200%, un quarto e
  mezzi semitoni dal 400%, libero dal 600%).
- Live accende il metronomo in basso, che ora si può spegnere; uscendo da Live si spegne.
- **Tempo e Durata** in due finestrine in basso a destra: Tempo con TAP, − + e il numero da
  scrivere; Durata in battute o in secondi (il righello mostra i secondi), − +, *Adatta al
  disegno* e *+4 battute*.
- *Carica l'esempio* è nel menu ≡, sopra Aiuto.
- MIDI: trascina la maniglia sopra la tastiera per farla più alta o più bassa (doppio clic:
  altezza normale).
- **Nuovi strumenti**: *Organo* (registri a canne con clic del tasto e rotary), *Ottoni*
  (il filtro si apre col fiato, la nota entra con un piccolo scivolo), *Coro* (vocale «a»),
  *Vibrafono* (tremolo del motore, tiene il glissando nella lettura Ottica), *Ocarina*; tra
  le percussioni da disegnare *Piatto*, *Campanaccio* e *Conga*. Il MIDI importato usa
  organi, ottoni, cori, vibrafono e ocarina quando il file li chiede; nell'add-on diventano
  il suono più vicino (Ocarina, Piatto e Campanaccio tornano uguali).
- **Pianoforte** acustico (corde percosse: armonici leggermente stonati come nelle corde
  vere, battimenti tra le corde, attacco del martelletto, coda che dura di più sulle note
  gravi), **fiati** (*Clarinetto*, *Oboe*, *Sassofono*) e **ottoni** (*Tromba*, *Trombone*,
  *Corno*). Gli strumenti melodici sono in ordine di famiglia: tastiere, percussioni
  intonate, corde, voci, fiati, ottoni, synth.
- **Strumenti campionati** (VS Chamber Orchestra CE, pubblico dominio): Pianoforte, Flauto,
  Clarinetto, Oboe, Tromba, Trombone e Corno ora suonano registrazioni vere; nuovi *Violino*,
  *Violoncello*, *Arpa*, *Fagotto*, *Tuba* e *Glockenspiel*. Le note lunghe di fiati, ottoni e
  archi continuano con un loop morbido; finché i campioni non sono scaricati (o nell'artifact)
  suona il synth dello strumento. Circa 6 MB, salvati per l'uso offline al primo avvio.
- **Archi veri** (sezioni di violoncelli, viole e violini) e **articolazioni**: *Archi tremolo*,
  *Archi pizzicato*, *Violino* e *Violoncello* anche *staccato* e *pizzicato*. Per il legato:
  Violino, Violoncello o Archi con la lettura *Quantizzata legata*.
- **34 percussioni registrate**: membrane (gran cassa, rullante orchestrale, tamburo grande, a
  cornice, bongo, tumba), metalli (gong, piatto sospeso, piatti a due, triangolo, campane
  nepalesi, sonagli, agogô, freno, albero di campanelli), legni (claves, temple block, tamburo a
  fessura), fruscii e sfregamenti (maracas, cabasa, tamburello, güiro, raganella, gran cassa
  sfregata, piatto con l'archetto, gong strisciato, tamburello rullato) e suoni concreti
  (incudine, lamiera, cucchiai, catena, mattone, bolle, vetro). Gli sfregamenti e i rullati
  durano quanto la linea disegnata.
- **Lista strumenti per famiglie** richiudibili (con i colori della famiglia in anteprima);
  tenendo premuto uno strumento lo senti suonare di più: un accordo arpeggiato che resta, o un
  piccolo ritmo per le percussioni.

## Non ancora rilasciato

- **Un tasto tenuto suona finché lo tieni premuto** (tastiera del computer, MIDI, disegno dal vivo): archi, fiati, organi, pad e
  ambienti si fermavano dopo 4 secondi. Ora girano senza stacchi, come nell'app.
- **La tastiera del portatile mostra le scorciatoie** (Windows, Lenovo Legion con le luci tasto per tasto): si
  accendono i tasti che fanno qualcosa nell'editor sotto il mouse e nella modalità in cui sei, ognuno del colore di
  ciò che fa (sposta, seleziona, aggiungi, elimina, tempo, vista, modalità, Doodle Music). Le scorciatoie sono lette da
  Blender: anche quelle degli altri add-on e quelle che hai cambiato o aggiunto tu; i comandi che in quel momento
  non si possono usare restano spenti. Tenendo Ctrl, Shift o Alt si vedono le loro. Con G, R o S **X è rosso, Y verde
  e Z blu**, e con *Suona con la tastiera* si accendono le note. Colori e interruttore in Preferences › *Luci della
  tastiera*. Con Doodle.exe aperto le luci sono del programma in primo piano; negli altri tornano le tue.
- **Doodle dal vivo.** La composizione aperta in Doodle (Doodle.exe o il browser, sullo stesso computer) si aggiorna in
  Blender mentre la modifichi, e quello che cambi in Blender va in Doodle. Cambia solo ciò che è diverso: il resto
  resta com'è, compreso quello che solo Blender ha (materiali, modificatori, nodi suoi). Si accende con **Doodle dal vivo**
  nel pannello Doodle Music o nelle Preferenze dell'add-on; è spento finché non lo chiedi, e ascolta soltanto la pagina di
  Doodle su questo computer. In Edit Mode aspetta che tu ne esca. In una Composizione Ritmica i tratti vanno solo da Blender a Doodle.
- **L'add-on si aggiorna da solo.** Quando una versione nuova è pubblicata su GitHub la scarica in sottofondo, la
  controlla e la installa quando riapri Blender: preferenze e file aperto restano come sono. Nel pannello *Musica*
  *Aggiorna ora* la mette subito. Blender deve avere il permesso di usare Internet: se manca, il pannello ha il pulsante
  *Consenti aggiornamenti*. Si spegne in *Preferences → Add-ons → Doodle Music → Aggiornamenti*.
- **Le Fascette passano da Blender:** un .doodle aperto in Blender e riportato nell'app ritrova le sue Fascette su ogni
  cavo (suono, note, valori, immagini, strumenti), anche quelle sul bordo di una Cornice e i cavi tagliati a metà. Prima
  sparivano. Spostando i nodi in Blender le Fascette li seguono; un cavo tolto in Blender lascia la sua. Sulla
  Scrivania di Blender non si vedono.
- **La Scrivania di Blender ha i nodi dell'app** (Aggiungi, divisi come nell'app), e un .doodle li porta avanti e indietro:
  - **Generatore:** onda, woosh, salita, pale, ronzio e vento, con lo stesso suono dell'app, numeri guidabili ed effetti;
  - **Traccia audio:** le registrazioni e i file dell'app, con le loro clip, volume e pan. Prima sparivano aprendo il
    progetto in Blender. Un nodo **File audio** di Blender diventa una traccia audio nell'app, e torna com'era;
  - **Teletrasporto:** ogni cavo esce dalla sua uscita. Prima i cavi dello stesso canale si mescolavano;
  - **Modificatore:** si aggiunge e si regola sul cavo. Prima, tornando nell'app, il suo effetto valeva due volte;
  - **Visualizzatore, Spettro e Fase:** disegnati nella scena in Geometry Nodes, da mettere in un render;
  - i movimenti registrati nell'app sui numeri dei nodi si sentono anche in Blender.
- **Suona con la tastiera, come nell'app:** suonano anche à, + e ù (e ò sulla tastiera italiana di Windows), i numeri da
  1 a 7 scelgono l'ottava e sulla tavola ritmica il **tastierino numerico** suona le corsie. **R** conta una battuta
  prima di registrare, **M** accende il metronomo, e le note registrate restano dove le hai suonate. Conteggio e
  aggancio si cambiano nelle Preferences.
- Restano solo nell'app i nodi di immagini, colori, texture, Sfondo, Nebbia, Fluido, Tastiera e Ingresso MIDI: in
  Blender ci sono materiali e compositor. Aprendo un progetto restano al loro posto e tornano nell'app.

- **Blender ↔ .doodle, il passaggio completo:** nel file passano anche le **sezioni da keyframe**, **tutti i
  disegni** di un livello (senza sezioni quelli che non suonano viaggiano nascosti e tornano ai loro fotogrammi) e
  gli **effetti con keyframe**, dei livelli e degli strumenti. Una ripetizione cambiata nell'app torna in Blender
  come un keyframe in più. Nell'app si sentono al massimo 32 battute: il resto è conservato. Gli effetti con
  keyframe degli strumenti e la dimensione del riverbero tornano in Blender ma non si sentono muovere nell'app.
  I .doodle esportati prima vanno esportati di nuovo.
- **Corretto:** Eco, Riverbero o Lo-fi con un keyframe che parte da 0 potevano spegnersi da soli su un livello nuovo.

- **Le note con Aggancio Libero restano dove le hai suonate anche in Blender:** aprendo un .doodle, le note
  suonate, scritte o spostate su Libero non tornano più sulla griglia, e quelle suonate alla tastiera tengono
  il loro tasto anche se è fuori dalla scala. Riesportando verso l'app restano libere.
- **Corretto:** in "Quantizzata legata" una frase che finiva fuori dalla griglia poteva restare muta.

- **Blender > .doodle > Blender senza perdere il suono:** ogni synth torna se stesso (prima il synth
  sinusoidale diventava Flauto e le Percussioni un Rullante), con swing, forza della quantizzazione, Ambiente,
  BPM con i decimali, durata, scala pentatonica minore, effetti, volumi e nomi degli strumenti, impostazioni dei
  livelli, volume e pan della clip (anche con i **keyframe**, che diventano automazione dell'app e viceversa),
  opacità punto per punto, tratti chiusi, campioni con Ripeti e note delle Librerie. Quello che si cambia
  nell'app vince. I .doodle salvati prima vanno esportati di nuovo.

- **Corretto nell'add-on (caccia ai bug):**
  - una composizione **duplicata** ha la sua Scrivania: prima copia e originale usavano gli stessi
    nodi, e i tratti tacevano o cambiavano strumento. I file già salvati così si separano
    all'apertura;
  - una **musica importata** segue la sua composizione: tace se è muta o se un'altra è in Solo, e
    la sua clip se ne va se la composizione è cancellata;
  - cancellando con X una composizione con la Scrivania, la sua tavola non resta più nella scena;
  - due composizioni con i **Modificatori di Blender** non si tolgono più il suono a vicenda;
  - ogni **Pilota** ha il suo Empty e il suo gruppo Geometry Nodes, anche quando si duplica;
  - nel file **.doodle** uno strumento nascosto resta muto, e con la forza della quantizzazione a
    0 le note restano dove sono state disegnate;
  - togliere un gruppo di livelli dentro un altro gruppo non dà più errore.
- **Add-on più leggero:** durante il Play i modificatori dei tratti (Array, Mirror, Trasposizione,
  Dissolvenza, Rumore) calcolano solo quando sono accesi. Dopo un render Pilota, Luci, Sabbia e
  Trama ascoltano il suono una volta sola insieme e riscrivono solo i keyframe cambiati. Alla
  prima apertura di un file vecchio i gruppi dei modificatori si aggiornano da soli.
- **Corretto nell'add-on:** una composizione con i Modificatori di Blender poteva restare senza
  suono all'apertura del file, fino alla prima modifica; un livello muto fermava Pilota, Luci e
  visualizer di tutti gli altri; il Pilota non funzionava con le sezioni a keyframe; un tratto con
  uno strumento nuovo poteva tacere quando si rifaceva solo il livello attivo; una modifica fatta
  durante un aggiornamento poteva andare persa.
- **Salva per la web app / .doodle più fedele:** il file tiene il **volume di ogni strumento** (il
  volume del livello nella Traccia, anche al ritorno in Blender), **Muto, Solo, volume e pan** dei
  gruppi di livelli e delle clip (sul cavo del Mixer o sulla traccia), il riverbero dello strumento,
  le percussioni di una **Composizione Ritmica** corsia per corsia e la fine di una composizione che
  si ferma a metà battuta.
- **Scrivania a nodi in Blender** (primo passo): *Apri la Scrivania* nel pannello Doodle Music
  apre un albero a nodi *Doodle Music* nel Node Editor, la stessa Scrivania della web app. Ogni
  livello è un nodo **Traccia** (con Muto e Volume), i cavi vanno nel **Mixer** (volume, pan e muto
  per ingresso), poi allo **Speaker** (quello che arriva qui si sente) e all'**Esporta** (WAV, MP3,
  MIDI, tracce separate). Un livello che non arriva a uno Speaker tace; un livello nuovo entra da
  solo nel Mixer. Un progetto .doodle aperto in Blender porta con sé i suoi nodi e i suoi cavi, e
  salvandolo di nuovo non perde nulla: i nodi che in Blender non suonano ancora (effetti,
  Oscillatori, note…) restano come *nodi della web app*, coi loro dati.
  Ci sono anche i nodi **Effetto** (Filtro, Riverbero, Eco, Lo-fi, EQ, Compressore, Stereo, Grani…
  con le stesse impostazioni degli effetti di livello: messo dopo un Mixer vale per tutte le tracce
  che ci passano), **Mix A/B** (sfuma tra due ingressi) e **Cornice** / **Appunti** della web app,
  che in Blender sono Frame (gli Appunti con il loro testo).
  E i nodi **Note**: Trasponi, Scala, Quantizza, Umanizza, Accordi e Arpeggiatore cambiano le
  note delle tracce disegnate prima che suonino (anche nell'export MIDI), come sulla web app e con
  gli stessi numeri a caso, quindi la traccia suona uguale nei due posti.
  E i **Valori**: Oscillatore, Numero, Passi, Casuale, Inverti e Trasla. Un cavo grigio da un
  Valore a un numero (il Volume o il Pan di una Traccia, un parametro di un Effetto o di un nodo
  Note) lo muove lungo il loop, con gli stessi conti della web app. Ogni numero che si può muovere
  ha la sua presa grigia; finché non è collegata è il suo slider.
  Il **tipo di dato** si vede su prese e cavi, come nell'app: audio verde (più scuro dopo un
  Mixer), valori grigio; un ingresso prende il colore di quello che gli arriva. Il corpo dei nodi
  resta grigio come quello dei nodi di Blender (l'intestazione dei nodi degli add-on è sempre
  rossa e Blender non la lascia cambiare). Un colore dato a mano a un nodo resta suo.
  Anche il **Fattore del Mix A/B** si può muovere con un Valore, l'**Inviluppo** segue il volume
  del suono che gli arriva (sotto lo 0 abbassa, come un sidechain) e la **Progressione** fa gli
  accordi sulle note che entrano, o un giro nella tonalità del brano, come nella web app.
- **Nodo Pilota**: la musica muove l'animazione. Le tracce collegate a un Pilota diventano, a ogni
  render, keyframe su un Empty "Pilota · nome": Volume, Colpo (1 a ogni nota, poi scende), Nota,
  Forza e da 3 a 16 Bande dello spettro. Un driver li porta ovunque; il gruppo Geometry Nodes
  "Doodle Music · Leggi · nome" li dà dentro qualsiasi albero Geometry Nodes. Durante il Play
  Doodle Music manda anche gli eventi `doodle.nota`, `doodle.colpo`, `doodle.battuta` e, dopo
  ogni render, `doodle.render_finito` sul bus che Frame By Plane e le Better condividono.
  L'idea viene da Sound Nodes Lite (negdo, GPL-3).
  Con **Note e ritmo singoli** il Pilota dà anche un'uscita per ogni nota (`nota_C4`…) e per ogni
  strumento del ritmo (`ritmo_kick`…), accesa mentre suona (o con la sua forza, o come un colpo).
- **Segui la musica** (tasto destro su qualsiasi proprietà animabile: la potenza di una luce,
  l'Emission di un materiale, l'opacità di un piano di Frame By Plane): scegli un canale di un
  Pilota e un Minimo e un Massimo, e la proprietà si muove con la musica (un driver semplice, che
  funziona anche senza script Python).
- **Splash di Frame By Plane e delle Better**: Doodle Music ne porta una copia ed è la quinta
  scheda (Menu Blender › Frame By Plane e Better Add-on).
- **Luce e Materiale** (Aggiungi › Luce / Materiale nella Scrivania): collega una traccia e la
  musica accende una luce (la sua Potenza) o fa brillare un materiale (la sua Emission Strength).
  *Segue*: Note (accesa mentre suona), Forza, Colpo (con Coda) o Volume; *Solo* tiene una sola
  nota (C4) o uno strumento del ritmo (kick), scelti tra quelli che si sentono; Minimo e Massimo.
  A ogni render diventano keyframe; luce e materiale si creano da soli se non ne scegli uno.
  Sono nodi solo dell'add-on: la web app non li tiene.
- **File audio** (*Importa musica…* nel pannello Doodle Music, Aggiungi › File audio, o un file
  trascinato sulla Scrivania): un .wav, .mp3, .flac o .ogg diventa un nodo. Collegato allo Speaker
  (anche passando da un Mixer) è una strip del Sequencer, con Inizio e Volume; collegato a Pilota,
  Luce, Materiale, Sabbia, Trama e ai nodi qui sotto li guida come una traccia disegnata. Dal suono
  si ricavano il volume, i colpi dei bassi (circa la cassa), dei medi e degli acuti (circa il
  charleston) e la nota che spicca: in un brano pieno sono una stima. Gli Effetti della Scrivania
  valgono solo per le tracce disegnate: il file suona com'è.
- **La musica guida tutto Blender**: nodi **Geometry Nodes** (gli ingressi del modificatore),
  **Modificatore**, **Effetto Grease Pencil**, **Compositor** (gli ingressi di un effetto o di un
  suo nodo) e **Oggetto** (posizione, rotazione, scala, visibilità, colore). Scegli dove e quale
  valore, dal Minimo al Massimo. **Luce** e **Materiale** ora muovono anche gli altri valori: colore,
  raggio, qualsiasi ingresso di un nodo del materiale. *Segue* ha anche Bassi, Medi e Acuti;
  **Morbidezza** fa scendere il valore piano piano. Per tutto il resto, tasto destro su un valore ›
  Segui la musica › *Nuovo nodo in Scrivania*.
  Un nodo non scrive sopra un'animazione o un driver che c'erano già: lo dice e li lascia stare.
  Se gli dai un altro valore da muovere, il primo torna com'era.
- **Nodo Strumento nella Scrivania** (Aggiungi › Strumento): una Traccia suona solo i tratti degli
  strumenti collegati alla sua presa arancione **Strumenti**, come nella web app. Staccando uno
  Strumento i suoi tratti tacciono (restano disegnati); collegandone uno nuovo prende i tratti
  dell'ultimo staccato; cambiando lo strumento nel nodo i tratti lo seguono. Disegnando con uno
  strumento che la traccia non ha, il suo nodo si collega da solo (e se ne va con l'ultimo tratto).
  Aprendo la Scrivania su una composizione di prima, ogni traccia riceve uno Strumento per ogni
  strumento che usa: suona come prima. Ritmiche, Voce e suoni campionati restano fuori dalla regola.
  Il .doodle porta nodi, cavi, livelli e `off` in entrambi i sensi (i tratti degli strumenti
  staccati ora restano nel progetto).
- **Interfaccia più ariosa:** nei pannelli, nei nodi della Scrivania e nelle preferenze i controlli
  sulla stessa riga non sono più attaccati: slider, icone, tendine e pulsanti hanno il loro spazio
  (restano uniti solo i pulsanti di una stessa scelta).
- **Nodi Note anche nella Timeline e sui livelli legati:** le note cambiate da Accordo, Trasponi,
  Scala, Arpeggiatore e gli altri nodi Note si vedono subito nella Timeline (prima comparivano solo
  dopo il render) e valgono anche per i livelli in modalità Legato, che prima li ignoravano.
- **Sabbia e Trama in Geometry Nodes** (Aggiungi › Sabbia / Trama nella Scrivania): la musica
  che arriva al nodo diventa un oggetto nella scena, "Sabbia · nome" o "Trama · nome", con un
  modificatore Geometry Nodes che si vede nella vista 3D e nel render.
  - **Sabbia**: la piastra di Chladni della web app. I granelli (una Simulation zone) saltano dove
    la piastra si muove e scivolano verso le linee ferme della nota che suona: note basse figure
    semplici, note alte figure fitte, un accordo unisce le sue due note più forti, la batteria
    agita soltanto. Una sabbia (un colore) per ogni cavo che entra. Agitazione, Zoom, Granelli,
    Luce, Sfondo come nella web app. La simulazione va mentre i frame scorrono in ordine (Play,
    render dell'animazione); per saltare avanti e indietro, fai il Bake del modificatore.
  - **Trama**: la stampa 16:9 della web app, con Nebbia (nuvole di colore per bassi, medi e alti e
    la linea del volume), Nastro (un nastro che gira con la musica, tagliato nei colori dei
    registri) e Tessuto (un intreccio: una striscia per passo del loop, una trama per registro,
    che si tesse mentre suona), Sfondo Carta o Nero, Grana. Si calcola a ogni frame: si può
    andare in qualsiasi punto senza Bake.
  Cambiare stile, sfondo o dimensione si vede subito, senza un nuovo render. I colori sono quelli
  della web app con Gestione colore › Vista *Standard* (con AgX vengono più tenui).

- **Progetti .doodle** (File › Importa / Esporta › *Progetto Doodle Music*): l'add-on apre e salva
  il file dell'app iPad, coi campioni dentro come WAV e il disegno come copertina. Un .doodle
  **trascinato** sulla Vista 3D (o sull'Outliner) si apre come nuova composizione. I .json restano.

- **Controller MIDI, tasti di trasporto**: Play, Stop, Pausa e Registra che mandano MIDI
  Machine Control (SysEx) o Start / Stop ora funzionano anche senza impararli, e si possono
  imparare su qualsiasi comando. Si apre anche la seconda porta dello stesso dispositivo
  ("DAW", "MIDIIN2"), dove molte tastiere mandano il trasporto.
- **Sostenuto sempre** (Preferenze → Tastiera MIDI, pannello Controller MIDI, Tab in *Suona con
  la tastiera*, o un pulsante del controller): le note continuano dopo aver lasciato il tasto,
  come col pedale premuto.

## 0.3.0

Tutto quello che è arrivato dopo la 0.2.0, insieme: 46 strumenti nuovi riordinati in gruppi,
file grandi più stabili, Voce più veloce e niente più export video.

### Nuovi strumenti, in gruppi

- **41 strumenti registrati nuovi** (tutti CC0, anche nella web app):
  - *Archi*: Violini (sezione), Violino tremolo, Viola (anche staccato e pizzicato),
    Contrabbasso (anche pizzicato).
  - *Ottoni*: Sezione di ottoni (tromba, corno, trombone e tuba insieme su ogni nota), Tromba con
    sordina, Tromba staccato, Corno con sordina, Trombone staccato.
  - *Chitarre e corde pizzicate*: Chitarra acustica, elettrica e jazz, Banjo, Dulcimer, Arpa
    celtica, Đàn tranh e Đàn tranh tremolo.
  - *Medievali e antichi* (famiglia nuova): Lira medievale, Salterio, Salterio ad arco, Flauto
    dolce soprano, tenore e basso (col contralto che c'era), Organo rinascimentale.
  - *Percussioni intonate*: Balafon, Campanelli a mano, Mbira, Timpani (anche nella tavola
    ritmica).
  - *Percussioni*: Battimani veri, Woodblock, Frusta, Vibraslap, Flessatono, Cimbali a dita, Mark
    tree, Campanaccio vero, Tamburo medievale (a corde), Ocean drum.
- **Le chitarre ripetono il pizzico**: chitarre, banjo, dulcimer e lira, tenuti a lungo, pizzicano
  di nuovo a ogni ottavo, a tempo col brano (anche nella web app).
- **Batteria elettronica rifatta** sul modello delle drum machine analogiche: Battimani (più mani
  non insieme e la coda della stanza), Cassa, Rullante, Charleston, Piatto, Rimshot, Tom e Shaker
  più veri. Nuove: **Cassa 808** e **Schiocco di dita**.
- **Medievali sintetizzati**: Ghironda (con i bordoni all'ottava e alla quinta sotto), Cornamusa,
  Bombarda.
- **Strumenti riordinati in gruppi**: ogni famiglia è divisa in gruppi di strumenti simili, ognuno
  col suo titolo e una linea tra un gruppo e l'altro (negli Archi: Orchestra d'archi, Violino,
  Viola, Violoncello, Contrabbasso); nella colonna delle famiglie una linea separa quelle vicine, e
  la finestra delle percussioni divide ogni colonna in gruppi. Il Campanaccio synth sta ora nella
  Batteria elettronica, Triangolo e Agogô nei Metalli, il Flauto dolce nei Medievali.
- I file salvati tengono i loro strumenti: i nuovi hanno numeri propri.
- **Web app**: gli stessi strumenti nuovi (con il pizzico ripetuto) e la stessa divisione in gruppi.
  Nella finestra Strumento ogni famiglia mostra i suoi gruppi con un titolo e una linea tra l'uno e
  l'altro, e una linea separa le famiglie vicine; anche il menu per aggiungere una percussione al
  beat mostra i gruppi. Nomi degli strumenti e dei gruppi tradotti in inglese, francese, spagnolo,
  russo e cinese (anche quelli della batteria acustica, che mancavano).
- **Web app**: ora ha anche Ghironda, Cornamusa e Bombarda (nei Medievali, gruppo *Ance e
  cornamuse* per le ultime due), Cassa 808 e Schiocco di dita (nella Batteria elettronica, gruppi
  *Cassa e rullante* e *Battimani*). Un progetto dell'add-on che li usa si apre nella web app con
  gli stessi strumenti, e viceversa.

### Add-on: più veloce e più stabile

- **Tolto l'export video (.mp4)** da *Proprietà → Output → Musica* e da *File → Esporta*:
  il video si fa a mano, con il render di Blender. Restano WAV, MP3, MIDI e gli stem.
- **Primo calcolo fino a 2,5 volte più veloce con la Voce**: la Voce di tutti i livelli
  comincia a cantare subito, su altri thread, mentre gli altri strumenti vengono
  sintetizzati. Una composizione di 300 tratti passa da 8,4 a 4,3 s, una di 1200 tratti
  (un minuto) da 23 a 15 s, una scena con 12 composizioni da 52 a 21 s.
- Ricalcolare una Voce già cantata (cambiando un altro livello, il volume, un effetto) passa
  da 3,3 s a 0,15 s in un brano di un minuto: le frasi già cantate sono ricordate già
  convertite a 44,1 kHz, e la curva del volume dallo spessore non costa più 2 s.
- **File grandi più stabili e reattivi** (provato con l'interfaccia di Blender 5.3 e 5.2 LTS su
  due composizioni da 16 livelli e 1500 tratti, con la Voce su 4 livelli ciascuna: modifiche,
  12 undo e 12 redo, play durante gli undo, Shift+D, salva e riapri, senza crash né errori):
  - le cache del suono si riempivano per numero di voci invece che per memoria, e due
    composizioni grandi si scacciavano a vicenda: ogni modifica ricantava la Voce e
    risintetizzava tutti i tratti. Ora un livello nuovo passa da 63 a 3 s, l'eco di un livello
    da 23 a 1,5 s, nascondere un livello da 16 a 3 s, il suono dopo 12 undo da 81 a 13-17 s. La
    Voce è tenuta in cache mono (metà memoria) e la stanza del master in float32;
  - aggiungere un livello, Shift+D, entrare e uscire da Draw o eliminare un oggetto facevano
    ricalcolare tutte le composizioni della scena, una dopo l'altra (Blender le segnala tutte
    come cambiate): ora si ricalcola solo quella cambiata, e la composizione modificata non
    aspetta più in coda dietro alle altre;
  - dopo qualche undo/redo la clip di un livello nascosto poteva puntare a un file già
    cancellato e l'add-on la considerava un suono mancante: è muta, ora va bene così (quando
    il livello torna visibile viene ricalcolato).
  - Sviluppo: `tools/stress_gui.py` ripete questa prova con l'interfaccia di Blender (Xvfb).
- Filtri dei synth, percussioni e ambienti più veloci: le FFT hanno lunghezze "comode"
  (una nota lunga un numero primo di campioni costava fino a 6 volte di più). Il suono è
  lo stesso, salvo le code dei filtri che non tornano più all'inizio della nota.

## 0.2.0

Tutto quello che è arrivato dopo la prima release pubblica, insieme: controller MIDI, pressione
e colore del tratto, tracce separate e video, Blender 5.2 LTS e Voce più veloce.

### Suonare dal vivo con un controller MIDI

- **Controller MIDI** (pannello N → Musica, e Preferenze): *Ascolta il controller* tiene aperta
  la porta MIDI anche fuori da *Suona con la tastiera*. Ogni comando ha il suo pulsante di
  **MIDI learn**: premilo e muovi una manopola, un fader o un pad. Un controllo fa un solo
  comando; la X lo dimentica.
- Manopole e fader: **Cutoff**, **Risonanza** e **Mix** del filtro DJ (il pad XY sullo schermo
  si muove con loro), **Varispeed** (al centro 0, ai lati ±12 semitoni), **Volume**, **Eco** e
  **Riverbero** del livello attivo.
- Pad e pulsanti tenuti premuti: **Ripetitore**, **Gate** e **Stop disco**, come i tasti 1-3 di
  *Effetti dal vivo*. Premuti una volta: tipo di filtro successivo, livello precedente /
  successivo, **Play / Stop** e **Registra** (il pulsante della Timeline).
- Con Registra acceso e la composizione in play ogni movimento diventa keyframe del livello; il
  suono della ripresa si calcola allo stop.
- Le note e i pad non imparati suonano lo strumento attivo (sulla tavola ritmica le corsie da
  C2), con velocity e pedale.
- La porta è condivisa con *Suona con la tastiera* (su Windows una porta si apre una volta
  sola): si possono usare insieme, e i tasti imparati come comandi non suonano note.
- Se il controller non è collegato l'add-on riprova ogni due secondi: basta attaccarlo.

### Pressione e colore del tratto che suonano

- **Colore → strumento**: un tratto dipinto col vertex color suona lo strumento del suo livello
  col colore più vicino, mentre resta disegnato col suo materiale. Si accende col nuovo pulsante
  a tavolozza accanto ad *Aggiungi strumento* (quando il livello ha almeno due strumenti): il
  pennello passa al vertex color e la palette **Doodle Music · Strumenti** in Draw Mode ha i
  colori degli strumenti del livello. Scegli un colore e disegni con quello strumento, senza
  cambiare materiale; anche un rosso più scuro resta il violino rosso. Vale per il suono, la
  Timeline, gli export WAV/MP3/MIDI e per *Suona mentre disegni*. I tratti non dipinti suonano
  come prima, col loro materiale; uno strumento nascosto zittisce anche i tratti col suo colore.
  In *Preferenze → Cosa suona nel tratto* è la voce **Strumento** del Vertex color.
- **Volume + vibrato premendo** (Preferenze → Spessore): lo spessore resta il volume, e dove il
  tratto si allarga rispetto al suo spessore abituale (premi di più la penna) la nota prende
  vibrato, fino alla profondità del Vibrato. Diversamente da *Volume + Vibrato*, che legge il
  tremolio della mano, qui il vibrato si decide: basta appoggiarsi sulla penna a fine nota.
- Nuovo preset **Pittore**: colore = strumento, premere = vibrato.

### Tracce separate e video

- **Stem, un file per livello**: in *Proprietà → Output → Musica* (e in *File → Esporta*) i
  pulsanti *WAV stem*, *MP3 stem* e *MIDI stem* scrivono una cartella con un file per ogni
  livello visibile, numerati nell'ordine dei livelli (*01 Livello 1.wav*, *02 Basso.wav*...).
  Gli audio sono tutti lunghi quanto il brano, con il volume, il pan e gli effetti del master
  di ciascun livello: messi in una DAW partono insieme e suonati insieme sono esattamente il WAV
  della composizione. I MIDI hanno una traccia per strumento del livello. I livelli muti o vuoti
  non danno file.
- **Video (.mp4)**: la tavola con la testina che scorre sul disegno e la musica, come
  nell'Esporta della web app. Formato 16:9, 1:1, 9:16 o il riquadro della tavola; 720p o
  1080p; con o senza audio. Lo fa il render di Blender da una camera temporanea davanti alla
  tavola (gli altri oggetti della scena restano fuori), con Workbench: pochi secondi per un
  brano breve. Dura quanto la clip della composizione nel Sequencer (il loop, tutte le sezioni,
  o fino alla Fine della scena) e l'audio è quello che senti premendo Play. Le impostazioni di
  render della scena e la camera tornano come erano.

### Blender 5.2 LTS e velocità

- Funziona anche su **Blender 5.2 LTS** (prima chiedeva 5.3). Tutti i test sono stati fatti
  girare in Blender veri, scaricati da blender.org: 5.2.0, 5.2.5 e 5.3.0. Su 5.2 i testi dei
  pulsanti "?" e degli avvisi sono semplici righe, senza grassetti e titoli (5.3 ha il Markdown).
- **Voce fino a 4 volte più veloce**: ogni frase (separata dalle altre da un silenzio) è cantata
  per conto suo, più frasi insieme, e ricordata. Un tratto Voce aggiunto o spostato ricanta solo
  la sua frase: in una scena di 300 tratti il primo calcolo passa da 36 a 10 s e un tratto Voce
  da 13-15 a 2-3 s. Il canto è lo stesso; cambiano solo le piccole variazioni casuali della gola
  (come cantare un'altra volta la stessa frase).
- Scene con molte composizioni più leggere: ogni aggiornamento della scena rilegge il Sequencer
  meno volte (con 12 composizioni il controllo costa quasi la metà).
- Sviluppo: `tools/blender_tests.py` lancia i test in un Blender vero, `tests/bench_scale.py`
  misura scene che crescono (più tratti, più composizioni, brani più lunghi).

## 0.1.0 (prima release pubblica)

- **macOS e Linux**: oltre a Windows ci sono gli zip per macOS Apple Silicon (`macos_arm64`),
  macOS Intel (`macos_x64`) e Linux (`linux_x64`), ognuno con le sue wheel di `rtmidi2`
  (tastiere MIDI) e `wasmtime` (Voce). `tools/build_zip.py` senza opzioni li costruisce tutti.
- Manifest pronto per [extensions.blender.org](https://extensions.blender.org): copyright,
  tutte le piattaforme e la spiegazione del permesso sui file entro i 64 caratteri richiesti
  (prima il validatore di Blender rifiutava lo zip). Un test controlla ogni zip con il
  validatore di Blender stesso.
- Workflow *Release*: un tag `v<versione>` costruisce i quattro zip e prepara una bozza di
  release su GitHub.
- README con GIF, download per sistema e una sezione in inglese; testo per la pagina dello
  store in `docs/extensions-listing.md`.

## 0.0.64

Rifiniture.

- **Tutto in una versione**: le novità dalla 0.0.50 alla 0.0.63, che stavano in rami separati,
  sono ora insieme in un'unica versione (effetti animabili, filtro DJ, effetti performance,
  colore e generatori, Voce, batteria acustica, riga delle percussioni, testi della Voce,
  interfaccia coerente, cambi di tonalità, Grani e Freeze).
- **Effetti in gruppi**: gli effetti del livello, ormai quindici, non sono più una lista lunga
  ma stanno in **Spazio** (Eco, Riverbero), **Colore** (Lo-fi, Intonazione, Distorsione, Voce,
  Modulazione), **Filtro**, **Nuvole** (Grani, Freeze), **Ritmo** (Ripetitore, Gate / Tremolo,
  Stop disco, Varispeed, Dal vivo) e **Canone**. Ogni gruppo dice quali effetti sono accesi
  anche da chiuso. Il **?** degli Effetti spiega i gruppi.
- **Suggerimenti ovunque**: passando il mouse su qualsiasi comando compare una spiegazione in
  italiano (prima circa 80 comandi non ne avevano: effetti, lettura, modificatori, Timeline,
  Preferenze, Esporta, giro di accordi...). Le scale dicono le loro note (*Maggiore: Do Re Mi
  Fa Sol La Si*) e le griglie ritmiche dove cadono le note.
- I cambi di tonalità e il giro di accordi non si offrono più sulla composizione Ritmica, dove
  non avrebbero effetto.
- Provati da script tutti i comandi dell'add-on sulle composizioni Note, Ritmica e Voce, e ogni
  impostazione del livello portata a ogni suo valore con il suono ricalcolato: nessun errore.

## 0.0.63

Nuvole di grani e suoni congelati.

- **Grani** tra gli effetti del livello (*Effetti → Grani*, con la sua spunta), come il Grain
  Delay di Ableton: il suono si sbriciola in grani che arrivano dopo (*Ritardo* in battiti),
  sparpagliati nel tempo (*Spray*, destra e sinistra in modo diverso), più acuti o più gravi
  (*Intonazione*) e lunghi quanto vuoi (*Grano*, da 10 a 500 ms). Il *Feedback* rimanda la
  nuvola dentro i grani: dura dopo le note e, con l'Intonazione, sale o scende a ogni giro.
- **Freeze** (*Effetti → Freeze*), come lo Spectral Time di Ableton: ogni tot battiti (*Ogni*)
  fa una foto dello spettro appena il suono comincia e la tiene sospesa fino al periodo dopo;
  prima della foto il suono passa com'è. *Morbidezza* fonde anche l'istante prima (suono
  tenuto più morbido). Anima la *Quantità* per congelare solo alcuni momenti.
- Tutti i numeri di Grani e la Quantità del Freeze si animano con keyframe e Graph Editor, come
  gli altri effetti. Stanno dopo il lo-fi e prima di eco, riverbero e filtro, quindi la nuvola
  ha anche l'eco e la stanza. Calcolati con NumPy, nessuna libreria nuova: su 30 secondi di
  suono servono circa 1 s (Grani con feedback) e 0,5 s (Freeze).

## 0.0.62

Cambi di tonalità e giri di accordi.

- **Cambi di tonalità** (*Scala e ritmo → Cambi di tonalità*, con la sua spunta): una lista di
  cambi, ognuno con **Battuta** (anche 2,5 = metà della seconda), **Tonica** e **Scala**. Da
  quella battuta il disegno cade sulla nuova scala: la stessa riga suona Do sotto Do maggiore e
  Do# sotto Mi maggiore. Valgono per le letture Quantizzata, Quantizzata legata e Gesto, per i
  cluster tonali, per l'**Armonia** (la terza sopra è minore sotto un accordo minore) e per il
  suono che senti mentre disegni. L'Ottica resta continua, come prima.
- **Accordi come scale**: tra le scale arrivano *Accordo maggiore*, *Accordo minore* e *Accordo
  di settima*: le note cadono solo sulle note dell'accordo, quindi una linea diventa un
  arpeggio. Si possono usare anche come scala di tutta la composizione.
- **Giro di accordi**: un menu che riempie i cambi sulla tonica della composizione, un accordo
  ogni mezza battuta, battuta o due battute: *Pop (I–V–vi–IV)*, *Canone*, *Jazz (ii–V–I)*,
  *Blues in 12 battute*, *Cadenza andalusa* e *Modulazioni per quinte* (la scala della
  composizione che sale di una quinta a ogni cambio). Se il loop è più corto del giro te lo
  dice: allunga la Durata per sentirlo tutto.
- **Sulla tavola**: in cima alla griglia c'è il nome di ogni cambio (*Am*, *G7*, *D dorica*,
  con Do Re Mi se nelle preferenze hai scelto i nomi italiani) e una linea dove cambia.
- Limiti: le battute sono di 4 battiti; i modificatori Array e Trasponi in gradi della scala e
  la web app usano ancora la scala della composizione.

## 0.0.61

Bug corretti e suono ricalcolato più in fretta.

- **Testina ferma con le sezioni a keyframe**: con tre o più keyframe (sezioni) la testina
  blu e il riquadro col numero restavano fermi all'inizio e la console si riempiva di
  `Error in PyDriver ... '(' was never closed`. Blender tiene solo 255 caratteri
  dell'espressione di un driver e quella della testina cresceva di circa 110 caratteri per
  sezione. Ora l'inizio della sezione corrente sta in una proprietà della composizione
  (`gp2m_section_start`, con i keyframe delle sezioni sul suo driver) e l'espressione della
  testina resta corta qualunque sia il numero di sezioni. Funziona sempre senza *Auto Run*
  degli script Python.
- **Effetti dal vivo** (tasti 1-4): se la composizione veniva eliminata mentre l'operatore era
  attivo, ogni evento dava un errore Python; se Blender lo fermava (un file aperto) restavano il
  timer e il testo nell'intestazione. Ora si chiude pulito.
- **Master più veloce**: compressore, saturazione e limiter del master lavorano sul posto
  invece di copiare la canzone a ogni passaggio: circa il 40% in meno di tempo (su 8 secondi
  da ~48 a ~30 ms con le clip per livello), con esattamente gli stessi campioni di prima. Si
  sente quando cambi volume, pan, opacità o disegni un tratto.

## 0.0.60

- **Testi della Voce nella Timeline**: le parole cantate dalla Composizione Voce compaiono come
  sottotitoli in una riga in alto, sopra le note (le percussioni restano nella loro riga in
  basso). Un blocchetto per sillaba, sopra la nota che la canta: `can-` `ta-` `re`; una sillaba
  tenuta su più note (melisma) allunga il suo blocchetto, le note oltre il testo mostrano "la".
  Nel Parlato ogni tratto mostra la frase che dice. Il testo troppo lungo per il suo blocchetto
  si accorcia con i puntini. Si spegne da *Mostra → Testi della Voce* nel menu della Timeline.
- **Italiano più chiaro nella Voce**: la r è vibrata (la r battuta di Chimera si sentiva come t o
  d: "campanaro" diventava "campanato"), la t è dentale come in italiano e la n prende il posto
  della consonante dopo (anche [ŋk], campo [mp], inverno [ɱv]). Misurato con un riconoscitore
  vocale su 12 frasi cantate e 8 dette, voce maschile e femminile: errori sulle lettere dal 26% al
  22% nel canto e dal 10% al 7% nel parlato.
- **Voce dal testo, la lingua scelta conta**: su Windows si cercano anche le voci moderne
  (Impostazioni → Ora e lingua → Voce), non solo quelle classiche; se il computer non ha una voce
  della lingua scelta compare un messaggio che dice quali voci ci sono (prima parlava con la voce
  italiana, e il cambio di lingua sembrava non funzionare). Su macOS si usa una voce installata
  della lingua scelta, qualunque sia il suo nome.

- **Strumento / Livello / Mixer**: sotto la lista dei livelli tre pulsanti scelgono cosa
  mostrano i pannelli sotto, nelle Proprietà e nella barra laterale.
  - **Strumento**: gli strumenti del livello, poi lo *Strumento attivo* (Categoria,
    Strumento, Volume, campione) e i suoi *Effetti*.
  - **Livello**: *Lettura e armonia* (con la Lettura, che prima stava sotto la lista), Voce,
    Modificatori ed Effetti del livello.
  - **Mixer**: volume, pan, volume della clip, Solo e Muto del livello; se il livello è in un
    gruppo, gli stessi controlli per il gruppo.
- **Effetti dello strumento con la spunta**, come quelli del livello: spenti e chiusi
  all'inizio. I file salvati prima suonano uguale: un effetto con la quantità sopra zero si
  accende da solo all'apertura.
- **Categoria** e **Strumento** su due righe, ognuna con la sua etichetta (pannello Strumento
  attivo e scheda Materiale).
- Più spazio tra i controlli: i cursori e i campi dei pannelli e delle Preferenze non sono più
  incollati l'uno all'altro.

## 0.0.59

- **Riga delle percussioni nella Timeline**: le note disegnate nella Timeline (pulsante con la
  nota musicale accanto a Overlays) mettono i colpi di percussione in una riga a parte in basso,
  con uno sfondo leggero e una linea sopra. Dentro la riga c'è una corsia sottile per ogni suono,
  dalla cassa in basso ai piatti in alto (ordine General MIDI), condivisa da tutte le
  composizioni mostrate. Le note dello strumento melodico restano sopra e non vengono più
  schiacciate dai colpi fuori tavola; un colpo breve resta comunque un blocchetto visibile. Le
  percussioni intonate (marimba, xilofono, vibrafono...) restano tra le note.

- **Interfaccia coerente in tutto l'add-on**:
  - **Effetti**: ognuno comincia con **Quantità** (anche Intonazione e Filtro, che prima la
    avevano in fondo o la chiamavano *Mix*), poi le sue regolazioni. *Forma* di Gate / Tremolo e
    *Quando* di Stop disco hanno la loro etichetta e stanno in colonna con il resto.
  - Gli **effetti dello strumento** (Materiale) usano gli stessi controlli e le stesse parole
    degli effetti del livello (*Tempo (battiti)* invece di *Tempo eco (battiti)*).
  - Le **unità** restano nelle etichette: *Trasposizione (semitoni)*, *Altezza (semitoni)* e
    *Tempo (battiti)* di Noise, *Centro nel tempo* / *Centro in altezza* di Simmetria, *Unisci
    tratti entro (battiti)*.
  - **?** in più pannelli: *Tavola e tempo*, *Effetti*, *Mix*, *Sequencer e ascolto* e il
    pannello della Scena hanno la loro spiegazione, come gli altri.
  - I pannelli principali si chiamano **Musica** con la nota in ogni scheda delle Proprietà
    (Dati oggetto, Output, Scena); anche *Doodle Music* nella barra laterale e *Gruppo* nel
    Sequencer hanno la nota.
  - **Suggerimenti in italiano** anche sui menu degli strumenti, sul menu ▾ dei livelli, sul
    pannello Gruppo del Sequencer e sulla selezione delle copie (prima erano in inglese).
  - **Preferenze** disposte come i pannelli (etichette a sinistra, valori a destra); il preset di
    mappatura in uso resta evidenziato; lo spessore di registrazione sta con la Tastiera MIDI.
  - *Gruppo* nel Sequencer: volume e pan in colonna, muto con l'altoparlante come nelle liste.
  - Testi uniformi: niente punti finali nelle etichette, *Importa MIDI…* e *Apri progetto
    web…* con i puntini (aprono una finestra), *File → Importa → Composizione musicale (.mid)*
    come in Esporta, *Modificatori di Blender* con lo stesso nome nel pannello, negli avvisi e
    nel messaggio che compare aggiungendo un modificatore (che indicava un pannello che non
    c'è più).

Bug corretti e add-on più leggero.

- **Importa MIDI con file rovinati o tagliati**: un .mid troncato (download interrotto, file
  danneggiato) faceva comparire un errore Python invece del messaggio «MIDI non leggibile».
  Ora le note che si possono leggere vengono importate, altrimenti compare il messaggio. Un tempo
  a 0 nel file non manda più in errore l'import, e i file con migliaia di cambi di tempo si
  leggono molto più in fretta.
- **Apri progetto della web app** con un .json danneggiato o di un altro programma (una lista
  dove ci vuole un oggetto, un numero dove ci vuole una lista...): prima poteva dare un errore
  Python, ora dice che non è un progetto della web app o apre quello che riesce a leggere.
- **Selezione delle copie di Array e Simmetria** in Modifica circa 20 volte più veloce: i punti
  delle copie sono portati sullo schermo tutti insieme invece che uno alla volta (con 50.000
  punti da circa 70 ms a meno di 4 ms per ogni clic, box o lazo).
- **Pad XY del filtro aperto due volte**: il primo pad restava attivo sotto il nuovo e
  riceveva anche lui i movimenti del mouse. Ora aprendo un pad il precedente si chiude.
- **Avvisi del Sequencer**: un secondo avviso arrivato poco dopo il primo spariva prima del
  tempo dalla barra di stato. Ora ogni avviso resta 4 secondi.
- Aprendo un altro file l'add-on non tiene più in coda le anteprime e gli avvisi del file
  precedente; disattivandolo non restano composizioni in attesa di ricalcolo.
- Gli aggiornamenti della scena controllano gli oggetti aggiunti o rinominati senza riordinarne
  i nomi ogni volta (più leggero nelle scene con molti oggetti).

## 0.0.58

- **Batteria acustica vera**: 18 colpi registrati da *Big Rusty Drums* di Karoryfer Samples
  (CC0, pubblico dominio), presi con i microfoni vicini e d'ambiente. **Batteria acustica**
  (con le bacchette, per il rock): cassa, rullante, rimshot, bacchetta sul cerchio, hi-hat
  chiuso, aperto e a pedale, tom alto, timpano, ride, campana del ride, crash. **Batteria jazz
  (spazzole)**, morbida: rullante, spazzola strisciata (dura quanto il tratto), hi-hat chiuso
  e aperto, ride e tom, tutti con le spazzole. Ci sono anche nella web app.
- **Percussioni in gruppi, in un'unica finestra**: nella Composizione Ritmica *Aggiungi
  strumento* e la tendina di ogni corsia mostrano tutte le percussioni divise in colonne:
  Batteria acustica, Batteria jazz (spazzole), Batteria elettronica (i suoni sintetici di
  prima), Percussioni intonate (marimba, xilofono, vibrafono... ora anche nelle corsie),
  Tamburi, Piatti e metalli, Legni fruscii e sfregamenti, Strumenti concreti. Gli stessi
  gruppi sono nella sezione Percussioni dei menu degli strumenti.
- **Ascoltare prima di disegnare**: ogni corsia ha il pulsante ▶ che fa sentire la sua
  percussione; scegliendone una dalla tendina la senti subito; passando il mouse su una
  percussione nella finestra la senti. *Suona* (accanto ad *Aggiungi strumento*) apre la
  tastiera: nella Ritmica A S D F G H J K L ò suonano le corsie dalla prima in alto (W E T Y U
  O le corsie dalla 11 alla 16), e con R registri i colpi nella loro corsia. Una tastiera MIDI
  suona le corsie dal Do2 in su.

## 0.0.57

- **Crash con Alt+S in Modifica evitato**: mentre Alt+S (spessore), G, R o S erano in corso in
  Modalità Modifica, l'add-on leggeva i tratti per mostrare subito le note nella Timeline, e
  questo dava al disegno una copia nuova dei suoi dati mentre Blender continuava a scrivere in
  quella vecchia, poi liberata: Blender si chiudeva. Ora durante la trasformazione le note
  vengono dai tratti valutati (se la composizione ha modificatori tuoi o più keyframe, arrivano
  appena lasci il mouse).
- **Composizione Ritmica, corsie vuote**: appena creata ha le otto corsie vuote, con scritto
  «Vuota» sulla tavola; i tratti in una corsia vuota non suonano. Anche le corsie aggiunte
  partono vuote.
- **Strumenti per corsia**: nella Ritmica il pannello degli strumenti del livello mostra una riga
  per corsia (Corsia 1 in cima) con la sua percussione, che si cambia dalla tendina o si toglie
  con la X. *Aggiungi strumento* propone solo le percussioni e mette quella scelta nella prima
  corsia vuota dall'alto (se sono tutte piene ne aggiunge una in cima).

## 0.0.56

- **Due crash di Blender 5.3 evitati** (provando la Composizione Voce): togliendo uno strumento
  (o un livello) mentre la composizione era in Modifica, Blender poteva chiudersi poco dopo,
  disegnando la vista o il pannello Proprietà. Ora lo strumento si toglie passando un attimo in
  Modalità Oggetto e poi si torna nella modalità di prima. In Modifica (e Scultura, Peso,
  Colore vertici) la testina e l'ordine dei livelli della tavola aspettano che tu esca, invece di
  essere rifatti sotto la selezione. Il pannello Voce non avvia più il motore mentre si disegna,
  e il motore non viene mai creato due volte insieme dal suono in sottofondo e dall'interfaccia.
  Anche la lista dei preset di un SoundFont resta la stessa finché non cambia.

## 0.0.54

- **La Voce**: un nuovo strumento che canta e parla con una voce umana simulata da
  [Chimera](https://github.com/jamesondh/chimera-vocal-synth) (MIT): polmoni, corde vocali,
  gola, bocca e naso, senza campioni. *Shift+A → Doodle Music → Composizione Voce* crea una
  tavola con la Voce; si può anche aggiungere a qualsiasi livello (*Voci e pad*).
- Pannello **Voce** del livello: **Testo** (una sillaba per nota, da sinistra a destra; un
  trattino da solo tiene la vocale su un'altra nota), **Canto** o **Parlato** (ogni tratto dice
  la frase successiva, alla sua altezza e nella sua durata), **Lingua**, **Donna**, **Bambino**
  e **Vibrato**. Le note vicine sono una frase: le consonanti arrivano prima del battito.
- **Italiano**: Chimera non lo sa ancora, l'add-on lo legge con le sue regole (c e g dolci,
  gn, gli, sc, doppie, accenti, accento sulla penultima) e gli passa le sillabe. Anche inglese,
  turco, finlandese, IPA; coreano, giapponese e russo dalla scrittura.
- Il motore è `chimera/chimera.wasm` (1,3 MB), eseguito con la wheel `wasmtime` inclusa nello
  zip; senza, la Voce suona come il Coro. Il disegno dal vivo e la tastiera usano il Coro.

## 0.0.53

Colore e generatori.

- **Quattro effetti nuovi per livello** (*Effetti*, ognuno con la sua spunta, come Eco e
  Riverbero):
  - **Intonazione**: più acuto o più grave di tanti semitoni **senza cambiare la durata**
    (phase vocoder con aggancio di fase, niente effetto "metallico" sui suoni tenuti). Con
    *Quantità* sotto il 100% si sente anche l'originale: un armonizzatore.
  - **Distorsione**: Saturazione (nastro), Overdrive, Fuzz e Wavefolder, con *Spinta* e
    *Tono*. Il volume resta quello di prima: cambia il colore, non quanto è forte.
  - **Voce**: il suono dice una vocale (a, e, i, o, u, con le formanti di una voce vera),
    **Parla** (le vocali si susseguono, come un talkbox) o va **Sott'acqua** (ovattato e
    ondeggiante). *Gola* sposta le formanti: cartone animato in su, orco in giù.
  - **Modulazione**: Chorus, Flanger e Phaser, con velocità, profondità e risonanza. Destra e
    sinistra si muovono in modo diverso: il suono si allarga.
- **Ambienti**: una nuova categoria di strumenti che sono texture generate, non note: Rumore
  bianco, rosa e marrone, Pioggia, Vento, Onde del mare, Fuoco, Vinile e Riser (rumore che sale
  per tutta la durata del tratto, come prima di un drop). Il tratto dura quanto la texture, la
  riga decide quanto è brillante, lo spessore quanto è forte. Sono calcolati dall'add-on: nessuna
  registrazione, nessuna licenza. Nei file salvati hanno numeri propri, quindi strumenti
  registrati aggiunti in futuro non li spostano.
- **Voce dal testo** (*Campione → Voce dal testo…*): scrivi una frase, la voce del computer la
  dice e diventa il suono dello strumento, intonato sulle righe. Usa le voci che il sistema ha già
  (Windows, `say` su macOS, `espeak-ng` su Linux): nulla da installare su Windows e Mac. Il suono
  è impacchettato nel .blend.

## 0.0.52

- **Filtro da DJ** tra gli effetti del livello (*Effetti → Filtro*): Passa basso, Passa alto o
  Passa banda, con **Cutoff** (da 20 Hz a 20 kHz, in scala logaritmica; accanto lo stesso valore
  in Hz), **Risonanza** e **Mix**. Agisce dopo eco e riverbero, quindi ovatta anche le code. È lo
  stesso filtro della web app (la risposta del BiquadFilterNode, calcolata con NumPy).
- **Pad XY** (*Filtro → Pad XY*): un pad come quello di GarageBand compare sulla Vista 3D; X è il
  Cutoff, Y la Risonanza. Trascina per suonare il filtro, Tab cambia tipo, R lo riapre, Esc o
  Invio chiude; intanto Spazio fa partire il loop. Con la registrazione automatica dei keyframe
  accesa (il pallino rosso della Timeline) ogni movimento diventa un keyframe di Cutoff e
  Risonanza: il suono segue la curva nel tempo (il filtro si ricalcola a blocchi di 2048 campioni)
  e la puoi ritoccare nel Graph Editor. Anche Mix e la casella Filtro si animano.
- **Preset** del filtro: *Sott'acqua*, *Telefono*, *Radio lontana*, *Fischio*.

## 0.0.51

- **Effetti performance**, come il pad DJ di GarageBand: nella tendina *Effetti* del livello
  arrivano *Ripetitore* (stutter a tempo, il frammento sotto la testina ripetuto da 1/2 a 1/32
  di battito), *Gate / Tremolo* (Gate, Tremolo o Pompa da sidechain, a tempo), *Stop disco*
  (il disco frena fino a fermarsi alla fine di ogni battuta, o seguendo la sua curva) e
  *Varispeed* (altezza e tempo insieme, come un giradischi). Le loro quantità si animano con
  keyframe e Graph Editor, come gli altri effetti.
- **Keyframe registrati**: con l'auto-keying acceso, cambiare la quantità di questi effetti
  inserisce un keyframe al fotogramma corrente; durante la riproduzione il suono aspetta lo
  stop invece di ricalcolarsi a ogni movimento.
- **Dal vivo**: un pulsante che fa suonare la composizione e trasforma i tasti 1-4 tenuti
  premuti (Ripetitore, Gate, Stop disco, Varispeed col mouse) in keyframe del livello attivo,
  da ritoccare poi nel Graph Editor. Esc finisce la ripresa.

## 0.0.50

- **Effetti animabili con keyframe e Graph Editor**: i parametri degli effetti (Eco, Tempo eco,
  Ripetizioni, Riverbero, Ampiezza stanza, Lo-fi) del livello e dello strumento (materiale) possono
  avere keyframe e modificatori di F-Curve (Noise, onde, Cycles...). Il suono li segue nel tempo:
  prima si sentiva solo il valore del fotogramma in cui veniva calcolato. Anche le caselle Eco,
  Riverbero e Lo-fi si possono animare per accenderli e spegnerli. Eco e riverbero sono "mandate":
  abbassando il mix le code già partite si spengono da sole; cambiando il tempo dell'eco le
  ripetizioni si piegano come un nastro, cambiando l'ampiezza della stanza le code si fondono.
  Con le sezioni dei keyframe ogni ripetizione del loop legge la curva al suo momento. Modificando
  le curve (anche quelle del materiale) il suono si aggiorna da solo.

## 0.0.49

- **Niente più errori in console dalla testina**: disegnando o in Edit Mode il riquadro della
  testina provava a impaginare le cifre del fotogramma mentre Blender stava disegnando, quando non
  si possono scrivere dati, e la console si riempiva di errori. Ora le cifre sono preparate
  all'avvio dell'add-on e, se ne manca una, subito dopo il disegno; nel frattempo il riquadro usa
  una larghezza stimata.

## 0.0.48

Add-on più leggero, stesso comportamento.

- **Riproduzione più fluida**: il numero del fotogramma nel riquadro della testina è scritto
  tutto in una volta invece che punto per punto: ogni fotogramma della riproduzione costa circa
  0,5 ms invece di quasi 3 ms.
- **Tavola ricostruita 10 volte più in fretta** (circa 5 ms invece di 50): cambiando ottave,
  durata, righe o tema, e aprendo un file vecchio.
- **Meno scatti cambiando volume, pan o strumenti**: i file WAV dei livelli sono preparati nel
  calcolo in sottofondo, e a Blender resta solo da scriverli: il tempo che l'interfaccia resta
  ferma quando arriva il nuovo suono passa da circa 15 a circa 8 ms.
- **Master più veloce** (compressore, saturazione, limiter): circa il 30% in meno, con lo stesso
  identico suono (campione per campione).
- **Lettura dei tratti più leggera**: strumento, volume ed effetti di ogni materiale sono letti
  una volta sola per disegno invece che per ogni tratto (con i campioni non si controlla più il
  file a ogni tratto).
- Le maniglie della tavola nel viewport preparano i conti una volta per composizione invece che
  per ogni maniglia; i blocchetti della Timeline trovano il loro colore senza cercarlo in lista.
- **La nota più alta suona anche mentre disegni**: la riga in cima alla tavola (per esempio il
  Do5 su un'ottava dal Do4) si sentiva nel suono calcolato ma non nell'anteprima durante il
  disegno.
- **L'ultimo strumento non si può togliere**: senza un altro strumento i suoi tratti finivano su
  un materiale della tavola (quello della testina).
- Codice pulito: tolte funzioni che nessuno usava più (vecchie forme delle maniglie, pannelli e
  helper rimasti da versioni precedenti) e unite le copie della scrittura degli attributi dei
  tratti (tavola, import MIDI, tastiera, progetti della web app).

## 0.0.47

- **Volume e pan animati si sentono.** Un modificatore del Graph Editor (un'onda col
  *Built-in Function* o il *Generator*, il *Noise*, i *Cycles*...) o dei semplici keyframe sul
  Volume del livello (la sua opacità), sul *Volume clip* o sul *Pan* del livello o di un suo
  gruppo non avevano effetto: il suono era calcolato una volta sola per tutto il loop col
  valore del fotogramma corrente, e la clip nel Sequencer riprendeva il valore fisso. Ora le
  curve sono lette per tutta la durata (due volte per fotogramma) e applicate al suono del
  livello, prima del master: si sentono nel Sequencer, negli export WAV/MP3 e si vedono
  nella forma d'onda della Timeline. Cambiando le curve il suono si aggiorna da solo. Anche il
  volume e il pan animati direttamente sulla clip del livello nel Sequencer finiscono negli
  export, e l'add-on non li sovrascrive più.
- **Note nella Timeline subito**: mentre disegni (e mentre sposti un tratto con G) i
  blocchetti delle note compaiono in pochi millisecondi, senza aspettare il calcolo del
  suono; la forma d'onda arriva subito dopo, col suono.
- **Blocchetti col colore del livello**: note e curve del flusso ottico prendono il colore
  del livello (lo stesso della sua strip nel Video Sequencer, o del gruppo che lo contiene);
  i livelli senza colore tengono quello dello strumento. Si spegne nel menu della Timeline
  (*Colore del livello*).
- **MIDI disegnato più leggibile**: le note suonate piano sono più chiare di quelle forti,
  ogni nota ha un segno chiaro dove attacca (le note ripetute sulla stessa riga restano
  distinte), le righe hanno un piccolo stacco tra loro e nel Bit le righe si stringono sulle
  percussioni usate invece di occupare tutte le 128 note. Le note fuori dalla tavola (canone,
  armonia, Trasponi) restano visibili.
- **Timeline più veloce**: i blocchetti sono costruiti tutti insieme (con NumPy) invece che
  uno alla volta: con migliaia di note il ridisegno costa una frazione di prima.

## 0.0.46

- **Le copie di Array e Simmetria si selezionano in Edit Mode**: un box (trascinando, con
  Shift o Ctrl, o con B), un lazo o un clic su una copia selezionano il tratto da cui è
  copiata. Modificandolo si muovono tutte le copie, come in Blender; per staccare le copie
  dal tratto c'è sempre *Applica* nel modificatore. I file salvati prima si aggiornano da
  soli all'apertura.

## 0.0.45

- **In e Out cambiati dalla Timeline restano**: con *Adatta l'intervallo della scena* acceso
  (e la composizione che non segue In/Out della scena) l'End tornava subito alla fine delle
  composizioni appena si cambiavano Start o End. Ora la fine della scena le segue solo quando
  si allungano o si accorciano (Durata, tavola scalata, ordine, Solo...); Start ed End messi a
  mano restano. Riaccendendo l'opzione l'End si adatta subito.

## 0.0.44

- **Forza quantizzazione** (*Ritmica*, sotto lo Swing): quanto le note si spostano verso la
  griglia. 100% come prima (sulla griglia), 50% a metà strada, 0% dove le hai disegnate: il
  tempo della mano resta, solo un po' più ordinato. Vale per Quantizzata e Quantizzata legata.
- **Forza del legato** (lettura *QL* e *OL* del livello): 100% come prima, le note si legano
  senza riattacco; più bassa, il suono cala un attimo prima di ogni nota nuova e la riattacca
  (0% = ogni nota staccata), mentre l'altezza continua a scivolare. Vale dentro un tratto e
  tra i tratti uniti.

## 0.0.43

- **Il suono arriva quando la testina tocca il tratto.** Archi, violino, violoncello, flauto,
  clarinetto, organo a canne, armonica, corno e gli altri strumenti registrati con l'attacco
  lento impiegano 0,05-0,2 s a farsi sentire: partendo esattamente sul tratto si sentivano
  dopo. Ora l'attacco comincia un attimo prima (al massimo 0,2 s, come fanno i musicisti e le
  librerie orchestrali), così la nota è piena dove inizia il tratto. Lo stesso per Archi,
  Pad e Coro sintetizzati. Colpi, percussioni e pizzicati erano già a tempo e non cambiano.
  All'inizio del loop l'attacco anticipato si sente alla fine del giro prima. Si spegne in
  *Preferenze → Cosa suona nel tratto → Attacco a tempo*.
- **Campione e Libreria senza silenzio iniziale**: un suono importato (o un campione SF2/SFZ)
  che comincia con un po' di silenzio suonava in ritardo; ora parte da dove inizia il suono.
- **Ritardo dell'audio di Blender**: Blender mescola l'audio a blocchi (*Preferenze →
  Sistema → Suono → Mixing Buffer*, 2048 campioni = 43-46 ms). Quando il ritardo si sente,
  o la riproduzione non segue l'audio, il pannello *Ascolto* lo dice e **Riduci il ritardo
  dell'audio** mette il buffer a 512 (circa 11 ms) e *Sync to Audio*. Se l'audio gracchia,
  rimetti un buffer più grande.
- **Quantizzata legata e Ottica legata più precise**: il glissando tra due note arriva sulla
  nuova nota proprio dove il tratto entra nella sua riga (prima era centrato lì, e la nota
  arrivava mezzo glissando dopo).
- **Quantizzata legata resta sulla scala nelle pause**: tra due tratti uniti tiene la nota
  di prima e scivola nella successiva solo alla fine della pausa (per il *Tempo di legato*),
  invece di attraversare lentamente tutte le note intermedie. Ottica legata continua a
  tracciare una linea dritta nella pausa, come prima.

## 0.0.42

- **In e Out per ogni composizione** (*Ascolto e Sequencer*): il primo e l'ultimo fotogramma
  della sua clip nel Video Sequencer. Cambiando l'In (o trascinando la clip) la composizione
  si sposta liberamente nel tempo, senza rifare il suono; cambiando l'Out (o trascinando la
  fine della clip) si allunga o si accorcia. **Allinea alla clip attiva** le dà In e Out della
  clip selezionata nel Sequencer (un video, un suono...): così ogni composizione può stare
  sotto la sua clip video. Ascoltando *Una dopo l'altra* l'In lo decide l'ordine.
- **Lista dei livelli**: occhio e lucchetto sono le prime icone a sinistra, allineate su ogni
  riga; dopo vengono la scaletta dei gruppi, le frecce, l'icona e il nome.
- **Gruppi colorati**: l'icona di un gruppo è quella dei gruppi Grease Pencil, nel colore del
  gruppo; il colore è lo stesso della clip del gruppo nel Sequencer e del gruppo Grease
  Pencil. Colorando la clip nel Sequencer si colora il gruppo, e viceversa. I gruppi nuovi
  prendono un colore da soli, come i livelli.
- Tolta la *clip propria* dei gruppi della 0.0.41: i gruppi restano dentro la meta-clip
  della composizione, che ora si sposta liberamente con In e Out.

## 0.0.41

- **L'occhio segue i gruppi, come le cuffie**: nella lista dei livelli, chiudendo l'occhio di un
  gruppo si chiudono quelli di tutti i suoi livelli (e sottogruppi), e riaprendolo si riaprono;
  quando tutti i livelli di un gruppo sono nascosti si chiude anche l'occhio del gruppo, e
  mostrando di nuovo un livello il gruppo torna visibile.
- **Clip propria per un gruppo di livelli** (opzione, icona clip sulla riga del gruppo o
  *Clip propria* nel pannello *Gruppo* del Sequencer): con *Un canale per livello* il gruppo
  esce dalla meta-clip della composizione e diventa una clip a sé nel Video Sequencer, sul
  canale sopra, con i suoi livelli dentro. Parte e si sposta con la composizione, tace quando
  la composizione o il gruppo sono muti; spegnendo l'opzione torna dentro la meta-clip.
- Questa versione contiene anche la 0.0.38, la 0.0.39 e la 0.0.40 insieme.

## 0.0.40

- **Copia, Incolla e Applica in ogni modificatore** (Array, Simmetria, Trasponi, Fade, Noise),
  sotto le sue impostazioni. *Copia* prende le impostazioni del modificatore; *Incolla* le mette
  nello stesso modificatore del livello attivo, anche di un'altra composizione, e lo accende
  (dal pannello *Ultima operazione* si può incollare in tutti i livelli). *Applica*, come in
  Blender, rende il modificatore parte dei tratti in tutti i keyframe e lo spegne: le copie di
  Array diventano tratti veri, Fade e Noise cambiano spessore e punti, il suono resta lo stesso
  (Noise prende la forma che si vede sul tratto). Va anche da Edit Mode e su un livello bloccato.

## 0.0.39

- Tratti sovrapposti: nelle letture *Quantizzata legata* e *Ottica legata* due tratti dello stesso
  strumento che si sovrappongono nel tempo (una nota molto alta sopra una molto bassa, o le copie di
  Array e Simmetria) ora suonano ognuno per conto suo. Prima il legato li univa in una sola voce,
  che suona una nota alla volta: quello iniziato dopo copriva l'altro, che si interrompeva. I tratti
  uno dopo l'altro (anche sovrapposti di meno di 50 ms) si uniscono come prima, e dove più linee
  continuano insieme ogni tratto prosegue quella con l'altezza più vicina. Le altre letture
  suonavano già i tratti separati. Stessa correzione nella web app.

## 0.0.38

- **Testi "fisici" sulla tavola.** Il nome della composizione (sulla linguetta sotto la
  tavola), il fotogramma nel riquadro blu della testina e i nomi di tasti e corsie non sono
  più disegnati sopra il viewport: sono riempimenti Grease Pencil della tavola, col font di
  Blender (anche i buchi di o, e, 8). Si muovono, ruotano e scalano con la composizione,
  si vedono anche in Draw Mode e compaiono nei render. Il riquadro della testina è grande
  quanto la tavola (come le linguette) e si allarga col numero; il numero si aggiorna a ogni
  fotogramma, anche nel render di un'animazione. Rinominando la composizione, il nome sulla
  tavola cambia da solo. Le tavole dei file salvati prima si rifanno all'apertura.
- **Use Preview Range aggiorna subito la tavola**: attivandolo o spegnendolo (o cambiandone
  inizio e fine) la zona fuori anteprima si scurisce o si schiarisce subito, senza aspettare
  il prossimo aggiornamento della scena.
- **Lista dei livelli a scaletta**: i livelli e i gruppi dentro un gruppo sono rientrati di due
  icone vuote per livello; i gruppi si aprono e chiudono con le frecce ▾ / ▸
  (`DOWNARROW_HLT` / `RIGHTARROW`).
- **Grip**: sotto il mouse e mentre li trascini (o selezionati) i pallini si illuminano del
  giallo-arancio dell'oggetto attivo del tema di Blender, come il bordo del riquadro della
  testina.

## 0.0.37

Tutto insieme: le novità di 0.0.36 (pannelli a tendine e Array/Trasponi che spostano il
tratto intero, qui sotto) e la correzione del box select.

- **Box select in Edit Mode di nuovo funzionante.** Con un modificatore del livello acceso
  (Array, Simmetria, Trasponi, Fade o Noise, con *Mostra sul tratto*) il box select (B o
  trascinando) non trovava i tratti: Blender li cercava spostati di quanto dista l'origine sul
  Do dall'angolo della tavola, così un riquadro attorno al tratto non prendeva niente (A invece
  selezionava tutto). Ora le copie si fanno sul tratto come disegnato e la selezione (box,
  lazo, clic) trova i punti dove sono. I file già salvati si sistemano da soli all'apertura.

## 0.0.36

Pannelli più ordinati, a tendine come in Blender
- **Tavola e tempo** è diviso in tre sottopannelli: *Tempo* (BPM, durata, In/Out della scena,
  Loop e sezioni da keyframe), *Estensione* (nota più bassa, ottave, tasti in più; nella
  Composizione Ritmica le corsie con le loro percussioni) e *Aspetto* (etichette, opacità della
  griglia, altezza riga, larghezza secondo, battiti; chiuso all'inizio). *Ricostruisci tavola* è
  l'icona ↻ nell'intestazione del pannello.
- **Ottave in cima / in fondo**: la riga "Sopra + − Sotto + −" diventa due righe allineate alle
  altre proprietà, con l'etichetta a sinistra e i pulsanti *Mostra* / *Nascondi* a destra
  (*Aggiungi* / *Togli* per le corsie). L'etichetta non esce più dal bordo.
- **Sequencer e ascolto** è diviso in *Ascolto* (tutte insieme, solo l'attiva, una dopo l'altra) e
  *Clip nel Sequencer* (un canale per livello, canale, partenza, ordine).
- **Effetti dello strumento** (Materiale) ha un sottopannello per effetto, come gli effetti del
  livello: *Eco*, *Riverbero* e *Lo-fi*, con l'elenco di quelli accesi in cima.

Livelli e icone
- **Solo di gruppo e livelli insieme**: le cuffie di un gruppo accendono (e spengono) quelle di
  tutti i livelli dentro, e un gruppo si accende da solo quando tutti i suoi livelli sono in Solo.
  Spegnendo il Solo di un livello dentro un gruppo in Solo, si spegne quello del gruppo e gli
  altri livelli restano in Solo.
- **Muto**: l'altoparlante con le onde (`MUTE_IPO_ON`) è il suono acceso, quello vuoto
  (`MUTE_IPO_OFF`) il muto, nella lista dei livelli, nelle composizioni e nel pannello Musica.
- *Aggiungi strumento* ha l'icona dell'altoparlante (`SPEAKER`).
- **Icone delle composizioni**: un piano roll per la Composizione Musicale e una griglia di passi
  per la Composizione Ritmica, in *Shift+A → Doodle Music*, nella lista Composizioni e nei pannelli.
- **Niente più sfarfallio nella lista dei livelli**: le icone dell'add-on (cuffie del Solo,
  strumenti, composizioni) vengono caricate subito all'avvio. Prima Blender le caricava la prima
  volta che comparivano e per un attimo disegnava al loro posto un cerchio di caricamento.
- Nella tendina delle categorie, la categoria in uso tiene la sua icona (prima diventava una
  spunta, che sui Piatti sembrava una "v").

Modificatori sul tratto
- **Array e Trasponi non deformano più il tratto.** Spostando "di grado" (nella scala) ogni
  punto andava sulla sua nota della scala, così una curva diventava a zigzag e a scalini, nel
  disegno e nel suono. Ora il tratto si sposta intero: il primo punto sale (o scende) dei gradi
  scelti e tutto il resto lo segue dello stesso numero di semitoni, quindi le copie hanno
  esattamente la forma dell'originale.

## 0.0.35

Tutto insieme: le novità di 0.0.31, 0.0.32, 0.0.33 e 0.0.34 (qui sotto) e i modificatori sul tratto.

Modificatori sul tratto
- **I modificatori dei livelli si vedono sul tratto.** Array, Simmetria, Trasponi, Fade e Noise
  non cambiano più solo il suono: cambia anche il disegno, con gli stessi calcoli. Il Fade
  assottiglia l'inizio (In), la fine (Out) o tutte e due le punte di ogni tratto (o del loop,
  con *Su: Loop*); Array mostra le copie, che salgono di grado e si assottigliano con *Smorza*;
  Simmetria mostra il tratto specchiato nel tempo e/o in altezza (e nasconde l'originale se
  *Tieni l'originale* è spento); Trasponi sposta il tratto sulle righe della scala; Noise lo fa
  tremare di altezza, spessore e tempo come lo si sente.
- I tratti disegnati non cambiano: ogni livello con modificatori accesi riceve un modificatore
  Geometry Nodes *GP2M Modificatori <livello>* che segue da solo le impostazioni del livello
  (anche cambiando scala, tonalità, BPM o durata). Spegni il modificatore e il tratto torna come
  l'hai disegnato. In Edit Mode si modificano i punti originali e si vede il risultato.
- *Mostra sul tratto* (pannello Modificatori del livello) lascia cambiare solo il suono, come prima.
- Con *Usa modificatori* acceso i modificatori del livello non vengono applicati due volte.

## 0.0.34

Tavola
- **Si sposta e si ruota dove vuoi**: un clic sulla tavola prende la composizione (prima prendeva
  la griglia, che è bloccata: trascinando con Tweak o con lo strumento Move non si muoveva nulla e
  sembrava tornare indietro). La lettura usa le coordinate locali della composizione: spostata o
  ruotata suona uguale, e il disegno resta sul suo piano anche ruotata.
- **Origine sul pallino del Do centrale (C4)**: l'origine della composizione è al centro del
  pallino. L'ottava di C4 resta sempre (maniglie, pulsanti e *Nota più bassa* non la tolgono).
  Nella Composizione Ritmica l'origine è nello stesso punto, nella corsia in basso (che resta).
- **Il grip in basso fa crescere solo verso il basso**: la composizione e il disegno non si
  spostano, scende solo il bordo della tavola. Le composizioni salvate prima prendono la nuova
  origine all'apertura, senza muoversi.
- **Linguette dietro la finestra**: i tre grip e la linguetta del nome sono disegnati sotto la
  finestra (escono da dietro), grandi come nel Figma e non si ingrandiscono più allontanandosi.
  Sotto il mouse si accendono i puntini. Il nome rimpicciolisce se non ci sta.
- **Selezione**: selezionata, diventa arancione solo il bordo della finestra (non cursore, tratti
  o linguette).
- *Shift+A → Doodle Music → Composizione Ritmica* (era "Composizione Bit").

Anteprima degli strumenti
- Le percussioni nelle tendine si sentono ripetute: tre volte i colpi corti, due quelli lunghi,
  una volta gong e piatti.

## 0.0.33

Composizione Ritmica (dal Figma "Composizione Bit")
- **Nuovo tipo di composizione**: *Shift+A → Doodle Music → Composizione Ritmica*. Stessa finestra,
  maniglie, cursore blu e anteprima della tavola delle note; al posto di tastiera e righe ci sono
  **8 corsie**, una percussione ciascuna (dal basso: Cassa, Rullante, Battimani, Tom, Rimshot,
  Charleston, Charleston aperto, Piatto).
- **La corsia sceglie il suono**: ogni tratto suona la percussione della corsia dove sta (la sua
  altezza mediana), qualunque sia la penna. Più in alto o più in basso dentro la corsia non cambia
  nulla: un tratto storto resta un solo colpo. Spessore e volume della penna danno la forza del colpo.
- **Bordi come nel disegno**: corsie #272727 / #242424 a righe alterne (la prima in alto è la più
  chiara), bordo di 2 px #1C1C1C tra una corsia e l'altra, pannelli #1B1B1B tagliati dagli angoli
  arrotondati (raggio 25) e contorno di 2 px #323232 sopra tutto, a sinistra e sulla griglia.
- **Nomi delle corsie** sul pannello di sinistra (si spengono con *Nomi delle corsie → Nessuna*).
- **Corsie dalle maniglie**: la maniglia in alto e quella in basso aggiungono o tolgono una corsia
  alla volta (da 1 a 16), il disegno non si sposta e ogni corsia tiene la sua percussione.
- Nel pannello *Tavola* si sceglie la percussione di ogni corsia; *Suona mentre disegni* fa
  sentire la percussione della corsia dove inizi il tratto.

## 0.0.32

**Tavola nuova, dal disegno in Figma.** La tavola ora è una finestra scura (#181818, bordo #252525,
angoli arrotondati) con dentro la tastiera e la griglia, anche loro arrotondate:
- **Tastiera:** tasti bianchi chiari (#DBDBDB) come su un pianoforte vero (Do, Re, Mi si dividono
  5 semitoni, Fa, Sol, La, Si 7), tasti neri scuri arrotondati verso i bianchi, allineati alle loro
  righe; un pallino su ogni Do (con *Etichette tasti: Solo Do*; le altre scelte scrivono ancora i
  nomi delle note).
- **Griglia:** righe dei tasti bianchi #2D2D2D e dei neri #262626, una linea dove due bianchi si
  toccano (Mi-Fa, Si-Do), linee dei secondi e dei battiti appena accennate. Fuori dal Preview
  Range la griglia è scurita al 65%. Le etichette dei secondi sopra la griglia non ci sono più.
- **Cursore blu** (#407FB7) con il numero del fotogramma nel riquadro sopra la finestra.
- **Maniglie a linguetta:** sopra e sotto la tastiera (tasti) e a destra (durata), linguette scure
  con otto puntini che escono dalla finestra; sotto il mouse i puntini si accendono, trascinandole
  diventano blu. Sono grandi quanto la tavola, ma da lontano non diventano più piccole di così.
- **Nome:** sotto la finestra una linguetta con il nome della composizione (si allarga per i nomi
  lunghi).
- I colori sono quelli del disegno, qualunque sia il tema di Blender.

Ogni composizione si porta dietro il suo cursore, anche la copia appena fatta con Shift+D; i
numeri del cursore stanno piatti sulla tavola; la tavola segue il mouse mentre ne trascini
altezza e larghezza, anche dalla fine della clip nel Sequencer.

- **Shift+D:** la copia ha subito la sua tavola, il suo cursore e le sue maniglie e li porta con
  sé mentre la sposti; resta dove la lasci. Prima, durante lo spostamento dopo Shift+D, il
  l'add-on non si accorgeva che stavi ancora trascinando: dopo un attimo rifaceva tavola e
  suono della copia sotto il mouse (lo stesso lavoro che con G aspetta la fine del movimento).
  Ora con Shift+D e Alt+D aspetta come con G; solo la tavola della copia viene creata subito.
- **Numeri del cursore piatti:** il numero del fotogramma nel riquadro del cursore, e il valore
  che compare trascinando le maniglie (durata, tasti), sono disegnati sul piano della
  composizione come il cursore: guardando di lato si inclinano con il riquadro invece di girarsi
  verso la vista.
- **Tasti in basso:** trascinando la maniglia sotto la tastiera le righe compaiono (o spariscono)
  sotto mentre trascini; la cima della tavola e il disegno restano fermi. Prima la tavola si
  aggiornava solo al rilascio e per un attimo veniva disegnata con le righe vecchie sulla nuova
  origine, così saltava su o giù. Esc o clic destro la rimettono com'era.
- **In tempo reale:** altezza (tasti sopra e sotto) e larghezza (durata) della tavola seguono
  il mouse mentre trascini le maniglie; il suono si rifà al rilascio.
- **Fine della clip nel Sequencer:** trascinando la maniglia destra della clip di una
  composizione la tavola si allunga o si accorcia mentre trascini (prima solo al rilascio,
  quando cambiava anche l'End della scena). Al rilascio l'End della scena segue come prima; con
  Esc tavola e clip tornano come erano.

## 0.0.31

Icone degli strumenti più chiare e minimal, strumenti in nuove categorie, due tendine per
sceglierli e l'anteprima del suono.

- **Icone ridisegnate:** pianoforte (tre tasti bianchi divisi e due neri), percussioni intonate
  (barre viste dall'alto e una bacchetta), campana, archi (violino con archetto), chitarra (la
  paletta, inclinata al contrario degli archi), arpa (ora una lira), pad (tre note lunghe tenute),
  dente di sega e onda quadra (meno onde, senza la linea sotto), percussioni (bacchette incrociate
  sul tamburo).
- **Icone solo per le categorie:** i singoli strumenti non hanno più un'icona. Fiati (una folata
  di vento), ottoni (una tromba minimal), piatti e strumenti concreti (una bottiglia) hanno la loro.
  Da 34 icone a 11.
- **Categorie nuove:** il sassofono è negli ottoni; Batteria, Tamburi, Legni e blocchi e Fruscii
  diventano **Percussioni**; hi-hat, crash, piatti, gong, campane nepalesi, sonagli, albero di
  campanelli, tamburello e freno sono nei **Piatti**; triangolo, campanaccio e agogo nelle
  **Percussioni intonate**; gli Oggetti diventano **Strumenti concreti**.
- **Due tendine:** nella lista dei livelli l'icona dello strumento apre le categorie (scegliendone
  una passi al suo primo strumento) e accanto la seconda tendina mostra solo gli strumenti di
  quella categoria; il pennello rende attivo lo strumento per disegnare. Le stesse due tendine
  sono nel pannello *Strumento musicale* del materiale.
- **Anteprima:** nei menu degli strumenti, fermandoti con il mouse su una voce senti una nota di
  quello strumento (parte con il suggerimento, dopo circa mezzo secondo, che ora descrive lo
  strumento). Si spegne in
  *Preferenze → Anteprima degli strumenti*.

## 0.0.30

Ctrl+Z e Ctrl+Shift+Z provati azione per azione in Blender 5.3 (tasti e mouse veri): crea
composizione, tratti, strumenti, rig, livelli, gruppi, impostazioni, composizioni, Sequencer.

- **Niente più crash di Blender con Ctrl+Z / Ctrl+Shift+Z.** Dopo *Nuovo livello* (o un'altra
  azione che crea clip nuove), qualche Ctrl+Z e Ctrl+Shift+Z potevano chiudere Blender. Le clip
  arrivano un momento dopo il passo di Undo (il suono si calcola dopo) e Blender, che rilegge solo
  i dati diversi fra due passi, teneva la scena con clip che puntavano a suoni appena buttati.
  Ora scena, composizioni, griglie e collezioni sono sempre rilette.
- **Rig: Ctrl+Z della durata non la accorcia più.** Trascinata la maniglia della durata da 8 a
  9,3 s, Ctrl+Z dava 6,7 s e Ctrl+Shift+Z 10,6 s: la clip ridata indietro sembrava trascinata nel
  Sequencer. Quello che la lettura del Sequencer confronta ora è salvato nel file con il passo.
- **Rig e pannello: Ctrl+Shift+Z ridà anche la griglia giusta** (ottave, tasti sopra e sotto,
  durata, BPM): prima tornavano le impostazioni nuove con la griglia vecchia.
- **Durata con *Segui In/Out della scena*:** Ctrl+Z tornava indietro di due passi (anche la
  Durata di prima). Ora il passo sa se è cambiata la Durata o l'End della scena.
- **Sequencer:** Ctrl+Shift+Z di una clip spostata (G, *Parte dopo*) o allungata dalla maniglia
  ora tiene lo spostamento; Ctrl+Z di H su un livello e di Ctrl+G sui livelli ora li annulla
  davvero (il livello restava muto, il gruppo restava).
- **H / Alt+H sulla clip di una composizione** ora la mette muta o la riaccende (*Muto*), come
  per i livelli; prima la clip tornava subito accesa.
- **Livello muto + Ctrl+Shift+Z:** la sua clip non resta più senza file. I file dei suoni
  vecchi restano su disco per un po' (fino a 160 file o 768 MB, nella cartella temporanea che
  Blender svuota all'uscita): dopo Ctrl+Z le clip suonano subito quello di prima, poi il suono si
  ricalcola.

## 0.0.29

- **Il volume di uno strumento non risintetizza più i tratti.** Le voci di uno strumento
  sono proporzionali al suo volume: si riusano quelle calcolate a volume 1 e si scalano
  (anche nelle letture legate). Le note MIDI tengono la loro velocity. Solo dove il volume
  porterebbe una voce oltre il tetto di ampiezza (dove veniva tagliata) il tratto si
  ricalcola come prima. Differenza con la sintesi completa sotto 1e-5.

## 0.0.28

Meno lag mentre disegni, modifichi e scolpisci (il suono è identico)

- **Il suono si calcola in sottofondo.** L'aggiornamento automatico calcola mix e bus master
  in un thread a parte: Blender legge i tratti prima (circa 2 ms) e scrive i file dopo
  (circa 3 ms), e nel frattempo il disegno, Edit e Sculpt non si fermano. Prima ogni
  aggiornamento bloccava Blender per 75–150 ms (3 livelli, loop di 8 s). Se nel frattempo
  cambi ancora qualcosa, il calcolo vecchio si butta e vale quello nuovo. Si può spegnere in
  *Preferenze → Avanzate → Calcola il suono in sottofondo*.
- **Niente aggiornamenti con la penna giù.** Mentre tieni premuto in Draw, Sculpt, Vertex o
  Weight Paint (anche fermo), il suono aspetta che alzi la penna, come già succedeva con G, R, S.
- **Bus master 3 volte più veloce.** La sala comune e il taglio dei bassi sono un solo prodotto
  nel dominio della frequenza (2 FFT invece di 4) quando la durata del loop in campioni ha
  fattori piccoli, cioè quasi sempre (8 s, 4 battute a 90 o 100 BPM...): da 84 a 25 ms per
  livello. La differenza con prima è sotto 1e-7, cento volte meno di un passo di un file a 16 bit.
- **Opacità del livello, volume master e muto non ricalcolano il riverbero comune.** La sala
  del bus master di ogni livello resta in memoria e si scala col volume: cambiare l'opacità
  passa da 175 a 95 ms, il volume master da 330 a 90 ms (e in sottofondo). Volume e pan della
  clip, come prima, non ricalcolano nulla.
- Disegnare o scolpire non ricontrolla più le impostazioni dei livelli a ogni movimento: solo
  quando aggiungi, rinomini, sposti o elimini livelli e gruppi.
- Corretto: con le *Sezioni da keyframe* gli effetti di riverbero dei livelli usavano sempre la
  Sala, anche con un altro ambiente scelto (Stanza, Auditorium, Chiesa).
- Corretto: se l'ambiente registrato non si legge, non viene riletto a ogni aggiornamento.
- `tests/bench_lag.py` misura cosa costa ogni aggiornamento (depsgraph, rigenerazione, volume,
  pan, opacità, muto).

## 0.0.27

Gruppi nel Sequencer, come i gruppi di Blender

- **Ctrl+G sulle clip di più composizioni**: diventano un **gruppo**. Sul tavolo restano
  composizioni separate, ognuna con i suoi livelli; nel Sequencer si muovono insieme, su un
  solo canale. Un gruppo può stare dentro un altro gruppo.
- **Alt+G su un gruppo** lo scioglie: le composizioni tornano fuori. **Alt+G sulla clip di una
  composizione** invece non si fa: la clip torna com'era, con un avviso.
- **Il gruppo è un bus**: volume, pan e muto del gruppo valgono per tutte le sue composizioni,
  anche nell'export. Si cambiano nella barra laterale del Sequencer (scheda Musica, pannello
  Gruppo); anche il Volume della meta-clip diventa il volume del gruppo. Un gruppo muto non
  viene ricalcolato; togliendo il muto le sue composizioni si aggiornano.
- **Ctrl+G sulle clip di alcuni livelli** (dentro la clip di una composizione): diventano un
  **gruppo di livelli** nella stessa composizione. Ogni gruppo di livelli, anche quelli fatti
  dalla lista dei livelli, è una meta-clip dentro la clip della composizione.
- **Alt+G sulla clip di un gruppo di livelli** scioglie il gruppo; incollare la clip di un
  livello dentro quella di un gruppo sposta il livello nel gruppo; eliminare la clip di un
  gruppo mette il gruppo in muto; spostare le clip su altri canali riordina anche dentro il
  gruppo.
- Anche il gruppo di livelli è un bus: il suo "Volume clip" e il suo pan valgono per tutti i
  suoi livelli (nel Sequencer e nell'export); muto e volume della sua meta-clip sono quelli
  del gruppo.
- Ctrl+Z riporta indietro gruppo e composizioni insieme.

## 0.0.26

Le clip delle composizioni nel Sequencer: cosa succede

- **Taglio (K) e scala (S, velocità)**: le clip di una composizione non si tagliano e non
  si scalano; se succede, la composizione torna intera da sola (con un avviso nella barra
  di stato). La durata si cambia dalla fine della clip. Anche l'**inizio** non si taglia.
- **Fine della clip con *Segui In/Out***: allungarla o accorciarla sposta l'End della scena.
- **Shift+D** sulla clip di una composizione crea una **nuova composizione** (copia del
  disegno, sul tavolo sopra le altre), sul canale e nel punto dove hai lasciato la copia.
  Nel viewport Shift+D faceva già così.
- **Rinominare la clip rinomina la composizione** (prima la composizione perdeva la clip e
  ne creava un'altra, con il suono doppio).
- **Eliminare la clip mette in muto la composizione**: togliendo il muto torna.
- **Muto = nessun calcolo**: una composizione muta non viene ricalcolata; mutare un livello
  muta solo la sua clip, senza rifare il suono degli altri (togliendo il muto il livello
  viene ricalcolato, nel caso sia cambiato).
- **Spostare nel tempo la clip di un livello** (dentro la meta) sposta i suoi tratti sulla
  tavola di altrettanto: quello che vedi è quello che senti.
- **Incollare o trascinare la clip di un livello nella meta di un'altra composizione**
  sposta il livello in quella composizione, con i suoi strumenti e le sue impostazioni;
  i tratti tengono tempi e note anche se le due tavole sono diverse.
- **Clip bloccata (lucchetto)**: l'add-on non la sposta e non legge più le sue modifiche.
- **Annulla (Ctrl+Z)** riporta indietro insieme la clip e il livello.

## 0.0.25

Tutto insieme: rig e colori del tema (0.0.23, 0.0.24) con la meta-clip per composizione e la
sincronizzazione tra Sequencer e livelli (vedi 0.0.22: muto, ordine, ritardo d'inizio, volume,
pan e colore tra livelli e clip). Provato insieme in Blender 5.3. In più:

- **Opacità della griglia** (*Tavola e tempo*): sfondo, righe, tastiera ed etichette diventano
  trasparenti quanto vuoi; il disegno resta pieno.
- **Maniglie delle ottave un tasto alla volta**: trascinandole aggiungi o togli un semitono
  per volta (in alto e in basso); con **Ctrl** un'ottava intera. Il disegno non si sposta.
- **Maniglia della durata senza aggancio**: si ferma su ogni fotogramma e, mentre trascini,
  la tavola e la meta-clip nel Sequencer cambiano insieme (il suono segue appena ti fermi).
  Al contrario, allungando o accorciando la fine della meta-clip nel Sequencer la
  composizione cambia durata e la tavola con il suo rig la segue.
- **Ctrl nel viewport aggancia alle battute** (4/4 al BPM della composizione): per la
  durata e per la testina.
- **Pan da 0 a 100** sotto il volume di ogni livello: 0 tutto a sinistra, 50 al centro,
  100 tutto a destra (è il Pan della clip del livello).

## 0.0.24

Ritocchi al rig

- Niente più messaggio in alto nel viewport: le maniglie non hanno il tooltip e durante il
  trascinamento l'header resta com'è. Il valore (durata in secondi, ottave) compare accanto
  alla maniglia mentre la sposti.
- Maniglie "spente" quando il mouse non è sopra: grigie e più trasparenti; si accendono
  al passaggio del mouse e prendono il colore dell'*Oggetto attivo* quando le selezioni
  o le trascini.
- **Clic per selezionare, G per spostare**: un clic su una maniglia la seleziona; premendo
  **G** la sposti con il mouse come un oggetto (clic o Invio conferma, Esc o tasto destro
  annulla). Un clic altrove o Esc la deseleziona. Senza maniglia selezionata G sposta gli
  oggetti come sempre.
- Il riquadro della testina ha sempre il colore esatto della testina della Timeline (prima
  sotto il mouse diventava più chiaro); hover e selezione si vedono sul bordo.

## 0.0.23

Rig in stile Frame by Plane e colori del tema di Blender

- **Maniglie come in Frame by Plane**: non sono più tratti di un terzo Grease Pencil ma
  gizmo disegnati a **dimensione fissa sullo schermo** (non diventano minuscole allontanando
  la vista né enormi avvicinandola), chiari con un bordo scuro; sotto il mouse e mentre le
  trascini prendono il colore dell'*Oggetto attivo* del tema. A destra la durata (◂ ▸),
  sopra e sotto la tastiera le ottave (▴ ▾). Gli oggetti *· Rig* della 0.0.22 vengono
  rimossi all'apertura del file.
- **Testina come nella Timeline**: la linea e il riquadro in cima hanno il colore della
  testina del tema (*Temi → Comune → Animazione → Playhead*) e il riquadro mostra il numero
  del fotogramma, come nella Timeline. Si trascina per spostare il cursore.
- **Tavola nei colori del tema**: sfondo, righe, linee dei secondi e dei battiti ed etichette
  vengono dal Dope Sheet del tema, i Do dal colore dei keyframe selezionati, l'ombra fuori
  dall'anteprima dal *Scene Strip Range*. Se cambi tema (o un suo colore) la tavola si
  aggiorna da sola entro un secondo, senza ricostruirla e senza rigenerare il suono.
- **Provato in Blender 5.3 con il mouse**: le quattro maniglie sono state trascinate con
  eventi del mouse veri (durata 8 → 9,5 s, un'ottava sopra, una sotto, testina dal
  fotogramma 30 al 69).
- GitHub Pages: il deploy fallito a volte ("No artifacts named github-pages") ora è in due
  job, come nel modello di GitHub, così l'artefatto è già registrato quando parte il deploy.

## 0.0.22

Il viewport come un tavolo: composizioni come livelli e maniglie disegnate

- **Composizioni come livelli**: nella sidebar (*Musica → Composizioni*) le composizioni
  della scena sono in una lista come i livelli, in alto la più alta nel Video Sequencer.
  Per ognuna canale, muto, occhio e lucchetto (valgono anche per la sua tavola); accanto
  aggiungi, duplica, elimina, su / giù (scambiano i canali con la vicina), inquadra e
  **Riordina** (impila le tavole nell'ordine dei canali). Cliccando una riga la
  composizione viene selezionata.
- **Una composizione, una clip**: nel Video Sequencer ogni composizione è una meta-clip
  su un solo canale, con dentro una clip per livello (con il loro colore). *Tab* per
  entrarci e regolare volume, pan e muto di ogni livello; il muto e il volume della
  meta valgono per tutta la composizione. Le strip dei livelli dei file salvati prima
  entrano nella meta da sole, tenendo volume e pan.
- **Il Sequencer comanda come la lista dei livelli** (nei due sensi):
  - *muto*: mutare un livello muta subito la sua clip (resta nella meta, muta, senza
    rifare il suono), e mutare la clip nel Sequencer muta il livello;
  - *ordine*: spostando la clip di un livello su un altro canale dentro la meta il livello
    sale o scende anche in Grease Pencil (dentro un gruppo, solo tra i livelli del gruppo);
    spostando la meta su un altro canale cambia l'ordine nella lista Composizioni;
  - *tempo*: spostando la meta più avanti la composizione parte dopo (*Parte dopo*, in
    *Sequencer e ascolto*), con testina e suono;
  - *volume, pan e colore* della clip sono quelli del livello (*Volume clip* e *Pan* sotto
    il volume del livello); valgono anche negli export. I valori animati con keyframe
    restano dei keyframe.
- **Una nuova composizione è un nuovo livello**: nel Sequencer va sopra tutte le altre e
  salta i canali che hanno già una clip; sul tavolo nasce sopra la più alta, allineata,
  invece che sul 3D cursor sopra le altre. Se dopo si aggiunge una clip (un video) su un
  suo canale, la composizione sale fino al primo canale libero: le clip non vengono
  mai spostate.
- **Ottave sopra e sotto senza spostare il disegno** (*Tavola e tempo → Sopra / Sotto*,
  o con le maniglie): aggiungere un'ottava sotto abbassa la nota più bassa e allarga la
  tavola verso il basso, ma ogni tratto resta dov'è nel mondo e suona le stesse note.
- **Maniglie disegnate (rig) in Object Mode**: *<composizione> · Rig* è un terzo
  Grease Pencil, bloccato e mai renderizzato, con maniglie a tratto: a destra la durata
  (si aggancia ai battiti, *Ctrl* per un valore libero; con *Segui In/Out* sposta l'End
  della scena), una goccia sulla testina che sposta il cursore della timeline, e sopra
  e sotto la tastiera le ottave. Si trascinano direttamente (sono gizmo invisibili sopra
  i tratti, quindi il click non seleziona la tavola); mentre trascini si muove solo la
  maniglia, tavola e suono cambiano al rilascio, con un solo passo di Annulla. In Draw,
  Edit e Sculpt Mode spariscono.

## 0.0.21

La griglia è un Grease Pencil a parte

- **Tavola separata**: tastiera, griglia, righe, etichette e ombra del Preview Range stanno in
  *<composizione> · Tavola*, un Grease Pencil figlio della composizione, bloccato e un poco
  dietro al disegno. Cliccando la griglia viene selezionata la composizione, quindi Draw Mode, G/R/S
  e i pannelli lavorano sempre sul Grease Pencil del disegno. La testina resta in cima alla
  composizione. Nella composizione restano solo i tuoi livelli e i tuoi strumenti.
- I file salvati prima spostano la griglia fuori dalla composizione all'apertura (i tratti
  mantengono i loro strumenti). Duplicando una composizione (Shift+D) la copia ha la sua tavola;
  cancellandola sparisce anche la tavola.

## 0.0.20

La composizione segue In e Out della scena; un colore per livello

- **Segui In/Out della scena** (*Tavola e tempo*, attivo per le nuove composizioni): la
  composizione dura da Start a End della scena. Cambiando In o Out la tavola e il suono si
  adattano subito; cambiando la *Durata* (o scalando la tavola) si sposta l'End della scena e le
  altre composizioni che la seguono si adeguano. La prima composizione che la segue porta la
  scena alla sua durata, quindi il suono non cambia. Con le *Sezioni da keyframe* il loop tiene
  la sua durata e l'ultima sezione arriva fino all'End; i keyframe dopo l'End non suonano.
  Ascoltando *Una dopo l'altra* ogni composizione tiene la sua durata. I file salvati prima
  restano com'erano: l'opzione si accende a mano. Il Preview Range continua a scurire la tavola
  fuori dall'intervallo, senza cambiare il suono. Nelle Preferenze: *Nuove composizioni → Segui
  In/Out della scena*.
- **Un colore per livello**: ogni livello ha un suo colore (scelto in automatico, il meno usato,
  o a mano dal pallino nella lista dei livelli) e la sua strip nel Video Sequencer, con *Un
  canale per livello*, ha lo stesso colore. Un livello duplicato prende un colore nuovo.

## 0.0.19

Passata di correzioni (livelli, Solo, file del suono, strumenti registrati)

- **Auto sul livello attivo sente anche gli altri livelli**: in Modalità Modifica e Scultura
  (e con *Usa modificatori*) si possono cambiare i tratti di tutti i livelli insieme, ma veniva
  rigenerato solo il livello attivo e gli altri restavano col suono vecchio. Ora un'impronta
  leggera dei tratti di ogni livello dice se è cambiato: se sì, si rigenera tutto.
- **Eliminare il livello in Solo riaccende gli altri**: con *Elimina livello*, con *Unisci* o
  con la lista dei livelli di Blender, gli altri livelli restavano attenuati al 10%.
- **Annulla/Ripeti con l'aggiornamento automatico spento**: Ctrl+Z riporta le strisce del
  Sequencer a file del suono già cancellati, e la composizione restava muta finché non si
  premeva *Rigenera*. Ora il suono viene riscritto. Anche su Windows, dove il file vecchio a
  volte resta sul disco, la striscia non suona più il suono di prima.
- **Strumenti registrati che non si leggono al primo colpo** (file bloccato per un attimo,
  add-on appena aggiornato): restavano muti per tutta la sessione. Ora la nota viene saltata
  come errore e riletta al render successivo; anche la tastiera non si blocca più.
- **Più robustezza**: una composizione con un errore nella tavola non ferma più
  l'aggiornamento delle altre; la tavola non viene mai ricostruita durante un G/R/S;
  disattivando l'add-on o aprendo un altro file non restano timer o richieste del file
  precedente.

## 0.0.18

Icone degli strumenti più semplici

- **Icone minimali a due toni**: le 34 icone degli strumenti sono ridisegnate con meno
  dettagli, poche forme grandi e due toni come le icone di Blender: la forma principale piena e
  una parte secondaria (manico, asta, bacchette, corde, supporto) più tenue. Si leggono meglio
  a 16 px nei menu e sotto i livelli.

## 0.0.17

Strumenti riordinati, con le loro icone

- **Strumenti per famiglia, registrati e synth insieme**: *+ Strumento* e il menu per cambiare
  strumento hanno tre colonne, *Melodici*, *Percussioni* e *Suoni tuoi*. Ogni famiglia
  (Tastiere, Archi, Legni, Ottoni, Batteria, Metalli...) è un sottomenu con prima gli strumenti
  registrati e poi quelli sintetizzati dello stesso tipo: non c'è più una colonna di synth da
  una parte e i registrati nascosti in *Registrati (web app)* dall'altra. Il menu *Strumento*
  della scheda Materiale segue lo stesso ordine. I file salvati tengono i loro strumenti.
- **Icone degli strumenti nello stile di Blender**: 34 icone monocromatiche e piatte
  (pianoforte, organo, violino, chitarra, arpa, clarinetto, flauto, sassofono, tromba, corno,
  coro, tamburo, cassa, piatto, gong, triangolo, maracas...), leggibili a 16 px. Ogni strumento
  ha la sua o quella della famiglia; si vedono accanto al nome dello strumento sotto i livelli,
  nei menu e nella scheda Materiale. Le disegna `tools/build_icons.py`
  (`tools/instrument_icons.py`).

## 0.0.16

Più veloce e più leggero, con lo stesso suono

Misurato con `tests/bench_perf.py` (3 livelli, 45 tratti, strumenti sintetici e registrati,
eco e riverbero su un livello, *Suono finito* acceso). L'audio calcolato è lo stesso di prima
(differenza massima sotto 1e-5 su mix e strip, verificata dal benchmark).

| | 0.0.15 | 0.0.16 |
|---|---|---|
| Primo calcolo della composizione | 1,0 s | 0,7 s |
| *Auto* dopo un tratto | 0,24 s | 0,19 s |
| *Auto* quando non cambia niente (selezione, undo, cambio modo) | 70 ms | 7 ms |
| *Rigenera* senza cambiamenti | 90 ms | 7 ms |
| Prima nota di tutti gli strumenti registrati | 1,8 s | 0,2 s |
| Memoria dei campioni dopo una nota di ogni strumento | 294 MB | 33 MB |
| Zip | 15,9 MB | 14,9 MB |

- **Strumenti registrati letti nota per nota**: scegliendo il pianoforte non vengono più
  decodificate tutte le sue 23 registrazioni, ma solo quelle delle note che suonano, la prima
  volta che servono. Il primo suono (anche disegnando dal vivo e con la tastiera) arriva prima e
  la memoria resta piccola.
- **Il mix finito resta in memoria**: quando una rigenerazione trova gli stessi livelli di prima
  (un aggiornamento senza modifiche, un undo, *Rigenera*) il *Suono finito* non viene ricalcolato.
- **Riverberi e low cut più rapidi**: una sola FFT di lunghezza veloce invece di blocchi, sui
  canali contigui; la saturazione calcola la curva solo dove il suono la raggiunge.
- **Meno lavoro per le strip**: per capire se il suono di un livello è cambiato i campioni
  vengono confrontati direttamente invece di calcolarne l'hash.
- **Zip più piccolo senza toccare la qualità**: le registrazioni identiche (6 note di
  *Archi* e *Archi pizzicato*, uguali a quelle del violoncello) sono nello zip una volta sola e
  gli MP3 sono compressi anche dallo zip.

## 0.0.15

Pannelli più compatti, modificatori ed effetti per livello

- **Pannelli riordinati** come quelli di Blender (*Proprietà → Dati oggetto → Musica*):
  *Livelli* subito sotto i pulsanti, poi *Tavola e tempo*, *Scala e ritmo*, *Mix* e
  *Sequencer e ascolto*, chiusi di base. Etichette a sinistra e valori a destra, niente
  riquadri: lo stato (note, tempo di calcolo, sezioni) è una riga sola sotto *Auto / Rigenera*.
- **Sotto la lista dei livelli**, per il livello attivo: *Lettura* e *Volume*, poi le tendine
  *Strumenti*, *Lettura e armonia*, *Modificatori* ed *Effetti*. Le stesse tendine ci sono
  anche nella barra laterale della Vista 3D.
- **Modificatori non distruttivi per livello**, come nella web app: *Array*, *Simmetria*,
  *Trasponi*, *Fade* (entrata, uscita o entrambi, su ogni tratto o su tutto il loop) e *Noise*.
  Ognuno ha la sua tendina con la spunta nell'intestazione per accenderlo e spegnerlo; i
  tratti disegnati non cambiano, cambia solo il suono (anche negli export e nel MIDI).
  Lavorano nell'ordine delle tendine. Il "?" del pannello spiega cosa fa ciascuno.
- **Effetti per livello con la spunta**: *Eco*, *Riverbero*, *Lo-fi* e *Canone*. Accesi con
  la quantità a zero partono da un valore che si sente. I file salvati prima tengono accesi
  gli effetti che usavano.
- **Copia e incolla le impostazioni di un livello** (le icone nell'intestazione *Livelli* o il
  menu ▾ della lista): lettura, armonia, modificatori ed effetti; *Incolla in tutti i livelli*
  li dà a tutta la composizione.
- **Web app**: i modificatori dei livelli (e quelli globali) arrivano dal file .json e tornano
  nell'export; il riverbero spento non viene esportato.
- *Suono finito* è una sotto-tendina di *Mix* con la spunta; gli effetti di uno strumento sono
  una tendina chiusa nel pannello *Materiale*.

## 0.0.14

Un canale per livello e volumi giusti

- **Volumi**: lo spessore ora è un volume assoluto, come nella web app (un tratto largo 0,8
  righe suona al massimo, i più sottili più piano). Prima il tratto più spesso di tutta la
  composizione diventava il "100%" e tutti gli altri tratti, di ogni livello e strumento,
  venivano abbassati di conseguenza: aggiungere un tratto spesso abbassava il resto del mix.
  Ora ogni strumento tiene il suo volume, qualunque cosa ci sia negli altri livelli. Anche il
  suono mentre disegni usa la stessa scala.
- **Un canale per livello** (Proprietà → Musica → Riproduzione, attivo di base): ogni livello
  suona su una sua strip nel Video Sequencer, su canali consecutivi a partire da *Canale*
  (il livello più in basso sul canale più basso), con le sue letture ed effetti. Nel Sequencer
  si può cambiare volume, pan o silenziare un singolo livello: le rigenerazioni lo mantengono.
  Ambiente, compressore e limiter del *Suono finito* sono calcolati sul mix e applicati uguali a
  ogni livello, così le strip insieme suonano esattamente come l'export. I livelli dentro i
  gruppi hanno ciascuno la loro strip; un gruppo muto, nascosto o fuori dal Solo toglie le strip
  dei suoi livelli. Spento, torna una strip unica con il mix.
- **Auto solo sul livello attivo** (il pulsante con il livello accanto ad *Auto*): mentre
  disegni, modifichi in Edit Mode o scolpisci, viene rigenerato solo il livello attivo e gli
  altri tengono il suono che avevano. Se cambia qualcos'altro (livelli aggiunti o tolti, muto,
  Solo, volume o lettura di un altro livello, strumenti, tavola) si rigenera tutto, e
  *Rigenera* aggiorna sempre tutti i livelli. Viene scritto un file solo per le strip il cui
  suono è cambiato.

## 0.0.13

Duplicare i livelli, gruppi di livelli, lista come quella di Blender

- Corretto un **crash** duplicando un livello dalla lista dei livelli Grease Pencil di Blender:
  la lista *Livelli e strumenti* restava un attimo indietro rispetto ai livelli e chiedeva a
  Blender un ordine con un buco. Ora l'ordine è sempre valido, e un livello aggiunto,
  duplicato o rinominato nella lista di Blender riceve subito le sue impostazioni (anche con
  Auto spento).
- **Lista dei livelli come quella di Blender**: ogni riga ha icona del livello (o del gruppo),
  lucchetto, occhio, nome, **audio** acceso/spento (si spegne e diventa grigio quando un altro
  livello è in Solo) e **Solo**. Il ♪ non è più nella lista: lo strumento si cambia sotto,
  con il pulsante icona + tendina accanto a ogni strumento. A destra: +, **nuovo gruppo**, −,
  ▾, ↑, ↓.
- Menu **▾** come quello di Blender: *Duplica* e *Duplica con keyframe vuoti* (la copia ha la
  stessa lettura, gli stessi effetti e le **sue copie degli strumenti**), *Mostra tutti*,
  *Nascondi gli altri*, *Blocca tutti*, *Sblocca tutti*, *Blocca i livelli inattivi*,
  *Ignora il blocco dei materiali*, *Unisci sotto*, *Unisci gruppo* (gli strumenti dei livelli
  uniti passano a quello che resta), poi *Nuovo gruppo*, *Sposta nel gruppo*, *Sciogli gruppo*.
  La tavola non viene mai toccata.
- **Gruppi di livelli**: si aprono e chiudono come in Blender; audio, Solo, occhio e lucchetto
  del gruppo valgono per tutti i suoi livelli (un gruppo spento o nascosto non suona, un
  gruppo in Solo fa suonare tutti i suoi livelli). ↑ / ↓ entrano ed escono dai gruppi. Anche
  i gruppi creati nella lista di Blender funzionano, e la testina resta sempre sopra.
- Il gruppo della tavola si chiama **Tavola Composizione** (i file salvati prima vengono
  rinominati all'apertura).

## 0.0.12

Livelli, Solo e Preview Range

- **Lista dei livelli** come quella dei livelli Grease Pencil di Blender (il livello in alto è
  il primo, + / −, ↑ / ↓, doppio clic per rinominare). A destra di ogni livello:
  - **♪** apre gli strumenti e **cambia quello del livello** (lo strumento attivo, se è del
    livello, altrimenti il primo); un livello senza strumenti ne riceve uno;
  - **muto**: il livello resta visibile ma non suona (neanche negli export);
  - **cuffie (Solo)**: suonano solo i livelli in Solo; gli altri tacciono e scendono al 10% di
    opacità, che torna quella di prima togliendo il Solo (se nel frattempo l'hai cambiata a
    mano, resta la tua);
  - onion skin, occhio e lucchetto, come nella lista di Blender.
- Sotto la lista: lettura, volume e strumenti del **livello attivo**; anche accanto a ogni
  strumento c'è **♪** per cambiarlo. I tratti restano dove sono e suonano con il nuovo
  strumento; colore e nome seguono il nuovo strumento, a meno che non li avessi cambiati tu.
- **Preview Range** nella tavola: con l'intervallo di anteprima della scena attivo, la griglia
  prima dell'In e dopo l'Out è oscurata (solo la tavola: tratti e musica non cambiano). Segue
  la testina, anche in "una dopo l'altra" e con le sezioni da keyframe.
- Web app: un livello silenziato nella web app diventa un livello **muto** (visibile) invece
  che nascosto, e viceversa all'export.
- Corretto un crash: con Auto attivo, la rigenerazione aspetta la fine di G/R/S/Alt+S in Edit
  Mode.
- Il menu **♪ Cambia strumento** ha anche i 69 strumenti registrati della 0.0.11, per famiglia
  in *Registrati (web app)* (la famiglia dello strumento attuale ha la spunta).

## 0.0.11

Tutti gli strumenti della web app
- **69 strumenti registrati**, con i loro suoni dentro l'add-on (gli stessi file MP3 della web
  app, VSCO 2 CE e VCSL, CC0): pianoforti, clavicembalo, organo a canne, percussioni intonate,
  archi (anche tremolo, staccato e pizzicato), arpa, legni, ottoni e 37 percussioni registrate.
  Si scelgono per famiglia in *+ Strumento → Registrati (web app)* e nel menu *Strumento* del
  materiale. Suonano come nella web app: la nota registrata più vicina riaccordata sulla linea,
  le note tenute in loop con dissolvenze oltre la fine della registrazione, i colpi interi, gli
  sfregamenti e i rullati lunghi quanto il tratto.
- **Organo, Coro e Ottoni**: i tre synth della web app che mancavano.
- **Ambiente del riverbero** (scheda Composizione, sotto *Ambiente*): Sala (sintetica, come
  prima), Stanza, Auditorium o Chiesa, dalle stesse risposte all'impulso della web app
  (HybridReverb2, CC BY-SA 4.0). Vale per tutti i riverberi della composizione.
- **Progetti della web app**: ogni strumento della web app si apre col suo strumento
  dell'add-on (prima i registrati diventavano il synth più vicino) e torna uguale salvando;
  anche l'ambiente del riverbero va e viene.
- **Importa MIDI**: un programma General MIDI che ha uno strumento registrato (violoncello,
  pianoforte, tromba…) usa quello; le note di batteria senza synth (conga, bongo, triangolo…)
  usano il colpo registrato.
- I synth con lo stesso nome di un registrato si chiamano ora *Flauto (synth)*, *Ocarina
  (synth)*, *Archi (synth)* e *Marimba (synth)*. I file .blend salvati prima tengono i loro
  strumenti.
- Lo zip passa da ~0,4 a ~16 MB per i suoni. `tools/build_addon_instruments.py` rigenera la
  lista degli strumenti dalla web app.

## 0.0.10

Timeline e finestre
- **Senza Timeline** (nessun Dope Sheet, Sequencer o 3D Viewport aperto, ad esempio solo
  Proprietà): la riproduzione fermata da Ctrl+Z riparte lo stesso (prima non ripartiva) e
  l'avviso dei modificatori sceglie una finestra con uno schermo valido. Tutti i giri sulle
  finestre saltano quelle senza schermo.
- **Timeline ridotta a barra** (solo l'intestazione): il suono nella Timeline non viene più
  calcolato né disegnato in una regione alta pochi pixel; in una Timeline bassa la forma d'onda
  resta dentro la regione invece di uscire sopra i numeri dei fotogrammi.
- *Suona con la tastiera*: il testo di aiuto va nell'intestazione dell'editor da cui è partito e
  viene tolto da lì all'uscita, anche se nel frattempo il mouse è su un altro editor; se l'editor
  non c'è (o è stato chiuso) va nella barra di stato.
- Creando una composizione, la vista frontale salta gli editor 3D senza vista; la composizione
  si crea anche quando il contesto non ha una collezione attiva (nella collezione della scena).
- Una composizione non collegata a nessuna scena non fa più fallire la rigenerazione chiamata da
  un timer senza finestra.

Prestazioni
- Il suono nella Timeline non rilegge più tutte le strip e i file audio (un `os.stat` per strip)
  e non ricrea la geometria a ogni ridisegno: durante la riproduzione disegna ciò che ha già
  pronto e ricalcola solo quando cambia qualcosa (suono rigenerato, strip spostate, impostazioni,
  zoom o scorrimento della vista).
- Linee della Timeline (curve del flusso ottico, contorni) con lo shader `POLYLINE_UNIFORM_COLOR`:
  restano spesse 2 px anche con Vulkan e Metal, dove `line_width_set` non ha effetto.
- **Suono finito più veloce**: il taglio dei bassi del master usava una sola FFT lunga quanto il
  loop, lentissima quando la lunghezza in campioni ha fattori primi grandi (quasi sempre, con
  durate libere): ora è una convoluzione circolare equivalente (differenza < 1e-9). Il master di
  un loop di 30 s passa da 1,7 s a 0,4 s, uno di 16 s da 0,6 a 0,2 s.
- La risposta all'impulso del riverbero e il suo spettro si calcolano una volta sola e i due
  canali si convolvono insieme.

## 0.0.9

- **Progetti della web app (.json)**: importando una composizione della web app, i nuovi strumenti
  (strumenti campionati di pianoforte, archi, fiati e ottoni, percussioni registrate, articolazioni
  degli archi, pianoforte a coda, clavicembalo, organo a canne, xilofono, campane tubolari, kalimba,
  flauto dolce, armonica, darbuka e cajón) diventano il suono più vicino dell'add-on invece di
  perdersi.
- Esportando verso la web app, triangolo, crash e campanaccio diventano ocarina, piatto crash e
  campanaccio della web app (prima flauto, charleston aperto e rimshot).

## 0.0.8

Blender 5.3
- Richiede **Blender 5.3** (tutti i test passano sulla 5.3.0).
- **?** nell'intestazione dei pannelli (Musica, Lettura, Strumento musicale, Output e barra
  laterale *Musica*): l'aiuto di quella parte in testo formattato (`label_markdown`, nuovo
  nella 5.3), come il **?** della web app. Via i testi fissi dai pannelli: restano i tooltip.
- Messaggi lunghi su più righe (`label_multiline`, 5.3): l'errore di generazione si legge per
  intero e non viene più tagliato a 120 caratteri; l'avviso dei keyframe va a capo.
- Blender 5.3 ha tolto la durata dei frame Grease Pencil: una pausa è un keyframe vuoto
  (*Insert Blank Frame*); con *Sezioni da keyframe* diventa una sezione muta (con test).
- I tratti chiusi con l'opzione **Ciclico** dei nuovi strumenti di disegno della 5.3 suonano
  anche il tratto di ritorno (già letto dall'add-on, ora spiegato nel **?** della Lettura).
- La barra laterale *Musica* funziona con la nuova ricerca della 5.3 (Ctrl+F), senza
  modifiche.

Allineamento con la web app
- **Progetto della web app (.json)**: *File → Import* lo apre come composizione (tratti,
  livelli con lettura, volume e riverbero, pennelli, tempo del disegno, suoni registrati come
  Campione, Beat come livello di colpi); *File → Export* (o *Output → Web app*) salva la
  composizione da aprire sull'iPad.
- *Shift+A → Doodle Music → Composizione dalla web app…*.

Suona mentre disegni
- **Suona mentre disegni** (come nella web app): in Draw Mode senti la punta del tratto mentre
  lo disegni, con lo strumento del tratto e la lettura del livello. Quantizzata, Legato e
  Gesto: una nota ogni volta che la punta entra in un'altra riga (nella scala scelta);
  Ottica: un suono tenuto che segue la punta (theremin); percussioni: un colpo all'inizio.
  Lo spessore dà il volume, insieme al volume dello strumento e del livello. Si spegne nelle
  Preferences o con il pulsante a matita accanto a *Suona con la tastiera*.

Strumenti e suono finito
- **Suono finito** (Lettura, attivo di default): sul mix della composizione passano una sala
  comune (*Ambiente*), un compressore morbido che lega i livelli, una saturazione dolce e un
  limiter. Il suono resta pieno e non distorce mai, anche con tanti tratti spessi insieme;
  il loop resta senza giunture. È la stessa catena della web app.
- **Armonia** per livello (add-on e web app): *Terza sopra*, *Sesta sotto*, *Accordo*,
  *Quinta*, *Ottava sotto*. Le voci aggiunte restano nella scala della composizione (con la
  scala cromatica armonizzano in maggiore), suonano più piano della melodia e finiscono anche
  nel MIDI. Le percussioni e le forme piene non vengono armonizzate; nelle letture legate le
  voci aggiunte non si legano alla melodia.
- **Nuovi strumenti** nell'add-on, come nella web app: *Piano elettrico* (FM), *Marimba*,
  *Pad*, *Basso*; percussioni *Charleston aperto*, *Rimshot*, *Shaker*. L'import MIDI li usa
  per pianoforti, marimba/xilofono, bassi, pad e per le note GM della batteria corrispondenti.
- Le nuove composizioni partono in scala **Maggiore** (come la web app): ogni nota cade in
  scala. Si cambia in *Lettura* o nelle Preferences; le composizioni esistenti non cambiano.
  L'import MIDI in una nuova composizione usa la scala cromatica, così le note del file
  restano esatte.

Correzioni
- **Eliminare uno strumento spostava i tratti degli strumenti successivi su un altro
  strumento** (due slot più in basso): Blender li sposta già da solo quando toglie lo slot.
- **Tastiera e griglia nere dopo Ctrl+Z** in Draw Mode su uno strumento appena aggiunto: la
  tavola ritrova i suoi colori subito dopo l'annullamento (con test).

## 0.0.7

- Nuovo nome: **Doodle Music** (menu Shift+A, pannelli, Preferences). L'identificativo
  dell'estensione resta `grease_pencil_to_music`, così si aggiorna sopra la 0.0.6 e i file
  .blend restano compatibili.

## 0.0.6

Novità
- **Timeline: audio + composizioni**. Nuova sorgente *Tutto* (ora predefinita): ogni strip
  audio del Sequencer su **qualsiasi canale** (anche il canale 1 quando non è una
  composizione), gli Speaker e le composizioni con note e curve, insieme. L'audio
  "normale" e le composizioni hanno due colori (*Colore audio*, *Colore composizioni*);
  la strip di una composizione non viene contata due volte.
- **Cinque letture** con lettere e icone, come nella web app: Q (Quantizzata), QL
  (Quantizzata legata), O (Ottica), **OL (Ottica legata, nuova)**, G (Gesto). I file
  salvati con 0.0.5 mantengono la loro lettura.
- **Legato tra i tratti** (QL e OL): i tratti dello stesso strumento (e con gli stessi
  effetti) più vicini di *Unisci tratti entro* diventano una sola voce che scivola, in
  altezza e volume, attraverso la pausa. Le percussioni non si legano.
- **Ottica per chitarra e campana**: in lettura ottica (e legata) un tono morbido tiene il
  suono dopo il pizzico e segue la linea, così il glissando si sente fino in fondo.

Miglioramenti tecnici
- **Render robusto**: un tratto o una nota che non si riesce a generare viene saltato
  (e segnalato nel pannello, *N parti saltate*, con il primo errore in console) invece di
  far fallire tutta la composizione; le parti saltate vengono riprovate al render dopo.
- **Memoria della cache limitata**: la cache dei tratti si ferma a 512 MB di audio e
  quella dei livelli a 256 MB (prima contava solo il numero di elementi); l'analisi dei
  tratti ha una cache a parte, così cambiare il legato non rilegge tutto.
- **Timeline**: i file audio che non si riescono a decodificare non vengono riletti a ogni
  ridisegno; i suoni impacchettati nel .blend ora si vedono.

## 0.0.5

Novità
- **Composizione vuota**: una nuova composizione parte con un solo livello e un solo
  strumento (Preferences per partire con più livelli o con un set di strumenti).
- **Livelli e strumenti nella stessa interfaccia**: *Nuovo livello* crea un livello; ogni
  livello è un riquadro (apri/chiudi) con lettura, occhio, cestino e dentro i **suoi
  strumenti**; *+ Strumento* aggiunge uno strumento a quel livello. Rinominare un livello
  si porta dietro i suoi strumenti.
- **Strumento "Libreria"**: suona SoundFont 2 (`.sf2`) e strumenti SFZ (`.sfz`) con scelta
  del preset (lettore incluso, nessuna dipendenza). Librerie libere consigliate in
  RESEARCH.md.
- **Tastiere MIDI**: *Suona con la tastiera* ascolta anche una tastiera MIDI collegata
  (velocity = volume, pedale di sustain, registrazione). Porta nelle Preferences.
- **Sezioni da keyframe**: ogni keyframe Grease Pencil diventa una sezione del brano che
  ripete il suo disegno fino al keyframe successivo; testina e durata della scena seguono.
- **Lettura "Gesto"**: il ritmo è la velocità della mano (tempo di disegno dei punti).
- **Canone** per livello: 2–4 voci, entrata in battiti, trasposizione in semitoni.
- **Preset di mappatura** nelle Preferences: Classico, Espressivo, McLaren, Pulito.
- **RESEARCH.md**: fonti della ricerca (progetti simili, add-on, librerie di strumenti,
  librerie Python) e idee per il futuro.

Correzioni
- Cambiando l'**inizio della scena** o gli **fps** le strip e la testina si risistemano da
  sole (prima restavano al vecchio frame finché non si ridisegnava).
- Aprendo un altro file non resta lo stato del file precedente (scala in corso, suono
  in cache con lo stesso nome di oggetto).
- L'avviso "modificatori non contati" non può più bloccare Blender quando gira senza
  interfaccia (render da riga di comando).
- *Suona con la tastiera*: porta MIDI e timer vengono liberati anche se Blender chiude
  l'operatore (caricamento di un file); il volume della velocity non dà più errore.
- Import MIDI più robusto con livelli senza keyframe; un SoundFont incompleto dà un
  messaggio chiaro invece di un errore Python; lettura SFZ di file con opcode prima di
  ogni intestazione.

## 0.0.4

Correzioni
- **Errore "filling the audio frame failed with ffmpeg"**: i WAV (suono nel Sequencer ed
  export) ora sono scritti senza FFmpeg; l'MP3 riprova con altri formati e spiega l'errore.
- **Scala della composizione**: non si moltiplica più durante il trascinamento (causa del
  blocco di Blender); viene applicata solo a gesto finito e fermo. Riverbero a blocchi:
  memoria limitata anche con loop lunghi.
- **Semicerchi, cerchi, zig-zag**: il tratto viene diviso nei pezzi che vanno avanti o
  indietro nel tempo e ognuno suona (due voci per un semicerchio, anche in lettura ottica).
- **Array e altri modificatori** non duplicano più la tavola.
- Tastiera: i tasti bianchi si allargano sopra metà dei tasti neri vicini, come su un
  pianoforte vero.

Novità
- **Lettura "Legato (morphing)"** per livello: note della scala unite da glissandi, una
  sola voce che scivola da una nota all'altra senza riattacco (tempo di legato regolabile).
- Creando una composizione si **resta in Object Mode** (Preferences: "Entra in Draw Mode"
  per il comportamento di prima).
- **Canale del Sequencer** per composizione: automatico (1, 2, 3…) o scelto a mano.
- **Import MIDI** (*File → Import → MIDI → Grease Pencil*, o Shift+A): una traccia per
  livello, programma General MIDI → strumento, batteria → percussioni, velocity → spessore,
  tavola adattata a BPM, durata e note.
- **Strumento "Campione"**: suona un suono di Blender (caricato o già nel Sequencer),
  intonato sulle righe, con nota base e loop.
- **Effetti per strumento** (eco, riverbero, lo-fi) nella scheda Materiale.
- **Volume visibile**: abbassando il volume di uno strumento i suoi tratti diventano più
  fini (o più trasparenti), secondo le Preferences; solo visivo.
- **Suona con la tastiera del PC** (A W S E D F T G Y H U J K…, Z/X ottava, R registra
  mentre la scena è in play).
- **Interfaccia fuori dal pannello N**: Proprietà → Dati oggetto (tavola, lettura, livelli,
  strumenti, Sequencer), Materiale (strumento, campione, effetti), Output (export), Scena
  (ascolto di tutte le composizioni); *File → Export*. Il pannello N resta compatto.
- **Preferences**: valori di partenza per le nuove composizioni (BPM, durata, note, ottave,
  griglia, scala, etichette, livelli, set di strumenti, frequenza), volume visibile,
  spessore dei tratti registrati.

## 0.0.3

- **Tastiera**: tasti neri sul lato della griglia (come un pianoforte vero), nomi
  delle note sul lato libero.
- **Controller nella Timeline**: pulsante con la nota musicale accanto agli Overlay
  (acceso/spento + menu). Sorgente: composizione attiva, tutte, una a scelta, mix del
  Sequencer, un canale del Sequencer, Speaker. Forma d'onda: picchi, piena, contorno,
  inviluppo RMS o nessuna; note MIDI; **flusso ottico** (curve di altezza dei tratti
  in lettura ottica); altezza, opacità e colore.
- **Ogni composizione ha le sue regole**: materiali-strumento propri (muto, volume e
  strumento non si influenzano più tra composizioni); dopo Shift+D / Alt+D dati e
  materiali vengono separati automaticamente.
- **Ascolto**: *Tutte insieme*, *Solo l'attiva* (segue la composizione su cui disegni),
  *Una dopo l'altra* (in fila per "Ordine", con la testina che parte al momento giusto).
  L'intervallo della scena si adatta.
- **Scala in Object Mode**: S + X allunga o accorcia la composizione, S + Z mostra più
  o meno ottave; i tratti non vengono deformati.
- Lista strumenti: il riquadro colore è separato dal nome.

## 0.0.2

- **Un unico oggetto**: tavola, tastiera, etichette e testina sono livelli bloccati
  (gruppi "GP2M Tavola" e "GP2M Testina") dentro la composizione. Niente più linee di
  parentela; **Shift+D** crea un nuovo piano di lavoro con il suo suono. I file 0.0.1
  vengono convertiti automaticamente.
- Tastiera con tasti bianchi e neri alti quanto le righe; etichette grigie sui tasti
  (solo Do, tasti bianchi, tutte, nessuna) disegnate con un font a tratto singolo.
- Preferenza **Nomi delle note**: C D E… oppure Do Re Mi…
- **UI List** per livelli (+, −, su, giù) e strumenti (+ con menu degli strumenti, −),
  con occhio aperto/chiuso corretto e **volume per strumento**.
- **Timeline**: forma d'onda e blocchetti delle note nella Timeline / Dope Sheet.
- **Percussioni**: Cassa, Rullante, Charleston, Piatto, Battimani, Tom, Campanaccio
  (note General MIDI nell'export).
- **Cluster**: le forme piene suonano come cluster tonale o banda di rumore.
- **Usa modificatori**: legge i tratti dopo Noise, Array, ecc.
- **Swing** sulla quantizzazione ritmica; tasto **Muto** per composizione.
- Playback: il file audio viene sostituito senza ricreare la strip, suono caricato in RAM,
  meno lavoro negli handler durante la riproduzione; **Ctrl+Z durante il play** riprende la
  riproduzione se Blender la ferma.
- Spessore = **Volume** di default; alla creazione la vista passa a *Solid → Texture*.
- Riempimenti colorati con il colore dello strumento.

## 0.0.1 — primo prototipo

- Shift+A → Grease Pencil to Music → Composizione Musicale: tavola nel piano X-Z
  con pianoforte verticale, righe dei semitoni, Do evidenziati (C3…C6), linee dei
  secondi e dei battiti, etichette, testina animata; 3 livelli, 8 materiali-strumento, Draw Mode.
- Lettura per livello: Quantizzata (scala, tonica, griglia ritmica) oppure Ottica (glissandi).
- 8 strumenti sintetizzati: Flauto, Ocarina, 8-bit, Synth, Archi, Chitarra, Campana, Percussioni.
- Mappatura degli attributi nelle Preferences: spessore (volume + vibrato), opacità,
  vertex color (pan), morbidezza (attacco).
- Effetti per livello: eco ping-pong, riverbero, lo-fi. Volume = opacità del livello.
- Mute: livelli e materiali nascosti non suonano (anche negli export).
- Aggiornamento automatico da Draw, Edit e Sculpt Mode, undo e apertura file.
- Suono nel Video Sequencer, intervallo della scena = loop; export WAV, MP3, MIDI.
- Avviso quando sono presenti modificatori o effetti (non ancora interpretati).
