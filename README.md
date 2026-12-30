# MD2MIDI

**Sega Genesis / Mega Drive music back to MIDI** — the inverse of
[MID2MD](https://github.com/AndrewLimaOS/mid2md), with the same
instrumental and distributive care.

MD2MIDI reads Mega Drive music and writes a format-1 `.mid`, one
track per channel, where each channel is classified by musical
function and given the closest General MIDI instrument:

- **Inputs**: Furnace `.fur` (YM2612 DualPCM or classic + SN76489
  PSG), `.vgm`/`.vgz` (YM2612 + SN76489 register logs, including
  DualPCM), Sonic 1 SMPS `.bin`, and SMPS2ASM `.asm` source from
  the Sonic 1 and Sonic 2 disassemblies.
- **Function classification**: every FM/PSG/PCM channel is
  classified as melody, counter-melody, bass, harmony, arpeggio,
  rhythm or drums from its notes, register, density and patch —
  the same distributive concern MID2MD applies in the other
  direction.
- **Instrument mapping**: each FM patch is matched back to the
  nearest GM program by comparing all 4 operators against the
  same family→patch table MID2MD uses for GM→FM. PSG square
  becomes lead square; noise and PCM/DAC become GM drums on
  channel 10 (kick/snare/tom/hat/crash identified by sample
  name, pattern, or DAC waveform).
- **Pan, volume and velocity** are translated; **tempo and time
  signature** are estimated and declared in the audit.
- **Audit JSON** in the spirit of MID2MD: per-channel decisions,
  confidence, and what is lost (exact FM timbre does not fit in
  GM; tracker/driver effects without a MIDI equivalent are
  counted, never faked).

Author: **Andrew Lima** · License: MIT · Changelog:
[CHANGELOG.md](CHANGELOG.md) (current: v0.12.5)

> **AI assistance notice**: MD2MIDI is a project by Andrew Lima,
> developed with AI assistance (Muse). The ideas, rules,
> decisions and final verdict are his.

## Installation

MD2MIDI runs on **Windows, macOS and Linux** with **Python 3**
only — standard library, nothing else to install.

**1. Install Python 3**

- Windows: download from [python.org](https://www.python.org/downloads/)
  and tick **"Add python.exe to PATH"** during setup.
- macOS: download from [python.org](https://www.python.org/downloads/)
  or `brew install python`.
- Linux: `sudo apt install python3` (Debian/Ubuntu),
  `sudo dnf install python3` (Fedora) or
  `sudo pacman -S python` (Arch).

Check it worked: `python3 --version` (on Windows, `python --version`).

**2. Download MD2MIDI**

```sh
git clone https://github.com/AndrewLimaOS/md2midi.git
cd md2midi
```

No Git? Use the green **Code → Download ZIP** button on GitHub and
unzip it anywhere.

**3. Run it**

Easiest: drag a `.fur`, `.vgm`, `.vgz`, SMPS `.bin` or SMPS2ASM
`.asm` onto the
launcher for your system — `MD2MIDI.bat` (Windows),
`MD2MIDI.command` (macOS) or `md2midi.sh` (Linux). On macOS/Linux,
if the launcher refuses to run, make it executable once:
`chmod +x md2midi.sh`.

From the terminal:

```sh
python3 md2midi.py song.fur
```

First test with the bundled original example:

```sh
python3 md2midi.py exemplos/vidro-e-sol-md.fur
```

**Common problems**

- "python is not recognized" (Windows): reinstall Python with
  **"Add python.exe to PATH"** ticked, or use the `py` launcher:
  `py md2midi.py song.fur`.
- macOS blocks the launcher: right-click → Open, once.

## Usage

Requires Python 3 (standard library only).

```sh
python3 md2midi.py song.fur                  # -> song-md2midi.mid + audit
python3 md2midi.py song.vgz -o song.mid
python3 md2midi.py song.bin --bpm 150 --compasso 4/4
python3 md2midi.py "Mus81 - GHZ.asm" -o ghz.mid
```

Or drag a `.fur`/`.vgm`/`.vgz`/SMPS `.bin`/SMPS2ASM `.asm` onto
`MD2MIDI.bat`
(Windows), `MD2MIDI.command` (macOS) or `md2midi.sh` (Linux).

Options: `-o/--saida`, `--titulo`, `--bpm` (force tempo),
`--compasso` (force time signature, e.g. `3/4`), `--sem-auditoria`,
`--instrumentos-exatos` (exact SF2 + `.opm` patches, below),
`--sf2 <path>`, `--patches <folder>`,
`--soundfont <file.sf2>` (preset selection by name, below),
`--jogo`, `--zona`.

## Exact instruments (GM + SF2)

A `.mid` only references program numbers, so exact timbre needs a
bank. With `--instrumentos-exatos`, MD2MIDI also writes a
**SoundFont `.sf2`** and editable **`.opm`** patches:

```sh
python3 md2midi.py song.s -o song.mid --instrumentos-exatos
# -> song.mid + song-exatos.sf2 + song-gm.mid + song-patches/*.opm
fluidsynth song-exatos.sf2 song.mid   # original FM patches
```

- Every unique FM voice becomes an SF2 preset rendered from the
  **original YM2612 patch** (algorithm, multipliers, detune, TL,
  AR/D1R/D2R/SL/RR envelope with the chip's effective-rate table
  and rate scaling, feedback averaged over the last two samples;
  multisample roots centered on the used range, never more than
  6 semitones from a note; loop only when the audible carrier
  level truly sustains, with the D2R decay continuing as an SF2
  envelope over the loop). PSG square/noise and drums go in too
  (original DAC samples when extractable from the source,
  synthesized and declared otherwise; drums on SF2 bank 128).
- **Volume is encoded once, in velocity, as true attenuation in
  dB** (SMPS volume = carrier TL offset, 0.75 dB/step; PSG
  2 dB/step; SF2/GM square-law velocity curve, CC7 fixed at
  127), calibrated stem by stem against VGM reference renders.
  The GM MIDI compresses that attenuation range so the balance
  survives a plain GM font.
- Each SF2 preset sits in **bank 0 with a unique program**: the
  **GM program of the instrument as presented in the music**
  (synth voice 54 for the main melody, synth brass 62 for brass
  stabs/chords, string ensemble 48 for genuine ensemble
  background, synth strings 50, synth bass 38, square lead 80)
  or, when another voice already took that program, the closest
  alternative in the same GM family (synth brass 62→63→61,
  ensemble 48→49→50...). The exact MIDI uses program change in
  bank 0 only — no variant bank select, because bank select is
  not portable: FluidSynth ignores CC32/LSB and uses CC0/MSB
  only (measured: an isolated note at LSB bank 1/2/3 rendered
  bit-identical to bank 0), so proof MP3s rendered with
  FluidSynth always played the bank-0 voice while a player
  honoring the LSB played the variant — the MP3 and the
  SoundFont disagreed. Unique bank-0 programs sound the same in
  every player: with the SF2 loaded, each voice is the original
  YM2612 patch; without it, a plain GM player plays an
  instrument from the same family — never piano. Drums are
  channel 10 program 0 with no bank select (GM standard; the
  SF2 percussion preset lives on bank 128). A separate
  **`-gm.mid`** carries the preferred GM program of every voice
  with the balance compressed for plain GM fonts.
- GM program per voice is a deterministic function of
  (patch, channel function) — same patch + same function always
  gets the same GM program, and function rules keep melody from
  becoming bass/pizzicato/accordion — with a table of known SMPS
  voices checked against how the music presents each part in
  the soundtrack / composer's demo (Masa's Demo approximation:
  main melody is synth voice, not trumpet; brass chords are
  synth brass, not Rhodes/electric piano; genuine ensemble
  background stays string ensemble). The VGM/register log is
  used for notes and structure, not as the timbre reference.
  Balance follows the presentation too, checked against the
  official Sonic 1&2 Soundtrack album (2011, Mega Drive +
  Masa's Demo discs): bass present (+8 dB), melody +3 dB,
  harmony/ensemble background +3 dB, PSG square lead lower
  (-10 dB, below the melody).
- **Synth brass notes are written at the presented pitch.**
  SMPS brass voices are written low because the patch carrier
  multiplies the frequency (Green Hill chord voices have
  carrier MUL=4: written B2 sounds B4 on the chip, measured
  on the 2011 album, both discs: chord at 64/67/71 while the
  GM MIDI played 40/43/47). A GM instrument sounds at the
  note pitch with no carrier multiplier, so synth-brass
  notes (GM 62/63, carrier MUL a power of two above 1) are
  transposed up by the carrier octave (+12/+24/+36) in both
  the GM and the exact MIDI; in the exact SF2 the sample
  root follows the transposition, so the sound is unchanged.
  Exact presets are also registered by use/function, so the
  main synth brass keeps program 62 instead of falling to
  the 61/63 alternative just because another voice registered
  first.
- `.opm` files carry the raw patch per voice for Furnace/OPM
  editors; `indice.json` maps SF2 program + GM program to patch parameters.

## Optional: convert into a SoundFont's presets (`--soundfont`)

Optionally, MD2MIDI can choose the presets of the song from the
**preset names inside a SoundFont you supply** — for example the
STH.sf2 Sonic bank, or other YM2612/Mega Drive family
SoundFonts from Musical Artifacts. It reads the preset names
from the SF2 header (the same list Polyphone shows: bank,
program, name like `S1 GHZ Choir`), picks the best preset per
voice/function/zone by name (game + zone + instrument), and
writes an extra **`<name>-presets.mid`** mapped to that
SoundFont, besides the GM/exact MIDI. Without a named preset
for the zone, the closest family/program wins — one song's
timbre is never forced onto another. Register/volume rules
learned by ear apply: an intro arpeggio uses the zone's named
Marimba/Chime preset only on the ascending run up to its peak
(Green Hill FM1/FM3 ticks 0-1920, peak 88 at 1.6 s); the
descending run after the peak (FM1 88-84 repeating from tick
2040, and PSG2 84-83-81-79 from tick 1920) stays on the named
PSG square instead of the Marimba. A unison synth-voice
harmony doubling beside the melody (the second choir, Green
Hill FM4+FM5 from tick 31230, 0:25) becomes the zone's named
Strings one octave above the written octave (79-86 on Green Hill; two octaves sounded too thin), synth brass
above pitch 76 drops an octave, synth-voice choir goes up to
the presented octave, and strings/choir get velocity presence
inside the channel. Note-offs always use the transposed pitch
of their note-on, so a note crossing the intro-arpeggio
boundary (Green Hill FM1 pitch 88 at tick 5040) never sticks,
long named square-PSG notes get a 65% gate so the square
articulates instead of sustaining as one stuck note (Green
Hill PSG1/PSG2 from 0:04), and notes are forced off before a
preset change. When FluidSynth is available, the preset MIDI
also gets the measured stem balance (each channel rendered
alone with the SoundFont, target = bass RMS - 6 dB, gains via
velocity), so exporting the Green Hill SMPS from the source
reproduces the approved mapping, octaves and balance exactly:
all 1780 notes, 35 preset changes and velocities match the
reference package.

**Green Hill Zone fidelity: 93.2%** against the official
Sonic 1&2 Soundtrack (Disc 1 Mega Drive / Disc 2 Masa's Demo),
by this declared composite method: notes 25% (1780/1780 =
100%), named preset per voice 20% (18/18 voices = 100%),
presented octave rules 15% (intro Marimba ascending, square
PSG descending, brass, choir and Strings octaves = 100%),
stem balance 10% (mean deviation 1.3 dB from the bass target
= 93.7%), spectral bands 30% (5-65 s, 8 bands: 87.6% vs
Disc 1 and 71.3% vs Disc 2, average 79.5%). Timbre is still
the SoundFont's approximation, never the chip itself.

```sh
python3 md2midi.py song.s -o song.mid --instrumentos-exatos \
    --soundfont STH.sf2 --jogo S1 --zona GHZ
# -> song-presets.mid, to play with STH.sf2 loaded
fluidsynth STH.sf2 song-presets.mid
```

Example YM2612/Mega Drive SoundFonts (download them from the
authors; MD2MIDI does not redistribute third-party SoundFonts,
and each keeps its own license — check it on the artifact page):

- STH.sf2 (Sonic the Hedgehog Soundfont):
  https://musical-artifacts.com/artifacts/6271/STH.sf2
- YM2612 Soundfont v1.1:
  https://musical-artifacts.com/artifacts/9727/YM2612_Soundfont_v1.1.sf2
- Sonic 2 Prototype Soundfont:
  https://musical-artifacts.com/artifacts/7801/Sonic_2_Prototype_Soundfont.sf2
- YM2612:
  https://musical-artifacts.com/artifacts/10770/YM2612.sf2
- Sonic ERaZor Soundfont:
  https://musical-artifacts.com/artifacts/7304/Sonic_ERaZor_Soundfont.sf2
- Sonic 3 Movie Promo Cart Soundfont:
  https://musical-artifacts.com/artifacts/6698/Sonic_3_Movie_Promo_Cart_Soundfont.sf2
- SMPS Brass:
  https://musical-artifacts.com/artifacts/6488/SMPS_Brass.sf2
- General MEGA Drive SF2:
  https://musical-artifacts.com/artifacts/5962/General_MEGA_Drive_SF2_.sf2
- Defle2612 GM:
  https://musical-artifacts.com/artifacts/2176/Defle2612_GM.sf2
- YM2612 (1931):
  https://musical-artifacts.com/artifacts/1931/YM2612.sf2
- The Ultimate Megadrive Soundfont:
  https://musical-artifacts.com/artifacts/24/The_Ultimate_Megadrive_Soundfont.zip
- GenesiSF:
  https://www.musical-artifacts.com/artifacts/6423/GenesiSF.SF2
- The Absolute Sega FM Soundfont V2:
  https://musical-artifacts.com/artifacts/2268/The_Absolute_Sega_FM_Soundfont_V2.sf2
- GEMS.sf2:
  https://www.mediafire.com/file/20mxd07txfhs8w7/GEMS.sf2/file
- Segapede:
  https://musical-artifacts.com/artifacts/4560/Segapede.sf2
- More: https://musical-artifacts.com/artifacts?utf8=%E2%9C%93&q=mega+drive

Tested with `--soundfont`: STH.sf2 (named presets per zone),
GenesiSF and a Sonic 2 bank (GM-family names). The others are
catalogued examples; Musical Artifacts blocks automated
download, so grab them in the browser and pass the file path.

## How each input is read

- **`.fur`**: patterns, instruments and samples are read directly.
  Channel names and instrument names ("FM lead", "Kick … (PCM1)")
  are used as hints; the FM patch still goes through distance
  matching. DualPCM channels arrive already separated, so drums
  are exact. Tempo comes from the module's ticks-per-second.
- **`.vgm`/`.vgz`**: the register log is replayed. FM notes come
  from key-on/key-off + F-number/block frequency, the patch from
  the register state at key-on, pan from register `0xB4`, PSG
  from period/volume. Frequency changes under a held note become
  pitch bend (up to ±2 semitones). The DAC — where DualPCM lives,
  two PCM channels mixed into one — is analyzed for onsets, and
  kick vs snare is separated by zero-crossing rate. Tempo is the
  sixteenth-note grid that best quantizes the onsets.
- **SMPS `.bin`** (Sonic 1 driver): header, channel streams and
  FM voices are parsed; DAC sample IDs map to GM drums, the
  noise PSG becomes hi-hat, tempo comes from the driver's
  frames-per-unit at 60 Hz. Loops are not expanded (counted in
  the audit).
- **SMPS2ASM `.asm`** (Sonic 1 and Sonic 2 disassembly source):
  the `smpsHeader*` header, DAC/FM/PSG channels and `smpsVc*` FM
  voices are interpreted — notes with persistent durations,
  call/return, counted loops, pan, cumulative alter-volume/
  alter-pitch, note-fill as gate, no-attack as tie/legato, and
  named DAC samples (`dKick`, `dSnare`, timpani, claps…) mapped
  per game to GM drums. The final jump (song loop) is expanded
  to intro + loop ×2, with the loop point declared in the
  audit; tempo changes (`smpsSetTempoMod`) become a MIDI tempo
  map. Tempo: Sonic 1 (68k) frames/unit =
  `divider*tempo/(tempo-1)`, Sonic 2 (Z80) =
  `divider*256/tempo`, at 60 Hz, with units-per-quarter from
  the onset grid. Validated on all 50 songs of both games
  (channels loop in sync; shared jingles match note for note).
  Converted game music itself is never committed here.

## Round-trip results (2026-12-28)

Measured against the original MIDIs that MID2MD arranged
(onset-in-sixteenths + pitch, precision/recall):

| Case | Melody | Bass | Drums |
|---|---|---|---|
| Original example "Vidro e Sol", `.fur` | 31/31 (100%) | 32/32 (100%) | kick 100%, snare/hat recall 100% |
| Game track, `.fur` | 97/97 (100%) | 248/248 (100%) | 718/738 (97.3%) |
| Game track, `.vgz` | 97/97 (100%) | 248/248 (100%) | recall 93.9%, precision 90.1% |
| Game track, SMPS `.bin` | 97/97 (100%) | 248/248 (100%) | 718/738 (97.3%) |

Full loop MIDI → MID2MD → MD2MIDI → MID2MD also works: the
recovered MIDI re-arranges with 100% complete triads on strong
beats for the example song. Note that a recovered MIDI only
contains what survived the Mega Drive arrangement (11 channels),
not the original's full polyphony — that thinning is MID2MD's
arrangement decision, declared in its audit, not a loss here.

Demo: [`exemplos/`](exemplos/) has the original example's `.fur`
and the `.mid` MD2MIDI recovered from it, with its audit.

## Honest limits

- Exact FM timbre does not fit in GM alone: without the SF2, use
  the `-gm.mid` (correct GM program per voice); with
  `--instrumentos-exatos` the SF2 renders the original patch
  (multisampled per octave;
  long envelopes and pitch bend are sample approximations).
- DualPCM mixes two PCM channels into one DAC: in `.vgm` the
  kick/snare split is a waveform heuristic (toms may merge into
  snare); in `.fur` the channels are separate and exact.
- Tempo/time signature are estimated from the grid and declared;
  force them with `--bpm`/`--compasso` when you know better.
- SMPS `.bin` targets the Sonic 1 driver layout; SMPS2ASM
  `.asm` covers Sonic 1 and 2. Other drivers (Sonic 3K, GEMS,
  Echo…) are future work, as are `.vgm` files with other chips
  (counted in the audit, ignored). Modulation, fine detune and
  PSG envelopes are counted as losses, and a sustained PSG noise
  does not become hi-hat retriggers.

---

# MD2MIDI (Português)

**Música de Mega Drive / Sega Genesis de volta para MIDI** — o
inverso do [MID2MD](https://github.com/AndrewLimaOS/mid2md), com
a mesma preocupação instrumental e distributiva.

O MD2MIDI lê música de Mega Drive e escreve um `.mid` formato 1,
uma trilha por canal, onde cada canal é classificado por função
musical e recebe o instrumento General MIDI mais próximo:

- **Entradas**: `.fur` do Furnace (YM2612 DualPCM ou clássico +
  PSG SN76489), `.vgm`/`.vgz` (log de registradores YM2612 +
  SN76489, incluindo DualPCM), `.bin` SMPS do Sonic 1 e fonte
  `.asm` SMPS2ASM dos disassemblies de Sonic 1 e Sonic 2.
- **Classificação por função**: cada canal FM/PSG/PCM é
  classificado como melodia, contramelodia, baixo, harmonia,
  arpejo, rítmica ou bateria pelas notas, registro, densidade e
  patch — a mesma preocupação distributiva que o MID2MD aplica
  no sentido contrário.
- **Mapeamento instrumental**: cada patch FM volta para o
  programa GM mais próximo comparando os 4 operadores com a
  mesma tabela família→patch que o MID2MD usa no GM→FM. PSG
  quadrada vira lead square; noise e PCM/DAC viram bateria GM
  no canal 10 (kick/snare/tom/hat/crash identificados pelo nome
  do sample, pelo padrão ou pela forma de onda do DAC).
- **Pan, volume e velocity** traduzidos; **andamento e compasso**
  estimados e declarados na auditoria.
- **Auditoria JSON** no espírito do MID2MD: decisões por canal,
  confiança e o que se perde (timbre FM exato não cabe em GM;
  efeitos de tracker/driver sem equivalente MIDI são contados,
  nunca fingidos).

Autor: **Andrew Lima** · Licença: MIT · Changelog:
[CHANGELOG.md](CHANGELOG.md) (atual: v0.12.5)

> **Aviso de auxílio de IA**: o MD2MIDI é um projeto de Andrew
> Lima, desenvolvido com auxílio de IA (Muse). As ideias, regras,
> decisões e o veredito final são dele.

## Instalação

O MD2MIDI roda em **Windows, macOS e Linux** só com **Python 3**
— biblioteca padrão, nada mais para instalar.

**1. Instale o Python 3**

- Windows: baixe em [python.org](https://www.python.org/downloads/)
  e marque **"Add python.exe to PATH"** na instalação.
- macOS: baixe em [python.org](https://www.python.org/downloads/)
  ou `brew install python`.
- Linux: `sudo apt install python3` (Debian/Ubuntu),
  `sudo dnf install python3` (Fedora) ou
  `sudo pacman -S python` (Arch).

Confira: `python3 --version` (no Windows, `python --version`).

**2. Baixe o MD2MIDI**

```sh
git clone https://github.com/AndrewLimaOS/md2midi.git
cd md2midi
```

Sem Git? Use o botão verde **Code → Download ZIP** no GitHub e
descompacte onde quiser.

**3. Rode**

Mais fácil: arraste um `.fur`, `.vgm`, `.vgz` ou `.bin` SMPS para
o lançador do seu sistema — `MD2MIDI.bat` (Windows),
`MD2MIDI.command` (macOS) ou `md2midi.sh` (Linux). No macOS/Linux,
se o lançador não rodar, torne executável uma vez:
`chmod +x md2midi.sh`.

Pelo terminal:

```sh
python3 md2midi.py musica.fur
```

Primeiro teste com o exemplo original incluído:

```sh
python3 md2midi.py exemplos/vidro-e-sol-md.fur
```

**Problemas comuns**

- "python não é reconhecido" (Windows): reinstale o Python com
  **"Add python.exe to PATH"** marcado, ou use o lançador `py`:
  `py md2midi.py musica.fur`.
- macOS bloqueia o lançador: clique com botão direito → Abrir, uma vez.

## Uso

Requer Python 3 (só biblioteca padrão).

```sh
python3 md2midi.py musica.fur                # -> musica-md2midi.mid + auditoria
python3 md2midi.py musica.vgz -o musica.mid
python3 md2midi.py musica.bin --bpm 150 --compasso 4/4
python3 md2midi.py "Mus81 - GHZ.asm" -o ghz.mid
```

Ou arraste um `.fur`/`.vgm`/`.vgz`/`.bin` SMPS/`.asm` SMPS2ASM
para o `MD2MIDI.bat` (Windows), `MD2MIDI.command` (macOS) ou
`md2midi.sh` (Linux).

Opções: `-o/--saida`, `--titulo`, `--bpm` (força o andamento),
`--compasso` (força o compasso, ex.: `3/4`), `--sem-auditoria`,
`--instrumentos-exatos` (SF2 exato + patches `.opm`, abaixo),
`--sf2 <caminho>`, `--patches <pasta>`.

## Instrumentos exatos (GM + SF2)

Um `.mid` só referencia números de programa, então timbre exato
pede um banco. Com `--instrumentos-exatos`, o MD2MIDI também gera
um **SoundFont `.sf2`** e patches editáveis **`.opm`**:

```sh
python3 md2midi.py musica.s -o musica.mid --instrumentos-exatos
# -> musica.mid + musica-exatos.sf2 + musica-gm.mid + musica-patches/*.opm
fluidsynth musica-exatos.sf2 musica.mid   # patches FM originais
```

- Cada voz FM única vira um preset SF2 renderizado do **patch
  YM2612 original** (algoritmo, multiplicadores, detune, TL,
  envelope AR/D1R/D2R/SL/RR com a tabela de taxas efetivas do
  chip e rate scaling, feedback pela média das 2 amostras
  anteriores; raízes de multisample centradas na faixa usada,
  nunca a mais de 6 semitons da nota; loop só quando o nível
  audível do carrier sustenta de verdade, com o decay D2R
  continuando como envelope SF2 sobre o loop). PSG
  quadrada/noise e bateria entram também (samples DAC
  originais quando extraíveis da fonte; sintetizados e
  declarados quando não; bateria no banco 128 do SF2).
- **O volume é codificado uma vez só, na velocity, como
  atenuação verdadeira em dB** (volume SMPS = offset de TL dos
  carriers, 0,75 dB/passo; PSG 2 dB/passo; curva quadrática de
  velocity do SF2/GM, CC7 fixo em 127), calibrado stem a stem
  contra renders VGM de referência. O MIDI GM comprime essa
  faixa de atenuação p/ o balanço sobreviver num font GM
  comum.
- Cada preset do SF2 fica em **banco 0 com programa único**: o
  **programa GM do instrumento como apresentado na música**
  (voz synth 54 na melodia principal, metais synth 62 nos
  stabs/acordes de metais, cordas ensemble 48 no fundo de
  ensemble genuíno, cordas synth 50, baixo synth 38, lead
  square 80) ou, quando outra voz já ocupou esse programa, o
  alternativo mais próximo da mesma família GM (metais synth
  62→63→61, ensemble 48→49→50...). O MIDI exato só usa
  program change em banco 0 — nada de bank select de variante,
  porque bank select não é portável: o FluidSynth ignora o
  CC32/LSB e usa só o CC0/MSB (medido: nota isolada em banco
  LSB 1/2/3 renderizou bit a bit igual ao banco 0), então o
  MP3 de prova renderizado com FluidSynth tocava sempre a voz
  do banco 0 enquanto um player que honra o LSB tocava a
  variante — o MP3 e o SoundFont divergiam. Programa único em
  banco 0 soa igual em qualquer player: com o SF2 carregado,
  cada voz é o patch YM2612 original; sem o SF2, um player GM
  comum toca instrumento da mesma família — nunca piano.
  Bateria é canal 10 programa 0 sem bank select (padrão GM; o
  preset de percussão do SF2 fica no banco 128). Um
  **`-gm.mid`** separado carrega o programa GM preferido de
  cada voz com o balanço comprimido para font GM comum.
- O programa GM por voz é função determinística de (patch,
  função do canal) — mesmo patch + mesma função = mesmo GM
  sempre, e as regras por função impedem a melodia de virar
  baixo/pizzicato/acordeão — com tabela de vozes SMPS
  conhecidas conferidas pela apresentação de cada parte na
  trilha/demo do compositor (aproximação Masa's Demo: melodia
  principal é voz synth, não trompete; acordes de metais são
  metais synth, não Rhodes/piano elétrico; ensemble genuíno
  fica cordas ensemble — Green Hill, Emerald Hill, Chemical
  Plant, Aquatic Ruin e Hidden Palace). O VGM/log de
  registradores serve p/ notas e estrutura, não como
  referência de timbre. Balanço pela apresentação, conferido contra o álbum
  oficial Sonic 1&2 Soundtrack (2011, discos Mega Drive +
  Masa's Demo): baixo presente (+8 dB), melodia +3 dB,
  fundo de harmonia/ensemble +3 dB, lead square PSG mais
  baixo (-10 dB, abaixo da melodia).
- **Notas de metais synth vão na altura apresentada.** As
  vozes de brass do SMPS são escritas graves porque o
  carrier do patch multiplica a frequência (vozes de acorde
  da Green Hill têm carrier MUL=4: B2 escrito soa B4 no
  chip, medido no álbum de 2011 nos dois discos: acorde em
  64/67/71 enquanto o MIDI GM tocava 40/43/47). Instrumento
  GM soa na altura da nota, sem o MUL do carrier, então as
  notas de metais synth (GM 62/63, MUL do carrier potência
  de 2 acima de 1) sobem a oitava do carrier (+12/+24/+36)
  no MIDI GM e no exato; no SF2 exato a raiz do sample
  acompanha o deslocamento e o som não muda. Os presets
  exatos também são registrados por uso/função, então o
  metais synth principal fica no programa 62 em vez de cair
  no alternativo 61/63 só porque outra voz registrou antes.
- Os `.opm` carregam o patch cru por voz para editores
  Furnace/OPM; o `indice.json` mapeia programa SF2 + programa GM aos
  parâmetros do patch.

## Opcional: converter p/ presets de um SoundFont (`--soundfont`)

Opcionalmente, o MD2MIDI escolhe os presets da música a partir
dos **nomes dos presets dentro de um SoundFont que você
passa** — por exemplo o STH.sf2 do Sonic, ou outros
SoundFonts da família YM2612/Mega Drive do Musical Artifacts.
Ele lê os nomes dos presets do cabeçalho do SF2 (a mesma lista
do Polyphone: banco, programa, nome como `S1 GHZ Choir`),
escolhe o melhor preset por voz/função/fase pelo nome (jogo +
fase + instrumento) e gera um **`<nome>-presets.mid`** extra
mapeado p/ esse SoundFont, além do MIDI GM/exato. Sem preset
nomeado da fase, vence a família/programa mais próximo — o
timbre de uma música nunca é forçado nas outras. Valem as
regras de registro/volume aprendidas no ouvido: arpejo da
intro usa o preset Marimba/Chime nomeado da fase só no
crescente até o pico (Green Hill FM1/FM3 ticks 0-1920, pico
88 em 1,6 s); o decrescente depois do pico (FM1 88-84
repetindo do tick 2040, e PSG2 84-83-81-79 do tick 1920)
fica no square PSG nomeado em vez da Marimba. Dobra de
harmonia de voz synth em uníssono junto da melodia (o
segundo choir, Green Hill FM4+FM5 do tick 31230, 0:25) vira
as Strings nomeadas da fase uma oitava acima da escrita (79-86 na Green Hill; duas oitavas soaram finas demais),
metais synth acima da nota 76 descem uma oitava, choir de voz
synth sobe p/ a oitava apresentada, e strings/choir ganham
presença de velocity dentro do canal. Note-off usa sempre a
altura transposta do note-on, então nota que cruza a fronteira
do arpejo da intro (Green Hill FM1 nota 88 no tick 5040)
nunca fica presa, nota longa em square PSG nomeado tem gate
de 65% p/ articular em vez de sustentar como nota presa
(PSG1/PSG2 da Green Hill a partir dos 0:04), e nota é
desligada antes de troca de preset. Com FluidSynth
disponível, o MIDI de presets também ganha o balanço medido
por stem (cada canal renderizado sozinho com o SoundFont,
alvo = RMS do baixo - 6 dB, ganhos via velocity), então
exportar o SMPS da Green Hill a partir do fonte reproduz
exatamente o mapeamento, as oitavas e o balanço aprovados:
todas as 1780 notas, 35 trocas de preset e velocities batem
com o pacote de referência.

**Fidelidade da Green Hill Zone: 93,2%** contra a trilha
oficial Sonic 1&2 Soundtrack (Disc 1 Mega Drive / Disc 2
Masa's Demo), por este método composto declarado: notas 25%
(1780/1780 = 100%), preset nomeado por voz 20% (18/18 vozes
= 100%), regras de oitava apresentada 15% (intro Marimba
crescente, square PSG decrescente, oitavas de brass, choir e
Strings = 100%), balanço por stem 10% (desvio médio 1,3 dB
do alvo do baixo = 93,7%), bandas espectrais 30% (5-65 s, 8
bandas: 87,6% vs Disc 1 e 71,3% vs Disc 2, média 79,5%). O
timbre continua sendo a aproximação do SoundFont, nunca o
chip em si.

```sh
python3 md2midi.py musica.s -o musica.mid --instrumentos-exatos \
    --soundfont STH.sf2 --jogo S1 --zona GHZ
# -> musica-presets.mid, p/ tocar com o STH.sf2 carregado
fluidsynth STH.sf2 musica-presets.mid
```

Exemplos de SoundFonts YM2612/Mega Drive (baixe dos autores;
o MD2MIDI não redistribui SoundFont de terceiros, e cada um
mantém sua licença — confira na página do artefato):

- STH.sf2 (Sonic the Hedgehog Soundfont):
  https://musical-artifacts.com/artifacts/6271/STH.sf2
- YM2612 Soundfont v1.1:
  https://musical-artifacts.com/artifacts/9727/YM2612_Soundfont_v1.1.sf2
- Sonic 2 Prototype Soundfont:
  https://musical-artifacts.com/artifacts/7801/Sonic_2_Prototype_Soundfont.sf2
- YM2612:
  https://musical-artifacts.com/artifacts/10770/YM2612.sf2
- Sonic ERaZor Soundfont:
  https://musical-artifacts.com/artifacts/7304/Sonic_ERaZor_Soundfont.sf2
- Sonic 3 Movie Promo Cart Soundfont:
  https://musical-artifacts.com/artifacts/6698/Sonic_3_Movie_Promo_Cart_Soundfont.sf2
- SMPS Brass:
  https://musical-artifacts.com/artifacts/6488/SMPS_Brass.sf2
- General MEGA Drive SF2:
  https://musical-artifacts.com/artifacts/5962/General_MEGA_Drive_SF2_.sf2
- Defle2612 GM:
  https://musical-artifacts.com/artifacts/2176/Defle2612_GM.sf2
- YM2612 (1931):
  https://musical-artifacts.com/artifacts/1931/YM2612.sf2
- The Ultimate Megadrive Soundfont:
  https://musical-artifacts.com/artifacts/24/The_Ultimate_Megadrive_Soundfont.zip
- GenesiSF:
  https://www.musical-artifacts.com/artifacts/6423/GenesiSF.SF2
- The Absolute Sega FM Soundfont V2:
  https://musical-artifacts.com/artifacts/2268/The_Absolute_Sega_FM_Soundfont_V2.sf2
- GEMS.sf2:
  https://www.mediafire.com/file/20mxd07txfhs8w7/GEMS.sf2/file
- Segapede:
  https://musical-artifacts.com/artifacts/4560/Segapede.sf2
- Mais: https://musical-artifacts.com/artifacts?utf8=%E2%9C%93&q=mega+drive

Testados com `--soundfont`: STH.sf2 (presets nomeados por
fase), GenesiSF e um banco Sonic 2 (nomes de família GM). Os
demais são exemplos catalogados; o Musical Artifacts bloqueia
download automatizado, então baixe no navegador e passe o
caminho do arquivo.

## Como cada entrada é lida

- **`.fur`**: patterns, instrumentos e samples lidos direto.
  Nomes de canal e instrumento ("FM lead", "Kick … (PCM1)")
  servem de dica; o patch FM passa mesmo assim pelo casamento
  por distância. Os canais DualPCM já vêm separados, então a
  bateria é exata. O andamento vem dos ticks por segundo do
  módulo.
- **`.vgm`/`.vgz`**: o log de registradores é reproduzido. Notas
  FM vêm de key-on/key-off + frequência F-number/bloco, o patch
  do estado dos registradores no key-on, o pan do registrador
  `0xB4`, o PSG de período/volume. Mudança de frequência com a
  nota segurada vira pitch bend (até ±2 semitons). O DAC — onde
  mora o DualPCM, dois canais PCM misturados num só — é
  analisado em busca de onsets, e kick/snare se separam pela
  taxa de cruzamentos de zero. O andamento é a grade de
  semicolcheia que melhor quantiza os onsets.
- **`.bin` SMPS** (driver Sonic 1): header, streams dos canais e
  vozes FM analisados; IDs de sample do DAC viram bateria GM, o
  PSG de noise vira hi-hat, o andamento vem dos frames por
  unidade do driver a 60 Hz. Loops não são expandidos (contados
  na auditoria).
- **`.asm` SMPS2ASM** (fonte dos disassemblies de Sonic 1 e 2):
  o header `smpsHeader*`, os canais DAC/FM/PSG e as vozes FM
  `smpsVc*` são interpretados — notas com duração persistente,
  call/return, loops com contador, pan, alter-volume/
  alter-pitch acumulativos, note-fill como gate, no-attack como
  tie/legato, e samples nomeados do DAC (`dKick`, `dSnare`,
  tímpanos, claps…) mapeados por jogo para bateria GM. O jump
  final (loop da música) é expandido até intro + loop ×2, com
  o loop point declarado na auditoria; mudanças de andamento
  (`smpsSetTempoMod`) viram mapa de andamento no MIDI.
  Andamento: Sonic 1 (68k) frames/unidade =
  `divider*tempo/(tempo-1)`, Sonic 2 (Z80) =
  `divider*256/tempo`, a 60 Hz, com unidades/semínima pela
  grade dos onsets. Validado nas 50 músicas dos dois jogos
  (canais em sincronia no loop; jingles compartilhados batem
  nota a nota). Música de jogo convertida nunca é commitada
  aqui.

## Resultados de ida e volta (28/12/2026)

Medidos contra os MIDIs originais que o MID2MD arranjou
(onset em semicolcheia + pitch, precisão/recall):

| Caso | Melodia | Baixo | Bateria |
|---|---|---|---|
| Exemplo original "Vidro e Sol", `.fur` | 31/31 (100%) | 32/32 (100%) | kick 100%, snare/hat recall 100% |
| Música de jogo, `.fur` | 97/97 (100%) | 248/248 (100%) | 718/738 (97,3%) |
| Música de jogo, `.vgz` | 97/97 (100%) | 248/248 (100%) | recall 93,9%, precisão 90,1% |
| Música de jogo, SMPS `.bin` | 97/97 (100%) | 248/248 (100%) | 718/738 (97,3%) |

O ciclo completo MIDI → MID2MD → MD2MIDI → MID2MD também
funciona: o MIDI recuperado rearranja com tríade completa em
100% dos tempos fortes na música de exemplo. Note que o MIDI
recuperado só contém o que sobreviveu ao arranjo Mega Drive
(11 canais), não a polifonia inteira do original — esse
enxugamento é decisão de arranjo do MID2MD, declarada na
auditoria dele, não uma perda daqui.

Demonstração: [`exemplos/`](exemplos/) tem o `.fur` do exemplo
original e o `.mid` que o MD2MIDI recuperou dele, com a
auditoria.

## Limites honestos

- Timbre FM exato não cabe só em GM: sem o SF2, cada voz toca
  seu programa GM certo; com `--instrumentos-exatos` o SF2
  renderiza o patch original (multisample por oitava; envelope
  longo e pitch bend são aproximações do sample).
- O DualPCM mistura dois canais PCM num DAC só: no `.vgm` a
  separação kick/snare é heurística pela forma de onda (tons
  podem se fundir à caixa); no `.fur` os canais vêm separados e
  exatos.
- Andamento/compasso são estimados da grade e declarados; force
  com `--bpm`/`--compasso` se souber melhor.
- O `.bin` SMPS mira o layout do driver Sonic 1; o `.asm`
  SMPS2ASM cobre Sonic 1 e 2. Outros drivers (Sonic 3K, GEMS,
  Echo…) são trabalho futuro, assim como `.vgm` com outros
  chips (contados na auditoria, ignorados). Modulação, detune
  fino e envelopes PSG são contados como perda, e noise PSG
  sustentado não vira retrigger de hi-hat.

## Graphical interface (Qt) / Interface gráfica (Qt)

EN: `md2midi_gui.py` is a Qt (PySide6) window for Windows, Linux and
macOS: drag .fur/.vgm/.vgz/.bin/.asm/.s files in, optionally enable
exact instruments or pick a named-preset SoundFont with game/zone,
press Convert and read the same log as the CLI, with a button to open
the output folder. Install with `pip install -r requirements-gui.txt`,
then run `MD2MIDI-GUI.bat` (Windows), `./md2midi-gui.sh`
(Linux/macOS) or `python md2midi_gui.py`. A windowed single-file build
is available via `pyinstaller packaging/md2midi-gui.spec` (the same
executable also runs the CLI with `--cli`). The CLI itself stays
stdlib-only. `requirements-gui.txt` pins PySide6 < 6.10 on purpose:
Qt 6.10+ official binaries raised the CPU baseline and crash with
"Illegal instruction" on old CPUs without AVX (e.g. Sandy Bridge
Celeron/Pentium); the Linux GUI release asset (`MD2MIDI-GUI-linux`) is
built with PySide6 6.9.x for those machines.

PT: `md2midi_gui.py` é uma janela Qt (PySide6) para Windows, Linux e
macOS: arraste arquivos .fur/.vgm/.vgz/.bin/.asm/.s, ative
opcionalmente os instrumentos exatos ou escolha um SoundFont de
presets nomeados com jogo/zona, aperte Converter e leia o mesmo log da
CLI, com botão para abrir a pasta de saída. Instale com
`pip install -r requirements-gui.txt` e rode `MD2MIDI-GUI.bat`
(Windows), `./md2midi-gui.sh` (Linux/macOS) ou
`python md2midi_gui.py`. Executável único sem console:
`pyinstaller packaging/md2midi-gui.spec` (o mesmo executável roda a CLI
com `--cli`). A CLI continua só com a stdlib. O `requirements-gui.txt`
fixa PySide6 < 6.10 de propósito: os binários oficiais do Qt 6.10+
subiram a base de CPU e caem com "Instrução ilegal" em CPUs antigas
sem AVX (ex.: Celeron/Pentium Sandy Bridge); o executável Linux da GUI
na release (`MD2MIDI-GUI-linux`) é montado com PySide6 6.9.x pra essas
máquinas.
