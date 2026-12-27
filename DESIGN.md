# Design

Documento di riferimento: decisioni prese e strada da fare.

## Idea

Disegnare il suono come McLaren (*Synchromy*, *Dots*) e Daphne Oram (Oramics),
dentro Blender, con la Grease Pencil al posto della pellicola. Riferimento
contemporaneo: *play_music_theory* di Tala Schlossberg (X = tempo, Y = altezza,
colore = voce).

## Decisioni

| Tema | Decisione |
|---|---|
| Blender | 5.3 (Grease Pencil v3); dalla 0.0.8 serve la 5.3 |
| Distribuzione | Extension zip, solo Windows x64 per le 0.0.x |
| Piano di disegno | X-Z ("il muro"), vista frontale |
| Tempo | X; linee verticali ai secondi, battiti più tenui |
| Altezza | Z; una riga per semitono, bande scure sui tasti neri, Do evidenziati |
| Lettura | per livello: **Quantizzata**, **Ottica**, **Legato** o **Gesto** (tempo del disegno) |
| Strumento | dal **materiale**; ogni strumento appartiene a un livello (UI unica livelli → strumenti) |
| Mute | materiale o livello nascosto = non si vede e non si sente (anche negli export) |
| Spessore / opacità / vertex color / morbidezza | mappatura scelta nelle Preferences, da menu con opzioni limitate |
| Strumenti | sintetizzati, più "Campione" (un suono) e "Libreria" (SoundFont .sf2 / .sfz, non incluse) |
| Effetti | per livello e per strumento: eco (ping-pong), riverbero (convoluzione), lo-fi; canone per livello |
| Uscite | una meta-clip per composizione nel Video Sequencer con una strip per livello dentro (o una strip col mix), export WAV, MP3, MIDI, overlay nella Timeline |
| Volume dello spessore | assoluto (0,8 righe = pieno, come la web app), mai relativo agli altri tratti |
| Suono finito per livello | parte lineare (ambiente, low cut) per livello; dinamica calcolata sul mix e applicata uguale a ogni livello: le strip sommate sono il mix |
| Oggetto | dalla 0.0.21 due Grease Pencil: la composizione (i tuoi livelli e la testina) e sua figlia *· Tavola* (griglia, tastiera, etichette, bloccata; cliccarla seleziona la composizione); dalla 0.0.23 le maniglie del rig sono gizmo a dimensione fissa sullo schermo, in stile Frame by Plane (l'oggetto *· Rig* della 0.0.22 viene rimosso); tavola e testina prendono i colori dal tema di Blender (theme.py) |
| Tavolo | le composizioni come livelli (lista in ordine di canale VSE); una nuova va sopra le altre nel Sequencer (saltando i canali con clip) e sul tavolo |
| Ottave sotto | cambiano la nota più bassa spostando l'origine dell'oggetto e i tratti all'opposto: il disegno resta fermo nel mondo e suona uguale |
| Indipendenza | ogni composizione ha dati e materiali-strumento propri (anche dopo Shift+D / Alt+D) |
| Ascolto | per scena: tutte insieme, solo l'attiva, una dopo l'altra (strip spostate, testina con offset) |
| Scala oggetto | X = durata del loop, Z = ottave; la scala torna a 1 a fine trasformazione |
| Edit / Sculpt Mode | qualsiasi modifica ai tratti rigenera il suono |
| Modificatori GP | ignorati per default (avviso), letti con "Modificatori di Blender" (Scala e ritmo); gli effetti visivi non suonano |
| Dipendenze | NumPy e `aud` di Blender; wheel incluse per ogni piattaforma: `rtmidi2` (MIT) per le tastiere MIDI e `wasmtime` (Apache-2.0) per la Voce |
| Nuova composizione | vuota, un livello e uno strumento (Preferences per cambiare) |
| Web app | stesso progetto: import/export del .json della web app (`web_project.py` puro, `web_io.py` in Blender) |
| Aiuto | niente testi fissi nei pannelli: tooltip e **?** nell'intestazione con testo Markdown (`label_markdown`, 5.3) |
| Forma del brano | facoltativa: ogni keyframe GP apre una sezione che ripete il suo loop fino al keyframe dopo |

## Architettura

```
reader.py      Grease Pencil  →  StrokeData (NumPy)           [bpy]
interpret.py   StrokeData     →  Voice + MidiNote              [puro]
synth.py       Voice          →  buffer stereo                 [puro]
effects.py     buffer livello →  eco / riverbero / lo-fi       [puro]
mixer.py       livelli        →  loop stereo (+ cache per tratto e per livello),
               canone, sezioni da keyframe affiancate             [puro]
layer_mods.py  StrokeData     →  StrokeData: Array, Simmetria, Trasponi, Fade, Noise
               del livello, solo nel suono (come la web app)  [puro]
midi.py        MidiNote       ↔  file .mid (scrittura e lettura) [puro]
libraries.py   .sf2 / .sfz    →  zone campionate (Zone)        [puro]
midi_input.py  tastiera MIDI  →  eventi nota (rtmidi2, letto dal thread principale)
engine.py      render → WAV in cartella temporanea → strip nel VSE; export  [bpy]
animix.py      volume / pan dei livelli animati (keyframe, modificatori F-Curve)
               → mixer.Envelope applicato al suono del livello         [bpy]
handlers.py    depsgraph / undo / load → rigenerazione con debounce        [bpy]
board.py       tavola, tastiera, etichette, testina come livelli della composizione  [bpy]
fonttext.py    testi della tavola come riempimenti GP col font di Blender  [bpy]
timeline.py    suono nella Timeline: sorgenti, stili, note, flusso ottico;
               pulsante nell'header del Dope Sheet (draw handler POST_PIXEL)  [bpy]
draw_sound.py  la punta del tratto suona mentre disegni (timer in Draw Mode)  [bpy]
keyboard.py    suonare e registrare con tastiera del PC o MIDI               [bpy]
midi_import.py file .mid → tratti Grease Pencil                           [bpy]
web_project.py progetto .json della web app ↔ dati della composizione       [puro]
desk_graph.py  grafo della Scrivania (state.desk): cavi, percorsi verso Speaker/Esporta [puro]
node_tree.py   la Scrivania in Blender: albero a nodi Doodle Music ↔ state.desk     [bpy]
vis_data.py    Sabbia e Trama: una riga di numeri per frame (modi, bande, nastro)  [puro]
visuals.py     Sabbia e Trama in Geometry Nodes: mesh di dati + gruppi + materiali [bpy]
web_io.py      apri / salva il progetto della web app                     [bpy]
help.py        pannelli "?" con l'aiuto in Markdown                      [bpy]
families.py    strumenti per famiglia (registrati, poi synth) e loro icone [puro]
icons.py       icone dell'add-on (icons/*.png) via bpy.utils.previews     [bpy]
props.py prefs.py operators.py ui.py samples.py feedback.py                 [bpy]
```

I moduli "puri" non importano `bpy` e sono testati direttamente; i test
d'integrazione installano lo zip in Blender 5.3 (`bpy` da PyPI) ed eseguono il
flusso completo. `tools/blender_tests.py` li fa girare in un Blender vero: passano tutti su
5.2.0, 5.2.5 e 5.3.0. Da 5.3 servono solo `label_multiline` e `label_markdown`: su 5.2
`compat.py` disegna lo stesso testo con etichette semplici. Blender 4.5 resta fuori: non ha il
riempimento per tratto (`fill_id`) né l'API Grease Pencil di 5.x, i dati si chiamano
`grease_pencils_v3` e Python è 3.11 (le wheel sono per 3.13).

Note tecniche su Blender 5.2 / 5.3 emerse durante lo sviluppo:

- dopo aver scritto posizioni via Python serve `drawing.tag_positions_changed()`,
  altrimenti il disegno ha limiti vuoti e non viene mostrato;
- il riempimento è per tratto (`fill_id`, `hide_stroke`), `show_fill` del materiale è deprecato;
- i livelli hanno `use_lights = False` per avere colori piatti;
- le proprietà personalizzate non si possono agganciare ai livelli GP: le
  impostazioni di livello stanno in una collection sui dati GP, per nome
  (la rinomina di un livello viene riconosciuta);
- i livelli nuovi nascono sempre in cima e `layers.move` salta un gruppo intero:
  dopo ogni aggiunta il gruppo della testina torna in cima;
- la testina è un livello la cui `translation` è pilotata da un driver sui dati GP;
- l'icona dell'occhio di `hide` cambia da sola: non va passata un'icona esplicita;
- lo scrittore WAV di FFmpeg in Blender fallisce a 48 kHz su certe lunghezze
  ("filling the audio frame failed"): i WAV si scrivono con il modulo `wave`;
- i modificatori GP hanno un filtro per pass index del livello: la tavola usa il pass 77;
- `gp.materials.pop(index=i)` sposta già da solo i tratti degli slot successivi (e quelli
  dello slot tolto sullo slot prima): non vanno spostati anche a mano;
- 5.3: niente più durata dei frame GP, una pausa è un keyframe vuoto (*Insert Blank Frame*):
  con *Sezioni da keyframe* diventa una sezione muta;
- 5.3: `UILayout.label_multiline` e `UILayout.label_markdown` per testi lunghi e aiuto;
  i pannelli con testo Markdown vanno in una regione `HEADER` e si aprono come popover;
- 5.3: la proprietà `name` predefinita dei PropertyGroup è di sola lettura: le
  impostazioni dei livelli dichiarano la loro `name`, quindi la rinomina continua a funzionare
  e ogni modificatore lo esclude;
- `Window.modal_operators` dice se uno Scala è ancora in corso: la scala dell'oggetto
  viene convertita in durata/ottave solo a trasformazione finita;
- le espressioni "semplici" dei driver accettano `fmod` e `a if c else b` (non `%`):
  la testina delle sezioni da keyframe usa solo queste, così funziona anche con
  l'esecuzione automatica di Python disattivata;
- il tempo di disegno di ogni punto è l'attributo `delta_time` (secondi dall'inizio del
  tratto); i tratti creati da script non lo hanno;
- `strips.new_sound` accetta un canale già occupato, ma assegnare `strip.channel` su un canale
  occupato sposta la strip più su: le strip dei livelli si ricreano sul canale giusto;
  i nomi delle strip si tagliano a 63 byte, per cui composizione e livello stanno anche in
  proprietà personalizzate della strip (`gp2m_composition`, `gp2m_layer`);
- `SoundStrip.content_start` sposta una strip senza tagliarla (`frame_start` è deprecato);
- le proprietà animate (keyframe, modificatori F-Curve) cambiano solo al fotogramma
  corrente, senza chiamare la loro `update`: volume e pan animati dei livelli si leggono
  con `FCurve.evaluate` per tutta la durata e si applicano al suono (`animix.py`); la parte
  animata resta fuori dal volume e dal pan fissi della clip. `SEQ_AUDIO_VOLUME_ANIMATED`
  di una strip si accende solo con `sound.update_animation_flags` (o il bake);
- cambiare `Sound.filepath` ricarica l'audio senza ricreare la strip (ma la durata
  della strip non si aggiorna: se cambia la lunghezza del loop la strip viene ricreata).

## Roadmap

- ~~Cluster~~ (0.0.2), ~~Usa modificatori~~ (0.0.2), ~~Swing~~ (0.0.2).
- ~~Import MIDI, Campione, effetti per strumento, tastiera del PC, UI nelle Proprietà~~ (0.0.4).
- ~~Tastiere MIDI, librerie SF2/SFZ, sezioni da keyframe, lettura Gesto, canone, preset di
  mappatura~~ (0.0.5).
- Uscita MIDI in tempo reale verso sintetizzatori esterni / DAW.
- Più testine (letture a velocità diverse dello stesso disegno).
- Pennelli-asset per strumento.
- ~~Grain delay e Freeze spettrale~~ (0.0.63).
- ~~Cambi di scala nel tempo~~ (0.0.62, sulla tavola invece che con i marker). Restano i cambi di BPM.
- Altre piattaforme (Linux, macOS).

### Web app

- ~~Pennelli con effetto sul suono, lazo, beat A/B, sezione Onda~~.
- ~~Video in una finestra mobile sincronizzata col play~~. Prossimo passo: esportare il video
  con la musica disegnata (MediaRecorder) e scegliere da quale secondo del video parte il loop.
- Onda che cambia nel tempo (più cicli disegnati, interpolati lungo la nota).
- Pennelli importati da librerie libere (MyPaint, CC0).

Le fonti delle ricerche sono in [RESEARCH.md](RESEARCH.md).
