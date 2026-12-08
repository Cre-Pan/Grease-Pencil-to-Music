# SPDX-License-Identifier: GPL-3.0-or-later
"""The "?" buttons: what each part does, like the web app's help.

The panels stay free of fixed explanations (as in the web app): hovering a
control shows its tooltip, the "?" in a panel header opens the whole story.
Written in Markdown and shown with ``UILayout.label_markdown`` (Blender 5.3; plain
wrapped labels on 5.2, see ``compat``).
"""

import bpy

from . import compat

HELP = {
    "MAIN": """\
## Doodle Music

Disegna sulla tavola e ascolta: **X è il tempo**, **Z è l'altezza** (una riga per
semitono), il **materiale è lo strumento**.

- *Shift+A → Doodle Music* crea una composizione (anche da un file MIDI).
- Disegna in **Draw Mode**: ogni tratto rigenera il suono e lo mette nel Sequencer.
- **Spessore** = volume, **opacità** = brillantezza, **morbidezza** = attacco
  (si cambia nelle Preferences dell'add-on).
- Un livello nascosto non si vede e non si sente.
- *Suona con la tastiera*: la tastiera del PC o una tastiera MIDI suonano lo
  strumento attivo; **R** registra mentre la scena è in play.

Altre impostazioni in *Proprietà → Dati oggetto* (tavola, lettura, livelli) e
*Materiale* (strumento, campione, effetti).

**Con la web app**: *File → Importa / Esporta → Progetto Doodle Music web (.json)*
porta lo stesso disegno tra l'iPad e Blender.
""",
    "TABLE": """\
## Il tavolo delle composizioni

Le composizioni stanno nella lista come i livelli: **in alto la più alta nel
Video Sequencer**. Nel Sequencer ogni composizione è **una meta-clip** su un solo
canale, con dentro una clip per livello: *Tab* per entrarci. Quello che cambi
sulle clip torna sui livelli: muto, volume, pan, colore e ordine (spostando una clip
su un altro canale). Spostando la meta più avanti la composizione parte dopo. Una nuova composizione è un nuovo livello: va sopra le altre,
sul tavolo e nella timeline, e salta i canali dove c'è già una clip (anche un
video aggiunto dopo la fa salire).

- **Occhio** e **lucchetto** valgono per la composizione e la sua tavola.
- **Su / giù** scambiano i canali con la vicina.
- **Riordina** impila tutte le tavole, la più bassa resta dov'è.

**Maniglie** (solo in Object Mode, con i Gizmo del viewport accesi; si trascinano):

- a **destra**: la durata (libera, *Ctrl* sulle battute); tavola e meta-clip la seguono;
- il **riquadro** con il fotogramma in cima alla testina: sposta il cursore della timeline (*Ctrl*: sulle battute);
- **sopra e sotto la tastiera**: mostrano o nascondono un tasto alla volta (*Ctrl*: un'ottava).

Un clic seleziona una maniglia, **G** la sposta con il mouse (clic conferma, Esc annulla).
  Il disegno non si sposta e suona le stesse note.
""",
    "VOICE": """\
## La Voce

Lo strumento **Voce** canta con una voce umana simulata da
[Chimera](https://github.com/jamesondh/chimera-vocal-synth): polmoni, corde vocali,
gola, bocca e naso, senza campioni.

- **Canto**: ogni tratto è una nota, il **Testo** dà una sillaba per nota, da
  sinistra a destra. Un tratto che sale o scende tiene la stessa sillaba sulle note
  che attraversa. Le note in più cantano "la".
- Un **trattino da solo** (`ca - sa`) tiene la vocale su un'altra nota.
- Le note vicine sono **una frase**: le consonanti arrivano prima del battito, come un
  cantante. Una pausa di almeno un terzo di secondo apre una frase nuova.
- **Una voce è una gola sola**: due note dello stesso livello non suonano insieme
  (quella che parte taglia l'altra). Per un coro usa più livelli.
- **Parlato**: ogni tratto dice la frase successiva del testo, partendo dalla sua
  altezza e stando nella sua lunghezza.
- **Donna** e **Bambino** cambiano il corpo della voce, con continuità.
- **Lingua**: italiano, inglese, turco, finlandese o IPA. Coreano, giapponese (kana) e
  russo si riconoscono dalla scrittura. La lingua cambia come si legge il testo:
  scrivi il testo nella lingua che scegli.
- **Nella Timeline** le parole cantate sono sottotitoli in una riga in alto, ognuna
  sopra la sua nota (*Mostra → Testi della Voce* nel menu della Timeline).

Lo spessore del tratto è il volume. Il disegno dal vivo e la tastiera usano il Coro;
il canto vero arriva quando il suono viene rigenerato.
""",
    "READING": """\
## Le cinque letture

Ogni livello ha la sua lettura, con le stesse lettere della web app:

- **Q · Quantizzata**: cambia nota a ogni riga, agganciata a scala e griglia.
- **QL · Quantizzata legata**: le note della scala scivolano l'una nell'altra.
- **O · Ottica**: alla McLaren, l'altezza segue la linea con glissandi.
- **OL · Ottica legata**: come Ottica, ma i tratti vicini diventano una voce sola.
- **G · Gesto**: il ritmo è quello della mano (tempo del disegno).

Le **forme piene** suonano tutte le note che coprono (*Cluster tonale*) oppure
rumore filtrato tra il bordo sotto e sopra (*Banda di rumore*). Un tratto chiuso
con l'opzione **Ciclico** degli strumenti di disegno di Blender 5.3 torna al primo
punto e suona anche il ritorno.

Il **canone** ripete il livello in 2–4 voci che entrano una dopo l'altra.

I **cambi di tonalità** (*Scala e ritmo → Cambi di tonalità*) fanno cadere il
disegno su un'altra scala, o sugli accordi di un **giro** (Pop, Blues...), da una
certa battuta in poi. I nomi dei cambi sono scritti in cima alla tavola.
""",
    "INSTRUMENT": """\
## Strumenti

Lo strumento è il **materiale** del tratto: ogni livello ha i suoi.

- **Sintetizzati**: flauto, ocarina, 8-bit, synth, archi, chitarra, campana e
  le percussioni (cassa, rullante, charleston, piatto…).
- **Campione**: un suono di Blender, intonato sulla *Nota del campione*.
  I suoni registrati nella web app arrivano così.
- **Libreria**: un SoundFont (`.sf2`) o uno strumento SFZ (`.sfz`).
  Librerie libere: *GeneralUser GS*, *FluidR3* (SF2), *Versilian VCSL* (SFZ, CC0).

Gli **effetti dello strumento** (eco, riverbero, lo-fi) si sommano a quelli del
livello.
""",
    "MODIFIERS": """\
## Modificatori del livello

Come nella web app: cambiano il suono e, insieme, il disegno: le copie di
Array compaiono, il Fade assottiglia l'inizio o la fine di ogni tratto, Trasponi
lo sposta di grado. I tratti disegnati restano come sono: spegni il modificatore
e tornano com'erano (**Mostra sul tratto** lascia cambiare solo il suono).
La spunta nell'intestazione li accende e li spegne.
Lavorano sempre in quest'ordine, dall'alto in basso:

- **Array**: ripete il tratto ogni tot battiti, anche salendo di grado.
- **Simmetria**: specchia nel tempo (retrogrado) o in altezza (inversione).
- **Trasponi**: sposta tutto, nella scala o a semitoni.
- **Fade**: il tratto (o tutto il loop) parte o finisce sottile, cioè piano.
- **Noise**: piccole imperfezioni di altezza, volume e tempo.

**Copia / Incolla** (nell'intestazione *Livelli* o nel menu ▾ della lista)
portano lettura, armonia, modificatori ed effetti da un livello agli altri.
""",
    "BOARD": """\
## Tavola e tempo

- **Tempo**: BPM e durata del loop. *Segui In/Out* fa durare la composizione da
  Start a End della scena. **Loop** fa rientrare le code (eco, riverbero, note
  lunghe) dall'inizio; **Sezioni da keyframe** fa di ogni keyframe una sezione
  che ripete il suo disegno fino al keyframe dopo.
- **Estensione**: la nota più bassa e le ottave. *Mostra / Nascondi* aggiunge o
  toglie un'ottava in cima o in fondo senza spostare il disegno: suona uguale.
  Nella composizione ritmica qui ci sono le **corsie**, una percussione ciascuna.
- **Aspetto**: etichette, opacità e misure della tavola. Cambiano solo il
  disegno, mai il suono.

Il pulsante ↻ nell'intestazione ricrea tavola, tastiera, etichette e testina.
""",
    "EFFECTS": """\
## Effetti del livello

Si applicano al suono del livello, dall'alto in basso; la spunta
nell'intestazione li accende e li spegne. Ogni effetto comincia con
**Quantità** (quanto si sente), poi le sue regolazioni. Quasi tutti si possono
animare con i keyframe (anche dal *Graph Editor*).

Sono divisi in gruppi; nell'intestazione di ogni gruppo vedi quali sono accesi.

- **Spazio**: **Eco** e **Riverbero**.
- **Colore**: **Lo-fi**, **Intonazione**, **Distorsione**, **Voce**,
  **Modulazione**.
- **Filtro**: il filtro da DJ, da suonare anche col *Pad XY*.
- **Nuvole**: **Grani** (il suono sbriciolato che arriva dopo) e **Freeze** (il
  suono fotografato e tenuto sospeso).
- **Ritmo**: **Ripetitore**, **Gate / Tremolo**, **Stop disco**, **Varispeed**,
  da suonare anche **dal vivo** (tasti 1-4 mentre la scena suona).
- **Canone**: il livello si ripete in altre voci che entrano una dopo l'altra.

Anche ogni strumento ha Eco, Riverbero e Lo-fi, con la loro spunta (*Strumento →
Effetti dello strumento*).
""",
    "MIX": """\
## Mix

- **Volume**: il volume di tutta la composizione.
- **Ambiente del riverbero**: la sala di tutti i riverberi della composizione
  (Sala, Stanza, Auditorium, Chiesa), come nella web app.
- **Suono finito**: ambiente comune, compressore e limiter sul mix, perché il
  suono resti pieno e non distorca mai. *Ambiente* dice quanto si sente la sala
  che lega tutti i livelli.
""",
    "LISTEN": """\
## Sequencer e ascolto

**Ascolto** (per tutta la scena):

- **Tutte insieme**: le composizioni suonano contemporaneamente.
- **Solo l'attiva**: suona solo quella su cui stai disegnando.
- **Una dopo l'altra**: in fila, nell'ordine scelto con *Ordine*.

**Clip nel Sequencer**: ogni composizione è una meta-clip (con *Un canale per
livello*, una clip per livello dentro). *Canale* 0 sceglie il primo libero;
*In* e *Out* spostano e allungano la composizione come una clip, senza rifare
il suono.

Se il suono arriva in ritardo sull'immagine, *Riduci il ritardo dell'audio*
abbassa il buffer audio di Blender.
""",
    "EXPORT": """\
## Esporta

- **WAV / MP3**: il suono della composizione (il loop, o tutte le sezioni).
- **MIDI**: una traccia per livello e strumento; le percussioni usano le note
  General MIDI della batteria.
- **Stem** (*un file per livello*): una cartella con un WAV, MP3 o MIDI per ogni
  livello visibile (*01 Livello 1.wav*...), tutti lunghi quanto il brano: messi
  nella DAW partono insieme, e suonati insieme sono la composizione intera.
- **Video (.mp4)**: la tavola con la testina che scorre sul disegno, e la musica.
  Formato 16:9, 1:1, 9:16 o il riquadro della tavola, 720p o 1080p. Lo fa il
  render di Blender (si vede nella finestra del render); dura quanto la clip
  della composizione nel Sequencer e l'audio è quello che senti premendo Play.
- **Web app (.json)**: il progetto da aprire sull'iPad con *File → Apri*: livelli,
  letture, tratti, forme piene e i campioni.
- *Mix di tutta la scena* mette insieme ogni composizione e l'audio del Sequencer.
""",
}


def _help_panel(key, space="PROPERTIES"):
    class Panel(bpy.types.Panel):
        bl_space_type = space
        bl_region_type = "HEADER"
        bl_label = "Aiuto"
        bl_ui_units_x = 20

        def draw(self, _context):
            compat.label_markdown(self.layout, HELP[key])

    Panel.__name__ = f"GP2M_PT_help_{key.lower()}"
    Panel.bl_idname = Panel.__name__
    return Panel


GP2M_PT_help_main = _help_panel("MAIN")
GP2M_PT_help_reading = _help_panel("READING")
GP2M_PT_help_instrument = _help_panel("INSTRUMENT")
GP2M_PT_help_export = _help_panel("EXPORT")
GP2M_PT_help_modifiers = _help_panel("MODIFIERS")
GP2M_PT_help_table = _help_panel("TABLE")
GP2M_PT_help_voice = _help_panel("VOICE")
GP2M_PT_help_board = _help_panel("BOARD")
GP2M_PT_help_effects = _help_panel("EFFECTS")
GP2M_PT_help_mix = _help_panel("MIX")
GP2M_PT_help_listen = _help_panel("LISTEN")


def button(layout, key):
    """The "?" button that opens the help ``key`` (for a panel's ``draw_header_preset``)."""
    layout.popover(panel=f"GP2M_PT_help_{key.lower()}", text="", icon="QUESTION")


classes = (GP2M_PT_help_main, GP2M_PT_help_reading, GP2M_PT_help_instrument,
           GP2M_PT_help_export, GP2M_PT_help_modifiers, GP2M_PT_help_table,
           GP2M_PT_help_voice, GP2M_PT_help_board, GP2M_PT_help_effects,
           GP2M_PT_help_mix, GP2M_PT_help_listen)
