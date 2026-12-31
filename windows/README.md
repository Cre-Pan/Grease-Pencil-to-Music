# Doodle Music per Windows 11

`Doodle.exe` è un file solo: una finestra nativa (C++) che mostra l'app web con WebView2, il motore già
presente in Windows 11. Il sito (`docs/app`) è dentro il .exe: si apre senza rete e, quando sul sito esce una
versione nuova, la propone nei Progetti.

- `src/main.cpp` finestra, WebView2, messaggi con la pagina (`window.__gp2mWin`), salvataggi, schermo intero
- `src/site.h` i file del sito dentro il .exe e la pagina più nuova
- `src/folder.h` la cartella dei progetti (gli stessi messaggi di `ios/Sources/ProjectFolder.swift`)
- `src/install.h` al primo avvio l'app si copia in `%LOCALAPPDATA%\Programs\Doodle Music` e mette le icone; `--uninstall` la toglie
- `src/update.h` l'aggiornamento di Doodle.exe dalla release `windows-app`
- `src/lights.h` le luci della tastiera, tasto per tasto (Lenovo Legion 2022-2024, controller ITE `048D:C9xx`). I
  messaggi vengono da [Lenovo Legion Toolkit](https://github.com/BartoszCichecki/LenovoLegionToolkit) (GPL-3.0) e
  [OpenRGB](https://openrgb.org) (GPL-2.0-or-later). Quali tasti e di che colore lo decide la pagina (`lightKeys`).
  Anche l'add-on per Blender accende questa tastiera (`grease_pencil_to_music/legion_keyboard.py`): ci pensa uno
  alla volta, quello in primo piano (un mutex e un evento, e lo stesso posto nel registro per il profilo di prima)
- `tools/leggi-tastiera.cmd` legge modello e luci della tastiera (solo lettura)
- `pack.py`, `build.cmd` la compilazione (le istruzioni sono in cima a `build.cmd`)
- `tests/smoke.js` prova il .exe vero; gira su GitHub a ogni modifica (`.github/workflows/windows.yml`)

I dati di lavoro sono in `%LOCALAPPDATA%\Doodle Music`, i progetti in `Documenti\Doodle Music`. I file .doodle si
aprono con Doodle.exe dal primo avvio; `Doodle.exe --unregister` toglie il collegamento.
`DOODLE_DEVTOOLS=1` accende gli strumenti per sviluppatori.
