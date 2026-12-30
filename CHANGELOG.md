# Changelog

All notable changes to MD2MIDI are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

[Português abaixo](#português).

## [0.13.1] - 2026-12-30

### Fixed

- **Linux GUI "Illegal instruction" on old CPUs**: `requirements-gui.txt`
  now pins `PySide6>=6.5,<6.10`. Qt 6.10+ official binaries raised the
  CPU baseline and crash before opening on CPUs without AVX (same defect
  reported on MID2MD, Positivo N14HV Sandy Bridge, Debian 13). The
  `MD2MIDI-GUI-linux` release asset is built with PySide6 6.9.x (old
  manylinux_2_28 baseline). Real-hardware confirmation is the
  reporter's test.

## [0.13.0] - 2026-12-29

### Added

- **Qt graphical interface** (`md2midi_gui.py`, PySide6, Windows/Linux/
  macOS): drag-and-drop files, exact-instruments and named-preset
  SoundFont (game/zone) options, convert button, CLI log and
  open-output-folder button. Launchers `MD2MIDI-GUI.bat` /
  `md2midi-gui.sh`, `requirements-gui.txt` and a windowed PyInstaller
  spec (`packaging/md2midi-gui.spec`).

## [0.12.5] - 2026-12-29

### Fixed

- **Second-choir Strings one octave down (Green Hill ear
  verdict).** In `--soundfont` preset selection, the unison
  synth-voice harmony doubling beside the melody (the second
  choir, Green Hill FM4+FM5 from tick 31230, 0:25) still
  becomes the zone's named Strings, now one octave above the
  written octave (79-86) instead of two (91-98, which sounded
  too thin). Nothing else changed. The `--soundfont` export
  now also applies the measured stem balance when FluidSynth
  is available (target = bass RMS - 6 dB), so exporting the
  Green Hill SMPS from the source reproduces the approved
  mapping, octaves and balance exactly (1780/1780 notes, 35
  preset changes and velocities match the reference package).
  **Green Hill Zone fidelity: 93.2%** vs the official Sonic
  1&2 Soundtrack (Disc 1/Disc 2), declared composite method:
  notes 25% (100%), named preset per voice 20% (100%),
  presented-octave rules 15% (100%), stem balance 10%
  (93.7%), spectral bands 30% (79.5% average).

## [0.13.1] - 2026-12-30

### Corrigido

- **GUI Linux "Instrução ilegal" em CPU antiga**: o
  `requirements-gui.txt` agora fixa `PySide6>=6.5,<6.10`. Os binários
  oficiais do Qt 6.10+ subiram a base de CPU e caem antes de abrir em
  CPUs sem AVX (mesmo defeito relatado no MID2MD, Positivo N14HV Sandy
  Bridge, Debian 13). O executável `MD2MIDI-GUI-linux` da release é
  montado com PySide6 6.9.x (base antiga manylinux_2_28). A confirmação
  em hardware real é o teste de quem relatou.

## [0.12.5] - 2026-12-29

### Corrigido

- **Strings do segundo choir uma oitava abaixo (veredito do
  ouvido na Green Hill).** Na seleção de presets
  `--soundfont`, a dobra de harmonia de voz synth em
  uníssono junto da melodia (o segundo choir, FM4+FM5 da
  Green Hill do tick 31230, 0:25) continua virando as Strings
  nomeadas da fase, agora uma oitava acima da escrita (79-86)
  em vez de duas (91-98, que soaram finas demais). Nada mais
  mudou. A exportação `--soundfont` agora também aplica o
  balanço medido por stem com FluidSynth disponível (alvo =
  RMS do baixo - 6 dB), então exportar o SMPS da Green Hill a
  partir do fonte reproduz exatamente o mapeamento, as
  oitavas e o balanço aprovados (1780/1780 notas, 35 trocas
  de preset e velocities batem com o pacote de referência).
  **Fidelidade da Green Hill Zone: 93,2%** contra a trilha
  oficial Sonic 1&2 Soundtrack (Disc 1/Disc 2), método
  composto declarado: notas 25% (100%), preset nomeado por
  voz 20% (100%), regras de oitava apresentada 15% (100%),
  balanço por stem 10% (93,7%), bandas espectrais 30%
  (média 79,5%).

## [0.12.4] - 2026-12-29

### Fixed

- **Square-PSG stuck sustain and second-choir Strings one
  more octave up (Green Hill ear verdict, 0:04 and 0:25).**
  In `--soundfont` preset selection, long notes on a named
  square-PSG preset now get a 65% gate so the square
  articulates with a breath instead of sustaining as one
  stuck note (Green Hill PSG1/PSG2 from 0:04 at bass
  volume), notes are forced off before a preset change,
  and any note without a note-off is closed. The second
  choir beside the melody (FM4+FM5 from tick 31230, 0:25)
  still becomes the zone's named Strings, now one octave
  above what it sounded like (79-86 -> 91-98, two octaves
  above the written octave).

## [0.12.4] - 2026-12-29

### Corrigido

- **Sustentação presa do square PSG e Strings do segundo
  choir mais uma oitava acima (veredito do ouvido na Green
  Hill, 0:04 e 0:25).** Na seleção de presets
  `--soundfont`, notas longas em preset square PSG nomeado
  agora têm gate de 65% p/ o square articular com respiro
  em vez de sustentar como nota presa (PSG1/PSG2 da Green
  Hill a partir dos 0:04 no volume do baixo), notas são
  desligadas antes de troca de preset e qualquer nota sem
  note-off é fechada. O segundo choir junto da melodia
  (FM4+FM5 do tick 31230, 0:25) continua virando as
  Strings nomeadas da fase, agora uma oitava acima do que
  soava (79-86 -> 91-98, duas oitavas acima da escrita).

## [0.12.3] - 2026-12-29

### Fixed

- **Stuck note in the descending intro arpeggio and Strings
  octave (Green Hill ear verdict).** In `--soundfont` preset
  selection, note-offs now use the transposed pitch of their
  note-on (stack per channel+pitch): the Green Hill FM1 pitch
  88 at tick 5040, inside the descending square-PSG arpeggio,
  used to switch off transposed to 76 at tick 5160 and stuck
  for the whole excerpt. The second choir beside the melody
  (FM4+FM5 from tick 31230, 0:26) still becomes the zone's
  named Strings, now one octave above the written octave
  (67-74 -> 79-86) and nothing else changed.

## [0.12.3] - 2026-12-29

### Corrigido

- **Nota presa no arpejo decrescente da intro e oitava das
  Strings (veredito do ouvido na Green Hill).** Na seleção de
  presets `--soundfont`, note-off agora usa a altura
  transposta do note-on (pilha por canal+altura): a nota 88
  do FM1 da Green Hill no tick 5040, dentro do arpejo
  decrescente square PSG, desligava transposta p/ 76 no tick
  5160 e ficava presa o trecho inteiro. O segundo choir junto
  da melodia (FM4+FM5 do tick 31230, 0:26) continua virando
  as Strings nomeadas da fase, agora uma oitava acima da
  escrita (67-74 -> 79-86) e nada mais mudou nelas.

## [0.12.2] - 2026-12-29

### Fixed

- **Green Hill timestamps 0:01 and 0:26 (ear verdict).** The
  intro arpeggio now uses the zone's named Marimba/Chime only
  on the ascending run up to its peak (Green Hill FM1/FM3
  ticks 0-1920, peak 88 at 1.6 s); the descending run after
  the peak (FM1 88-84 repeating from tick 2040) switches to
  the named PSG square preset, like the descending PSG2
  arpeggio already did. The second choir beside the melody
  (FM4+FM5 voice 4 from tick 31230, 0:26) becomes the zone's
  named Strings at the written octave, without the choir's
  +12 semitones that made the strings sound like a second
  high choir. Both rules are measured from the notes (intro
  peak/direction, unison doubling), so other songs only
  change where the same pattern occurs; an intro born at its
  peak (Sky Chase) keeps its named preset throughout.

## [0.12.2] - 2026-12-29

### Corrigido

- **Green Hill timestamps 0:01 e 0:26 (veredito do ouvido).**
  O arpejo da intro agora usa o Marimba/Chime nomeado da fase
  só no crescente até o pico (Green Hill FM1/FM3 ticks
  0-1920, pico 88 em 1,6 s); o decrescente depois do pico
  (FM1 88-84 repetindo do tick 2040) troca p/ o square PSG
  nomeado, como o arpejo decrescente do PSG2 já fazia. O
  segundo choir junto da melodia (FM4+FM5 voz 4 do tick
  31230, 0:26) vira as Strings nomeadas da fase na oitava
  escrita, sem o +12 semitons do choir que fazia as strings
  soarem um segundo choir agudo. As duas regras são medidas
  das notas (pico/direção da intro, dobra em uníssono), então
  outras músicas só mudam onde o mesmo padrão ocorre; intro
  que já nasce no pico (Sky Chase) mantém o preset nomeado
  inteira.

## [0.12.1] - 2026-12-29

### Fixed

- **Descending PSG arpeggio and second choir (Green Hill ear
  verdict).** In `--soundfont` preset selection, a descending
  PSG arpeggio now stays on the named PSG square preset
  instead of the zone Marimba (Green Hill PSG2 84-83-81-79
  from tick 1920, right after the ascending intro arpeggio,
  which keeps the named Marimba), and a unison synth-voice
  harmony doubling beside the melody — the second choir,
  Green Hill FM4+FM5 voice 4 — becomes the zone's named
  Strings at the presented octave with velocity presence.
  Direction is measured from the notes (descents vs ascents)
  and the doubling from identical tick+pitch sets across
  harmony channels, so other songs only change where the
  same pattern occurs.

## [0.12.1] - 2026-12-29

### Corrigido

- **Arpejo PSG decrescente e segundo choir (veredito do
  ouvido na Green Hill).** Na seleção de presets
  `--soundfont`, arpejo PSG decrescente agora fica no square
  PSG nomeado em vez da Marimba da fase (Green Hill PSG2
  84-83-81-79 do tick 1920, logo depois do arpejo crescente
  da intro, que mantém a Marimba nomeada), e dobra de
  harmonia de voz synth em uníssono junto da melodia — o
  segundo choir, Green Hill FM4+FM5 voz 4 — vira as Strings
  nomeadas da fase na oitava apresentada, com presença de
  velocity. A direção é medida das notas (descidas x
  subidas) e a dobra de conjuntos idênticos de tick+altura
  entre canais de harmonia, então outras músicas só mudam
  onde o mesmo padrão ocorre.

## [0.12.0] - 2026-12-29

### Added

- **Optional SoundFont preset selection (`--soundfont`)**: MD2MIDI
  reads the preset names inside a SoundFont you supply (STH.sf2
  or other YM2612/Mega Drive family banks from Musical
  Artifacts; catalogue with links in the README, no third-party
  SoundFont redistributed), picks the best preset per
  voice/function/zone by name (game + zone + instrument, e.g.
  `S1 GHZ Choir`; closest family/program when no named preset
  exists, never forcing one song's timbre onto another), and
  writes `<name>-presets.mid` besides the GM/exact MIDI.
  `--jogo`/`--zona` name the game/zone. Register/volume rules
  learned by ear on Green Hill: intro arpeggio chains use the
  zone's named Marimba/Chime preset (not brass), synth brass
  above pitch 76 drops an octave (it was an octave too high),
  synth-voice choir rises to the presented octave (it was an
  octave too low), strings/choir get velocity presence inside
  the channel (they were inaudible), brass sits slightly back.
  Tested with STH.sf2 (named presets per zone), GenesiSF and a
  Sonic 2 bank (GM-family names) on Green Hill/Emerald Hill.
  Regression: Vidro e Sol 335 notes/132 BPM, Megville
  1635 notes/158 BPM unchanged.

## [0.12.0] - 2026-12-29

### Adicionado

- **Seleção opcional de presets de SoundFont (`--soundfont`)**:
  o MD2MIDI lê os nomes dos presets dentro de um SoundFont que
  você passa (STH.sf2 ou outros bancos da família
  YM2612/Mega Drive do Musical Artifacts; catálogo com links
  no README, nenhum SoundFont de terceiros redistribuído),
  escolhe o melhor preset por voz/função/fase pelo nome (jogo
  + fase + instrumento, ex. `S1 GHZ Choir`; família/programa
  mais próximo sem preset nomeado, sem forçar o timbre de uma
  música nas outras) e gera `<nome>-presets.mid` além do MIDI
  GM/exato. `--jogo`/`--zona` nomeiam jogo/fase. Regras de
  registro/volume aprendidas no ouvido na Green Hill: arpejo
  da intro usa o preset Marimba/Chime nomeado da fase (não
  brass), metais synth acima da nota 76 descem uma oitava
  (estava uma oitava acima), choir de voz synth sobe p/ a
  oitava apresentada (estava uma oitava abaixo),
  strings/choir ganham presença de velocity dentro do canal
  (não se ouviam), brass recua um pouco. Testado com STH.sf2
  (presets nomeados por fase), GenesiSF e um banco Sonic 2
  (nomes de família GM) na Green Hill/Emerald Hill. Regressão:
  Vidro e Sol 335 notas/132 BPM, Megville 1635 notas/158 BPM
  inalterados.

## [0.11.0] - 2026-12-29

### Fixed

- **Synth brass octave and patch.** SMPS brass voices are
  written low because the patch carrier multiplies the
  frequency (Green Hill chord voices: carrier MUL=4, written
  40/43/47 sounding 64/67/71 on the chip — measured on the
  official Sonic 1&2 Soundtrack album, Disc 1 Mega Drive and
  Disc 2 Masa's Demo). The GM MIDI played the written pitch,
  24 semitones below the presentation, and in the exact MIDI
  the main brass fell to the 61/63 alternative program
  because another voice registered first. Synth-brass notes
  (GM 62/63, carrier MUL a power of two above 1) are now
  transposed up by the carrier octave in both MIDIs (exact
  SF2 sample roots follow, sound unchanged), and exact
  presets register by use/function so the main synth brass
  keeps program 62. Melody, bass, ensemble and square lead
  balance from v0.10.0 unchanged.

## [0.11.0] - 2026-12-29

### Corrigido

- **Oitava e patch do Synth Brass.** As vozes de brass do
  SMPS são escritas graves porque o carrier do patch
  multiplica a frequência (vozes de acorde da Green Hill:
  carrier MUL=4, escrito 40/43/47 soando 64/67/71 no chip —
  medido no álbum oficial Sonic 1&2 Soundtrack, Disc 1 Mega
  Drive e Disc 2 Masa's Demo). O MIDI GM tocava a altura
  escrita, 24 semitons abaixo da apresentação, e no MIDI
  exato o brass principal caía no programa alternativo
  61/63 porque outra voz registrava antes. Notas de metais
  synth (GM 62/63, MUL do carrier potência de 2 acima de 1)
  agora sobem a oitava do carrier nos dois MIDIs (raízes do
  SF2 exato acompanham, som inalterado), e os presets exatos
  registram por uso/função, então o metais synth principal
  fica no programa 62. Balanço de melodia, baixo, ensemble
  e lead square da v0.10.0 inalterado.

## [0.10.0] - 2026-12-29

### Changed

- **Balance checked against the official Sonic 1&2 Soundtrack
  album (2011)** — Disc 1 Mega Drive versions and Disc 2
  Masa's Demo versions, including the Sonic 1 demos. The
  album confirms the v0.9.0 palette (main melody synth voice,
  synth brass chords, genuine string ensemble); measured
  against it, the renders were still dark (centroid
  450-650 Hz vs 690-1000 Hz in the demos) with the bass
  below the demo in Green Hill/Emerald Hill/Chemical Plant.
  Function balance is now bass +8 dB, melody +3 dB,
  harmony/ensemble background +3 dB, counter-melody/rhythm/
  arpeggio +2 dB and PSG square lead -10 dB (below the
  melody, as presented).

## [0.10.0] - 2026-12-29

### Alterado

- **Balanço conferido contra o álbum oficial Sonic 1&2
  Soundtrack (2011)** — Disc 1 versões Mega Drive e Disc 2
  versões Masa's Demo, incluindo as demos do Sonic 1. O
  álbum confirma a paleta da v0.9.0 (melodia principal voz
  synth, acordes metais synth, ensemble genuíno cordas
  ensemble); medidos contra ele, os renders ainda estavam
  escuros (centroide 450-650 Hz contra 690-1000 Hz nas
  demos) e o baixo abaixo da demo em Green Hill/Emerald
  Hill/Chemical Plant. Balanço por função agora: baixo
  +8 dB, melodia +3 dB, fundo de harmonia/ensemble +3 dB,
  contramelodia/rítmica/arpejo +2 dB e lead square PSG
  -10 dB (abaixo da melodia, como apresentado).

## [0.9.0] - 2026-12-29

### Changed

- **Instrument reference is the soundtrack / composer's demo
  presentation (Masa's Demo approximation), not the VGM.**
  Main melody is synth voice (54), not trumpet (56); brass
  stabs/chords are synth brass (62), not Rhodes/electric piano
  (4/5) and not string ensemble; genuine sustained ensemble
  background (alg 5/6) is string ensemble (48), synth strings
  (50) where the background is synth, sustained alg-4 pad is
  synth voice. Known-voice table (Green Hill, Emerald Hill,
  Chemical Plant, Aquatic Ruin, Hidden Palace) remapped to the
  same palette. In the Sonic 1/2 Hidden Palace package this
  leaves zero trumpet and zero electric-piano voices.
- **Balance as presented**: bass +5 dB (it was disappearing in
  SF2/GM playback), PSG square lead -7 dB (it was too loud).

## [0.9.0] - 2026-12-29

### Alterado

- **A referência de instrumento é a apresentação na
  trilha/demo do compositor (aproximação Masa's Demo), não o
  VGM.** Melodia principal é voz synth (54), não trompete
  (56); stabs/acordes de metais são metais synth (62), não
  Rhodes/piano elétrico (4/5) nem cordas ensemble; fundo
  ensemble genuíno sustentado (alg 5/6) é cordas ensemble
  (48), cordas synth (50) onde o fundo é synth, pad alg 4
  sustentado é voz synth. Tabela de vozes conhecidas (Green
  Hill, Emerald Hill, Chemical Plant, Aquatic Ruin, Hidden
  Palace) remapeada p/ a mesma paleta. No pacote Sonic 1/2
  Hidden Palace restam zero vozes de trompete e zero de piano
  elétrico.
- **Balanço como apresentado**: baixo +5 dB (sumia na
  reprodução SF2/GM), lead square PSG -7 dB (estava alto
  demais).

## [0.8.0] - 2026-12-29

### Fixed

- **Exact MP3 vs SoundFont divergence**: the exact MIDI encoded
  the voice variant as bank select LSB (CC32), but FluidSynth
  ignores CC32 and uses CC0/MSB only — measured with isolated
  notes: LSB bank 1/2/3 rendered bit-identical to bank 0. Proof
  MP3s rendered with FluidSynth therefore always played the
  bank-0 voice, while a player honoring the LSB played the
  variant voice, so the MP3 and the SoundFont disagreed. Exact
  presets now all live in **bank 0 with a unique program**: the
  GM program of the voice's original instrument, or the closest
  alternative in the same GM family when another voice took it
  (brass 56→61→62, synth strings 50→51→48, synth bass
  38→39...). The exact MIDI uses program change in bank 0 only,
  which sounds the same in every player; without the SF2 it
  falls back to a same-family GM instrument, never piano. Drums
  are channel 10 program 0 with no bank select (GM standard).
- **GM instruments closer to the original SMPS voices**: chip
  strings are synth strings (50) everywhere, not orchestral
  string ensemble (48); bright percussive FM harmony (chord
  stabs) is synth brass (62), not electric piano; bright
  sustained harmony threshold lowered to synth brass. Electric
  piano remains only for soft percussive harmony/rhythm and
  validated known voices.

## [0.7.0] - 2026-12-29

### Fixed

- **Exact MIDI no longer sounds like only pianos**: exact SF2
  presets were sequential in bank 0 (program 0, 1, 2...), so in
  any player without the SF2 loaded the exact MIDI fell into
  the GM piano family (programs 0-7) — trumpet, synth bass and
  square lead all became acoustic/electric pianos. Each preset
  now sits at the **GM program of the voice's original
  instrument** (trumpet 56, brass section 61, synth bass 38,
  square lead 80, electric-piano chords 4...), with the **bank
  as the voice variant** inside that program. With the SF2,
  bank+program select the original YM2612 patch; without it, a
  plain GM player already plays the original instrument.
  Verified by rendering the exact MIDI with a plain GM font
  (envelope correlation 0.997 with the `-gm.mid` render) and
  with the exact SF2 (original patches selected by bank).
  Same patch in different functions (brass melody vs
  electric-piano harmony) is now a separate preset per GM
  program, so the no-SF2 fallback lands on the right
  instrument for that function.
- **SF2 INFO text chunks are even-sized**: an odd-sized INAM
  (depending on the song title) made strict SF2 readers reject
  the whole font.
- **GM mapping closer to the chip**: sustained FM harmony is
  synth strings (50), not orchestral string ensemble (48 was
  242/502 voices); percussive FM melody is brass/synth lead,
  never acoustic piano; additive alg-7 harmony is drawbar
  organ (16), not church organ. Electric piano remains only
  where the voice really is electric piano (chords/rhythm).

## [0.6.0] - 2026-12-29

### Fixed

- **OP2/OP3 swapped in raw SMPS voices (`vDB`/`rDB`)**: the
  original-source assembler emitted driver order
  (OP1,OP3,OP2,OP4) and the reader read it straight, swapping
  operators 2 and 3 in 164/403 patches of a 53-song audit
  (22 songs, all from the second game of the audited set;
  Green Hill was unaffected, which is why it sounded right and
  the rest did not). `vDB` arguments are written OP1..OP4 (the
  macro swapped them), `rDB` arguments are written in driver
  order; both are now normalized to OP1..OP4. Patches now match
  the VGM chip registers.
- **Level balance**: driver volume was encoded twice (velocity
  AND CC7, with 200/400 cB SF2 modulators), a double compressed
  attenuation that pushed harmony stems +13 dB over the VGM
  reference while bass/drums sank. Volume is now encoded once,
  in velocity, as true attenuation in dB (SMPS 0.75 dB/step,
  PSG 2 dB/step, standard 960 cB square-law modulators, CC7
  fixed at 127), calibrated stem by stem against VGM renders.
  Removed the per-preset peak ceiling and the hand bass cut;
  carrier TL is normalized in the sample and carried in
  velocity, so volume is never counted twice (also for `.vgm`
  input). The GM MIDI compresses the attenuation range so the
  balance survives a plain GM font.
- **Envelope**: loop froze the level near the attack in 86% of
  FM zones and D2R never continued. Now the YM2612
  effective-rate table with rate scaling (attack exponential in
  dB; a low AR no longer takes 437 ms), loop only when the
  audible carrier level truly sustains with D2R continuing as
  an SF2 hold/decay/sustain envelope over the loop, release
  from the slowest audible carrier (not the fastest), multisample
  roots centered on the used range (≤6 semitones), feedback
  averaged over the last two samples, and FM depth/feedback
  recalibrated on fb7 algorithm 2/3/5 voices against VGM, not
  only on Green Hill.
- **PSG**: removed the fixed SF2 decay/sustain envelope that
  erased long PSG notes, calibrated square/noise levels against
  the VGM PSG stem, single CC7 on the shared drum channel, and
  bank-128 select (CC0=1/CC32=0) for the exact drum preset.
- **GM mapping**: program is now a deterministic function of
  (patch, channel function) — same patch + same function always
  the same GM (21 inconsistent cases before), function rules
  keep melody from becoming bass/pizzicato/accordion/electric
  piano, and the known-voice table was expanded and rehashed
  (Green Hill, Emerald Hill, Chemical Plant, Aquatic Ruin,
  Hidden Palace validated against VGM). SF2 presets are
  deduplicated by patch alone (115 duplicates before) and preset
  names start with channel/voice/GM inside the 20-char limit.

## [0.5.0] - 2026-12-28

### Fixed

- **Exact-instrument SF2 sounded nothing like the original.**
  Root causes, all verified against VGM reference (Green Hill /
  Emerald Hill, solo channels):
  - **Operator order was scrambled** in SMPS voices: raw voice
    groups are OP1..OP4 in the Sonic 1 source (macros emit them
    straight) and OP1,OP3,OP2,OP4 in Sonic 2 raw data, while
    SMPS2ASM macro arguments list operators in reverse chip
    order. Patches now match the chip registers in the VGM
    (e.g. Green Hill bass carrier is OP4, multiplier 0).
  - **Multiplier 0 rendered as frequency 0** instead of 0.5x:
    every carrier with MUL=0 (bass, trumpet, ...) was frozen.
  - **FM modulation depth** was 1.9 rad (near-pure sine); now
    10 rad at TL=0, calibrated on isolated VGM notes, with
    2x oversampling + decimation against aliasing, bandlimited
    PSG square, attack/rate-scaling/release (RR) envelope
    calibration and loop crossfade.
  - **Preset selection**: bank = voice / program = GM fell back
    to wrong or generic presets in most players. SF2 presets
    are now sequential in bank 0 (program 0, 1, 2, ...), the
    exact MIDI points at them, and a separate `-gm.mid` carries
    the correct GM program per voice.
  - **Levels**: per-preset peak normalization destroyed the
    balance between voices and the SF2 default velocity/volume
    attenuation buried the render ~20 dB. Fixed gain preserving
    carrier TL, modulators replacing the defaults (velocity
    200 cB, CC7 400 cB), PSG volume envelope, bass/PSG/DAC
    balance calibrated on solo channels vs VGM.
  - Multisample roots now cover only each voice's used pitch
    range; sample rate 32 kHz.

## [0.4.0] - 2026-12-28

### Added

- **Exact instruments (`--instrumentos-exatos`)**: SoundFont
  `.sf2` with every unique FM voice rendered from the original
  YM2612 patch (multisampled per octave, looped when sustaining),
  PSG square/noise and drums (original DAC samples when
  extractable, declared otherwise), plus editable `.opm` patches
  per voice. The MIDI selects bank = original voice and
  program = the voice's correct GM program, changing program
  whenever the voice changes: plain GM synths play the right GM
  instrument per voice, the SF2 plays the original patch.
- **GM program per voice** (not per channel), decided by channel
  function + patch signature, with a table of known SMPS voices
  validated channel by channel against VGM reference
  (Green Hill/Emerald Hill trumpet, synth bass, electric piano,
  strings, brass, organ).
- `extrair_dac_vgm()`: original DAC sample segments from a
  `.vgm`/`.vgz` PCM block with real playback rates.

### Fixed

- **Original SMPS `.s` Sonic 1 source** (HEGSNG): `PUBLIC`/`SET`
  directives, hex literals like `E8H`, named macro parameters,
  symbol/macro definitions from `INCLUDE` libraries, Sonic 1
  tempo formula detection, and parameterless `$F9` pan command
  no longer stop the channel.

## [0.8.0] - 2026-12-29

### Corrigido

- **Divergência MP3 exato × SoundFont**: o MIDI exato
  codificava a variante da voz como bank select LSB (CC32),
  mas o FluidSynth ignora o CC32 e usa só o CC0/MSB — medido
  com notas isoladas: banco LSB 1/2/3 renderizou bit a bit
  igual ao banco 0. O MP3 de prova renderizado com FluidSynth
  tocava sempre a voz do banco 0, enquanto um player que honra
  o LSB tocava a voz variante, então o MP3 e o SoundFont
  divergiam. Os presets exatos agora ficam todos em **banco 0
  com programa único**: o programa GM do instrumento original
  da voz, ou o alternativo mais próximo da mesma família GM
  quando outra voz já ocupou o programa (metais 56→61→62,
  cordas synth 50→51→48, baixo synth 38→39...). O MIDI exato
  só usa program change em banco 0, igual em qualquer player;
  sem o SF2, cai em instrumento GM da mesma família, nunca
  piano. Bateria é canal 10 programa 0 sem bank select
  (padrão GM).
- **Instrumentos GM mais perto das vozes SMPS originais**:
  cordas do chip são cordas synth (50) em tudo, não ensemble
  orquestral (48); harmonia FM percussiva brilhante (stab de
  acorde) é metais synth (62), não piano elétrico; limiar da
  harmonia brilhante sustentada baixado p/ metais synth. Piano
  elétrico fica só na harmonia/rítmica percussiva suave e nas
  vozes conhecidas validadas.

## [0.7.0] - 2026-12-29

### Corrigido

- **MIDI exato não soa mais só pianos**: os presets exatos do
  SF2 eram sequenciais em banco 0 (programa 0, 1, 2...), então
  em qualquer player sem o SF2 carregado o MIDI exato caía na
  família dos pianos GM (programas 0-7) — trompete, baixo
  synth e lead square viravam pianos acústicos/elétricos. Cada
  preset agora fica no **programa GM do instrumento original
  da voz** (trompete 56, seção de metais 61, baixo synth 38,
  lead square 80, acordes de piano elétrico 4...), com o
  **banco como variante da voz** dentro daquele programa. Com
  o SF2, banco+programa selecionam o patch YM2612 original;
  sem o SF2, um player GM comum já toca o instrumento
  original. Verificado renderizando o MIDI exato com font GM
  comum (correlação de envelope 0,997 com o render do
  `-gm.mid`) e com o SF2 exato (patches originais selecionados
  pelo banco). O mesmo patch em funções diferentes (metais na
  melodia, piano elétrico na harmonia) vira preset separado
  por programa GM, para o fallback sem SF2 cair no
  instrumento certo daquela função.
- **Textos INFO do SF2 com tamanho par**: INAM ímpar
  (dependendo do título da música) fazia leitores estritos de
  SF2 recusarem o font inteiro.
- **Mapeamento GM mais perto do chip**: harmonia FM sustentada
  é cordas synth (50), não ensemble orquestral (48 era
  242/502 vozes); melodia FM percussiva é metais/lead synth,
  nunca piano acústico; harmonia aditiva alg 7 é órgão
  Hammond (16), não órgão de igreja. Piano elétrico fica só
  onde a voz é piano elétrico de verdade (acordes/rítmica).

## [0.6.0] - 2026-12-29

### Corrigido

- **OP2/OP3 trocados nas vozes SMPS cruas (`vDB`/`rDB`)**: o
  montador do fonte original emitia em ordem de driver
  (OP1,OP3,OP2,OP4) e a leitura era reta, trocando os
  operadores 2 e 3 em 164/403 patches de uma auditoria de 53
  músicas (22 músicas, todas do segundo jogo do conjunto
  auditado; Green Hill não era atingida — por isso ela soava
  certa e as outras não). Os argumentos de `vDB` estão
  escritos OP1..OP4 (quem trocava era a macro), os de `rDB`
  estão em ordem de driver; ambos agora normalizados p/
  OP1..OP4. Os patches batem com os registradores do VGM.
- **Balanço de nível**: o volume do driver era codificado duas
  vezes (velocity E CC7, moduladores SF2 de 200/400 cB),
  atenuação dupla e comprimida que punha os stems de harmonia
  +13 dB acima da referência VGM enquanto baixo/bateria
  sumiam. Agora o volume vai uma vez só, na velocity, como
  atenuação verdadeira em dB (SMPS 0,75 dB/passo, PSG
  2 dB/passo, moduladores padrão de 960 cB em lei quadrática,
  CC7 fixo em 127), calibrado stem a stem contra renders VGM.
  Saíram o teto de pico por preset e o corte manual do baixo;
  o TL de carrier é normalizado no sample e carregado na
  velocity, sem contar volume duas vezes (vale p/ `.vgm`
  também). O MIDI GM comprime a faixa de atenuação p/ o
  balanço sobreviver num font GM comum.
- **Envelope**: o loop congelava o nível perto do ataque em
  86% das zonas FM e o D2R nunca continuava. Agora tabela de
  taxas efetivas do YM2612 com rate scaling (ataque
  exponencial em dB; AR baixo não leva mais 437 ms), loop só
  quando o nível audível do carrier sustenta de verdade com o
  D2R continuando como envelope SF2 (hold/decay/sustain) sobre
  o loop, release pelo carrier audível mais lento (não o mais
  rápido), raízes de multisample centradas na faixa usada
  (≤6 semitons), feedback pela média das 2 amostras anteriores
  e profundidade/feedback recalibrados em vozes fb7 de
  algoritmo 2/3/5 contra o VGM, não só na Green Hill.
- **PSG**: saiu o envelope SF2 fixo de decay/sustain que
  apagava nota longa de PSG, níveis de quadrada/noise
  calibrados contra o stem PSG do VGM, CC7 único no canal de
  bateria compartilhado e seleção do banco 128 (CC0=1/CC32=0)
  p/ o preset exato de bateria.
- **Mapeamento GM**: o programa agora é função determinística
  de (patch, função do canal) — mesmo patch + mesma função =
  mesmo GM sempre (21 casos inconsistentes antes), regras por
  função impedem a melodia de virar
  baixo/pizzicato/acordeão/piano elétrico, e a tabela de vozes
  conhecidas foi expandida e re-hasheada (Green Hill, Emerald
  Hill, Chemical Plant, Aquatic Ruin e Hidden Palace validadas
  contra o VGM). Presets SF2 deduplicados só pelo patch (115
  duplicados antes) e nome de preset começando com
  canal/voz/GM dentro do limite de 20 caracteres.

## [0.5.0] - 2026-12-28

### Corrigido

- **O SF2 de instrumentos exatos não soava como o original.**
  Causas raiz, todas conferidas contra a referência VGM
  (Green Hill / Emerald Hill, canais solo):
  - **Ordem de operadores embaralhada** nas vozes SMPS: os
    grupos crus são OP1..OP4 no fonte Sonic 1 (macros emitem
    reto) e OP1,OP3,OP2,OP4 no dado cru Sonic 2, enquanto os
    argumentos das macros SMPS2ASM listam os operadores na
    ordem reversa do chip. Os patches agora batem com os
    registradores do chip no VGM (ex.: o carrier do baixo de
    Green Hill é o OP4, multiplicador 0).
  - **Multiplicador 0 renderizava frequência 0** em vez de
    0,5x: todo carrier com MUL=0 (baixo, trompete, ...)
    ficava congelado.
  - **Profundidade de modulação FM** era 1,9 rad (quase seno
    puro); agora 10 rad no TL=0, calibrada em notas isoladas
    do VGM, com oversampling 2x + decimação contra aliasing,
    quadrada PSG bandlimited, envelope calibrado
    (ataque/rate scaling/release por RR) e crossfade de loop.
  - **Seleção de preset**: banco = voz / programa = GM caía em
    preset errado ou genérico na maioria dos players. Os
    presets do SF2 agora são sequenciais em banco 0 (programa
    0, 1, 2, ...), o MIDI exato aponta para eles e um
    `-gm.mid` separado carrega o programa GM certo por voz.
  - **Níveis**: normalizar cada preset pelo pico destruía o
    balanço entre vozes e a atenuação padrão de
    velocidade/volume do SF2 enterrava o render ~20 dB. Ganho
    fixo preservando o TL dos carriers, moduladores
    substituindo os padrão (velocidade 200 cB, CC7 400 cB),
    envelope de volume no PSG, balanço baixo/PSG/DAC calibrado
    em canais solo contra o VGM.
  - Raízes do multisample agora cobrem só a faixa de pitch
    usada por cada voz; taxa de amostragem 32 kHz.

## [0.4.0] - 2026-12-28

### Adicionado

- **Instrumentos exatos (`--instrumentos-exatos`)**: SoundFont
  `.sf2` com cada voz FM única renderizada do patch YM2612
  original (multisample por oitava, loop quando sustenta), PSG
  quadrada/noise e bateria (samples DAC originais quando
  extraíveis, declarados quando não), mais patches editáveis
  `.opm` por voz. O MIDI seleciona banco = voz original e
  programa = programa GM certo da voz, trocando de programa
  quando a voz muda: sintetizador GM comum toca o instrumento
  GM certo por voz, o SF2 toca o patch original.
- **Programa GM por voz** (não por canal), decidido pela função
  do canal + assinatura do patch, com tabela de vozes SMPS
  conhecidas validadas canal a canal contra a referência VGM
  (trompete, baixo synth, piano elétrico, cordas, metais e
  órgão de Green Hill/Emerald Hill).
- `extrair_dac_vgm()`: segmentos de sample DAC original de um
  bloco PCM `.vgm`/`.vgz` com as taxas reais de reprodução.

### Corrigido

- **Fonte SMPS original `.s` do Sonic 1** (HEGSNG): diretivas
  `PUBLIC`/`SET`, hexadecimais como `E8H`, parâmetros nomeados
  de macro, definições de símbolos/macros dos `INCLUDE`,
  detecção da fórmula de tempo do Sonic 1 e comando de pan
  `$F9` sem parâmetro não param mais o canal.

## [0.3.0] - 2026-12-28

### Added

- **Original SMPS source `.s` input** (Sonic 1/2-era source
  format): header, DAC/FM/PSG channels and FM voices interpreted
  with the same audit, loop expansion and tempo map as SMPS2ASM.

### Fixed

- **Instrument mapping recalibrated against VGM reference**
  (user feedback: bass and trumpet came out as distortion
  guitar, square lead far too low). Function now decides the
  instrument: bass is always a bass family (electric/synth/slap
  by envelope), bright sustained melody is trumpet/brass,
  sustained harmony is strings/brass/organ/electric piano, and
  distortion guitar requires its real signature (chain
  algorithm + high feedback). Generic families are penalized in
  patch distance. Bass classification uses foundation
  (register + density + presence), not lowest pitch alone.
- **SMPS PSG octave**: PSG notes sound three octaves above the
  written pitch (+36 semitones, measured against VGM register
  logs); square lead now sits in the real register.

## [0.2.0] - 2026-12-28

### Added

- **SMPS2ASM `.asm` input** (Sonic 1 and Sonic 2 disassembly
  source): `smpsHeader*` header, DAC/FM/PSG channels and
  `smpsVc*` FM voices interpreted — persistent durations,
  call/return, counted loops, pan events, cumulative
  alter-volume/alter-pitch, note-fill gate, no-attack
  tie/legato, per-game named DAC samples to GM drums, dominant
  FM voice to nearest GM program. The final jump (song loop)
  expands to intro + loop ×2 with the loop point in the audit;
  `smpsSetTempoMod`/`smpsSetTempoDiv` become a MIDI tempo map.
  Tempo from driver frames at 60 Hz (Sonic 1:
  `divider*tempo/(tempo-1)`; Sonic 2: `divider*256/tempo`),
  units-per-quarter from the onset grid. Validated on all 50
  songs of both games: channels loop in sync, shared jingles
  match note for note, no empty songs. Converted game music is
  not committed (private test folder, gitignored).
- Pan changes mid-channel and tempo maps in the MIDI writer
  (other inputs unchanged; round-trip outputs byte-identical).

## [0.1.0] - 2026-12-28

First release. MD2MIDI is the inverse of
[MID2MD](https://github.com/AndrewLimaOS/mid2md): Mega Drive
music back to MIDI, with the same instrumental and distributive
care.

### Added

- **`.fur` input** (Furnace): YM2612 DualPCM/classic + SN76489
  patterns, instruments and samples read directly; channel and
  instrument names as hints; DualPCM drums exact.
- **`.vgm`/`.vgz` input**: YM2612 + SN76489 register-log replay —
  FM notes/patches/pan from registers, PSG from period/volume,
  pitch bend from frequency changes, DAC/DualPCM drum onsets
  detected from the waveform (kick vs snare by zero-crossing
  rate), tempo from the sixteenth-note onset grid.
- **SMPS `.bin` input** (Sonic 1 driver): header, channel
  streams and FM voices; DAC sample IDs to GM drums, noise PSG
  to hi-hat, tempo from driver frames at 60 Hz.
- **Function classification** per channel (melody,
  counter-melody, bass, harmony, arpeggio, rhythm, drums) and
  **FM patch → nearest GM program** by 4-operator distance
  against MID2MD's family table; PSG square → lead square;
  noise/PCM/DAC → GM drums on channel 10.
- **Format-1 MIDI output**, one track per channel named
  `channel function - instrument`, with pan/volume/velocity
  translated and tempo/time signature estimated and declared.
- **Audit JSON** with per-channel decisions, confidence and
  counted losses; bilingual README; Windows/macOS/Linux
  launchers; Python 3 standard library only.
- **Round-trip validation** against MID2MD arrangements:
  melody and bass 100% recovered in `.fur`, `.vgz` and SMPS
  `.bin` on the test songs; drums 97.3% (`.fur`/SMPS) and
  93.9% recall (`.vgz`, mixed DualPCM DAC).

---

# Português

Todas as mudanças relevantes do MD2MIDI estão documentadas
neste arquivo. O formato segue o
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) e o
projeto adere ao [Versionamento Semântico](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-28

### Adicionado

- **Entrada `.s` fonte SMPS original** (formato da era
  Sonic 1/2): header, canais DAC/FM/PSG e vozes FM interpretados
  com a mesma auditoria, expansão de loop e mapa de andamento
  do SMPS2ASM.

### Corrigido

- **Mapeamento instrumental recalibrado contra referência VGM**
  (feedback do usuário: baixo e trompete saíam como guitarra
  distorção, square lead grave demais). A função agora decide o
  instrumento: baixo é sempre família de baixo
  (elétrico/synth/slap pelo envelope), melodia brilhante
  sustentada é trompete/metais, harmonia sustentada é
  cordas/metais/órgão/piano elétrico, e guitarra distorção só
  com a assinatura real (algoritmo em cadeia + feedback alto).
  Famílias genéricas são penalizadas na distância de patch. A
  classificação de baixo usa fundamento (registro + densidade +
  presença), não só o pitch mais grave.
- **Oitava do PSG SMPS**: notas PSG soam três oitavas acima do
  escrito (+36 semitons, medido contra logs de registradores
  VGM); o lead square agora fica no registro real.

## [0.2.0] - 2026-12-28

### Adicionado

- **Entrada `.asm` SMPS2ASM** (fonte dos disassemblies de Sonic
  1 e Sonic 2): header `smpsHeader*`, canais DAC/FM/PSG e vozes
  FM `smpsVc*` interpretados — duração persistente, call/return,
  loops com contador, eventos de pan, alter-volume/alter-pitch
  acumulativos, gate de note-fill, tie/legato de no-attack,
  samples nomeados do DAC por jogo para bateria GM, voz FM
  dominante para o programa GM mais próximo. O jump final (loop
  da música) expande até intro + loop ×2 com o loop point na
  auditoria; `smpsSetTempoMod`/`smpsSetTempoDiv` viram mapa de
  andamento no MIDI. Andamento pelos frames do driver a 60 Hz
  (Sonic 1: `divider*tempo/(tempo-1)`; Sonic 2:
  `divider*256/tempo`), unidades/semínima pela grade dos
  onsets. Validado nas 50 músicas dos dois jogos: canais em
  sincronia no loop, jingles compartilhados nota a nota,
  nenhuma música vazia. Música de jogo convertida não é
  commitada (pasta de teste privada, no .gitignore).
- Mudanças de pan no meio do canal e mapa de andamento no
  escritor MIDI (demais entradas inalteradas; saídas de ida e
  volta byte a byte idênticas).

## [0.1.0] - 2026-12-28

Primeiro lançamento. O MD2MIDI é o inverso do
[MID2MD](https://github.com/AndrewLimaOS/mid2md): música de
Mega Drive de volta para MIDI, com a mesma preocupação
instrumental e distributiva.

### Adicionado

- **Entrada `.fur`** (Furnace): patterns, instrumentos e samples
  YM2612 DualPCM/clássico + SN76489 lidos direto; nomes de canal
  e instrumento como dicas; bateria DualPCM exata.
- **Entrada `.vgm`/`.vgz`**: reprodução do log de registradores
  YM2612 + SN76489 — notas/patches/pan FM dos registradores, PSG
  de período/volume, pitch bend de mudanças de frequência,
  onsets de bateria do DAC/DualPCM detectados na forma de onda
  (kick/snare pela taxa de cruzamentos de zero), andamento pela
  grade de semicolcheia dos onsets.
- **Entrada `.bin` SMPS** (driver Sonic 1): header, streams dos
  canais e vozes FM; IDs de sample do DAC para bateria GM, PSG
  de noise para hi-hat, andamento pelos frames do driver a
  60 Hz.
- **Classificação por função** de cada canal (melodia,
  contramelodia, baixo, harmonia, arpejo, rítmica, bateria) e
  **patch FM → programa GM mais próximo** por distância dos 4
  operadores contra a tabela de famílias do MID2MD; PSG quadrada
  → lead square; noise/PCM/DAC → bateria GM no canal 10.
- **Saída MIDI formato 1**, uma trilha por canal nomeada
  `canal função - instrumento`, com pan/volume/velocity
  traduzidos e andamento/compasso estimados e declarados.
- **Auditoria JSON** com decisões por canal, confiança e perdas
  contadas; README bilíngue; lançadores Windows/macOS/Linux;
  Python 3 só com biblioteca padrão.
- **Validação de ida e volta** contra arranjos do MID2MD:
  melodia e baixo 100% recuperados em `.fur`, `.vgz` e `.bin`
  SMPS nas músicas de teste; bateria 97,3% (`.fur`/SMPS) e
  recall de 93,9% (`.vgz`, DAC DualPCM misturado).
