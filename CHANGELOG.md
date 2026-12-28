# Changelog

All notable changes to MD2MIDI are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

[Português abaixo](#português).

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
