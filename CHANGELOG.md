# Changelog

All notable changes to MD2MIDI are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

[Português abaixo](#português).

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
