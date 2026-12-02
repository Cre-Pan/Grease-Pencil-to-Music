CHIMERA, the physically modelled voice of the "Voce" instrument
================================================================

chimera.wasm  the CHIMERA engine (https://github.com/jamesondh/chimera-vocal-synth),
              crate chimera-wasm built for wasm32-unknown-unknown, unmodified.
              Commit 9ce7771455630d616f29a4aa5cf1e152643ddb75 (version 0.2.1).
              MIT licence: LICENSE-chimera.txt.
cmudict.txt.gz  the CMU Pronouncing Dictionary as CHIMERA ships it (public/data),
              for English lyrics. BSD-style licence: LICENSE-cmudict.txt.

Rebuild with: python tools/build_chimera.py [commit]
The add-on runs the module with the wasmtime wheel (wheels/), see voice.py.
