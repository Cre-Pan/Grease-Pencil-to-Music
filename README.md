# Doodle Music

*(prima si chiamava Grease Pencil to Music)*

**Disegna musica in Blender.** Doodle Music è un add-on per **Blender 5.3** (e 5.2 LTS) che
trasforma i disegni Grease Pencil in musica: disegni su una tavola, e la tavola suona. Si ispira
al *suono disegnato* di Norman McLaren e Daphne Oram (Oramics).

[**⬇ Scarica**](https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/latest) ·
[**Prova nel browser**](https://cre-pan.github.io/Grease-Pencil-to-Music/) ·
[Novità](CHANGELOG.md) · [English](#in-english)

![Un disegno che suona: tre tratti, tre strumenti, poi la testina che li legge](docs/img/demo-web.gif)

*Sopra: la web app gemella (stesso motore, stessi strumenti), che apre e salva gli stessi
progetti dell'add-on. Sotto: la tavola in Blender.*

![La tavola musicale in Blender](docs/tavola.png)

- **X = tempo** (linee verticali = secondi, più tenui i battiti)
- **Z = altezza** (una riga per semitono, tastiera verticale a sinistra: tasti alti quanto le righe, neri verso la griglia)
- **Materiale = strumento**, con volume per strumento: decine di strumenti registrati (CC0) e sintetizzati, batterie e una voce che canta le parole
- **Spessore, opacità, vertex color, morbidezza** modellano il suono (configurabile)
- **Forme piene = cluster** (note della scala coperte dalla forma, oppure banda di rumore)
- **Suona mentre disegni**, con tastiera MIDI, effetti per livello, Sequencer e Timeline
- **Esporta** in WAV, MP3 e MIDI; importa i MIDI come disegni

> Stato: **0.1, prima versione pubblica**. Funziona su Windows, macOS (Apple Silicon e
> Intel) e Linux. Segnala problemi e idee nelle
> [Issues](https://github.com/Cre-Pan/Grease-Pencil-to-Music/issues).

## Installazione

Serve **Blender 5.3** o più recente.

1. Dalla pagina [Add-on per Blender](https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/tag/blender-addon)
   scarica lo zip del tuo sistema:

   | Sistema | File |
   |---|---|
   | Windows | `grease_pencil_to_music-<versione>-windows_x64.zip` |
   | macOS con Apple Silicon (M1 e successivi) | `grease_pencil_to_music-<versione>-macos_arm64.zip` |
   | macOS con Intel | `grease_pencil_to_music-<versione>-macos_x64.zip` |
   | Linux | `grease_pencil_to_music-<versione>-linux_x64.zip` |

2. In Blender: *Edit → Preferences → Get Extensions → ▾ (in alto a destra) → Install from Disk…*
   (oppure trascina lo zip nella finestra di Blender).
3. Scegli lo zip. L'add-on si attiva da solo.

Serve una volta sola: poi l'add-on **si aggiorna da solo**. Scarica in sottofondo la versione nuova e la installa quando
riapri Blender, con le tue preferenze e il file aperto come prima. Nel pannello *Musica* compare *Aggiorna ora* per
averla subito. Serve *Allow Online Access* acceso in Blender (il pannello ha il pulsante *Consenti aggiornamenti*); si spegne in
*Preferences → Add-ons → Doodle Music → Aggiornamenti*.

Ogni zip contiene già tutto: gli strumenti registrati e le due librerie Python che servono per
le tastiere MIDI (`rtmidi2`) e per la Voce (`wasmtime`). Non serve installare altro e l'add-on
usa internet solo per aggiornarsi.

## Uso

1. Nel viewport 3D: **Shift+A → Doodle Music → Composizione Musicale**.
   Viene creata *Composizione Musicale 1*, il Grease Pencil su cui disegni (con la testina in
   cima), e sua figlia *Composizione Musicale 1 · Tavola*, un Grease Pencil a parte con
   tastiera, griglia ed etichette. Anche i testi (nomi dei tasti e delle corsie, nome della
   composizione sotto la tavola, fotogramma nel riquadro blu della testina) sono tratti della
   tavola, col font di Blender: si muovono e ruotano con la composizione e compaiono nei
   render. La tavola è bloccata e cliccandola selezioni la
   composizione: entrando in **Draw Mode** disegni sempre sulla composizione, mai sulla griglia.
   La composizione parte **vuota**: un livello con un solo strumento (Flauto). La vista
   passa a frontale, *Solid → Texture*; si resta in Object Mode (passa a **Draw Mode** per
   disegnare).
2. In *Proprietà → Dati oggetto → Musica → Livelli* c'è la lista dei livelli e dei gruppi,
   come quella dei livelli Grease Pencil (**+**, **nuovo gruppo**, **−**, **▾**, ↑ / ↓, doppio
   clic per rinominare). Ogni riga: icona, lucchetto, occhio, nome, **audio** (acceso/spento;
   si spegne e diventa grigio quando un altro livello è in *Solo*) e **cuffie** per il *Solo*
   (gli altri livelli tacciono e scendono al 10% di opacità). Un gruppo si apre e chiude come
   in Blender e il suo audio, Solo, occhio e lucchetto valgono per tutti i suoi livelli (le
   cuffie e l'occhio del gruppo e dei suoi livelli si accendono e spengono insieme). Occhio
   e lucchetto sono le prime icone a sinistra, allineate su ogni riga; l'icona di un gruppo
   ha il colore della sua clip nel Sequencer (e viceversa). ↑ / ↓ entrano ed escono dai
   gruppi. Il menu **▾** è come quello di Blender: duplica (con
   impostazioni e strumenti copiati), mostra tutti / nascondi gli altri, blocca / sblocca
   tutti, unisci sotto / unisci gruppo, nuovo gruppo, sposta nel gruppo, sciogli gruppo; la
   tavola (l'oggetto *· Tavola*) non viene mai toccata. Sotto la lista ci sono lettura, volume e gli strumenti del
   livello attivo: **+ Strumento** ne aggiunge altri (sintetizzati, percussioni, Campione,
   Libreria), **♪** accanto a uno strumento lo cambia (i tratti restano), il pulsante col nome
   lo rende quello con cui disegni.
3. Disegna. Appena stacchi la penna il suono viene rigenerato.
4. Premi **Spazio**: la testina rossa scorre e senti il disegno, in loop.
   Nella **Timeline** vedi la forma d'onda e i blocchetti delle note (vedi sotto).
5. Modifica in **Edit Mode** o **Sculpt Mode**: il suono si aggiorna. Box, lazo o clic su una
   copia di Array o Simmetria selezionano il tratto originale.
6. **Shift+D** duplica tutta la composizione: ogni copia è un nuovo "piano di lavoro"
   con le sue regole (strumenti, volumi, muti) e il suo suono.
7. **Ascolto** (pannello principale): *Tutte insieme*, *Solo l'attiva* oppure
   *Una dopo l'altra*.
8. In **Object Mode**, **S X** allunga o accorcia la composizione e **S Z** mostra più o
   meno ottave, senza deformare i tratti.

### Dove sono le impostazioni

| Dove | Cosa |
|---|---|
| Proprietà → **Dati oggetto** → Musica | stato, tavola e tempo, lettura, **livelli con i loro strumenti**, canone, canale del Sequencer, **un canale per livello** |
| Proprietà → **Materiale** → Strumento musicale | tipo di strumento, volume, campione, effetti dello strumento |
| Proprietà → **Output** → Musica | export WAV / MP3 / MIDI, **stem** (un file per livello), mix di tutta la scena |
| Proprietà → **Scena** → Musica | ascolto delle composizioni (canali, ordine, muto) |
| *File → Import / Export* | composizione da MIDI; composizione in WAV / MP3 / MIDI o stem; **progetto della web app (.json)** |
| **?** nell'intestazione dei pannelli | spiega quella parte (come il **?** della web app): c'è in ogni pannello principale e in Tavola e tempo, Scala e ritmo, Modificatori, Effetti, Mix, Sequencer e ascolto |
| Barra laterale **N → Musica** | versione compatta per quando disegni |
| Preferences dell'add-on | mappatura degli attributi (con preset), valori delle nuove composizioni, tastiera e controller MIDI |

### Suona mentre disegni

In Draw Mode senti il tratto mentre lo disegni, come nella web app: con le letture
Quantizzata, Legato e Gesto suona una nota ogni volta che la punta entra in un'altra riga
(nella scala scelta), con Ottica un suono tenuto segue la punta come un theremin, le
percussioni danno un colpo all'inizio. Lo spessore è il volume. Si spegne con il pulsante a
matita accanto a *Suona con la tastiera* o nelle Preferences.

### Dalla web app a Blender e ritorno

Lo stesso disegno passa dall'iPad a Blender e viceversa con il progetto `.json` della web app
(*Esporta → Progetto* o *File → Salva* nella web app):

- **Aprire in Blender**: *File → Import → Progetto Doodle Music web (.json)* (anche
  *Shift+A → Doodle Music → Composizione dalla web app…*). Diventa una nuova composizione con
  BPM, battute, ottave, scala, tonica e griglia del progetto; ogni livello mantiene nome,
  lettura (Q, QL, O, OL, G), volume (opacità del livello) e riverbero; ogni tratto mantiene
  strumento, spessore, opacità e **tempo del disegno** (per la lettura Gesto). I pennelli
  diventano attributi di Blender: *Pieno* → tratto riempito e ciclico, *Aerografo* →
  morbidezza (attacco lento), *Matita* → opacità più bassa (suono più scuro). I **suoni
  registrati** nella web app diventano strumenti *Campione* (impacchettati nel .blend), il
  **Beat** diventa un livello *Beat* con un colpo per ogni passo (swing e pattern A/B
  compresi). Un livello silenziato nella web app è muto in Blender (visibile, non suona).
- **Tornare sull'iPad**: *File → Export → Progetto Doodle Music web (.json)* o il pulsante
  *Web app (.json)* in *Proprietà → Output*, poi nella web app *File → Apri*. Gli
  strumenti Campione entrano nel file come suoni, e con loro tutti i disegni dei livelli, le
  sezioni da keyframe (una dopo l'altra, fino a 32 battute) e gli effetti con keyframe. Senza
  sezioni nell'app si vede e si sente solo il keyframe attivo all'inizio della scena.
- Le onde disegnate (sezione Onda) non esistono ancora in Blender: quei tratti suonano col
  piano elettrico (o lo strumento più vicino). Gli strumenti che l'add-on non ha ancora usano
  il più simile.

### Suonare con la tastiera

*Suona con la tastiera* (pannello N o Dati oggetto): **A W S E D F T G Y H U J K O L P ò à + ù**
sono le note (come i tasti di un pianoforte), **Z / X** cambiano ottava e **1-7** la scelgono, **R**
registra (conta una battuta, poi parte il play): ogni tasto tenuto diventa un tratto sul livello
attivo, dove l'hai suonato. **M** accende il metronomo, **Esc** esce. Sulla tavola ritmica le corsie
sono anche sul tastierino numerico: 1 è la prima. Conteggio e aggancio sono nelle Preferences.

Una **tastiera MIDI** collegata suona insieme alla tastiera del PC (velocity = volume, pedale
di sustain); la porta si sceglie nelle Preferences (vuoto = la prima trovata). Con le
sezioni da keyframe la nota registrata finisce nel disegno della sezione che sta suonando.

### Suonare dal vivo con un controller MIDI

Pannello N → Musica → **Controller MIDI** (anche nelle Preferences): *Ascolta il controller*
apre la porta e la tiene aperta finché non lo spegni. Accanto a ogni comando c'è un pulsante:
premilo, poi muovi una manopola o premi un pad del controller (MIDI learn).

| Gruppo | Comandi |
|---|---|
| Filtro | Cutoff, Risonanza, Mix (manopole: sono la X e la Y del pad XY), Tipo successivo |
| Effetti dal vivo | Ripetitore, Gate, Stop disco (tieni premuto il pad), Varispeed (manopola, al centro 0) |
| Livello | Volume, Eco, Riverbero, livello precedente / successivo |
| Trasporto | Play / Stop, Registra keyframe |

I comandi valgono per il livello attivo. Con **Registra** acceso (il pulsante della Timeline) e la
composizione in play, ogni movimento diventa keyframe da ritoccare nel Graph Editor; il suono
della ripresa arriva quando fermi il play. Le note e i pad non imparati suonano lo strumento
attivo (sulla tavola ritmica le corsie, da C2). La porta è la stessa di *Suona con la tastiera*:
le due cose vanno insieme.

### Suono nella Timeline

Nell'header della Timeline / Dope Sheet, accanto agli Overlay, c'è il pulsante con la
**nota musicale**: lo accende e lo spegne, la freccia apre le opzioni.

| Opzione | Scelte |
|---|---|
| Sorgente | **tutto** (predefinita: ogni strip audio del Sequencer su qualsiasi canale, gli Speaker e le composizioni con le loro note), composizione attiva, tutte le composizioni, una composizione, mix del Sequencer, un canale del Sequencer, Speaker |
| Forma d'onda | picchi, piena, contorno, inviluppo RMS, nessuna |
| Mostra | note (MIDI), flusso ottico (curve dei tratti in lettura ottica) |
| Aspetto | altezza, opacità, **colore audio** (il suono che non è una composizione) e **colore composizioni** |

Con *Tutto* vedi insieme l'audio "normale" (una voce, una base, la musica di un video) e
le composizioni, ognuno col suo colore: la strip di una composizione non viene contata due
volte. Si leggono anche i suoni impacchettati nel .blend.

Tutto si controlla dalla barra laterale **N → Musica**:

| Pannello | Cosa contiene |
|---|---|
| Doodle Music | *Auto* (aggiornamento automatico) con **solo livello attivo**, *Genera suono*, muto, tastiera, suona mentre disegni; stato e avvisi in una riga; **Ascolto** (insieme / solo l'attiva / una dopo l'altra) |
| Livelli | lista dei livelli e dei **gruppi** come in Grease Pencil (+, nuovo gruppo, −, ▾, ↑ / ↓): lucchetto, occhio, nome, **audio** on/off, **Solo** (cuffie: gli altri al 10%); sotto, i pulsanti **Strumento / Livello / Mixer** scelgono cosa mostrano i pannelli; **copia / incolla** le impostazioni del livello nell'intestazione |
| ↳ Strumenti | gli strumenti del livello attivo (colore, nome, ▾ cambia, **volume**, occhio, ×) e *Aggiungi strumento* |
| ↳ Strumento attivo, Effetti dello strumento | (Strumento) Categoria e Strumento, volume, campione; Eco, Riverbero, Lo-fi con la spunta |
| ↳ Mixer: Livello, Gruppo | (Mixer) volume, pan, volume clip, Solo e Muto del livello e del suo gruppo |
| ↳ Lettura e armonia | (Livello) lettura, glissando e unione dei tratti (letture legate), forme piene, **armonia** |
| ↳ Modificatori | **Array**, **Simmetria**, **Trasponi**, **Fade**, **Noise**: ognuno con la spunta nell'intestazione, come i modificatori di Blender |
| ↳ Effetti | in gruppi, ognuno con la spunta: **Spazio** (Eco, Riverbero), **Colore** (Lo-fi, Intonazione, Distorsione, Voce, Modulazione), **Filtro**, **Nuvole** (Grani, Freeze), **Ritmo** (Ripetitore, Gate / Tremolo, Stop disco, Varispeed, **Dal vivo** per suonarli e registrarli in keyframe), **Canone** |
| Esporta | **WAV**, **MP3**, **MIDI**, **stem** per livello |

### Come viene letto un tratto

Cinque letture per livello, con le stesse lettere della web app (come i metodi di
fusione di Procreate):

- **Q · Quantizzata**: il tratto cambia nota ogni volta che attraversa una riga.
  Le note vengono agganciate alla scala scelta e alla griglia ritmica (con swing).
- **QL · Quantizzata legata**: le note sono quelle della scala, ma il tratto è un'unica voce
  che scivola da una nota all'altra senza riattaccare (tempo di legato regolabile); anche
  i tratti vicini dello stesso strumento si legano tra loro.
- **O · Ottica**: alla McLaren, l'altezza segue la linea in modo continuo, con glissandi.
  Chitarra e campana tengono il suono (un tono morbido sotto il pizzico) e scivolano con
  la linea; le percussioni restano colpi.
- **OL · Ottica legata**: come Ottica, ma i tratti dello stesso strumento più vicini di
  *Unisci tratti entro* (1 battito di default) diventano una sola voce, che scivola
  nella pausa invece di riattaccare. Il MIDI conserva le note di ogni tratto.
- **G · Gesto (tempo del disegno)**: il ritmo è quello della mano. Il tratto parte dove inizia
  e dura quanto hai impiegato a disegnarlo: una linea verticale tracciata in fretta è una
  scala rapida, una lenta è un arpeggio lento. I tratti senza tempo di disegno (import MIDI,
  registrati) vengono letti come *Quantizzata*.
- **Armonia** (per livello): aggiunge voci che accompagnano le note disegnate, sempre nella
  scala della composizione: *Terza sopra*, *Sesta sotto*, *Accordo* (terza e quinta),
  *Quinta*, *Ottava sotto*. Le voci aggiunte suonano più piano e finiscono anche nel MIDI.
- **Cambi di tonalità** (*Scala e ritmo → Cambi di tonalità*): da una certa battuta il
  disegno cade su un'altra scala o su un accordo (*Accordo maggiore*, *minore*, *di
  settima*). *Giro di accordi* li crea in un colpo sulla tonica della composizione (Pop
  I–V–vi–IV, Canone, Jazz ii–V–I, Blues in 12 battute, Cadenza andalusa, Modulazioni per
  quinte). Valgono per le letture quantizzate, i cluster, l'armonia e il disegno dal vivo;
  i nomi dei cambi sono scritti in cima alla tavola.
- **Canone** (per livello): il livello si ripete in 2–4 voci che entrano dopo N battiti,
  ognuna trasposta di N semitoni rispetto alla precedente; in loop le voci rientrano
  dall'inizio, come in un canone a ruota.
- **Sezioni da keyframe** (*Tavola e tempo → Tempo*): ogni keyframe Grease Pencil apre una sezione
  (strofa, ritornello…) che ripete il suo disegno fino al keyframe successivo; l'ultima
  suona un loop. La testina riparte a ogni sezione e la scena dura quanto il brano.
- **Segui In/Out della scena** (*Tavola e tempo → Tempo*): la composizione dura da Start a End della
  scena; spostando In o Out tavola e suono si adattano, cambiando la *Durata* si sposta l'End.
- **Colore del livello**: il pallino nella lista dei livelli; la strip del livello nel
  Sequencer ha lo stesso colore.
- **Forma piena** (tratto riempito): *Cluster tonale* suona tutte le note della scala che
  copre; *Banda di rumore* è rumore filtrato tra il bordo inferiore e superiore della forma
  (come il sintetizzatore ANS).
- Un punto (un tocco) è una nota breve; le percussioni suonano sempre un colpo solo.
- Un tratto che torna indietro nel tempo (semicerchio, cerchio, zig-zag) suona in ogni sua
  parte, come sotto un lettore ottico: un semicerchio sono due voci.

### Modificatori ed effetti del livello

Sotto la lista dei livelli, la tendina **Modificatori** ha gli stessi modificatori non
distruttivi della web app, uno per tipo e per livello: *Array* (ripete il tratto ogni tot
battiti, anche salendo di grado o di semitoni, e può riempire il loop), *Simmetria*
(retrogrado nel tempo, inversione in altezza), *Trasponi*, *Fade* (entrata, uscita o entrambi,
su ogni tratto o su tutto il loop) e *Noise* (piccole imperfezioni di altezza, volume e tempo).
I tratti disegnati non cambiano: cambia solo quello che si sente, export e MIDI compresi.
Lavorano dall'alto in basso, nell'ordine delle tendine. La tendina **Effetti** ha *Eco*,
*Riverbero*, *Lo-fi* e *Canone* del livello. Ogni tendina ha la spunta nell'intestazione.

Gli **effetti performance**, come il pad DJ di GarageBand o Beat Repeat di Ableton, seguono
il BPM: *Ripetitore* (ripete il frammento sotto la testina, da 1/2 a 1/32 di battito),
*Gate / Tremolo* (volume a scatti, ondeggiante, o la "pompa" di un sidechain), *Stop disco*
(il disco frena fino a fermarsi, a ogni ciclo o dove lo animi) e *Varispeed* (altezza e tempo
insieme, come un giradischi). Le loro quantità si possono animare: con il pulsante di
registrazione (auto-keying) della Timeline acceso, ogni modifica diventa un keyframe, da
ritoccare poi nel Graph Editor. **Dal vivo** fa partire la riproduzione: tieni premuti
1 Ripetitore, 2 Gate, 3 Stop disco, 4 Varispeed (muovendo il mouse a destra o a sinistra);
quello che suoni diventa keyframe ed Esc finisce. Il suono è ricalcolato alla fine della
ripresa, non in tempo reale.
**Copia / Incolla** (icone nell'intestazione *Livelli*, o nel menu ▾) portano lettura,
armonia, modificatori ed effetti su un altro livello o su tutti.

### Suono finito

Attivo di default (*Mix → Suono finito*, la spunta nell'intestazione). Sul mix della composizione passano, come nella
web app: una sala comune (*Ambiente*, regolabile), un taglio dei bassi inudibili, un
compressore morbido che lega i livelli, una saturazione dolce e un limiter a −1 dB. Così il
disegno suona pieno e rotondo e non distorce mai, anche con tanti tratti spessi insieme; le
code e il compressore rientrano dall'inizio del loop, senza giunture. Spento, resta solo il
controllo dei picchi di prima.

*Ambiente del riverbero* (sotto *Ambiente*) sceglie, come nella web app, la sala di tutti i
riverberi della composizione: **Sala** (il riverbero sintetico, con *Ampiezza stanza*),
Stanza, Auditorium o Chiesa, risposte all'impulso registrate del database di HybridReverb2
(Ruhr-Universität Bochum, CC BY-SA 4.0). Vale per il riverbero dei livelli, degli strumenti e
per l'ambiente comune, e si salva nei progetti della web app.

### Strumenti

L'add-on ha tutti i 148 strumenti della web app, più i suoi sintetizzati. *+ Strumento* (e la
freccia accanto a uno strumento, per cambiarlo) li mostra in tre colonne: *Melodici* (tastiere,
percussioni intonate | archi, chitarre e corde pizzicate | legni, ottoni | medievali e antichi |
voci e pad, synth), *Percussioni* (batterie | tamburi, metalli, legni e blocchi, fruscii e
sfregamenti, oggetti) e *Suoni tuoi* (Campione, Libreria), con una linea tra le famiglie
vicine. Ogni famiglia è un sottomenu diviso in **gruppi di strumenti simili**, ognuno col suo
titolo e una linea tra un gruppo e l'altro: negli *Archi* per esempio *Orchestra d'archi*,
*Violino*, *Viola*, *Violoncello*, *Contrabbasso*. In ogni gruppo vengono prima i registrati e poi
i sintetizzati dello stesso tipo (*Flauto* e *Flauto (synth)* stanno insieme). Anche la finestra
delle percussioni della tavola ritmica divide ogni colonna in gruppi con una linea. Ogni strumento ha un'icona
minimale a due toni nello stile di Blender, la stessa nella lista dei livelli, nei menu e nel menu
*Strumento* della scheda Materiale.

**Registrati** (gli stessi file della web app, dentro lo zip dell'add-on, tutti CC0 tranne il piano
Rhodes, CC BY 4.0): dal VS
Chamber Orchestra Community Edition, dalla Versilian Community Sample Library, da Big Rusty
Drums, Shinyguitar ed Emilyguitar di Karoryfer, da Cithara Barbarica e da ganjo. Tastiere
(Pianoforte, Pianoforte a coda, Clavicembalo, Organo a canne), percussioni intonate (Marimba,
Vibrafono, Xilofono, Glockenspiel, Campane tubolari, Kalimba), archi (Archi, tremolo,
pizzicato; Violino e Violoncello, anche staccato e pizzicato), Arpa, legni (Flauto, Flauto
dolce, Ocarina, Clarinetto, Oboe, Fagotto, Sassofono, Armonica), ottoni (Tromba, Trombone,
Corno, Tuba) e 37 percussioni registrate (membrane, metalli, legni e blocchi, fruscii e
sfregamenti, oggetti). Dalla 0.3.0 anche: archi (Violini in sezione, Violino tremolo, Viola
anche staccato e pizzicato, Contrabbasso anche pizzicato), ottoni (Sezione di ottoni, Tromba con
sordina e staccato, Corno con sordina, Trombone staccato), chitarre (acustica, elettrica, jazz),
Banjo, Dulcimer, Arpa celtica, Đàn tranh (anche tremolo), medievali e antichi (Lira medievale,
Salterio pizzicato e ad arco, Flauto dolce soprano, tenore e basso, Organo rinascimentale),
percussioni intonate (Balafon, Campanelli a mano, Mbira, Timpani) e altre dieci percussioni
(Battimani veri, Woodblock, Frusta, Vibraslap, Flessatono, Cimbali a dita, Mark tree,
Campanaccio vero, Tamburo medievale, Ocean drum).
Suonano la nota registrata più vicina, riaccordata sulla linea; quelli
tenuti (archi, fiati, organo a canne) ripetono la parte centrale con dissolvenze quando la
nota dura più della registrazione. Le percussioni registrate sono un colpo intero; quelle
sfregate o rullate (Güiro, Raganella, Tamburello rullato…) durano quanto il tratto. I file si
leggono la prima volta che lo strumento suona. Le chitarre, il banjo, il dulcimer e la lira
**ripetono il pizzico** quando la nota è lunga: una pennata a ogni ottavo, a tempo col brano
(in giù forte, in su un po' più piano), la corda smorzata sotto la pennata nuova.

**Sintetizzati** — Melodici: Piano elettrico (FM), Organo, Flauto (synth), Marimba (synth),
Campana (FM), Chitarra (Karplus-Strong), Archi (synth), Coro, Pad, Ottoni, Synth, 8-bit,
Ocarina (synth), Basso, e i medievali Ghironda (con i bordoni all'ottava e alla quinta),
Cornamusa e Bombarda.
Percussioni: Percussioni (generiche, dipendono dalla riga), Cassa, Cassa 808, Rullante,
Battimani, Schiocco di dita, Charleston, Charleston aperto, Tom (intonato sulla riga), Rimshot,
Shaker, Piatto, Campanaccio: modellati sulle drum machine analogiche (il battimani sono più mani
non proprio insieme con la coda della stanza, hi-hat e piatti sono le sei onde quadre metalliche).
**Campione**: qualsiasi suono di Blender (*Carica suono…* o un suono del Sequencer),
intonato sulla nota base. **Libreria**: un SoundFont (`.sf2`) o uno strumento SFZ (`.sfz`),
con scelta del preset; librerie libere: GeneralUser GS, FluidR3 (SF2), Versilian VCSL (SFZ,
CC0) — vedi [RESEARCH.md](RESEARCH.md). Ogni strumento ha anche i suoi effetti (scheda Materiale). Nel MIDI le percussioni usano
le note General MIDI della batteria.

### La Voce (Chimera)

**Shift+A → Doodle Music → Composizione Voce** crea una tavola con lo strumento **Voce**:
una voce umana simulata da [Chimera](https://github.com/jamesondh/chimera-vocal-synth)
(polmoni, corde vocali, gola, bocca e naso, senza campioni). La Voce si può anche aggiungere
a qualsiasi composizione con *+ Strumento → Voci e pad*.

- Nel pannello **Voce** del livello si scrive il **Testo**: ogni tratto è una nota e canta una
  sillaba, da sinistra a destra (`can-ta-re` o `cantare`, è lo stesso). Un trattino da solo
  (`ca - sa`) tiene la vocale su un'altra nota; le note in più cantano "la".
- **Canto** o **Parlato**: nel Parlato ogni tratto dice la frase successiva, alla sua altezza
  e nella sua durata.
- **Lingua**: italiano (lettore dell'add-on), inglese, turco, finlandese o IPA; coreano,
  giapponese (kana) e russo si riconoscono dalla scrittura.
- **Donna** e **Bambino** cambiano il corpo della voce con continuità; **Vibrato** sulle note
  tenute. Lo spessore del tratto è il volume.
- Una voce è una gola sola: nello stesso livello la nota che parte taglia quella prima. Per un
  coro, più livelli.

Il motore è il file WebAssembly di Chimera (`chimera/chimera.wasm`, MIT), eseguito con la wheel
`wasmtime`: circa 2,5 volte più veloce del tempo reale per livello. Il disegno dal vivo e la
tastiera usano il Coro; senza `wasmtime` la Voce suona come il Coro. Nella web app per ora la
Voce è il Coro. `python tools/build_chimera.py` ricompila il motore.

### Preferences dell'add-on

| Voce | Opzioni (default in grassetto) |
|---|---|
| Nomi delle note | **C D E F G A B**, Do Re Mi Fa Sol La Si |
| Suona mentre disegni | **sì** (anche dal pulsante a matita accanto a *Suona con la tastiera*) |
| Riprendi il play dopo Ctrl+Z | **sì** |
| Spessore | **Volume**, Volume + Vibrato, Volume + vibrato premendo, Vibrato, Brillantezza, Nessuno |
| Opacità | **Brillantezza**, Volume, Nessuno |
| Vertex color | **Nessuno**, Pan stereo (rosso = sinistra, blu = destra), Brillantezza, Strumento |
| Morbidezza | **Attacco**, Nessuno |
| Luci della tastiera | **sì** (solo Windows, con le Lenovo Legion 2022-2024 con una luce per tasto): i tasti delle scorciatoie dell'editor sotto il mouse, un colore per tipo di comando |

**Preset**: *Classico* (quello sopra), *Espressivo* (jitter = vibrato, colore = pan),
*McLaren* (spessore e opacità = volume, colore chiaro = brillante), *Pittore* (colore =
strumento, premere = vibrato), *Pulito* (ogni tratto suona uguale).

*Volume + Vibrato* separa lo spessore in due: l'andamento lento è il volume,
l'irregolarità veloce (per esempio il jitter del pennello Ink) diventa vibrato.
*Volume + vibrato premendo* invece mette vibrato dove il tratto si allarga rispetto al suo
spessore abituale: premendo di più la penna a fine nota la fai vibrare.

**Colore → strumento** (Vertex color = *Strumento*, o il pulsante a tavolozza accanto ad
*Aggiungi strumento*): un tratto dipinto col vertex color suona lo strumento del livello col
colore più vicino. Il pulsante mette il pennello in modalità vertex color e crea la palette
*Doodle Music · Strumenti* con i colori degli strumenti del livello: in Draw Mode scegli il
colore e disegni con quello strumento senza cambiare materiale. I tratti non dipinti suonano col
loro materiale.

Lo spessore è un volume **assoluto**, uguale alla web app: un tratto largo 0,8 righe suona al
massimo, uno più sottile più piano. Non dipende dagli altri tratti: un tratto spesso in un
livello non abbassa gli altri strumenti.

## Doodle dal vivo

Con Blender e Doodle (`Doodle.exe` o la pagina nel browser) aperti sullo stesso computer, la stessa composizione
resta uguale nei due programmi mentre la modifichi, in un verso e nell'altro.

1. In Blender, pannello **Doodle Music**: accendi **Doodle dal vivo**.
2. In Doodle: File › **Blender dal vivo…**, accendi l'interruttore, poi **Porta questo progetto in Blender**. Per il
   verso contrario, lì sotto trovi le composizioni aperte in Blender.

Un browser la prima volta può chiedere il permesso di raggiungere questo computer. Il collegamento resta nel .blend:
se modifichi da una parte sola con l'altra chiusa, le modifiche si uniscono quando si ritrovano. Dall'iPad non si può.
Nel codice: `live_merge.py` (che cosa è cambiato), `live_apply.py` (lo scrive sulla composizione), `live_server.py` (la
porta, solo 127.0.0.1 e solo per la pagina di Doodle) e `live.py`; nella pagina, «Blender dal vivo» in `web/app.html`.

## Web app per iPad (senza App Store)

La stessa idea gira anche nel browser, pensata per iPad e Apple Pencil: sezioni **Disegna**,
**Beat** (step sequencer con pattern A e B), **MIDI** (piano roll, tastiera sul vetro, import
.mid), **Onda** (disegni la forma d'onda di uno strumento) ed **Esporta** (WAV + MIDI in .zip,
PNG, progetto .json).

Per installarla come app sulla schermata Home, che funziona anche offline:

1. Su GitHub: *Settings → Pages → Build and deployment → Deploy from a branch*, scegli il
   branch con questa cartella `docs/` (oggi `claude/v0.0.1-prototype`, `main` dopo il merge)
   e la cartella **/docs**, poi *Save*.
2. Dopo un minuto apri in **Safari** sull'iPad
   `https://cre-pan.github.io/Grease-Pencil-to-Music/app/`.
3. *Condividi → Aggiungi alla schermata Home* (anche da Chrome per iPad: Condividi nella barra
   degli indirizzi → Aggiungi alla schermata Home). Si apre a tutto schermo e funziona anche
   senza connessione; i disegni restano salvati nell'app. Per esportare usa il foglio di
   condivisione → *Salva su File*.

**Progetti**: tutte le composizioni restano sul dispositivo in una galleria con le anteprime e le
cartelle (il tasto accanto a *File*, o *File → Progetti…*). Tieni premuto un progetto per il menu
o trascinalo su una cartella per spostarlo. Restano solo su quel dispositivo: per una copia di
sicurezza o per passarle a Blender usa *Esporta* (file `.json`).

**Aggiornamenti**: quando il branch di GitHub Pages cambia, l'app installata scarica la nuova
versione la prima volta che la apri con la connessione e, nella Libreria, mostra il popup
*Update* con la versione di prima e quella nuova: *Update Now* la apre, *Remind Me Later* lo
richiede dopo qualche ora. I disegni restano. Il numero sta in `web/version.json` e sale da solo
con `tools/build_web.py` quando la pagina cambia. Il link di GitHub Pages è pubblico: chi lo ha può usare l'app,
ognuno con i propri disegni sul proprio dispositivo.

Il sorgente è `web/app.html`; `python tools/build_web.py` rigenera `docs/app/` (pagina,
manifest, icone e service worker).

**Lingue**: italiano, inglese, francese, spagnolo, cinese (semplificato) e russo, da
*Impostazioni → Interfaccia → Lingua*. Al primo avvio l'app sceglie la lingua dell'iPad. Le
frasi sono scritte in italiano nel sorgente: `python tools/i18n_extract.py` le raccoglie in
`web/i18n/source.json`, le traduzioni stanno in `web/i18n/<lingua>.json` e
`python tools/build_i18n.py` le inserisce in `web/app.html` (poi `tools/build_web.py`).
Per aggiungere una lingua basta un nuovo file `.json` con le stesse chiavi.

**Icona personalizzata**: `web/icon-template.png` (e `.svg`) è una griglia di costruzione a
sezione aurea, nello stile della griglia delle icone Apple, con in rosso la maschera
arrotondata che applica iPadOS. Disegna il logo su una tela quadrata 1024 o 2048 px con il
template come livello in alto, esporta un PNG quadrato senza angoli arrotondati come
`web/icon.png` e rilancia `tools/build_web.py`. I template ufficiali sono negli
[Apple Design Resources](https://developer.apple.com/design/resources/).

### Pennelli

Tocca il pennello (in alto a destra) quando è già attivo per aprire la libreria. Ogni pennello
cambia anche il suono.

| Pennello | Aspetto | Suono |
|---|---|---|
| Liscio | segue la pressione | lo spessore è il volume |
| Inchiostro ruvido | rumore su posizione e spessore, come *Ink Rough* di Blender (slider Ruvidezza) | vibrato e tremolo irregolari |
| Matita | grana di grafite, sottile | più scuro |
| Pennarello | spessore costante, punta piatta | volume fermo |
| Aerografo | bordi sfumati | attacco lento |
| Puntini | un punto a ogni passo della griglia | arpeggio di note brevi |
| Pieno | chiude la forma da solo e la riempie | cluster: tutte le note coperte |

**Gomma**: tocca la gomma già attiva per scegliere *Tratto intero*, *Punti* (cancella solo dove
passi e divide il tratto) o *Fino agli incroci* (toglie il pezzo tra i due incroci più vicini
con altri tratti, come in Blender), e la dimensione.

**Lazo** (icona tratteggiata, tasto S): disegna un giro sopra i tratti del livello attivo: viene
preso ogni tratto che ha almeno un punto dentro. Trascinali (si agganciano alla griglia e ai
semitoni), poi Duplica, Strumento attuale, Elimina o Fine.

**Live** (icona registra, tasto R): appoggia la Pencil sulla tavola e il tempo scorre da solo
con il play; muovi la Pencil solo in alto e in basso per la nota, premi di più per suonare più
forte, alzala per una pausa. Ogni giro del loop diventa un nuovo tratto.

**In alto**: a sinistra il logo (nero o bianco col tema; toccalo per le informazioni sul
progetto), il menu **File** (Nuova, Apri, Salva, immagini e video, sfondo e Rimuovi lo sfondo,
**Preferenze…** anche con ⌘,, esempio) e il nome (toccalo per rinominare); a parte il **?**, che spiega
ogni cosa della schermata in cui sei. A destra tre isole: strumenti, **Livelli** e il colore
(lo strumento). Se manca spazio le sezioni mostrano solo le icone e le isole si mettono in
colonna.

**Livelli**: tieni premuto un livello per *Duplica*, *Unisci sotto*, *Cancella* (toglie i
tratti, il livello resta) ed *Elimina livello*, in un menu vicino al dito; tienilo e
trascinalo per spostarlo. Con un solo livello, scorrere a sinistra lo cancella.

**Gesti uguali ovunque** per i pulsanti acceso/spento (M del beat, altoparlante e occhio dei
livelli): tocco = solo quello; tieni premuto = solo quello acceso, gli altri spenti (di nuovo:
tutti accesi); trascina in verticale = tutti quelli che tocchi come il primo. Tenere premuto
un livello, un tuo suono o un'onda apre il suo menu vicino al dito.

**Immagini e video**: *⋯ → Importa immagine o video…* li apre in finestre mobili sopra la
tavola (anche più di una); il video segue play, stop e ogni giro del loop. Si spostano dalla
barra e si ridimensionano dall'angolo; l'audio del video è spento finché non lo accendi; dove
il browser lo permette c'è anche il picture in picture di sistema. Il pulsante con
l'immagine (o *⋯ → Sfondo della tavola…*) mette il file **dietro i tratti**, per ricalcarlo:
opacità e adattamento in *Impostazioni → Tavola*.

**Esporta**: Audio e MIDI (.zip, WAV, MIDI, tracce separate), **Video** della tavola con la
linea del tempo che scorre e la musica (MP4 su iPad, 720p o 1080p, registrato in tempo reale):
formato **Tavola, 16:9, 1:1 o 9:16** (per YouTube, post e storie), inquadratura **Tutta la
tavola** o **Segue il tempo** (la tavola scorre sotto il cursore come uno spartito, i loop uno
dopo l'altro, la tastiera resta a sinistra; compare solo dove la tavola intera sarebbe troppo
piccola), **pallini sul cursore** dove la linea del tempo legge il disegno (col colore dello
strumento, e un anello che si apre dove comincia un tratto), **titolo e avanzamento**;
un'anteprima mostra il fotogramma prima di registrare. Gli stessi pallini (e gli anelli)
compaiono sulla tavola ogni volta che suona.
**Immagine** PNG (con la tavola o trasparente, livelli insieme o un PNG per livello in un
.zip, 1×–3×), Progetto (.json). Dopo un'eliminazione il messaggio in basso ha **Annulla**.

**MIDI**: in alto a destra *Seleziona* (fai un giro sulle note e trascinale: si spostano i
tratti da cui vengono), *Registra* e **↻ Ricarica l'audio** (se non senti più niente), più
Livelli e strumento.

**Impostazioni** (icona con i cursori): un pannello grande con le categorie Tavola, Pennello e
Pencil (sensibilità della pressione con la curva, spessore minimo, *Solo Pencil*), Audio,
Interfaccia (tema, nomi delle note, sezioni come icone) e Info con le scorciatoie.

**Solo Pencil**: in automatico, appena usi la Pencil le dita non disegnano più: scorrono il
Beat, ingrandiscono la tavola e fanno i gesti.

**Beat**: l'interruttore accanto al titolo accende o spegne il beat; i template sono nel menu
≡ a destra. *Griglia | Pad*: in Pad suoni la batteria dal vivo su otto pad colorati (anche con
i tasti A S D F G H J K) e con *Registra nel pattern* i colpi entrano nel passo più vicino
mentre il loop gira. Con *Pattern A e B* acceso ogni traccia ha due pattern: *Modifica A | B* sceglie
quale modifichi (il pallino verde dice quale sta suonando), *Copia A in B* parte da una copia,
la *Sequenza* dice quale suona in ogni battuta (tocca: A → B → pausa). I template mettono in
B una variazione con un fill e suonano A A A B.

**Onda**: disegni un ciclo del suono, come la colonna sonora ottica di Norman McLaren. Il
bordo sopra della forma è il canale sinistro, quello sotto il destro; il riempimento tra i
due è il suono. *Tratto* disegna un bordo (sopra o sotto, l'altro è lo specchio), *Pieno*
chiude ogni linea in una forma che dà entrambi i bordi; passando dall'uno all'altro il disegno
resta. *Simmetrico* fa sentire lo stesso suono nelle due orecchie; il **?** in alto spiega i passi;
due dita annullano, tre ripetono. *Disegna con questa onda* la usa come strumento; le onde sono anche in *Strumento →
Onde disegnate* ed entrano nel progetto .json.

### Modificatori (come in Blender)

In *Livelli*, toccando il livello attivo si apre la sua pila di **Modificatori**; sotto
l'elenco dei livelli c'è quella di *Modificatori del file*, che vale per ogni livello (dopo i
suoi). Non sono distruttivi: cambiano come vedi e senti i tratti (tavola, suono, MIDI, video,
miniature) senza toccarli, e funzionano **dal vivo anche mentre disegni**, compreso il suono
che senti sotto la Pencil. Ognuno si accende e spegne con l'interruttore; dal menu **⋯** lo
sposti nella pila, lo duplichi, lo elimini o lo **Applichi** (diventa parte dei tratti).

| Modificatore | Cosa fa |
|---|---|
| **Fade** | lo spessore (cioè il volume) parte sottile e/o finisce sottile: *In*, *Out*, *In e out*; su *Ogni tratto* o su *Tutto il brano* (un crescendo); *Lunghezza* e *Minimo* |
| **Array** | ripete il tratto *Ogni* tot battiti (mostra anche i secondi), *Copie* o *Ripeti fino alla fine*; *Altezza* sale o scende a ogni copia in gradi della scala (le scale) o in semitoni; *Eco* fa ogni copia più sottile. Con *Ogni* a 0 le copie suonano insieme (accordi) |
| **Simmetria** | specchia nel *Tempo* (retrogrado) e/o in *Altezza* (inversione) attorno a due centri regolabili, mostrati sulla tavola come linee tratteggiate; *Tieni l'originale* |
| **Trasponi** | sposta in gradi della scala o in semitoni |
| **Umanizza** | piccole imperfezioni di tempo, altezza e spessore; *Altro caso* cambia il sorteggio |

L'ordine conta, come in Blender: un *Umanizza* dopo un *Array* rende ogni copia diversa. Le
copie non si selezionano col lazo (si sposta il tratto disegnato e le copie lo seguono). I
modificatori sono salvati nel progetto .json; l'import in Blender per ora legge i tratti
disegnati, senza modificatori (*Applica* prima di esportare per portarli in Blender).

### Gesti della web app

| Gesto | Azione |
|---|---|
| Tocco con due / tre / quattro dita | annulla / ripeti / play-stop |
| Pinch, due dita che trascinano | ingrandisci, sposta la tavola |
| Tieni premuto su un tratto | contagocce: strumento e opacità |
| Tocco sui numeri di battuta | da dove parte il play |
| Livello: scorri a sinistra / a destra | elimina / seleziona più livelli |
| Livello: tieni premuto e trascina | cambia l'ordine |
| Occhio o altoparlante tenuti premuti | solo quel livello visibile / udibile |
| Nome di una traccia del beat tenuto premuto | volume e intonazione |
| Pennello o gomma già attivi, tocco | libreria dei pennelli / modi della gomma |
| Livello, suono o onda tenuti premuti | menu vicino al dito |
| M / altoparlante / occhio: tocco · tieni · trascina | solo questo · solo questo acceso · tutti come il primo |
| Lazo: cerchia, poi trascina | sposta i tratti scelti |
| Apple Pencil: squeeze / doppio tocco | play-pausa / pennello ↔ gomma (solo dentro un'app che li inoltra: Safari non li passa alle pagine web, vedi sotto) |

**Squeeze e doppio tocco della Pencil**: iPadOS li dà solo alle app native (UIPencilInteraction),
non alle pagine web né alle PWA. La web app è pronta: un guscio nativo (WKWebView) che li riceve
chiama `window.doodlePencil("squeeze")` o `window.doodlePencil("doubleTap")`, oppure manda alla
pagina il messaggio `{ doodlePencil: "squeeze" }`.

## Limiti noti (0.0.x)

- Senza *Sezioni da keyframe* viene letto solo il keyframe attivo all'inizio della scena.
- Le librerie SF2/SFZ usano un campione per tasto (niente strati di velocity né inviluppi
  del SoundFont).
- Con *Modificatori di Blender* vengono letti i tratti del frame corrente.
- Gli effetti visivi (shader effects) non cambiano il suono.
- La Chitarra non fa glissandi in modalità ottica.

## Sviluppo

I test usano Blender come modulo Python (`bpy` da PyPI):

```bash
python -m venv .venv
.venv/bin/pip install bpy==5.3.0 pytest wasmtime
.venv/bin/python -m pytest
python tools/build_zip.py          # -> dist/: uno zip per sistema (Windows, macOS arm64 e x64, Linux)
```

Gli stessi test girano anche dentro un Blender vero (scaricato da blender.org, in background e
con le impostazioni di fabbrica in una cartella temporanea): così si provano le versioni supportate,
5.2 LTS e 5.3.

```bash
.venv/bin/python tools/blender_tests.py ~/blender-5.2.5-linux-x64/blender -q
.venv/bin/python tools/blender_tests.py ~/blender-5.3.0-linux-x64/blender -q
.venv/bin/python tools/blender_tests.py ~/blender-5.3.0-linux-x64/blender tests/bench_scale.py -s -q  # scene grandi
```

Vedi [DESIGN.md](DESIGN.md) per decisioni e roadmap, [RESEARCH.md](RESEARCH.md) per le fonti, [CHANGELOG.md](CHANGELOG.md) per le versioni.

### Aggiornamenti dell'add-on

A ogni modifica dell'add-on su `main` il workflow *Blender add-on* prova i test e pubblica i quattro zip, con
`addon.json`, nella release
[blender-addon](https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/tag/blender-addon). Gli add-on
installati la controllano all'apertura di Blender e ogni 6 ore, scaricano in sottofondo la versione più recente e la
installano alla riapertura (`grease_pencil_to_music/updater.py`). Vale la data del commit, non `version`. Gli zip per
extensions.blender.org si fanno con `--store`, senza aggiornamento automatico: lì ci pensa il sito.

### Pubblicare una versione

1. Aggiorna `version` in `grease_pencil_to_music/blender_manifest.toml` e il [CHANGELOG](CHANGELOG.md).
2. Crea e invia un tag `v<versione>` (per esempio `git tag v0.1.0 && git push origin v0.1.0`).
   Il workflow *Release* costruisce i quattro zip, li controlla col validatore di Blender e
   prepara una **bozza** di release su GitHub con gli zip allegati: la pubblichi tu.
3. Su [extensions.blender.org](https://extensions.blender.org) carica gli stessi quattro zip
   (uno per sistema) nella stessa versione. Testo e immagini per la pagina sono in
   [docs/extensions-listing.md](docs/extensions-listing.md).

## In English

**Doodle Music** is an add-on for Blender 5.3 (and 5.2 LTS) that turns Grease Pencil drawings into music, in
the spirit of Norman McLaren's and Daphne Oram's *drawn sound*. Draw on a board: X is time,
height is pitch, the material is the instrument, and thickness, opacity and colour shape the
sound. Hear strokes while you draw them, play them with a MIDI keyboard, add per-layer
effects, and export WAV, MP3 or MIDI. Download the zip for your system from
[Releases](https://github.com/Cre-Pan/Grease-Pencil-to-Music/releases/latest) and install it
with *Edit → Preferences → Get Extensions → ▾ → Install from Disk…*. The interface is in
Italian for now. A browser version runs at
[cre-pan.github.io/Grease-Pencil-to-Music](https://cre-pan.github.io/Grease-Pencil-to-Music/).

## Licenza

GPL-3.0-or-later. La voce dello strumento Voce è
[Chimera](https://github.com/jamesondh/chimera-vocal-synth) di Jameson Hodge (MIT), con il
dizionario di pronuncia CMU (licenza BSD); vedi `grease_pencil_to_music/chimera/`. La wheel
[wasmtime](https://github.com/bytecodealliance/wasmtime-py) è Apache-2.0.
La visualizzazione nella Timeline si ispira a
[Timeline Audio Visualizer](https://github.com/OwOpq/timeline-audio-visualizer) (GPL-3.0).

Gli strumenti campionati e le percussioni registrate della web app
vengono da [VS Chamber Orchestra: Community Edition](https://github.com/sgossner/VSCO-2-CE)
di Versilian Studios (Sam Gossner, Simon Dalzell; pianoforte verticale di Simon Dalzell, Ivy
Audio), in pubblico dominio (CC0 1.0); `tools/build_samples.py` li converte in
`docs/app/samples/`. La batteria acustica (con le bacchette e con le spazzole jazz) viene da
[Big Rusty Drums](https://github.com/sfzinstruments/karoryfer.big-rusty-drums) di Karoryfer
Samples, anch'essa in pubblico dominio (CC0 1.0); la converte `tools/build_drums.py`. Gli
strumenti aggiunti nella 0.3.0 vengono dalle stesse due librerie Versilian e da
[Shinyguitar](https://github.com/sfzinstruments/karoryfer.shinyguitar) ed
[Emilyguitar](https://github.com/sfzinstruments/karoryfer.emilyguitar) di Karoryfer Samples,
[Cithara Barbarica](https://github.com/sfzinstruments/cithara-barbarica) (lira medievale) e
[ganjo](https://github.com/sfzinstruments/ganjo) di itsclipping (banjo), tutte in pubblico
dominio (CC0 1.0); le converte `tools/build_more_samples.py`, che accorda anche ogni nota.
Le batterie jazz, rock, funk e lo-fi e gli altri strumenti di gennaio 2027 li fa
`tools/build_kits.py` da [Virtuosity Drums](https://github.com/sfzinstruments/virtuosity_drums),
Swirly Drums, Gogodze Phu Vol II e altre librerie di Karoryfer Samples e di Versilian Studios
(CC0 1.0); i suoni 808 e 909, i synth e gli effetti da cinema sono sintetizzati dallo stesso
script. Il piano Rhodes viene da
[jRhodes3](https://github.com/sfzinstruments/jlearman.jRhodes3d) di Jeff Learman
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), accorciato e livellato. L'elenco
completo è in `docs/app/samples/LICENSE.txt`.
