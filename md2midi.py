#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MD2MIDI — o inverso do MID2MD.

Lê música de Mega Drive / Sega Genesis (.fur do Furnace com
YM2612 DualPCM ou clássico + SN76489, .vgm/.vgz com YM2612 +
SN76489 incluindo DualPCM, .bin SMPS do Sonic 1 e
.asm SMPS2ASM do Sonic 1 e do Sonic 2 e .s fonte
SMPS original da era Sonic 1/2) e devolve um
.mid formato 1, uma trilha por canal, com a mesma preocupação
instrumental e distributiva do MID2MD:

- cada canal FM/PSG/PCM é classificado por função musical
  (melodia, contramelodia, baixo, harmonia, arpejo, rítmica,
  bateria) pela análise de notas, registro, densidade e patch;
- o patch FM de cada canal volta para o programa GM mais
  próximo, casando os parâmetros dos 4 operadores contra a
  mesma tabela família->patch que o MID2MD usa no sentido
  contrário (inverso do mapa GM->FM);
- PSG quadrada vira lead square, noise e PCM/DAC viram bateria
  GM no canal 10 (kick/snare/tom/hat/crash identificados pelo
  nome do sample, pelo padrão ou pela forma de onda do DAC);
- pan, volume e velocity são traduzidos; andamento e compasso
  são estimados e declarados na auditoria;
- auditoria JSON no espírito do MID2MD: decisões por canal,
  confiança e o que se perde (timbre FM exato não cabe em GM,
  efeitos de tracker/driver sem equivalente, etc.).

Autor: Andrew Lima. Projeto desenvolvido com auxílio de IA;
ideias, regras, decisões e veredito de Andrew Lima.
Licença MIT. Python 3, só biblioteca padrão.
"""

import argparse
import array
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zlib
from collections import Counter

AUTOR = 'Andrew Lima'
PPQ = 480

# ------------------------------------------------------------------
# Tabelas instrumentais (espelho do MID2MD)
# ------------------------------------------------------------------
# Família -> programa GM representativo (inverso de
# familia_do_programa do MID2MD: o programa mais típico da
# família, não uma promessa de timbre idêntico).
FAMILIA_PROGRAMA = {
    'lead': 80, 'lead_soft': 81, 'pad': 89, 'cordas': 48,
    'dist': 30, 'muted': 28, 'baixo': 33, 'baixo_synth': 38,
    'harpa': 46, 'piano': 0, 'epiano': 4, 'orgao': 16,
    'guitarra_limpa': 27, 'brass': 61, 'brass_synth': 62,
    'reed': 68, 'flauta': 73,
    'sino': 9, 'coro': 52, 'cravo': 6, 'clav': 7, 'celesta': 8,
    'marimba': 12, 'orgao_hammond': 16, 'orgao_igreja': 19,
    'acordeao': 21, 'violao': 25, 'baixo_acustico': 32,
    'baixo_eletrico': 33, 'cordas_solo': 40,
    'cordas_ensemble': 48, 'cordas_synth': 50,
    'voz_synth': 54,
    'pizzicato': 45, 'trompete': 56,
    'trombone': 57, 'sax': 65, 'clarinete': 71,
    'percussivo': 47, 'etnico': 104, 'fx_synth': 96,
    'kick_fm': None,  # vira bateria GM 36
}

# Bateria GM (canal 10)
DRUM = {'kick': 36, 'snare': 38, 'clap': 39, 'tom_baixo': 45,
        'tom': 47, 'tom_alto': 50, 'hat_fechado': 42,
        'hat_aberto': 46, 'crash': 49, 'ride': 51, 'perc': 75}

CARRIERS = {0: (3,), 1: (3,), 2: (3,), 3: (3,), 4: (1, 3),
            5: (1, 2, 3), 6: (1, 2, 3), 7: (0, 1, 2, 3)}


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(round(v))))


def _deslocamento_brass_synth(patch, programa_gm):
    """Semitons a somar à nota escrita de uma voz Synth
    Brass (GM 62/63) p/ ela soar na oitava apresentada.

    As vozes de brass do SMPS são escritas graves porque o
    carrier do patch multiplica a frequência: na Green Hill
    as vozes de acorde (FM3/FM4/FM5) têm carriers MUL=4, a
    nota escrita 47 (B2) soa 71 (B4) no chip — medido no
    álbum oficial Sonic 1&2 (2011), Disc 1 Mega Drive e
    Disc 2 Masa's Demo: acorde em 64/67/71, enquanto o
    MIDI GM tocava 40/43/47, 24 semitons abaixo (feedback
    do Athrio, 29/12/2026: "o Synth Brass do GM e da exata
    não estão na oitava correta e no patch correto"). Um
    instrumento GM soa na altura da nota, sem o MUL do
    carrier, então a nota do MIDI (GM e exato) vai na
    altura apresentada; no SF2 exato a raiz do sample
    acompanha o deslocamento e o som não muda.

    Só brass synth e só quando o carrier audível dominante
    é potência de 2 maior que 1 (MUL 2/4/8 = +12/+24/+36);
    MUL 3/5/6/7 é timbre harmônico, fundamental continua
    sendo a nota escrita. As outras famílias ficam como
    estão (melodia/baixo/ensemble/square validados pelo
    ouvido do Athrio na v0.10.0)."""
    if programa_gm not in (62, 63) or not patch:
        return 0
    alg, _fb, ops = patch
    carriers = [ops[i] for i in CARRIERS.get(alg, (3,))]
    tl_min = min(op[2] for op in carriers)
    audiveis = [op for op in carriers if op[2] <= tl_min + 16]
    muls = [op[1] for op in audiveis if op[1] > 1]
    if not muls:
        return 0
    mul = min(muls)
    if mul & (mul - 1):
        return 0
    return 12 * (mul.bit_length() - 1)


# Tabelas espelhadas do MID2MD (mesma fonte de verdade
# instrumental): patches FM por familia e nomes GM.
PATCHES_MID2MD = {'lead': (4, 5, [(1, 1, 12, 31, 9, 2, 1, 6), (1, 1, 0, 31, 8, 2, 1, 6), (2, 2, 18, 31, 10, 2, 1, 6), (1, 1, 4, 31, 9, 2, 1, 6)]), 'lead_soft': (4, 2, [(1, 1, 22, 28, 12, 5, 3, 8), (1, 1, 8, 28, 11, 5, 3, 8), (2, 2, 28, 28, 12, 5, 3, 8), (1, 1, 12, 28, 11, 5, 3, 8)]), 'pad': (6, 2, [(1, 1, 25, 13, 6, 0, 0, 7), (1, 1, 23, 13, 6, 0, 0, 7), (5, 2, 30, 12, 6, 0, 0, 7), (5, 3, 30, 12, 6, 0, 0, 7)]), 'cordas': (5, 1, [(1, 1, 22, 17, 6, 0, 0, 7), (1, 1, 20, 17, 6, 0, 0, 7), (5, 2, 27, 15, 6, 0, 0, 7), (5, 1, 23, 15, 6, 0, 0, 7)]), 'dist': (0, 6, [(1, 1, 18, 31, 7, 1, 0, 6), (1, 1, 22, 31, 7, 1, 0, 6), (1, 1, 24, 31, 8, 1, 0, 6), (1, 1, 18, 31, 6, 1, 0, 6)]), 'muted': (4, 2, [(1, 1, 20, 31, 16, 10, 5, 8), (1, 1, 20, 31, 15, 9, 5, 8), (3, 3, 29, 31, 16, 10, 5, 8), (1, 1, 26, 31, 15, 9, 5, 8)]), 'baixo': (4, 4, [(1, 1, 14, 31, 9, 1, 0, 6), (1, 1, 8, 31, 8, 1, 0, 6), (0, 0, 16, 31, 10, 1, 0, 6), (1, 1, 13, 31, 9, 1, 0, 6)]), 'baixo_synth': (4, 3, [(1, 1, 18, 31, 10, 1, 0, 6), (1, 1, 12, 31, 9, 1, 0, 6), (0, 0, 10, 31, 11, 1, 0, 6), (1, 1, 18, 31, 10, 1, 0, 6)]), 'harpa': (4, 1, [(1, 1, 20, 31, 13, 8, 4, 8), (1, 1, 13, 31, 12, 7, 4, 8), (2, 2, 27, 31, 13, 8, 4, 8), (1, 1, 19, 31, 12, 7, 4, 8)]), 'piano': (4, 3, [(1, 1, 14, 31, 14, 6, 5, 7), (1, 1, 4, 31, 12, 5, 4, 7), (2, 2, 22, 31, 16, 8, 5, 7), (1, 1, 8, 31, 13, 6, 4, 7)]), 'epiano': (5, 2, [(1, 1, 20, 31, 12, 6, 4, 7), (1, 1, 8, 31, 10, 5, 3, 7), (5, 2, 28, 31, 14, 8, 5, 7), (5, 1, 14, 31, 11, 6, 4, 7)]), 'orgao': (7, 0, [(1, 1, 18, 31, 4, 0, 0, 6), (1, 2, 24, 31, 4, 0, 0, 6), (1, 3, 30, 31, 4, 0, 0, 6), (1, 4, 36, 31, 4, 0, 0, 6)]), 'guitarra_limpa': (4, 2, [(1, 1, 16, 31, 13, 7, 4, 7), (1, 1, 6, 31, 11, 6, 4, 7), (2, 2, 26, 31, 15, 9, 5, 7), (1, 1, 12, 31, 12, 7, 4, 7)]), 'brass': (4, 3, [(1, 1, 16, 24, 8, 2, 1, 6), (1, 1, 6, 24, 7, 2, 1, 6), (2, 2, 24, 22, 9, 2, 1, 6), (1, 1, 10, 24, 8, 2, 1, 6)]), 'reed': (4, 3, [(1, 1, 18, 26, 8, 3, 1, 6), (1, 1, 6, 26, 7, 3, 1, 6), (3, 3, 30, 24, 10, 4, 2, 6), (1, 1, 10, 26, 8, 3, 1, 6)]), 'flauta': (4, 1, [(1, 1, 30, 24, 8, 4, 2, 7), (1, 1, 8, 24, 7, 4, 2, 7), (2, 2, 38, 24, 10, 5, 3, 7), (1, 1, 12, 24, 8, 4, 2, 7)]), 'sino': (4, 2, [(1, 3, 18, 31, 10, 7, 5, 8), (1, 1, 6, 31, 9, 6, 4, 8), (1, 5, 30, 31, 12, 9, 6, 8), (1, 1, 12, 31, 10, 7, 5, 8)]), 'coro': (6, 1, [(1, 1, 26, 14, 6, 1, 0, 7), (1, 1, 24, 14, 6, 1, 0, 7), (5, 2, 32, 12, 6, 1, 0, 7), (5, 3, 34, 12, 6, 1, 0, 7)]), 'cravo': (4, 2, [(1, 1, 16, 31, 18, 12, 6, 8), (1, 1, 6, 31, 16, 10, 5, 8), (2, 2, 24, 31, 18, 12, 6, 8), (1, 1, 10, 31, 16, 10, 5, 8)]), 'clav': (4, 3, [(1, 1, 18, 31, 20, 14, 7, 9), (1, 1, 4, 31, 18, 12, 6, 9), (3, 3, 28, 31, 20, 14, 7, 9), (1, 1, 12, 31, 18, 12, 6, 9)]), 'celesta': (4, 1, [(1, 2, 24, 31, 10, 7, 5, 8), (1, 1, 10, 31, 9, 6, 4, 8), (1, 4, 34, 31, 12, 9, 6, 8), (1, 1, 16, 31, 10, 7, 5, 8)]), 'marimba': (4, 2, [(1, 1, 20, 31, 16, 11, 7, 8), (1, 1, 8, 31, 14, 9, 6, 8), (1, 4, 32, 31, 16, 11, 7, 8), (1, 1, 14, 31, 14, 9, 6, 8)]), 'orgao_hammond': (7, 0, [(1, 1, 16, 31, 6, 0, 0, 6), (1, 2, 22, 31, 6, 0, 0, 6), (1, 3, 28, 31, 6, 0, 0, 6), (1, 4, 34, 31, 6, 0, 0, 6)]), 'orgao_igreja': (7, 0, [(1, 1, 18, 22, 4, 0, 0, 5), (1, 2, 24, 22, 4, 0, 0, 5), (1, 1, 20, 22, 4, 0, 0, 5), (1, 3, 32, 22, 4, 0, 0, 5)]), 'acordeao': (5, 2, [(1, 1, 20, 20, 6, 1, 0, 6), (1, 1, 18, 20, 6, 1, 0, 6), (5, 2, 26, 20, 6, 1, 0, 6), (5, 2, 28, 20, 6, 1, 0, 6)]), 'violao': (4, 2, [(1, 1, 18, 31, 14, 8, 5, 7), (1, 1, 8, 31, 12, 7, 4, 7), (2, 2, 28, 31, 15, 9, 5, 7), (1, 1, 14, 31, 13, 7, 4, 7)]), 'baixo_acustico': (4, 3, [(1, 1, 16, 31, 11, 4, 2, 6), (1, 1, 8, 31, 10, 3, 1, 6), (0, 0, 20, 31, 12, 4, 2, 6), (1, 1, 15, 31, 11, 4, 2, 6)]), 'baixo_eletrico': (4, 4, [(1, 1, 13, 31, 9, 1, 0, 6), (1, 1, 7, 31, 8, 1, 0, 6), (0, 0, 15, 31, 10, 1, 0, 6), (1, 1, 12, 31, 9, 1, 0, 6)]), 'cordas_solo': (4, 2, [(1, 1, 20, 24, 7, 2, 1, 6), (1, 1, 8, 24, 6, 2, 1, 6), (2, 2, 30, 24, 8, 2, 1, 6), (1, 1, 13, 24, 7, 2, 1, 6)]), 'cordas_ensemble': (5, 1, [(1, 1, 24, 15, 6, 0, 0, 7), (1, 1, 22, 15, 6, 0, 0, 7), (5, 2, 29, 13, 6, 0, 0, 7), (5, 1, 25, 13, 6, 0, 0, 7)]), 'pizzicato': (4, 2, [(1, 1, 18, 31, 18, 12, 7, 8), (1, 1, 8, 31, 16, 10, 6, 8), (2, 2, 28, 31, 18, 12, 7, 8), (1, 1, 14, 31, 16, 10, 6, 8)]), 'trompete': (4, 4, [(1, 1, 14, 26, 9, 2, 1, 6), (1, 1, 4, 26, 8, 2, 1, 6), (2, 2, 22, 24, 10, 2, 1, 6), (1, 1, 9, 26, 9, 2, 1, 6)]), 'trombone': (4, 3, [(1, 1, 16, 22, 8, 2, 1, 6), (1, 1, 6, 22, 7, 2, 1, 6), (2, 2, 26, 20, 9, 2, 1, 6), (1, 1, 11, 22, 8, 2, 1, 6)]), 'sax': (4, 3, [(1, 1, 17, 26, 8, 3, 1, 6), (1, 1, 5, 26, 7, 3, 1, 6), (3, 3, 29, 24, 10, 4, 2, 6), (1, 1, 10, 26, 8, 3, 1, 6)]), 'clarinete': (4, 1, [(1, 1, 24, 26, 8, 3, 1, 6), (1, 1, 8, 26, 7, 3, 1, 6), (1, 3, 36, 24, 10, 4, 2, 6), (1, 1, 13, 26, 8, 3, 1, 6)]), 'percussivo': (4, 3, [(1, 2, 20, 31, 18, 13, 8, 9), (1, 1, 8, 31, 16, 11, 7, 9), (1, 5, 30, 31, 18, 13, 8, 9), (1, 1, 15, 31, 16, 11, 7, 9)]), 'etnico': (4, 2, [(1, 1, 20, 28, 10, 6, 4, 7), (1, 1, 9, 28, 9, 5, 3, 7), (2, 2, 30, 28, 11, 7, 4, 7), (1, 1, 15, 28, 10, 6, 4, 7)]), 'kick_fm': (4, 2, [(1, 1, 10, 31, 22, 15, 15, 12), (1, 1, 0, 31, 20, 14, 15, 12), (1, 2, 26, 31, 24, 15, 15, 12), (1, 1, 6, 31, 20, 14, 15, 12)]), 'fx_synth': (6, 3, [(1, 1, 24, 16, 8, 3, 2, 7), (1, 1, 22, 16, 8, 3, 2, 7), (5, 3, 30, 16, 8, 3, 2, 7), (5, 2, 32, 16, 8, 3, 2, 7)])}

NOMES_GM = ['Piano acústico', 'Piano brilhante', 'Piano elétrico (grand)', 'Piano honky-tonk', 'Piano elétrico 1', 'Piano elétrico 2', 'Cravo', 'Clavinet', 'Celesta', 'Glockenspiel', 'Caixa de música', 'Vibrafone', 'Marimba', 'Xilofone', 'Sinos tubulares', 'Dulcimer', 'Órgão Hammond', 'Órgão percussivo', 'Órgão rock', 'Órgão de igreja', 'Órgão de palheta', 'Acordeão', 'Harmônica', 'Bandoneão', 'Violão nylon', 'Violão aço', 'Guitarra jazz', 'Guitarra limpa', 'Guitarra muted', 'Guitarra overdrive', 'Guitarra distorção', 'Harmônicos de guitarra', 'Baixo acústico', 'Baixo elétrico (dedo)', 'Baixo elétrico (palheta)', 'Baixo fretless', 'Baixo slap 1', 'Baixo slap 2', 'Baixo synth 1', 'Baixo synth 2', 'Violino', 'Viola', 'Violoncelo', 'Contrabaixo', 'Cordas tremolo', 'Cordas pizzicato', 'Harpa', 'Tímpanos', 'Cordas ensemble 1', 'Cordas ensemble 2', 'Cordas synth 1', 'Cordas synth 2', 'Coro aahs', 'Coro oohs', 'Voz synth', 'Orquestra hit', 'Trompete', 'Trombone', 'Tuba', 'Trompete com surdina', 'Trompa', 'Seção de metais', 'Metais synth 1', 'Metais synth 2', 'Sax soprano', 'Sax alto', 'Sax tenor', 'Sax barítono', 'Oboé', 'Corne inglês', 'Fagote', 'Clarinete', 'Flauta piccolo', 'Flauta', 'Flauta doce', 'Flauta de pã', 'Garrafa soprada', 'Shakuhachi', 'Assobio', 'Ocarina', 'Lead square', 'Lead sawtooth', 'Lead calliope', 'Lead chiff', 'Lead charang', 'Lead voz', 'Lead fifths', 'Lead baixo+lead', 'Pad new age', 'Pad quente', 'Pad polissynth', 'Pad coro', 'Pad arco', 'Pad metálico', 'Pad halo', 'Pad sweep', 'FX chuva', 'FX trilha sonora', 'FX cristal', 'FX atmosfera', 'FX brilho', 'FX duendes', 'FX ecos', 'FX ficção', 'Sitar', 'Banjo', 'Shamisen', 'Koto', 'Kalimba', 'Gaita de fole', 'Violino folk', 'Shanai', 'Sino de trenó', 'Agogô', 'Tambores de aço', 'Bloco de madeira', 'Tambor taiko', 'Tom melódico', 'Tambor synth', 'Prato reverso', 'Traste de guitarra', 'Ruído de respiração', 'Costa do mar', 'Canto de pássaro', 'Telefone', 'Helicóptero', 'Aplauso', 'Tiro']


# ------------------------------------------------------------------
# Patch FM -> família/programa GM (inverso do mapa do MID2MD)
# ------------------------------------------------------------------

def _distancia_patch(a, b):
    """Distância ponderada entre dois patches (alg, fb, ops).

    ops: 4 tuplas (dt, mult, tl, ar, dr, d2r, sl, rr[, ...]).
    Algoritmo diferente pesa muito (muda a topologia); mult e TL
    dos moduladores definem o caráter; envelope separa percussivo
    de sustentado. TL de carrier é volume, pesa pouco.
    """
    alg_a, fb_a, ops_a = a
    alg_b, fb_b, ops_b = b
    d = 0.0
    if alg_a != alg_b:
        # algoritmos com mesmos carriers são primos próximos
        if CARRIERS.get(alg_a) == CARRIERS.get(alg_b):
            d += 6.0
        else:
            d += 18.0
    d += abs(fb_a - fb_b) * 1.2
    carriers = CARRIERS.get(alg_a, (3,))
    pesos = (0.4, 2.2, 1.0, 0.9, 0.7, 0.5, 0.8, 0.4)  # dt..rr
    escalas = (3.0, 4.0, 32.0, 12.0, 12.0, 8.0, 6.0, 6.0)
    for i in range(4):
        oa, ob = ops_a[i], ops_b[i]
        for j in range(8):
            peso = pesos[j]
            if j == 2 and i in carriers:
                peso = 0.25          # TL carrier ~ volume
            if j == 2 and i not in carriers:
                peso = 1.6           # TL modulador = brilho
            d += peso * abs(oa[j] - ob[j]) / escalas[j] * 4.0
    return d


def familia_do_patch(patch):
    """Patch FM -> (família, distância, confiança 0..1)."""
    alg, fb, ops = patch
    def _penalidade(fam):
        # Famílias genéricas só vencem com a assinatura real:
        # distorção FM é algoritmo em cadeia + feedback alto +
        # modulador forte; sem isso, o template casava com
        # qualquer voz sustentada (baixo/trompete virando
        # guitarra distorção no Sonic).
        if fam == 'dist' and not (alg <= 2 and fb >= 5):
            return 30.0
        if fam == 'fx_synth' and alg < 5:
            return 18.0
        if fam == 'kick_fm':
            carriers = CARRIERS.get(alg, (3,))
            perc = any(ops[i][4] >= 18 and ops[i][6] >= 12
                       for i in carriers)
            return 0.0 if perc else 25.0
        return 0.0
    dists = sorted((_distancia_patch(patch, p) + _penalidade(fam),
                    fam)
                   for fam, p in PATCHES_MID2MD.items())
    melhor, fam = dists[0]
    segunda = dists[1][0]
    # confiança: casamento exato ~1; margem sobre a 2ª família ajuda
    conf = math.exp(-melhor / 14.0)
    if segunda > 0:
        conf = min(1.0, conf * (0.75 + 0.25 * segunda
                                / max(segunda, melhor + 1e-9)))
    return fam, round(melhor, 2), round(conf, 3)


# Dicas de nome de instrumento/canal (o .fur do MID2MD nomeia
# "FM lead", "Kick CounterGM (PCM1)" etc.; jogos ripados também
# costumam nomear). Nome manda sobre distância quando é claro.
_DICAS_FAMILIA = [
    ('kick_fm', ('kick fm', 'fm kick')),
    ('baixo_eletrico', ('baixo', 'bass')),
    ('clarinete', ('clarinete', 'clarinet')),
    ('epiano', ('epiano', 'e.piano', 'electric piano')),
    ('piano', ('piano',)),
    ('cordas_ensemble', ('cordas', 'strings', 'string')),
    ('coro', ('coro', 'choir', 'chorus', 'vocal', 'voz')),
    ('flauta', ('flauta', 'flute')),
    ('trompete', ('trompete', 'trumpet')),
    ('sax', ('sax',)),
    ('orgao_hammond', ('orgao', 'organ')),
    ('pad', ('pad',)),
    ('lead', ('lead', 'melodia')),
    ('harpa', ('harpa', 'harp')),
    ('sino', ('sino', 'bell')),
    ('dist', ('dist', 'guitarra dist', 'overdrive')),
    ('guitarra_limpa', ('guitarra', 'guitar')),
    ('brass', ('brass', 'metais')),
]
_DICAS_BATERIA = [
    ('kick', ('kick', 'bumbo', 'bass drum', 'bd')),
    ('snare', ('snare', 'caixa', 'sd')),
    ('clap', ('clap', 'palma')),
    ('crash', ('crash', 'prato')),
    ('ride', ('ride',)),
    ('hat_aberto', ('hat aberto', 'open hat', 'ohat')),
    ('hat_fechado', ('hat', 'hi-hat', 'hihat', 'chimbal')),
    ('tom', ('tom', 'timpani')),
]


def _dica(nome, tabela):
    n = (nome or '').lower()
    for chave, palavras in tabela:
        if any(p in n for p in palavras):
            return chave
    return None


# ------------------------------------------------------------------
# Classificação por função (mesma preocupação distributiva)
# ------------------------------------------------------------------

def _stats(notas, duracao_beats):
    if not notas:
        return dict(notas=0)
    pitches = [n['pitch'] for n in notas]
    durs = [max(0.01, n['fim'] - n['ini']) for n in notas]
    # polifonia média amostral por onset
    return dict(
        notas=len(notas),
        pitch_medio=round(sum(pitches) / len(pitches), 1),
        pitch_min=min(pitches), pitch_max=max(pitches),
        duracao_media=round(sum(durs) / len(durs), 2),
        densidade=round(len(notas) / max(1.0, duracao_beats), 2),
        velocity_media=round(sum(n.get('vel', 90) for n in notas)
                             / len(notas), 1))


def classificar(canais, duracao_beats):
    """Atribui função a cada canal melódico; bateria já vem marcada.

    Regras no espírito do MID2MD: baixo é o canal grave de
    fundamento; melodia é o mais notável (registro alto, notas
    sustentadas, família de lead); arpejo é denso e curto;
    rítmica é curta e repetitiva em registro médio; o resto é
    harmonia/contramelodia. Dica de nome de canal conta, mas a
    análise de notas manda quando discorda forte.
    """
    melodicos = [c for c in canais if not c.get('bateria')
                 and c['notas']]
    for c in canais:
        c['stats'] = _stats(c['notas'], duracao_beats)
        if c.get('bateria'):
            c['funcao'] = 'bateria'
            c['motivo'] = c.get('motivo', 'canal de percussão')
    if not melodicos:
        return
    # baixo: menor pitch médio entre canais com fundamento
    candidatos_baixo = [c for c in melodicos
                        if c['stats']['pitch_medio'] <= 58]
    baixo = None
    if candidatos_baixo:
        # fundamento: grave, denso, presente e curto vence o
        # acorde grave esparso (GHZ: FM2 baixo pitch 50 denso
        # ganha do FM4 acorde pitch 44 esparso, como no VGM)
        def fundamento(c):
            st = c['stats']
            return (-st['pitch_medio'] + st['densidade'] * 8.0
                    + st['velocity_media'] / 4.0
                    - st['duracao_media'] * 4.0
                    - (6.0 if c['tipo'] == 'psg' else 0.0))
        baixo = max(candidatos_baixo, key=fundamento)
        baixo['funcao'] = 'baixo'
        baixo['motivo'] = ('fundamento grave/denso/presente '
                           '(pitch médio %.0f, %.1f notas/beat)'
                           % (baixo['stats']['pitch_medio'],
                              baixo['stats']['densidade']))
    # melodia: notabilidade = registro + sustentação + família lead
    leadness = {'lead': 1.0, 'clarinete': 0.85, 'flauta': 0.9,
                'sax': 0.9, 'reed': 0.9, 'trompete': 0.85,
                'brass': 0.8, 'dist': 0.8, 'cordas_solo': 0.75,
                'piano': 0.6, 'epiano': 0.6, 'guitarra_limpa': 0.7,
                'violao': 0.6, 'orgao_hammond': 0.65, 'sino': 0.5,
                'harpa': 0.5, 'cordas_ensemble': 0.4, 'coro': 0.4,
                'pad': 0.2, 'fx_synth': 0.3, 'muted': 0.3}
    restantes = [c for c in melodicos if c is not baixo]
    def notabilidade(c):
        s = c['stats']
        score = (s['pitch_medio'] - 45) / 45.0
        score += min(0.5, s['duracao_media'] * 0.35)
        score += leadness.get(c.get('familia'), 0.5) * 0.7
        if c['tipo'] == 'psg':
            score -= 0.5         # apoio quadrado raramente é a voz
        if c['tipo'] == 'fm':
            score += 0.25
        if 'melodia' in c['nome'].lower():
            score += 0.35
        return score
    melodia = None
    if restantes:
        melodia = max(restantes, key=notabilidade)
        melodia['funcao'] = 'melodia'
        melodia['motivo'] = ('mais notável (pitch médio %.0f, '
                             'família %s)'
                             % (melodia['stats']['pitch_medio'],
                                melodia.get('familia') or
                                melodia['tipo']))
    for c in restantes:
        if c is melodia:
            continue
        s = c['stats']
        if s['densidade'] >= 2.2 and s['duracao_media'] <= 0.4:
            c['funcao'] = 'arpejo'
            c['motivo'] = ('denso e curto (%.1f notas/beat)'
                           % s['densidade'])
        elif s['duracao_media'] <= 0.35 and s['densidade'] >= 1.2:
            c['funcao'] = 'ritmica'
            c['motivo'] = 'notas curtas e frequentes'
        elif (melodia is not None
              and s['pitch_medio'] >= melodia['stats']['pitch_medio'] - 7
              and s['duracao_media'] >= 0.5):
            c['funcao'] = 'contramelodia'
            c['motivo'] = 'linha sustentada perto do registro da melodia'
        else:
            c['funcao'] = 'harmonia'
            c['motivo'] = 'sustentação/preenchimento harmônico'




def _features_patch(patch):
    """Assinatura audível do patch: brilho, sustentação, ataque."""
    if not patch:
        return dict(brilho=0.5, sustenta=0.5, percussivo=0.5,
                    alg=4, fb=0, carriers=2)
    alg, fb, ops = patch
    carriers = CARRIERS.get(alg, (3,))
    mods = [ops[i] for i in range(4) if i not in carriers]
    # TL de modulador baixo = modulação forte = brilho
    brilho = 1.0 - min(1.0, (min(o[2] for o in mods) if mods
                             else 60) / 70.0)
    # SL baixo = sustain alto; DR alto + SL alto = percussivo
    sustenta = 1.0 - (sum(ops[i][6] for i in carriers)
                      / len(carriers)) / 15.0
    percussivo = min(1.0, (sum(ops[i][4] for i in carriers)
                           / len(carriers)) / 24.0
                     * (1.0 - sustenta + 0.4))
    return dict(brilho=round(brilho, 2),
                sustenta=round(sustenta, 2),
                percussivo=round(percussivo, 2),
                alg=alg, fb=fb, carriers=len(carriers))


# Programas GM permitidos por função: a função manda
# (melodia nunca vira baixo/pizzicato/acordeão/piano
# elétrico, como acontecia em 21 casos da auditoria).
# Paleta de apresentação OST / Masa's Demo (correção de rumo
# do Athrio, 29/12/2026): o instrumento GM é o que a música
# apresenta na OST, com aproximação de timbre de demo GM/XG do
# Masato Nakamura — melodia principal é Voz synth (54), não
# trompete; stab/acorde de metais é Metais synth (62), não
# Rhodes/piano elétrico nem ensemble; fundo de cordas
# sustentado alg 5/6 é Cordas ensemble (48) onde a OST
# apresenta ensemble, cordas synth (50) no resto do fundo.
_GM_PERMITIDOS = {
    'melodia': {9, 16, 54, 62, 63, 80, 81},
    'contramelodia': {16, 19, 40, 46, 48, 49, 50, 52, 54,
                      62, 63, 73, 80, 81, 89},
    'harmonia': {16, 19, 40, 46, 48, 49, 50, 52, 54, 62, 63,
                 89},
    'baixo': {33, 36, 38},
    'ritmica': {12, 27, 28, 46, 54, 62},
    'arpejo': {8, 9, 12, 46, 48, 54},
}


def _gm_por_patch_funcao(patch, funcao):
    """Programa GM como função determinística de (patch,
    função) — mesmo patch + mesma função = mesmo GM sempre
    (sem limiar de pitch médio do canal, que fazia o mesmo
    patch virar 48, 4 ou 16 conforme a música)."""
    f = _features_patch(patch)
    fam, _dist, _conf = familia_do_patch(patch)
    prog_fam = FAMILIA_PROGRAMA.get(fam)
    if funcao == 'baixo':
        if f['percussivo'] >= 0.55:
            return 36, 'baixo_slap', 'baixo percussivo/slap'
        if f['alg'] <= 3 and f['sustenta'] >= 0.5:
            return 38, 'baixo_synth', 'baixo synth sustentado'
        if f['sustenta'] >= 0.65 and f['brilho'] < 0.45:
            return 38, 'baixo_synth', 'baixo synth suave'
        return 33, 'baixo_eletrico', 'baixo elétrico'
    if funcao == 'melodia':
        # OST/Masa's Demo: melodia principal apresentada é
        # Voz synth (54); stab percussivo brilhante é Metais
        # synth (62). Trompete (56) não é a melodia do Sonic
        # (veredito do Athrio, 29/12/2026).
        if f['percussivo'] >= 0.65 and f['sustenta'] < 0.35:
            if f['brilho'] >= 0.45:
                return 62, 'brass_synth', \
                    'melodia percussiva: metais synth (OST)'
            return 54, 'voz_synth', \
                'melodia percussiva: voz synth (OST)'
        if f['alg'] == 7:
            return 16, 'orgao_hammond', 'melodia alg7: órgão FM'
        return 54, 'voz_synth', \
            'melodia principal: voz synth (OST/Masa demo)'
    if funcao in ('harmonia', 'contramelodia'):
        if f['alg'] == 7:
            # 4 carriers aditivos = órgão FM (Hammond/drawbar),
            # não órgão de igreja
            return 16, 'orgao_hammond', 'harmonia alg7: órgão FM'
        if f['percussivo'] >= 0.55:
            # Stab de acorde apresentado na OST é Metais
            # synth (62) — não Rhodes/piano elétrico, que era
            # o defeito ouvido pelo Athrio (29/12/2026).
            return 62, 'brass_synth', \
                'harmonia percussiva: metais synth (OST)'
        if (f['brilho'] >= 0.55 and f['carriers'] >= 2
                and f['sustenta'] >= 0.3):
            return 62, 'brass_synth', \
                'harmonia brilhante: metais synth (OST)'
        if f['sustenta'] >= 0.5:
            # Fundo sustentado: ensemble genuíno (alg 5/6,
            # ataque de cordas) fica Cordas ensemble (48),
            # como a OST apresenta; pad alg 4 sustentado é
            # Voz synth (54); o resto, cordas synth (50).
            # Ensemble onde é ensemble, synth onde é synth —
            # nem 48 em tudo, nem 50 apagando o ensemble.
            if f['alg'] in (5, 6):
                return 48, 'cordas_ensemble', \
                    'fundo sustentado alg5/6: cordas ensemble (OST)'
            if f['alg'] == 4 and f['brilho'] < 0.55:
                return 54, 'voz_synth', \
                    'pad sustentado: voz synth (OST)'
            return 50, 'cordas_synth', \
                'fundo sustentado: cordas synth (OST)'
        if prog_fam in _GM_PERMITIDOS[funcao]:
            return prog_fam, fam, 'família do patch na harmonia'
        return 50, 'cordas_synth', \
            'harmonia sustentada: cordas synth (OST)'
    if funcao == 'ritmica':
        if f['percussivo'] >= 0.5 and f['brilho'] >= 0.6:
            return 12, 'marimba', 'rítmica percussiva: marimba'
        if f['percussivo'] >= 0.5:
            return 28, 'muted', 'rítmica curta: guitarra muted'
        return 62, 'brass_synth', 'rítmica: metais synth (OST)'
    if funcao == 'arpejo':
        if prog_fam in _GM_PERMITIDOS['arpejo']:
            return prog_fam, fam, 'família do patch no arpejo'
        if f['percussivo'] >= 0.5:
            return 54, 'voz_synth', 'arpejo percussivo: voz synth (OST)'
        return 46, 'harpa', 'arpejo sustentado: harpa'
    if prog_fam is not None:
        return prog_fam, fam, 'família do patch'
    return 80, 'lead', 'lead padrão'


def ajustar_instrumento(canal):
    """Função manda no instrumento, de forma determinística
    em (patch, função). PSG quadrada é lead square (baixo
    PSG vira baixo synth)."""
    if canal.get('bateria'):
        return
    funcao = canal.get('funcao')
    if canal['tipo'] == 'psg':
        if funcao == 'baixo':
            canal['programa'], canal['familia'] = 38, 'baixo_synth'
            canal['motivo_patch'] = 'PSG de fundamento: baixo synth'
        else:
            canal['programa'], canal['familia'] = 80, 'lead'
            canal['motivo_patch'] = 'PSG quadrada: lead square GM'
        return
    patch = canal.get('patch')
    if not patch:
        return
    prog, familia, motivo = _gm_por_patch_funcao(patch, funcao)
    f = _features_patch(patch)
    canal['programa'] = prog
    canal['familia'] = familia
    canal['motivo_patch'] = (
        '%s (função %s; patch alg %d fb %d, brilho %.2f, '
        'sustentação %.2f)' % (motivo, funcao, f['alg'],
                               f['fb'], f['brilho'],
                               f['sustenta']))


# ------------------------------------------------------------------
# Escritor MIDI formato 1
# ------------------------------------------------------------------

def _vlq(n):
    n = max(0, int(n))
    partes = [n & 0x7F]
    n >>= 7
    while n:
        partes.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(partes))


def _track(eventos):
    """eventos: [(tick, ordem, bytes)] -> chunk MTrk."""
    dados = bytearray()
    tick_ant = 0
    for tick, _ordem, ev in sorted(eventos,
                                   key=lambda e: (e[0], e[1])):
        dados += _vlq(tick - tick_ant)
        dados += ev
        tick_ant = tick
    dados += _vlq(0) + b'\xFF\x2F\x00'
    return b'MTrk' + struct.pack('>I', len(dados)) + bytes(dados)


def _meta(tipo, payload):
    return bytes([0xFF, tipo]) + _vlq(len(payload)) + payload


def escrever_midi(caminho, titulo, bpm, compasso, canais,
                  tempos=None):
    """canais já classificados, com programa/canal_midi/notas."""
    num, den = compasso
    micros = int(round(60_000_000 / bpm))
    condutor = [
        (0, 0, _meta(0x03, titulo.encode('utf-8', 'replace'))),
        (0, 1, _meta(0x51, struct.pack('>I', micros)[1:])),
        (0, 2, _meta(0x58, bytes([num, int(math.log2(den)),
                                  24, 8]))),
        (0, 3, _meta(0x01, ('Arranjo Mega Drive -> MIDI pelo '
                            'MD2MIDI (Andrew Lima).').encode())),
    ]
    for beat, bpm_ev in (tempos or []):
        micros_ev = int(round(60_000_000 / bpm_ev))
        condutor.append((int(round(beat * PPQ)), 1,
                         _meta(0x51,
                               struct.pack('>I', micros_ev)[1:])))
    tracks = [_track(condutor)]
    for c in canais:
        ch = c['canal_midi']
        nome = c['nome_trilha']
        ev = [(0, 0, _meta(0x03, nome.encode('utf-8', 'replace')))]
        if c.get('eventos_programa'):
            for beat_ev, banco_ev, prog_ev in \
                    c['eventos_programa']:
                tick_ev = int(round(beat_ev * PPQ))
                # bank select explícito banco 0 (CC0=CC32=0):
                # presets exatos vivem todos em banco 0 com
                # programa único — bank select de variante
                # divergia por player (FluidSynth ignora CC32,
                # player XG honra; ver BancoExato)
                ev.append((tick_ev, 1,
                           bytes([0xB0 | ch, 0,
                                  min(127, banco_ev // 128)])))
                ev.append((tick_ev, 1,
                           bytes([0xB0 | ch, 32,
                                  banco_ev % 128])))
                ev.append((tick_ev, 1,
                           bytes([0xC0 | ch, prog_ev & 0x7F])))
        elif not c.get('bateria'):
            ev.append((0, 1, bytes([0xC0 | ch,
                                    c['programa'] & 0x7F])))
        else:
            # bateria: canal 10 programa 0 SEM bank select
            # (padrão GM; o preset de percussão do SF2 fica
            # no banco 128, que todo player associa ao
            # canal 10 — CC0=1 fazia player estilo GS
            # procurar banco 1 programa 0 e cair em outra
            # font)
            ev.append((0, 1, bytes([0xC0 | ch, 0])))
        # CC7 único em 127: volume vai na velocity (lei em
        # dB); DAC e noise dividem o canal 10 sem conflito
        ev.append((0, 2, bytes([0xB0 | ch, 7, 127])))
        pan_ini = 64 if c.get('bateria') else c.get('pan', 64)
        ev.append((0, 3, bytes([0xB0 | ch, 10,
                                _clamp(pan_ini, 0, 127)])))
        for beat_pan, pan_ev in ([] if c.get('bateria')
                                 else c.get('pan_eventos', [])[1:]):
            ev.append((int(round(beat_pan * PPQ)), 3,
                       bytes([0xB0 | ch, 10,
                              _clamp(pan_ev, 0, 127)])))
        for n in c['notas']:
            ini = int(round(n['ini'] * PPQ))
            fim = max(ini + 30, int(round(n['fim'] * PPQ)))
            pitch = _clamp(n['pitch'], 0, 127)
            vel = _clamp(n.get('vel', 96), 1, 127)
            ev.append((ini, 5, bytes([0x90 | ch, pitch, vel])))
            ev.append((fim, 4, bytes([0x80 | ch, pitch, 64])))
            for tick_beat, bend in n.get('bends', []):
                valor = _clamp(8192 + bend * 4096, 0, 16383)
                ev.append((int(round(tick_beat * PPQ)), 6,
                           bytes([0xE0 | ch, valor & 0x7F,
                                  (valor >> 7) & 0x7F])))
            if n.get('bends'):
                ev.append((fim, 7, bytes([0xE0 | ch, 0, 64])))
        tracks.append(_track(ev))
    cab = b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks), PPQ)
    with open(caminho, 'wb') as f:
        f.write(cab + b''.join(tracks))


# ------------------------------------------------------------------
# Entrada .fur (Furnace): YM2612 DualPCM/clássico + SN76489
# ------------------------------------------------------------------
# Layout v219 (o que o MID2MD escreve e o Furnace 0.6.x lê):
# header 32B, bloco INFO, depois blocos INS2/SMP2/PATN apontados
# pela tabela de ponteiros do INFO. Patterns: nota = pitch+48,
# 180 = note-off; flags bit0 nota, bit1 instrumento, bit2 volume,
# bit3/4 efeito+valor, bit5/6 segundo efeito; 0x80|n = pula
# n+2 linhas; 0xFF fim. Linha = semicolcheia no arranjo MID2MD.

_CHIP_CANAIS = {0xBE: ('fm', 7), 0x83: ('fm', 6), 0x03: ('psg', 4)}


def _blocos_fur(raw):
    """Varre blocos INS2/SMP2/PATN por magic (robusto a versão)."""
    blocos = {'INS2': [], 'SMP2': [], 'PATN': []}
    i = 0
    while i + 8 <= len(raw):
        magic = raw[i:i + 4]
        if magic in (b'INS2', b'SMP2', b'PATN'):
            tam = struct.unpack_from('<I', raw, i + 4)[0]
            if 0 < tam <= len(raw) - i - 8:
                blocos[magic.decode()].append(raw[i + 8:i + 8 + tam])
                i += 8 + tam
                continue
        i += 1
    return blocos


def _ins_fur(body):
    """INS2 -> dict(nome, tipo, patch FM ou sample_idx)."""
    nome = ''
    patch = None
    sample_idx = None
    pos = 4                      # versão u16 + tipo u16
    while pos + 4 <= len(body):
        code = body[pos:pos + 2]
        tam = struct.unpack_from('<H', body, pos + 2)[0]
        dados = body[pos + 4:pos + 4 + tam]
        if code == b'NA':
            nome = dados.split(b'\0')[0].decode('utf-8', 'replace')
        elif code == b'FM' and len(dados) >= 36:
            alg = dados[1] >> 4
            fb = dados[1] & 7
            ops = [None] * 4
            for k, idx in enumerate((0, 2, 1, 3)):  # ordem OPN 1/3/2/4
                o = dados[4 + k * 8:4 + (k + 1) * 8]
                ops[idx] = (o[0] >> 4, o[0] & 15, o[1], o[2] & 31,
                            o[3] & 31, o[4] & 31, o[5] >> 4,
                            o[5] & 15)
            patch = (alg, fb, ops)
        elif code == b'SM' and len(dados) >= 2:
            sample_idx = struct.unpack_from('<H', dados, 0)[0]
        elif code == b'EN':
            break
        pos += 4 + tam
    tipo = 'fm' if patch else ('sample' if sample_idx is not None
                               else 'psg')
    return dict(nome=nome, tipo=tipo, patch=patch,
                sample_idx=sample_idx)


def _pattern_fur(body, pat_len):
    """PATN -> (canal, índice, [linha|None]*pat_len)."""
    canal = body[1]
    indice = struct.unpack_from('<H', body, 2)[0]
    dados = body[5:]
    linhas = []
    i = 0
    while i < len(dados) and len(linhas) < pat_len:
        b = dados[i]
        i += 1
        if b == 0xFF:
            break
        if b == 0:
            linhas.append(None)
            continue
        if b & 0x80:
            linhas.extend([None] * min((b & 0x7F) + 2,
                                       pat_len - len(linhas)))
            continue
        linha = {}
        if b & 0x01:
            linha['nota'] = dados[i]; i += 1
        if b & 0x02:
            linha['ins'] = dados[i]; i += 1
        if b & 0x04:
            linha['vol'] = dados[i]; i += 1
        efeitos = []
        for bit_fx, bit_val in ((0x08, 0x10), (0x20, 0x40)):
            fx = val = None
            if b & bit_fx:
                fx = dados[i]; i += 1
            if b & bit_val:
                val = dados[i]; i += 1
            if fx is not None:
                efeitos.append((fx, val))
        linha['efeitos'] = efeitos
        linhas.append(linha)
    linhas.extend([None] * (pat_len - len(linhas)))
    return canal, indice, linhas


def ler_fur(caminho):
    raw = open(caminho, 'rb').read()
    try:
        raw = zlib.decompress(raw)
    except zlib.error:
        pass                     # .fur sem compressão também existe
    if raw[:16] != b'-Furnace module-':
        raise ValueError('não é um módulo Furnace (.fur)')
    versao = struct.unpack_from('<H', raw, 16)[0]
    info_off = struct.unpack_from('<I', raw, 20)[0]
    if raw[info_off:info_off + 4] != b'INFO':
        raise ValueError('.fur sem bloco INFO no offset esperado')
    info_len = struct.unpack_from('<I', raw, info_off + 4)[0]
    info = raw[info_off + 8:info_off + 8 + info_len]
    speed1, speed2 = info[1], info[2]
    tps = struct.unpack_from('<f', info, 4)[0]
    pat_len, n_orders = struct.unpack_from('<HH', info, 8)
    n_ins, _n_wave, n_samp = struct.unpack_from('<HHH', info, 14)
    n_pat = struct.unpack_from('<I', info, 20)[0]
    chips = [c for c in info[24:56] if c]
    # título/autor após flags (120..248 no layout v219)
    pos = 248
    def _str(p):
        fim = info.find(b'\0', p)
        return info[p:fim].decode('utf-8', 'replace'), fim + 1
    titulo, pos = _str(pos)
    autor, pos = _str(pos)
    pos += 4 + 20                # tuning float + flags
    pos += 4 * (n_ins + n_samp + n_pat)   # tabela de ponteiros
    # canais por chip, na ordem
    tipos_canal = []
    for chip in chips:
        if chip in _CHIP_CANAIS:
            tipo, n = _CHIP_CANAIS[chip]
            tipos_canal.extend([tipo] * n)
    n_chan = len(tipos_canal)
    orders = []
    for c in range(n_chan):
        orders.append(list(info[pos + c * n_orders:
                                pos + (c + 1) * n_orders]))
    pos += n_chan * n_orders + 3 * n_chan
    nomes = []
    for _ in range(n_chan):
        nome, pos = _str(pos)
        nomes.append(nome)
    curtos = []
    for _ in range(n_chan):
        nome, pos = _str(pos)
        curtos.append(nome)
    comentario, pos = _str(pos)

    blocos = _blocos_fur(raw)
    instrumentos = [_ins_fur(b) for b in blocos['INS2']]
    samples = []
    for b in blocos['SMP2']:
        nome = b.split(b'\0')[0].decode('utf-8', 'replace')
        samples.append(nome)
    patterns = {}
    for b in blocos['PATN']:
        canal, indice, linhas = _pattern_fur(b, pat_len)
        patterns[(canal, indice)] = linhas

    # andamento: linha = semicolcheia. No .fur do MID2MD o tps
    # carrega fator 2 de calibração do Furnace (medido 27/12/2026:
    # sem ele o render sai com metade do andamento), então
    # linhas/s = tps/speed/2. Em .fur de terceiros, tps/speed é
    # direto. O comentário do MID2MD denuncia a origem.
    do_mid2md = 'MID2MD' in comentario
    linhas_por_seg = tps / max(1, speed1)
    if do_mid2md:
        linhas_por_seg /= 2.0
    bpm = linhas_por_seg * 60.0 / 4.0
    total_linhas = n_orders * pat_len
    duracao_beats = total_linhas / 4.0

    canais = []
    perdas = Counter()
    for c in range(n_chan):
        tipo_chip = tipos_canal[c]
        notas = []
        aberta = None
        ins_atual = None
        vol_atual = None
        pan = 64
        patches_usados = Counter()
        for ordem in range(n_orders):
            linhas = patterns.get((c, orders[c][ordem]),
                                  [None] * pat_len)
            for r, linha in enumerate(linhas):
                if not linha:
                    continue
                passo = ordem * pat_len + r
                if 'ins' in linha:
                    ins_atual = linha['ins']
                if 'vol' in linha:
                    vol_atual = linha['vol']
                for fx, val in linha.get('efeitos', []):
                    if fx == 0x80 and val is not None:
                        pan = _clamp(val / 2, 0, 127)
                    else:
                        perdas['efeito_furnace_%02x' % fx] += 1
                nota = linha.get('nota')
                if nota is None:
                    continue
                if nota >= 180:              # note-off/release
                    if aberta:
                        aberta['fim'] = passo / 4.0
                        notas.append(aberta)
                        aberta = None
                    continue
                if aberta:
                    aberta['fim'] = passo / 4.0
                    notas.append(aberta)
                ins = (instrumentos[ins_atual]
                       if ins_atual is not None
                       and ins_atual < len(instrumentos) else {})
                if ins.get('patch'):
                    patches_usados[ins_atual] += 1
                # velocity a partir da coluna de volume exponencial
                if tipo_chip == 'psg':
                    vel = _clamp(45 + (vol_atual or 11) * 5, 30, 120)
                else:
                    vel = _clamp(30 + (vol_atual or 110) * 0.75,
                                 25, 127)
                aberta = dict(ini=passo / 4.0,
                              fim=duracao_beats,
                              pitch=_clamp(nota - 48, 0, 127),
                              vel=vel, pan=pan,
                              ins_nome=ins.get('nome', ''),
                              ins_tipo=ins.get('tipo', tipo_chip),
                              patch=ins.get('patch'),
                              sample_idx=ins.get('sample_idx'))
        if aberta:
            notas.append(aberta)
        if not notas:
            continue
        # tipo real do canal: sample manda (PCM), senão chip
        tipos_ins = Counter(n['ins_tipo'] for n in notas)
        nome_canal = nomes[c] if c < len(nomes) else 'Canal %d' % c
        curto = curtos[c] if c < len(curtos) else nome_canal
        canal = dict(nome=nome_canal, curto=curto, notas=notas,
                     pan=int(notas[len(notas) // 2].get('pan', 64)))
        if tipos_ins.get('sample', 0) >= len(notas) * 0.5:
            canal['tipo'] = 'pcm'
            # bateria ou vocal? pelo nome do instrumento/sample
            nomes_ins = ' '.join(n['ins_nome'] for n in notas).lower()
            if any(p in nomes_ins for p in ('vocal', 'voz')):
                canal['bateria'] = False
                canal['familia'] = 'coro'
                canal['programa'] = 85
                canal['motivo'] = 'vocal PCM vira lead voz GM'
            else:
                canal['bateria'] = True
                for n in notas:
                    tipo_drum = _dica(n['ins_nome'], _DICAS_BATERIA) \
                        or 'tom'
                    n['pitch'] = DRUM[tipo_drum]
                    n['fim'] = n['ini'] + 0.25
                canal['motivo'] = 'PCM de bateria (sample nomeado)'
        elif tipo_chip == 'psg':
            canal['tipo'] = 'noise' if c == n_chan - 1 else 'psg'
            nomes_ins = ' '.join(n['ins_nome'] for n in notas).lower()
            if canal['tipo'] == 'noise' or 'hat' in nomes_ins \
                    or 'ride' in nomes_ins:
                canal['bateria'] = True
                canal['tipo'] = 'noise'
                for n in notas:
                    dur = n['fim'] - n['ini']
                    tipo_drum = _dica(n['ins_nome'], _DICAS_BATERIA)
                    if not tipo_drum:
                        tipo_drum = ('hat_aberto' if dur > 0.4
                                     else 'hat_fechado')
                    n['pitch'] = DRUM[tipo_drum]
                    n['fim'] = n['ini'] + min(0.5, max(0.125, dur))
                canal['motivo'] = 'noise PSG vira hi-hat GM'
            else:
                canal['familia'] = 'lead'   # quadrada
                canal['programa'] = 80
                canal['motivo'] = 'PSG quadrada vira lead square GM'
        else:
            canal['tipo'] = 'fm'
            if patches_usados:
                ins_dom = patches_usados.most_common(1)[0][0]
                patch = instrumentos[ins_dom]['patch']
                nome_ins = instrumentos[ins_dom]['nome']
                dica = _dica(nome_ins, _DICAS_FAMILIA)
                fam, dist, conf = familia_do_patch(patch)
                if dica and dica != fam:
                    canal['familia'] = dica
                    canal['confianca'] = 0.9
                    canal['motivo_patch'] = (
                        'nome do instrumento "%s" manda; distância '
                        'de patch apontava %s (%.1f)'
                        % (nome_ins, fam, dist))
                else:
                    canal['familia'] = fam
                    canal['patch'] = patch
                    canal['confianca'] = conf
                    canal['motivo_patch'] = (
                        'patch FM casado com a família %s '
                        '(distância %.1f)' % (fam, dist))
                if canal['familia'] == 'kick_fm':
                    canal['bateria'] = True
                    for n in notas:
                        n['pitch'] = DRUM['kick']
                        n['fim'] = n['ini'] + 0.25
                    canal['motivo'] = 'kick FM vira bumbo GM'
                else:
                    canal['programa'] = FAMILIA_PROGRAMA[
                        canal['familia']]
            else:
                canal['familia'] = 'lead'
                canal['programa'] = 80
                canal['confianca'] = 0.3
                canal['motivo_patch'] = 'sem patch legível; lead padrão'
        canais.append(canal)
    fonte = dict(formato='fur', versao_furnace=versao,
                 chips=['0x%02X' % c for c in chips],
                 titulo=titulo, autor=autor, comentario=comentario,
                 orders=n_orders, pat_len=pat_len,
                 instrumentos=[i['nome'] for i in instrumentos],
                 samples=samples, do_mid2md=do_mid2md,
                 bpm_estimado=round(bpm, 2),
                 bpm_motivo=('tps/speed do INFO'
                             + (' com fator 2 do MID2MD' if do_mid2md
                                else '')))
    return dict(titulo=titulo or os.path.splitext(
                    os.path.basename(caminho))[0],
                bpm=bpm, compasso=(4, 4), canais=canais,
                duracao_beats=duracao_beats, fonte=fonte,
                perdas=perdas)


# ------------------------------------------------------------------
# Entrada .vgm/.vgz: YM2612 + SN76489 (inclui DualPCM)
# ------------------------------------------------------------------
# VGM é log de registradores a 44.100 Hz. Reconstruímos notas por
# key-on/key-off + frequência (F-num/bloco), patch pelo estado
# dos registradores no key-on, pan pelo reg. 0xB4, PSG por
# período/volume, e o DAC (canal 6, onde mora o DualPCM) por
# detecção de onset na forma de onda. Andamento: grade de
# semicolcheia que melhor quantiza os onsets.

def _freq_para_pitch(freq):
    if freq <= 0:
        return None
    return 69 + 12 * math.log2(freq / 440.0)


def _estimar_grade(tempos):
    """(bpm, passo_seg) da semicolcheia que melhor quantiza onsets."""
    if len(tempos) < 8:
        return 120.0, 60.0 / 120.0 / 4
    melhor = None
    bpm = 50.0
    while bpm <= 220.0:
        passo = 60.0 / bpm / 4
        erro = 0.0
        for t in tempos:
            q = t / passo
            erro += abs(q - round(q))
        erro /= len(tempos)
        # leve preferência por BPM "redondo" em empate prático
        custo = erro + 0.002 * abs(bpm - round(bpm))
        if melhor is None or custo < melhor[0]:
            melhor = (custo, bpm, passo, erro)
        bpm += 0.25
    _c, bpm, passo, erro = melhor
    return bpm, passo


def ler_vgm(caminho):
    data = open(caminho, 'rb').read()
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    if data[:4] != b'Vgm ':
        raise ValueError('não é um arquivo VGM')
    versao = struct.unpack_from('<I', data, 8)[0]
    sn_clock = struct.unpack_from('<I', data, 0x0C)[0] & 0x3FFFFFFF
    ym_clock = struct.unpack_from('<I', data, 0x2C)[0] & 0x3FFFFFFF \
        if len(data) > 0x30 else 7670454
    if not ym_clock:
        ym_clock = 7670454
    if not sn_clock:
        sn_clock = 3579545
    data_off = struct.unpack_from('<I', data, 0x34)[0] \
        if versao >= 0x150 else 0
    pos = 0x34 + data_off if data_off else 0x40
    gd3_off = struct.unpack_from('<I', data, 0x14)[0]
    titulo = ''
    if gd3_off:
        try:
            g = 0x14 + gd3_off
            tam = struct.unpack_from('<I', data, g + 8)[0]
            texto = data[g + 12:g + 12 + tam].decode('utf-16-le',
                                                     'replace')
            partes = [p for p in texto.split('\0') if p]
            titulo = partes[0] if partes else ''
        except Exception:
            titulo = ''

    # estado YM2612: regs[porta][reg]
    regs = [bytearray(256), bytearray(256)]
    fm_notas = [[] for _ in range(6)]
    fm_aberta = [None] * 6
    fm_pan = [64] * 6
    dac_ativo = False
    dac_amostras = []            # (tempo_seg, valor 0..255)
    psg_periodo = [0, 0, 0]
    psg_vol = [15, 15, 15, 15]
    psg_noise_ctrl = 0
    psg_notas = [[], [], [], []]
    psg_aberta = [None] * 4
    latch = None
    perdas = Counter()
    tempo = 0.0                  # segundos (amostras/44100)
    amostras = 0

    def fm_freq(ch):
        porta = 0 if ch < 3 else 1
        c = ch % 3
        lo = regs[porta][0xA0 + c]
        hi = regs[porta][0xA4 + c]
        fnum = ((hi & 7) << 8) | lo
        bloco = (hi >> 3) & 7
        if fnum == 0:
            return 0.0
        return fnum * ym_clock / (144.0 * 2 ** (21 - bloco))

    def fm_patch(ch):
        porta = 0 if ch < 3 else 1
        c = ch % 3
        alg_fb = regs[porta][0xB0 + c]
        ops = [None] * 4
        # registradores por operador: offsets 0,4,8,12 -> OP1..OP4
        # na ordem de escrita do chip (1,3,2,4 nos slots)
        for slot, idx in enumerate((0, 2, 1, 3)):
            base = slot * 4 + c
            dt_mul = regs[porta][0x30 + base]
            tl = regs[porta][0x40 + base] & 0x7F
            ar = regs[porta][0x50 + base] & 31
            dr = regs[porta][0x60 + base] & 31
            d2r = regs[porta][0x70 + base] & 31
            sl_rr = regs[porta][0x80 + base]
            ops[idx] = (dt_mul >> 4, dt_mul & 15, tl, ar, dr, d2r,
                        sl_rr >> 4, sl_rr & 15)
        return (alg_fb & 7, (alg_fb >> 3) & 7, ops)

    def fm_fechar(ch, quando):
        if fm_aberta[ch]:
            fm_aberta[ch]['fim_seg'] = quando
            fm_notas[ch].append(fm_aberta[ch])
            fm_aberta[ch] = None

    def psg_fechar(ch, quando):
        if psg_aberta[ch]:
            psg_aberta[ch]['fim_seg'] = quando
            psg_notas[ch].append(psg_aberta[ch])
            psg_aberta[ch] = None

    fim = len(data)
    while pos < fim:
        cmd = data[pos]
        pos += 1
        if cmd == 0x66:
            break
        elif cmd in (0x52, 0x53):
            porta = cmd - 0x52
            reg, val = data[pos], data[pos + 1]
            pos += 2
            regs[porta][reg] = val
            if porta == 0 and reg == 0x28:
                sel = val & 7
                ch = sel if sel < 3 else sel - 1
                if 0 <= ch < 6:
                    if val & 0xF0:
                        fm_fechar(ch, tempo)
                        pitch_f = _freq_para_pitch(fm_freq(ch))
                        if pitch_f is not None:
                            pan_bits = regs[1 if ch >= 3 else 0][
                                0xB4 + ch % 3] >> 6
                            fm_pan[ch] = {1: 16, 2: 112}.get(
                                pan_bits, 64)
                            tl_car = min(
                                fm_patch(ch)[2][i][2]
                                for i in CARRIERS.get(
                                    fm_patch(ch)[0], (3,)))
                            fm_aberta[ch] = dict(
                                ini_seg=tempo, fim_seg=tempo,
                                pitch_f=pitch_f,
                                vel=_vel_de_atenuacao_db(
                                           _ATENUACAO_BASE_FM_DB),
                                patch=fm_patch(ch), bends=[])
                    else:
                        fm_fechar(ch, tempo)
            elif porta == 0 and reg == 0x2B:
                dac_ativo = bool(val & 0x80)
                if dac_ativo:
                    fm_fechar(5, tempo)
            elif porta == 0 and reg == 0x2A:
                dac_amostras.append((tempo, val))
            elif 0xA0 <= reg <= 0xA6:
                # mudança de frequência com nota aberta: bend ou
                # retrigger silencioso (legato de driver)
                ch = (reg & 3) + (3 if porta else 0)
                if ch < 6 and fm_aberta[ch]:
                    novo = _freq_para_pitch(fm_freq(ch))
                    if novo is not None:
                        delta = novo - fm_aberta[ch]['pitch_f']
                        if abs(delta) >= 0.08:
                            if abs(delta) <= 2.0:
                                fm_aberta[ch]['bends'].append(
                                    (tempo, delta))
                            else:
                                perdas['legato_fm_sem_keyon'] += 1
                                antiga = fm_aberta[ch]
                                fm_fechar(ch, tempo)
                                fm_aberta[ch] = dict(
                                    ini_seg=tempo, fim_seg=tempo,
                                    pitch_f=novo,
                                    vel=antiga['vel'],
                                    patch=antiga['patch'],
                                    bends=[])
        elif cmd == 0x50:
            val = data[pos]
            pos += 1
            if val & 0x80:
                latch = val
                ch = (val >> 5) & 3
                if val & 0x10:               # volume
                    psg_vol[ch] = val & 15
                    if ch < 3:
                        if psg_vol[ch] < 15 and not psg_aberta[ch] \
                                and psg_periodo[ch] > 1:
                            freq = sn_clock / (32.0
                                               * psg_periodo[ch])
                            pf = _freq_para_pitch(freq)
                            if pf:
                                psg_aberta[ch] = dict(
                                    ini_seg=tempo, fim_seg=tempo,
                                    pitch_f=pf,
                                    vel=_vel_psg(psg_vol[ch]),
                                    bends=[])
                        elif psg_vol[ch] >= 15:
                            psg_fechar(ch, tempo)
                    else:
                        if psg_vol[3] < 15 and not psg_aberta[3]:
                            psg_aberta[3] = dict(
                                ini_seg=tempo, fim_seg=tempo,
                                pitch_f=81.0,
                                vel=_vel_psg(psg_vol[3]), bends=[],
                                noise_ctrl=psg_noise_ctrl)
                        elif psg_vol[3] >= 15:
                            psg_fechar(3, tempo)
                else:                        # período/noise
                    if ch < 3:
                        psg_periodo[ch] = (psg_periodo[ch] & 0x3F0) \
                            | (val & 15)
                    else:
                        psg_noise_ctrl = val & 7
            elif latch is not None:
                ch = (latch >> 5) & 3
                if not (latch & 0x10) and ch < 3:
                    psg_periodo[ch] = (psg_periodo[ch] & 15) \
                        | ((val & 0x3F) << 4)
                    if psg_aberta[ch] and psg_periodo[ch] > 1:
                        freq = sn_clock / (32.0 * psg_periodo[ch])
                        pf = _freq_para_pitch(freq)
                        if pf:
                            delta = pf - psg_aberta[ch]['pitch_f']
                            if abs(delta) >= 0.08:
                                if abs(delta) <= 2.0:
                                    psg_aberta[ch]['bends'].append(
                                        (tempo, delta))
                                else:
                                    perdas['legato_psg'] += 1
                                    antiga = psg_aberta[ch]
                                    psg_fechar(ch, tempo)
                                    psg_aberta[ch] = dict(
                                        ini_seg=tempo,
                                        fim_seg=tempo, pitch_f=pf,
                                        vel=antiga['vel'], bends=[])
        elif cmd == 0x61:
            n = struct.unpack_from('<H', data, pos)[0]
            pos += 2
            amostras += n
            tempo = amostras / 44100.0
        elif cmd == 0x62:
            amostras += 735
            tempo = amostras / 44100.0
        elif cmd == 0x63:
            amostras += 882
            tempo = amostras / 44100.0
        elif 0x70 <= cmd <= 0x7F:
            amostras += (cmd & 15) + 1
            tempo = amostras / 44100.0
        elif 0x80 <= cmd <= 0x8F:
            # DAC sample + espera curta (PCM mono clássico)
            perdas['dac_stream_curto'] += 1
            amostras += cmd & 15
            tempo = amostras / 44100.0
        elif cmd == 0x67:
            pos += 1                       # 0x66 de compatibilidade
            tipo = data[pos]
            tam = struct.unpack_from('<I', data, pos + 1)[0]
            pos += 5 + tam
            perdas['bloco_dados_%02x' % tipo] += 1
        elif cmd == 0x68:
            pos += 11
        elif cmd == 0xE0:
            pos += 4
        elif 0x90 <= cmd <= 0x95:
            pos += {0x90: 4, 0x91: 4, 0x92: 5, 0x93: 10,
                    0x94: 1, 0x95: 4}[cmd]
            perdas['dac_stream_controle'] += 1
        elif cmd in (0x51, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
                     0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F):
            pos += 2
            perdas['chip_extra_%02x' % cmd] += 1
        elif cmd == 0x4F:
            pos += 1
        elif cmd in (0x30, 0x31):
            pos += 1
        elif 0x40 <= cmd <= 0x4E:
            pos += 2
        else:
            perdas['comando_desconhecido_%02x' % cmd] += 1
            break
    for ch in range(6):
        fm_fechar(ch, tempo)
    for ch in range(4):
        psg_fechar(ch, tempo)
    duracao_seg = tempo

    # bateria do DAC: onset por salto de energia na forma de onda.
    # DualPCM mistura 2 canais num DAC só: kick (grave, decaimento
    # lento, poucos cruzamentos) vs snare/tom (ruído, muitos
    # cruzamentos) por heurística declarada.
    hits_dac = []
    if len(dac_amostras) > 200:
        # reamostra p/ grade uniforme de ~13.750 Hz do DualPCM
        passo_t = 1.0 / 13750.0
        onda = []
        idx = 0
        t = dac_amostras[0][0]
        while t <= dac_amostras[-1][0]:
            while idx + 1 < len(dac_amostras) \
                    and dac_amostras[idx + 1][0] <= t:
                idx += 1
            onda.append((t, dac_amostras[idx][1] - 128))
            t += passo_t
        # energia em janelas de 3 ms
        jan = max(8, int(0.003 / passo_t))
        energias = []
        for i in range(0, len(onda) - jan, jan // 2):
            seg = onda[i:i + jan]
            energias.append((seg[0][0],
                             sum(v * v for _t, v in seg) / jan))
        ultimo = -1.0
        for i in range(2, len(energias)):
            t_i, e_i = energias[i]
            antes = max(e for _t, e in energias[max(0, i - 4):i])
            if e_i > 350 and e_i > antes * 3 and t_i - ultimo > 0.04:
                # classifica pelos 40 ms seguintes
                seg = [v for tt, v in onda
                       if t_i <= tt < t_i + 0.04]
                cruz = sum(1 for a, b in zip(seg, seg[1:])
                           if (a < 0) != (b < 0))
                taxa_cruz = cruz / max(1, len(seg))
                pico = max((abs(v) for v in seg), default=0)
                tipo = 'kick' if taxa_cruz < 0.10 else 'snare'
                hits_dac.append(dict(ini_seg=t_i,
                                     fim_seg=t_i + 0.2,
                                     pitch_f=float(DRUM[tipo]),
                                     vel=_clamp(pico, 40, 127),
                                     bends=[], drum=tipo))
                ultimo = t_i
        if hits_dac:
            perdas['dac_dualpcm_misturado'] = len(hits_dac)

    # grade/andamento pelos onsets melódicos + bateria
    onsets = [n['ini_seg'] for ch in range(6) for n in fm_notas[ch]]
    onsets += [n['ini_seg'] for ch in range(3) for n in psg_notas[ch]]
    onsets += [h['ini_seg'] for h in hits_dac]
    bpm, passo = _estimar_grade(sorted(onsets))

    def converter(notas):
        out = []
        for n in notas:
            ini = round(n['ini_seg'] / passo) / 4.0
            fim = max(ini + 0.125,
                      round(n['fim_seg'] / passo) / 4.0)
            out.append(dict(
                ini=ini, fim=fim,
                pitch=_clamp(n['pitch_f'], 0, 127),
                vel=n['vel'], patch=n.get('patch'),
                drum=n.get('drum'),
                bends=[(round(t / passo) / 4.0, d)
                       for t, d in n.get('bends', [])]))
        return out

    canais = []
    for ch in range(6):
        if not fm_notas[ch]:
            continue
        patches = Counter()
        for n in fm_notas[ch]:
            patches[n['patch'][0], n['patch'][1],
                    tuple(n['patch'][2])] += 1
        (alg, fb, ops), _n = patches.most_common(1)[0]
        patch = (alg, fb, [tuple(o) for o in ops])
        fam, dist, conf = familia_do_patch(patch)
        canal = dict(nome='FM%d' % (ch + 1), curto='FM%d' % (ch + 1),
                     tipo='fm', notas=converter(fm_notas[ch]),
                     pan=fm_pan[ch], familia=fam, confianca=conf, patch=patch,
                     motivo_patch=('patch dos registradores casado '
                                   'com %s (distância %.1f)'
                                   % (fam, dist)))
        if fam == 'kick_fm':
            canal['bateria'] = True
            for n in canal['notas']:
                n['pitch'] = DRUM['kick']
                n['fim'] = n['ini'] + 0.25
            canal['motivo'] = 'kick FM vira bumbo GM'
        else:
            canal['programa'] = FAMILIA_PROGRAMA[fam]
        canais.append(canal)
    for ch in range(3):
        if not psg_notas[ch]:
            continue
        canais.append(dict(
            nome='PSG%d' % (ch + 1), curto='PSG%d' % (ch + 1),
            tipo='psg', notas=converter(psg_notas[ch]), pan=64,
            familia='lead', programa=80, confianca=0.8,
            motivo_patch='PSG quadrada vira lead square GM'))
    if psg_notas[3]:
        notas = converter(psg_notas[3])
        for n in notas:
            dur = n['fim'] - n['ini']
            n['pitch'] = DRUM['hat_aberto' if dur > 0.4
                              else 'hat_fechado']
            n['fim'] = n['ini'] + min(0.5, max(0.125, dur))
        canais.append(dict(nome='Noise', curto='NOI', tipo='noise',
                           notas=notas, pan=64, bateria=True,
                           motivo='noise PSG vira hi-hat GM'))
    if hits_dac:
        notas = converter(hits_dac)
        for n, h in zip(notas, hits_dac):
            n['pitch'] = DRUM[h['drum']]
            n['fim'] = n['ini'] + 0.25
        canais.append(dict(
            nome='DAC/DualPCM', curto='PCM', tipo='pcm',
            notas=notas, pan=64, bateria=True,
            motivo=('onsets detectados na forma de onda do DAC; '
                    'kick/snare por cruzamentos de zero '
                    '(DualPCM mistura os 2 canais)')))
    fonte = dict(formato='vgm', versao='0x%X' % versao,
                 ym2612_clock=ym_clock, sn76489_clock=sn_clock,
                 duracao_seg=round(duracao_seg, 2),
                 dac_amostras=len(dac_amostras),
                 bpm_estimado=round(bpm, 2),
                 bpm_motivo='grade de semicolcheia que melhor '
                            'quantiza os onsets')
    return dict(titulo=titulo or os.path.splitext(
                    os.path.basename(caminho))[0],
                bpm=bpm, compasso=(4, 4), canais=canais,
                duracao_beats=duracao_seg / passo / 4.0,
                fonte=fonte, perdas=perdas)


# ------------------------------------------------------------------
# Entrada .bin SMPS (Sonic 1, driver 68k)
# ------------------------------------------------------------------
# Header: ponteiro das vozes, nº canais FM (com DAC) e PSG,
# divider e tempo principal; depois header por canal (DAC, FM,
# PSG). Stream: $80 pausa, $81-$DF nota (MIDI = byte-$75),
# $01-$7F duração acumulada, $E0-$FF flags de coordenação.
# Voz FM: 25 bytes (fb/alg + grupos na ordem op4,op2,op3,op1).

_SMPS_FLAGS = {0xE0: 1, 0xE1: 1, 0xE2: 1, 0xE3: 0, 0xE4: 0,
               0xE5: 1, 0xE6: 1, 0xE7: 0, 0xE8: 1, 0xE9: 1,
               0xEA: 1, 0xEB: 1, 0xEC: 1, 0xED: 0, 0xEE: 0,
               0xEF: 1, 0xF0: 4, 0xF1: 0, 0xF2: 0, 0xF3: 1,
               0xF4: 0, 0xF5: 1, 0xF6: 2, 0xF7: 4, 0xF8: 2,
               0xF9: 0, 0xFA: 0, 0xFB: 1, 0xFC: 1, 0xFD: 0,
               0xFE: 1, 0xFF: 1}
_SMPS_DAC = {0x81: 'kick', 0x82: 'snare', 0x83: 'tom',
             0x88: 'tom_alto', 0x89: 'tom', 0x8A: 'tom_baixo',
             0x8B: 'tom_baixo'}


def _smps_voz_patch(dados, idx, ordem=(0, 1, 2, 3)):
    """Voz SMPS de 25 bytes -> patch (alg, fb, ops OP1..OP4).

    Os grupos de 4 bytes vêm na ordem OP1,OP2,OP3,OP4 do chip
    (conferido contra os registradores do VGM de Green Hill:
    baixo DT/MUL $0A,$70,$30,$00 e TL $24,$2D,$13,$80 caem nos
    registradores OP1/OP3/OP2/OP4 exatamente assim). A exceção é
    a voz crua do driver Sonic 2 (SMPS Z80), cujos grupos vêm
    OP1,OP3,OP2,OP4: passe ordem=(0,2,1,3)."""
    b = dados[idx * 25:(idx + 1) * 25]
    if len(b) < 25:
        return None
    alg = b[0] & 7
    fb = (b[0] >> 3) & 7
    ops = [None] * 4
    for k, op_idx in enumerate(ordem):
        dt_mul = b[1 + k]
        rs_ar = b[5 + k]
        am_dr = b[9 + k]
        d2r = b[13 + k] & 31
        sl_rr = b[17 + k]
        tl = b[21 + k] & 0x7F
        ops[op_idx] = (dt_mul >> 4, dt_mul & 15, tl,
                       rs_ar & 31, am_dr & 31, d2r,
                       sl_rr >> 4, sl_rr & 15,
                       rs_ar >> 6, (am_dr >> 7) & 1)
    return (alg, fb, ops)


def ler_smps(caminho):
    data = open(caminho, 'rb').read()
    if len(data) < 6:
        raise ValueError('arquivo SMPS curto demais')
    voz_ptr = struct.unpack_from('>H', data, 0)[0]
    n_fm, n_psg = data[2], data[3]
    divider, tempo_main = data[4], data[5]
    if not (1 <= n_fm <= 6 and 0 <= n_psg <= 3 and divider >= 1):
        raise ValueError('header SMPS Sonic 1 não reconhecido '
                         '(canais FM/PSG ou divider fora do esperado)')
    pos = 6
    headers = []
    for i in range(n_fm):
        ptr = struct.unpack_from('>H', data, pos)[0]
        transp, vol = data[pos + 2], data[pos + 3]
        if transp >= 128:
            transp -= 256
        headers.append(dict(tipo='dac' if i == 0 else 'fm',
                            ptr=ptr, transp=transp, vol=vol))
        pos += 4
    for i in range(n_psg):
        ptr = struct.unpack_from('>H', data, pos)[0]
        transp, vol = data[pos + 2], data[pos + 3]
        if transp >= 128:
            transp -= 256
        headers.append(dict(tipo='psg', ptr=ptr, transp=transp,
                            vol=vol))
        pos += 6
    vozes_raw = data[voz_ptr:] if voz_ptr < len(data) else b''

    perdas = Counter()
    canais_brutos = []
    duracoes = []
    for hi, h in enumerate(headers):
        notas = []
        cursor = 0               # unidades SMPS
        voz = None
        pan = 64
        vol_at = h['vol']
        sem_ataque = False
        p = h['ptr']
        guarda = 0
        nota_pendente = None     # (pitch, ini_unidades)
        while p < len(data) and guarda < 200000:
            guarda += 1
            b = data[p]
            p += 1
            if b >= 0xE0:
                n_param = _SMPS_FLAGS.get(b, 0)
                params = data[p:p + n_param]
                p += n_param
                if b == 0xF2:
                    break
                if b == 0xF6:
                    perdas['loop_smps_nao_expandido'] += 1
                    break
                if b == 0xEF and params:
                    voz = params[0]
                elif b == 0xE0 and params:
                    pan = {0x80: 16, 0x40: 112}.get(params[0] & 0xC0,
                                                     64)
                elif b in (0xE6, 0xEC) and params:
                    delta = params[0] - 256 if params[0] >= 128 \
                        else params[0]
                    vol_at = max(0, vol_at + delta)
                elif b == 0xE7:
                    sem_ataque = True
                elif b in (0xF0, 0xF1):
                    perdas['modulacao_smps'] += 1
                elif b == 0xF3:
                    perdas['noise_form_smps'] += 1
                continue
            if b >= 0x80:
                # nota/pausa: duração vem nos bytes seguintes
                dur = 0
                while p < len(data) and 1 <= data[p] <= 0x7F:
                    dur += data[p]
                    p += 1
                if dur == 0:
                    dur = 1
                duracoes.append(dur)
                if b > 0x80:
                    if h['tipo'] == 'dac':
                        tipo_drum = _SMPS_DAC.get(b, 'perc')
                        notas.append(dict(
                            ini_u=cursor, fim_u=cursor + dur,
                            pitch=DRUM[tipo_drum], drum=tipo_drum,
                            vel=110, voz=None, pan=pan))
                    else:
                        pitch = b - 0x75 + h['transp'] + (36 if h['tipo'] == 'psg' else 0)  # PSG SMPS soa 3 oitavas acima do escrito (ref. VGM)
                        vel = _vel_fm(vol_at)
                        if sem_ataque and notas and \
                                notas[-1]['fim_u'] == cursor:
                            notas[-1]['fim_u'] = cursor + dur
                            perdas['tie_smps_fundido'] += 1
                        else:
                            notas.append(dict(
                                ini_u=cursor, fim_u=cursor + dur,
                                pitch=pitch, vel=vel, voz=voz,
                                pan=pan))
                sem_ataque = False
                cursor += dur
            # byte de duração solto já foi consumido acima
        canais_brutos.append((h, notas, cursor, pan))

    # unidades por semicolcheia: MDC das durações (o encoder usa
    # múltiplos); andamento pelos frames a 60 Hz do driver
    from math import gcd
    unidades = 0
    for d in duracoes:
        unidades = gcd(unidades, d)
    if unidades <= 0 or unidades > 24:
        unidades = 4
        perdas['unidades_smps_estimadas'] += 1
    frames_unidade = divider * tempo_main / max(1, tempo_main - 1)
    frames_semicolcheia = unidades * frames_unidade
    bpm = 900.0 / frames_semicolcheia if frames_semicolcheia else 120
    duracao_beats = max((c for _h, _n, c, _p in canais_brutos),
                        default=0) / unidades / 4.0

    canais = []
    contadores = Counter()
    for h, notas_u, _cursor, pan in canais_brutos:
        if not notas_u:
            continue
        notas = [dict(ini=n['ini_u'] / unidades / 4.0,
                      fim=max(n['ini_u'] / unidades / 4.0 + 0.125,
                              n['fim_u'] / unidades / 4.0),
                      pitch=_clamp(n['pitch'], 0, 127),
                      vel=n['vel'], bends=[],
                      voz=n.get('voz'), drum=n.get('drum'))
                 for n in notas_u]
        if h['tipo'] == 'dac':
            canais.append(dict(nome='DAC bateria', curto='DAC',
                               tipo='pcm', notas=notas, pan=64,
                               bateria=True,
                               motivo='DAC SMPS: ids de sample '
                                      'Sonic 1 -> bateria GM'))
            continue
        contadores[h['tipo']] += 1
        nome = '%s%d' % (h['tipo'].upper(), contadores[h['tipo']])
        if h['tipo'] == 'psg':
            # último PSG com notas curtas repetidas = noise/hat
            eh_noise = (contadores['psg'] == n_psg
                        and len(set(n['pitch'] for n in notas)) <= 2
                        and all(n['fim'] - n['ini'] <= 0.5
                                for n in notas))
            if eh_noise:
                for n in notas:
                    n['pitch'] = DRUM['hat_fechado']
                canais.append(dict(nome=nome + ' noise',
                                   curto='NOI', tipo='noise',
                                   notas=notas, pan=pan,
                                   bateria=True,
                                   motivo='PSG3 noise vira hi-hat GM'))
            else:
                canais.append(dict(nome=nome, curto=nome, tipo='psg',
                                   notas=notas, pan=pan,
                                   familia='lead', programa=80,
                                   confianca=0.8,
                                   motivo_patch='PSG quadrada vira '
                                                'lead square GM'))
            continue
        vozes_usadas = Counter(n['voz'] for n in notas_u
                               if n['voz'] is not None)
        canal = dict(nome=nome, curto=nome, tipo='fm', notas=notas,
                     pan=pan,
                     vozes=[_smps_voz_patch(vozes_raw, i)
                            for i in range(len(vozes_raw) // 25)])
        patch = None
        if vozes_usadas:
            patch = _smps_voz_patch(vozes_raw,
                                    vozes_usadas.most_common(1)[0][0])
        if patch:
            fam, dist, conf = familia_do_patch(patch)
            canal['familia'] = fam
            canal['patch'] = patch
            canal['confianca'] = conf
            canal['motivo_patch'] = ('voz SMPS casada com %s '
                                     '(distância %.1f)' % (fam, dist))
            if fam == 'kick_fm':
                canal['bateria'] = True
                for n in notas:
                    n['pitch'] = DRUM['kick']
                canal['motivo'] = 'kick FM vira bumbo GM'
            else:
                canal['programa'] = FAMILIA_PROGRAMA[fam]
        else:
            canal['familia'] = 'lead'
            canal['programa'] = 80
            canal['confianca'] = 0.3
            canal['motivo_patch'] = 'sem voz legível; lead padrão'
        canais.append(canal)
    fonte = dict(formato='smps', divider=divider,
                 tempo_principal=tempo_main,
                 unidades_por_semicolcheia=unidades,
                 canais_fm=n_fm, canais_psg=n_psg,
                 bpm_estimado=round(bpm, 2),
                 bpm_motivo='frames/unidade do driver Sonic 1 a '
                            '60 Hz + MDC das durações')
    return dict(titulo=os.path.splitext(os.path.basename(caminho))[0],
                bpm=bpm, compasso=(4, 4), canais=canais,
                duracao_beats=duracao_beats, fonte=fonte,
                perdas=perdas)



# ------------------------------------------------------------------
# Entrada .asm SMPS2ASM (Sonic 1 e Sonic 2, disassemblies)
# ------------------------------------------------------------------
# Fonte assembly SMPS2ASM: header smpsHeader*, canais DAC/FM/PSG
# com dc.b de notas (nC6, nEb6, nRst, dKick...), durações hex que
# persistem, macros de coordenação (call/return, loop com
# contador, jump final = loop da música, setvoice, pan, altervol,
# alterpitch acumulativo, notefill = gate, noattack = tie/legato,
# modulação contada) e vozes FM smpsVc* no fim. Semântica das
# macros conferida no _smps2asm_inc.asm dos disassemblies:
# smpsAlterNote é detune (E1), smpsAlterPitch soma transposição
# (E9), smpsLoop repete o total de vezes do contador.
# Andamento: Sonic 1 (68k) frames/unidade = divider*tempo/
# (tempo-1); Sonic 2 (Z80) = divider*256/tempo (acumulador que
# estoura); as duas fórmulas se confirmam nas funções de
# conversão s1TempotoS2/s2TempotoS1 do próprio include. Unidades
# por semínima estimadas pela grade dos onsets + alinhamento de
# compasso do loop + BPM plausível, tudo declarado na auditoria.
# O jump final é expandido 1 vez (intro + loop x2) e o loop
# point vai declarado na auditoria.

_SMPS2ASM_DAC = {
    # nome do sample -> bateria GM, por jogo (ids do include:
    # S1 dKick=$81 dSnare=$82 dTimpani=$83 dHiTimpani=$88...;
    # S2 dKick=$81 dSnare=$82 dClap=$83 dScratch=$84 ...)
    'dKick': 'kick', 'dSnare': 'snare', 'dClap': 'clap',
    'dHiClap': 'clap', 'dMidClap': 'clap', 'dLowClap': 'clap',
    'dVLowClap': 'clap', 'dScratch': 'perc',
    'dTimpani': 'tom', 'dHiTimpani': 'tom_alto',
    'dMidTimpani': 'tom', 'dLowTimpani': 'tom_baixo',
    'dVLowTimpani': 'tom_baixo', 'dHiTom': 'tom_alto',
    'dMidTom': 'tom', 'dLowTom': 'tom_baixo',
    'dFloorTom': 'tom_baixo',
}
_NOTA_RE = re.compile(r'^n([A-G])(s|b)?(\d)$')
_SEMITOM = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}


def _asm_num(tok):
    """$1F / 31 / -$0C -> int; None se não for número."""
    tok = tok.strip()
    sinal = 1
    if tok.startswith('-'):
        sinal, tok = -1, tok[1:]
    if tok.startswith('$') and not any(c in tok for c in '*+/'):
        try:
            return sinal * int(tok[1:], 16)
        except ValueError:
            return None
    if re.fullmatch(r'\d+', tok):
        return sinal * int(tok)
    if any(c in tok for c in '*+/'):
        # expressões simples do disassembly (ex.: $C*2)
        try:
            return sinal * _avaliar_expr(tok, {})
        except ValueError:
            return None
    return None


def _asm_signed(v):
    return v - 256 if v is not None and v >= 128 else v


def _parse_asm(texto):
    """-> (itens, rotulos). itens: ('label', nome) ou
    ('stmt', palavra, [args]). Comentários fora; blocos
    if/else/endif resolvidos p/ o dado original (sem a correção
    opcional FixMusicAndSFXDataBugs dos disassemblies)."""
    itens = []
    rotulos = {}
    pilha_if = []                # True = ramo atual ativo
    for linha in texto.splitlines():
        linha = linha.split(';')[0].rstrip()
        if not linha.strip():
            continue
        m = re.match(r'^([A-Za-z_][\w.]*):\s*(.*)$', linha)
        if m and not linha[0].isspace():
            if all(pilha_if):
                rotulos[m.group(1)] = len(itens)
                itens.append(('label', m.group(1)))
            linha = m.group(2)
            if not linha.strip():
                continue
        partes = linha.strip().split(None, 1)
        palavra = partes[0]
        resto = partes[1] if len(partes) > 1 else ''
        if palavra == 'if':
            # "if FixMusicAndSFXDataBugs" = correção opcional:
            # fica o dado original (else). "if ...=0" e
            # "if ~~FixMusicAndSFXDataBugs" (dupla negação =
            # dado original, sem else): ramo if ativo.
            pilha_if.append('=0' in resto.replace(' ', '')
                            or resto.strip().startswith('~~'))
            continue
        if palavra == 'else':
            if pilha_if:
                pilha_if[-1] = not pilha_if[-1]
            continue
        if palavra == 'endif':
            if pilha_if:
                pilha_if.pop()
            continue
        if not all(pilha_if):
            continue
        args = [a.strip() for a in resto.split(',')] if resto else []
        itens.append(('stmt', palavra, args))
    return itens, rotulos


def _vozes_asm(itens, inicio, jogo=1):
    """Vozes FM a partir do rótulo: grupos smpsVc* (args na
    ordem reversa do chip, ver abaixo)
    ou dc.b crus de 25 bytes. -> lista de patches (alg, fb, ops)."""
    vozes = []
    atual = None
    crus = []
    for item in itens[inicio:]:
        if item[0] != 'stmt':
            continue
        _t, palavra, args = item
        if palavra == 'smpsVcAlgorithm':
            if atual:
                vozes.append(atual)
            atual = dict(alg=_asm_num(args[0]) or 0, fb=0)
        elif atual is not None and palavra.startswith('smpsVc'):
            vals = [_asm_num(a) or 0 for a in args]
            atual[palavra[6:]] = vals
        elif palavra == 'dc.b' and atual is None:
            for a in args:
                v = _asm_num(a)
                if v is not None:
                    crus.append(v & 0xFF)
    if atual:
        vozes.append(atual)
    patches = []
    for v in vozes:
        def campo(nome, padrao=0):
            vals = v.get(nome, [])
            return (vals + [padrao] * 4)[:4]
        dt, cf = campo('Detune'), campo('CoarseFreq')
        tl, ar = campo('TotalLevel'), campo('AttackRate', 31)
        d1, d2 = campo('DecayRate1'), campo('DecayRate2')
        dl, rr = campo('DecayLevel'), campo('ReleaseRate', 15)
        rs, am = campo('RateScale'), campo('AmpMod')
        # As macros smpsVc* listam os operadores na ordem
        # reversa do chip (op1 da macro = OP4 carrier, op4 da
        # macro = OP1): a emissão do _smps2asm_inc.asm grava
        # op4,op3,op2,op1 (S1) / op4,op2,op3,op1 (S2) e o dado
        # cru resultante é OP1..OP4 (S1) / OP1,OP3,OP2,OP4 (S2).
        ops = [(dt[3 - i] & 7, cf[3 - i] & 15, tl[3 - i] & 0x7F,
                ar[3 - i] & 31, d1[3 - i] & 31, d2[3 - i] & 31,
                dl[3 - i] & 15, rr[3 - i] & 15,
                rs[3 - i] & 3, am[3 - i] & 1)
               for i in range(4)]
        fb = v.get('Feedback', [0])[0]
        patches.append((v['alg'] & 7, fb & 7, ops))
    if not patches and len(crus) >= 25:
        for i in range(len(crus) // 25):
            p = _smps_voz_patch(bytes(crus), i,
                                ordem=(0, 2, 1, 3) if jogo == 2
                                else (0, 1, 2, 3))
            if p:
                patches.append(p)
    return patches


def _executar_canal_asm(itens, rotulos, inicio, fim, cab, jogo,
                        divider, perdas, expandir_ate_u=None):
    """Interpreta um canal SMPS2ASM -> dict com notas em unidades
    (ini_u/fim_u), loop point, eventos de pan/tempo, contagens."""
    notas = []
    cursor = 0.0                 # unidades (divider do header)
    pc = inicio
    pilha = []
    contadores = {}
    voz = None
    pan = 64
    pan_eventos = [(0.0, 64)]
    vol_at = cab.get('vol', 0)
    transp_at = cab.get('transp', 0)
    fill = 0
    chan_div = divider
    last_dur = None
    atual = None                 # evento aguardando duração
    sem_ataque = False
    expandiu = False
    loop_point_u = None
    loop_alvo = None
    tempos = []                  # (cursor_u, tipo, valor)
    noise = False
    guarda = 0

    def escala():
        return chan_div / float(divider)

    def finalizar():
        nonlocal atual, cursor, sem_ataque
        if atual is None:
            return
        dur = atual['dur']
        if dur is None:
            dur = last_dur if last_dur is not None else 16
            if last_dur is None:
                perdas['duracao_inicial_assumida'] += 1
        dur_u = dur * escala()
        atual['fim_cursor_u'] = atual['ini_u'] + dur_u
        gate = dur
        if fill and atual['pitch'] is not None \
                and not atual.get('drum'):
            gate = min(dur, fill)
        atual['fim_u'] = atual['ini_u'] + gate * escala()
        cursor = atual['fim_cursor_u']
        if atual['pitch'] is not None:
            # tie: noattack + mesmo pitch colado funde na anterior
            if atual.get('sem_ataque') and notas \
                    and notas[-1]['pitch'] == atual['pitch'] \
                    and abs(notas[-1]['fim_cursor_u']
                            - atual['ini_u']) < 1e-6 \
                    and not atual.get('drum'):
                notas[-1]['fim_u'] = atual['fim_u']
                notas[-1]['fim_cursor_u'] = atual['fim_cursor_u']
                perdas['tie_noattack_fundido'] += 1
            else:
                if atual.get('sem_ataque') and notas \
                        and not atual.get('drum'):
                    atual['vel'] = _clamp(atual['vel'] * 0.89,
                                          20, 127)
                    perdas['legato_noattack'] += 1
                notas.append(atual)
        atual = None

    while pc < fim and guarda < 3000000:
        guarda += 1
        item = itens[pc]
        pc += 1
        if item[0] == 'label':
            continue
        _t, palavra, args = item
        if palavra == 'dc.b':
            for tok in args:
                v = _asm_num(tok)
                if v is not None:
                    # duração: soma no evento atual e persiste;
                    # solta (após noattack/rótulo) estende a
                    # anterior ou avança como pausa
                    if atual is not None:
                        # bytes somam na nota (nota longa), mas a
                        # duração que persiste é o último byte
                        atual['dur'] = (atual['dur'] or 0) + v
                        last_dur = v
                    else:
                        last_dur = v
                        if sem_ataque and notas and abs(
                                notas[-1]['fim_cursor_u']
                                - cursor) < 1e-6:
                            notas[-1]['fim_u'] += v * escala()
                            notas[-1]['fim_cursor_u'] += \
                                v * escala()
                            perdas['tie_noattack_fundido'] += 1
                        cursor += v * escala()
                        sem_ataque = False
                    continue
                finalizar()
                if tok == 'nRst':
                    atual = dict(ini_u=cursor, pitch=None, dur=None)
                elif tok == 'smpsNoAttack':
                    sem_ataque = True
                    perdas['noattack'] += 1
                elif tok == 'nMaxPSG':
                    atual = dict(ini_u=cursor, pitch=81 + transp_at + 36,
                                 dur=None, vel=_vel_psg(vol_at),
                                 voz=voz, pan=pan,
                                 sem_ataque=sem_ataque)
                    sem_ataque = False
                elif tok in _SMPS2ASM_DAC or tok.startswith('d'):
                    tipo_drum = _SMPS2ASM_DAC.get(tok, 'perc')
                    if tok not in _SMPS2ASM_DAC:
                        perdas['dac_desconhecido_' + tok] += 1
                    atual = dict(ini_u=cursor,
                                 pitch=DRUM[tipo_drum], dur=None,
                                 vel=112, voz=None, pan=pan,
                                 drum=tipo_drum)
                    sem_ataque = False
                else:
                    m = _NOTA_RE.match(tok)
                    if not m:
                        perdas['token_desconhecido_' + tok] += 1
                        continue
                    pitch = (int(m.group(3)) + 1) * 12 \
                        + _SEMITOM[m.group(1)] \
                        + (1 if m.group(2) == 's'
                           else -1 if m.group(2) == 'b' else 0) \
                        + transp_at \
                        + (36 if cab['tipo'] == 'psg' else 0)
                    vel = _vel_psg(vol_at) if cab['tipo'] == 'psg' \
                        else _vel_fm(vol_at)
                    atual = dict(ini_u=cursor, pitch=pitch,
                                 dur=None, vel=vel, voz=voz,
                                 pan=pan, sem_ataque=sem_ataque)
                    sem_ataque = False
            continue
        # macros de coordenação
        if palavra == 'smpsCall':
            finalizar()
            alvo = rotulos.get(args[0])
            if alvo is None:
                perdas['call_sem_rotulo'] += 1
                break
            pilha.append(pc)
            pc = alvo
        elif palavra == 'smpsReturn':
            finalizar()
            if not pilha:
                break
            pc = pilha.pop()
        elif palavra == 'smpsLoop':
            finalizar()
            conta = _asm_num(args[1]) or 1
            alvo = rotulos.get(args[2])
            feitos = contadores.get(pc, 0)
            if alvo is not None and feitos + 1 < conta:
                contadores[pc] = feitos + 1
                pc = alvo
            else:
                contadores[pc] = 0
        elif palavra == 'smpsJump':
            finalizar()
            alvo = rotulos.get(args[0])
            if alvo is None:
                break
            if expandir_ate_u is None:
                if expandiu:
                    break
            elif cursor >= expandir_ate_u - 1.01:
                break
            if not expandiu:
                loop_point_u = cursor
                loop_alvo = args[0]
            expandiu = True
            pc = alvo
        elif palavra == 'smpsStop':
            finalizar()
            break
        elif palavra == 'smpsSetvoice':
            finalizar()
            voz = _asm_num(args[0])
        elif palavra == 'smpsPan':
            finalizar()
            pan = {'panLeft': 16, 'panRight': 112,
                    'panCenter': 64, 'panCentre': 64,
                    'panNone': 64}.get(args[0], pan)
            if pan_eventos[-1][1] != pan:
                pan_eventos.append((cursor, pan))
        elif palavra in ('smpsAlterVol', 'smpsPSGAlterVol',
                         'smpsPSGAlterVolS2'):
            finalizar()
            vol_at += _asm_signed(_asm_num(args[0]) or 0)
        elif palavra == 'smpsAlterPitch':
            finalizar()
            transp_at += _asm_signed(_asm_num(args[0]) or 0)
        elif palavra == 'smpsAlterNote':      # detune fino (E1)
            finalizar()
            perdas['detune_smps2asm'] += 1
        elif palavra == 'smpsNoteFill':
            finalizar()
            fill = _asm_num(args[0]) or 0
        elif palavra in ('smpsModSet', 'smpsModOff', 'smpsModOn'):
            finalizar()
            perdas['modulacao_smps2asm'] += 1
        elif palavra == 'smpsPSGform':
            finalizar()
            noise = True
            perdas['psg_noise_form'] += 1
        elif palavra == 'smpsPSGvoice':
            finalizar()
            perdas['envelope_psg'] += 1
        elif palavra == 'smpsChanTempoDiv':
            finalizar()
            chan_div = max(1, _asm_num(args[0]) or divider)
            perdas['chan_tempo_div'] += 1
        elif palavra == 'smpsSetTempoMod':
            finalizar()
            tempos.append((cursor, 'mod', _asm_num(args[0])))
        elif palavra == 'smpsSetTempoDiv':
            finalizar()
            tempos.append((cursor, 'div', _asm_num(args[0])))
        elif palavra in ('smpsNop', 'smpsFade', 'smpsWeirdD1LRR'):
            finalizar()
            perdas[palavra[4:].lower() + '_smps2asm'] += 1
        elif palavra.startswith('smpsHeader') \
                or palavra.startswith('smpsVc'):
            break                # caiu no header/vozes: fim
        else:
            finalizar()
            perdas['macro_desconhecida_' + palavra] += 1
    finalizar()
    return dict(notas=notas, cursor_u=cursor,
                loop_point_u=loop_point_u, loop_alvo=loop_alvo,
                pan_eventos=pan_eventos, tempos=tempos,
                noise=noise)


# Lei de volume única (auditoria 29/12/2026, causa nº 2):
# o volume do driver é codificado UMA vez, na velocity, com
# atenuação em dB conhecida. O modulador SF2 côncavo de
# 960 cB (o padrão do SF2, e a lei quadrática do GM) dá
# atenuação = -40*log10(vel/127) dB — conferido no
# FluidSynth. CC7 fica fixo em 127 (antes velocity E CC7
# codificavam o mesmo volume com moduladores 200/400 cB:
# atenuação dupla e comprimida, fundo FM +13 dB vs VGM).
# SMPS: volume é offset de TL dos carriers, 0,75 dB/passo.
# PSG SN76489: 2 dB/passo. As bases calibram o nível
# absoluto FM/PSG contra os stems do VGM (DAC = referência,
# stem já certo em +0,4 dB).
_ATENUACAO_BASE_FM_DB = 1.2
_ATENUACAO_BASE_PSG_DB = 7.5


def _vel_de_atenuacao_db(att_db):
    return _clamp(127.0 * (10.0 ** (-max(0.0, att_db) / 40.0)),
                  1, 127)


def _vel_fm(vol):
    return _vel_de_atenuacao_db(
        _ATENUACAO_BASE_FM_DB + max(0, vol) * 0.75)


def _vel_psg(vol):
    return _vel_de_atenuacao_db(
        _ATENUACAO_BASE_PSG_DB + max(0, vol) * 2.0)


def _frames_por_unidade(jogo, divider, tempo):
    if jogo == 2:
        return divider * 256.0 / max(1, tempo)
    return divider * tempo / float(max(1, tempo - 1))


def ler_smps2asm(caminho, upb_forcado=None):
    texto = open(caminho, encoding='utf-8',
                 errors='replace').read()
    itens, rotulos = _parse_asm(texto)
    jogo = None
    voz_rotulo = None
    n_fm = n_psg = 0
    divider = tempo = None
    cabecalhos = []
    for item in itens:
        if item[0] != 'stmt':
            continue
        _t, palavra, args = item
        if palavra == 'smpsHeaderStartSong':
            jogo = _asm_num(args[0])
        elif palavra == 'smpsHeaderVoice':
            voz_rotulo = args[0]
        elif palavra == 'smpsHeaderChan':
            n_fm, n_psg = _asm_num(args[0]), _asm_num(args[1])
        elif palavra == 'smpsHeaderTempo':
            divider, tempo = _asm_num(args[0]), _asm_num(args[1])
        elif palavra == 'smpsHeaderDAC':
            cabecalhos.append(dict(tipo='dac', rotulo=args[0],
                                   transp=0, vol=0))
        elif palavra == 'smpsHeaderFM':
            cabecalhos.append(dict(
                tipo='fm', rotulo=args[0],
                transp=_asm_signed(_asm_num(args[1]) or 0),
                vol=_asm_num(args[2]) or 0))
        elif palavra == 'smpsHeaderPSG':
            cabecalhos.append(dict(
                tipo='psg', rotulo=args[0],
                transp=_asm_signed(_asm_num(args[1]) or 0),
                vol=_asm_num(args[2]) or 0,
                envelope=args[4] if len(args) > 4 else None))
    if jogo not in (1, 2) or not cabecalhos or not divider \
            or not tempo:
        raise ValueError('não é um .asm SMPS2ASM de Sonic 1/2 '
                         '(header smpsHeader* não reconhecido)')
    vozes = []
    fim_dados = len(itens)
    if voz_rotulo in rotulos:
        vozes = _vozes_asm(itens, rotulos[voz_rotulo], jogo)
        fim_dados = rotulos[voz_rotulo]

    perdas = Counter()

    def executar(cab, perdas_c, expandir_ate_u):
        if cab['rotulo'] not in rotulos:
            return None
        return _executar_canal_asm(itens, rotulos,
                                   rotulos[cab['rotulo']],
                                   fim_dados, cab, jogo, divider,
                                   perdas_c,
                                   expandir_ate_u=expandir_ate_u)

    brutos = _expandir_canais(cabecalhos, executar, perdas)
    if not any(res['notas'] for _c, res in brutos):
        raise ValueError('nenhuma nota no .asm %s' % caminho)
    return _montar_smps(
        brutos, vozes, jogo, divider, tempo, n_fm, n_psg,
        perdas, os.path.splitext(os.path.basename(caminho))[0],
        upb_forcado=upb_forcado)


def _expandir_canais(cabecalhos, executar, perdas):
    """Duas passagens: mede intro/seção de cada canal expandindo
    o jump final 1x; depois reexecuta expandindo até o fim da
    2ª volta da seção modal (intro + loop x2), para canais de
    período menor (ex.: padrão de bateria) não sumirem na
    segunda metade. executar(cab, perdas, expandir_ate_u)
    -> res ou None se o canal não existe."""
    medicoes = []
    for cab in cabecalhos:
        res = executar(cab, Counter(), None)
        if res is None:
            continue
        if res['loop_point_u'] is not None:
            secao = res['cursor_u'] - res['loop_point_u']
            if secao > 0:
                medicoes.append((secao,
                                 res['loop_point_u'] - secao))
    alvo_u = None
    if medicoes:
        secao_ref = Counter(s for s, _i in medicoes) \
            .most_common(1)[0][0]
        intros = [i for s, i in medicoes
                  if s == secao_ref and i >= 0]
        alvo_u = (min(intros) if intros else 0) + 2 * secao_ref
    brutos = []
    contadores = Counter()
    for cab in cabecalhos:
        res = executar(cab, perdas, alvo_u)
        if res is None:
            perdas['canal_sem_rotulo'] += 1
            continue
        if cab['tipo'] != 'dac':
            contadores[cab['tipo']] += 1
            cab['nome'] = '%s%d' % (cab['tipo'].upper(),
                                    contadores[cab['tipo']])
        else:
            cab['nome'] = 'DAC'
        brutos.append((cab, res))
    return brutos


def _montar_smps(brutos, vozes, jogo, divider, tempo,
                 n_fm, n_psg, perdas, titulo,
                 formato='smps2asm', rotulo='SMPS2ASM',
                 driver=None, upb_forcado=None):
    if driver is None:
        driver = 'SMPS 68k' if jogo == 1 else 'SMPS Z80'
    # unidades por semínima: grade de semicolcheia dos onsets +
    # loop/compasso alinhados + BPM plausível
    fpu = _frames_por_unidade(jogo, divider, tempo)
    onsets = [n['ini_u'] for _c, res in brutos for n in res['notas']]
    loops_u = [res['cursor_u'] - res['loop_point_u']
               for _c, res in brutos
               if res['loop_point_u'] is not None
               and res['cursor_u'] > res['loop_point_u']]
    total_u = max(res['cursor_u'] for _c, res in brutos)
    melhor = None
    for upb in (8, 12, 16, 24, 32, 48, 64):
        bpm_c = 3600.0 / (upb * fpu)
        grade = sum(1 for o in onsets
                    if abs(o / (upb / 4.0)
                           - round(o / (upb / 4.0))) < 0.01) \
            / max(1, len(onsets))
        barra_loop = (sum(1 for l in loops_u
                          if abs(l / (4 * upb)
                                 - round(l / (4 * upb))) < 0.01)
                      / len(loops_u)) if loops_u else 0.5
        resto = abs(total_u / (4 * upb)
                    - round(total_u / (4 * upb)))
        # penalidade de BPM com teto: com delay zerado/inválido
        # o BPM calculado desaba e não pode arrastar a grade
        score = 2.0 * grade + barra_loop + (0.5 if resto < 0.02
                                            else 0.0) \
            - 1.2 * min(3.0, abs(math.log2(bpm_c / 135.0)))
        if melhor is None or score > melhor[0]:
            melhor = (score, upb, bpm_c, grade)
    _score, upb, bpm, grade = melhor
    if upb_forcado:
        # grade ambígua (ex.: delay zerado no fonte): quem
        # chama declara as unidades/semínima; fica na auditoria
        upb = upb_forcado
        bpm = 3600.0 / (upb * fpu)
        grade = sum(1 for o in onsets
                    if abs(o / (upb / 4.0)
                           - round(o / (upb / 4.0))) < 0.01) \
            / max(1, len(onsets))

    # mapa de andamento (SetTempoMod/SetTempoDiv de qualquer
    # canal; primeiro evento de cada posição vence)
    eventos_tempo = {}
    for _c, res in brutos:
        for cursor_u, tipo, valor in res['tempos']:
            if valor:
                eventos_tempo.setdefault(round(cursor_u / upb, 4),
                                         (tipo, valor))
    tempos = []
    div_at, mod_at = divider, tempo
    for beat in sorted(eventos_tempo):
        tipo, valor = eventos_tempo[beat]
        if tipo == 'mod':
            mod_at = valor
        else:
            div_at = valor
        bpm_ev = 3600.0 / (upb * _frames_por_unidade(
            jogo, div_at, mod_at))
        if beat == 0:
            bpm = bpm_ev
        else:
            tempos.append((beat, bpm_ev))
    if eventos_tempo:
        perdas['mudancas_de_andamento'] = len(eventos_tempo)

    canais = []
    loops_info = {}
    for cab, res in brutos:
        if res['loop_point_u'] is not None:
            loops_info[cab['nome']] = dict(
                loop_point_beat=round(res['loop_point_u'] / upb, 2),
                alvo=res['loop_alvo'],
                expandido_1x=True)
        if not res['notas']:
            continue
        notas = [dict(ini=n['ini_u'] / upb,
                      fim=max(n['ini_u'] / upb + 0.03,
                              n['fim_u'] / upb),
                      pitch=_clamp(n['pitch'], 0, 127),
                      vel=n['vel'], bends=[],
                      voz=n.get('voz'), drum=n.get('drum'))
                 for n in res['notas']]
        pan_eventos = [(u / upb, p) for u, p in res['pan_eventos']]
        pan_ini = pan_eventos[0][1] if pan_eventos else 64
        if cab['tipo'] == 'dac':
            for n in notas:
                n['fim'] = n['ini'] + 0.25
            canais.append(dict(
                nome='DAC bateria', curto='DAC', tipo='pcm',
                notas=notas, pan=64, bateria=True,
                motivo='DAC ' + rotulo + ' Sonic %d: sample nomeado '
                       '-> bateria GM' % jogo))
            continue
        nome = cab['nome']
        if cab['tipo'] == 'psg':
            pitches = set(n['pitch'] for n in notas)
            eh_noise = res['noise'] or (
                nome == 'PSG3' and len(pitches) <= 2
                and all(n['fim'] - n['ini'] <= 0.5 for n in notas))
            if eh_noise:
                for n in notas:
                    dur = n['fim'] - n['ini']
                    n['pitch'] = DRUM['hat_aberto' if dur > 0.4
                                      else 'hat_fechado']
                    n['fim'] = n['ini'] + min(0.5,
                                              max(0.125, dur))
                canais.append(dict(
                    nome=nome + ' noise', curto='NOI', tipo='noise',
                    notas=notas, pan=pan_ini,
                    pan_eventos=pan_eventos, bateria=True,
                    motivo='PSG3 noise (smpsPSGform/nMaxPSG) '
                           'vira hi-hat GM'))
            else:
                canais.append(dict(
                    nome=nome, curto=nome, tipo='psg', notas=notas,
                    pan=pan_ini, pan_eventos=pan_eventos,
                    familia='lead', programa=80, confianca=0.8,
                    motivo_patch='PSG quadrada vira lead square GM'))
            continue
        # FM: voz dominante por duração total -> patch -> GM
        dur_por_voz = Counter()
        for n in res['notas']:
            if n.get('voz') is not None:
                dur_por_voz[n['voz']] += n['fim_cursor_u'] \
                    - n['ini_u']
        canal = dict(nome=nome, curto=nome, tipo='fm', notas=notas,
                     pan=pan_ini, pan_eventos=pan_eventos,
                     vozes=vozes)
        patch = None
        voz_dom = None
        if dur_por_voz:
            voz_dom = dur_por_voz.most_common(1)[0][0]
            if 0 <= voz_dom < len(vozes):
                patch = vozes[voz_dom]
        if patch:
            fam, dist, conf = familia_do_patch(patch)
            canal['familia'] = fam
            canal['patch'] = patch
            canal['confianca'] = conf
            canal['motivo_patch'] = (
                'voz FM $%02X dominante (de %d usadas) casada '
                'com %s (distância %.1f)'
                % (voz_dom, len(dur_por_voz), fam, dist))
            if fam == 'kick_fm':
                canal['bateria'] = True
                for n in notas:
                    n['pitch'] = DRUM['kick']
                    n['fim'] = n['ini'] + 0.25
                canal['motivo'] = 'kick FM vira bumbo GM'
            else:
                canal['programa'] = FAMILIA_PROGRAMA[fam]
        else:
            canal['familia'] = 'lead'
            canal['programa'] = 80
            canal['confianca'] = 0.3
            canal['motivo_patch'] = 'sem voz legível; lead padrão'
        canais.append(canal)

    fonte = dict(
        formato=formato, jogo='Sonic %d' % jogo,
        driver=driver,
        canais_fm=n_fm, canais_psg=n_psg, vozes_fm=len(vozes),
        divider=divider, tempo_principal=tempo,
        frames_por_unidade=round(fpu, 4),
        unidades_por_seminima=upb,
        unidades_forcadas=bool(upb_forcado),
        grade_semicolcheia=round(grade, 3),
        bpm_estimado=round(bpm, 2),
        bpm_motivo=('frames/unidade do driver Sonic %d a 60 Hz '
                    '(%s) + unidades/semínima pela grade'
                    % (jogo, 'divider*tempo/(tempo-1)' if jogo == 1
                       else 'divider*256/tempo')),
        loop=dict(expandido_1x=True,
                  descricao='jump final expandido até o fim da '
                            '2ª volta da seção mais longa '
                            '(intro + loop x2; canais de '
                            'período menor repetem mais); '
                            'loop point por canal abaixo',
                  canais=loops_info),
        mudancas_de_andamento=[
            dict(beat=round(b, 2), bpm=round(v, 2))
            for b, v in tempos])
    return dict(titulo=titulo,
                bpm=bpm, compasso=(4, 4), canais=canais,
                duracao_beats=total_u / upb, fonte=fonte,
                perdas=perdas, tempos=tempos,
                limites_extra=[
                    rotulo + ': o loop da música (jump final) '
                    'foi expandido até intro + loop x2; o loop '
                    'point está na auditoria (fonte.loop).',
                    rotulo + ': modulação (vibrato), detune fino '
                    'e envelopes PSG são contados em "perdas"; '
                    'noise PSG sustentado não vira retrigger '
                    'de hi-hat.',
                    rotulo + ': um programa GM por canal (voz FM '
                    'dominante); trocas de voz no meio do canal '
                    'não viram troca de programa.',
                ])




# ------------------------------------------------------------------
# Entrada .s fonte SMPS original (era Sonic 1/2)
# ------------------------------------------------------------------
# Fonte assembly anterior aos disassemblies: header com TDW
# (ponteiro de voz/canais) + DB (nº FM/PSG, divider, delay) e
# DEFB bias/volume por canal (ou macros VOICE/FMCH/PSGH da
# variante antiga), canais em DB com símbolos de nota
# (CN6/AS5/DF5, NL = pausa), durações simbólicas (L16, LF4,
# L16_3...) redefinidas por música via EQU, comandos de
# coordenação nomeados (LRPAN, FEV, CMCALL/CMREPT/CMJUMP + JDW,
# CMVADD, CMBIAS, CMGATE, TIE, FVR/VRON/VROFF, EV, CMNOIS,
# TEMPO_CHG, SET_TFLG, CMEND/CMRET), bateria DAC nomeada
# (B/S/HC/SC/TP1/HT/MT/LT/CO1/HH...) e vozes FM no fim via
# macros CNF/MD/RSAR/D1R/D2R/RRL/TL ou grupos VDB/rDB de
# 25 bytes. Macros do próprio arquivo (AUTOBEND e afins) são
# expandidas com substituição %1..%9; blocos IF 0 ficam fora.
# Montamos o stream de bytes SMPS (o mesmo que o driver Z80
# lia) e executamos com a mesma semântica do SMPS2ASM:
# duração persistente que soma, call/return, loop com
# contador, jump final expandido (intro + loop x2), pan,
# alter-volume/pitch acumulativos, note-fill, tie/no-attack.
# Andamento: fórmula do driver Z80 (divider*256/delay).

def _simbolos_smps_original():
    sim = {'NL': 0x80, 'ON': 1, 'OFF': 0,
           'LSET': 0x80, 'RSET': 0x40, 'LRSET': 0xC0,
           # bateria DAC
           'B': 0x81, 'S': 0x82, 'HC': 0x83, 'SC': 0x84,
           'TP1': 0x88, 'TP2': 0x89, 'TP3': 0x8A, 'TP4': 0x8B,
           'HT': 0x8C, 'MT': 0x8D, 'LT': 0x8E,
           'CO1': 0x8F, 'CO2': 0x90, 'CO3': 0x91,
           'HH': 0xC6, 'OH': 0xC6,
           # comandos de coordenação
           'LRPAN': 0xE0, 'FDT': 0xE1, 'SET_TFLG': 0xE2,
           'CMRET': 0xE3, 'ITEM_END': 0xE4, 'CMBASE': 0xE5,
           'CMVADD': 0xE6, 'CMTAB': 0xE7, 'TIE': 0xE7,
           'SRE': 0xE7, 'CMGATE': 0xE8, 'CMBIAS': 0xE9,
           'TEMPO_CHG': 0xEA, 'SNG_BASE': 0xEB, 'PVADD': 0xEC,
           'FEV': 0xEF, 'FVR': 0xF0, 'VRON': 0xF1,
           'CMEND': 0xF2, 'CMNOIS': 0xF3, 'VROFF': 0xF4,
           'EV': 0xF5, 'CMJUMP': 0xF6, 'CMREPT': 0xF7,
           'CMCALL': 0xF8,
           # durações padrão (a música pode redefinir via EQU)
           'L32_3': 1, 'L16_3': 2, 'L16': 3, 'L8_3': 4,
           'L8': 6, 'L4_3': 8, 'LF8': 9, 'L4': 12,
           'LF4': 18, 'L2': 24, 'LF2': 36, 'L1': 48,
           'L83': 8, 'L163': 4}
    for i in range(8):
        sim['NOIS%d' % i] = 0xE0 + i
    # notas: letra + N/S/F + oitava; byte = MIDI + $75
    for oitava in range(8):
        for letra, semi in _SEMITOM.items():
            for sufixo, delta in (('N', 0), ('S', 1), ('F', -1)):
                midi = (oitava + 1) * 12 + semi + delta
                sim['%s%s%d' % (letra, sufixo, oitava)] = \
                    midi + 0x75
    return sim


_TOKEN_EXPR = re.compile(
    r'\s*(?:(\$[0-9A-Fa-f]+)|([0-9][0-9A-Fa-f]*[Hh]|[A-Fa-f][0-9A-Fa-f]*[Hh])|(%[01]+)'
    r'|(\d+)|([A-Za-z_][\w]*)|(.))')


def _avaliar_expr(expr, simbolos):
    """Expressão do assembler original: decimal, hex com H,
    binário com %, símbolos, + - * / | & e parênteses."""
    tokens = []
    pos = 0
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN_EXPR.match(expr, pos)
        if not m or m.end() == pos:
            raise ValueError('expressão não entendida: %r' % expr)
        pos = m.end()
        dolar, hexv, binv, decv, nome, outro = m.groups()
        if dolar:
            tokens.append(('num', int(dolar[1:], 16)))
        elif hexv:
            tokens.append(('num', int(hexv[:-1], 16)))
        elif binv:
            tokens.append(('num', int(binv[1:], 2)))
        elif decv:
            tokens.append(('num', int(decv)))
        elif nome:
            chave = nome.upper()
            if chave not in simbolos and chave in (
                    'LF16', 'L32', 'LF32') and 'L16' in simbolos:
                # semicolcheia pontuada / fusa derivadas do L16
                # vigente (a música pode não definir)
                base = simbolos['L16']
                simbolos[chave] = {'LF16': base * 3 // 2,
                                   'L32': max(1, base // 2),
                                   'LF32': max(1, base * 3 // 4)
                                   }[chave]
            if chave not in simbolos:
                raise ValueError('símbolo desconhecido no fonte '
                                 'SMPS original: %s' % nome)
            tokens.append(('num', simbolos[chave]))
        elif outro.strip():
            tokens.append(('op', outro))
    tokens.append(('op', '$'))
    idx = [0]

    def olhar():
        return tokens[idx[0]]

    def consumir(op=None):
        tok = tokens[idx[0]]
        if op is None or tok == ('op', op):
            idx[0] += 1
            return tok
        return None

    def primario():
        tok = consumir()
        if tok == ('op', '('):
            valor = soma()
            if not consumir(')'):
                raise ValueError('parêntese aberto em %r' % expr)
            return valor
        if tok == ('op', '-'):
            return -primario()
        if tok == ('op', '+'):
            return primario()
        if tok[0] == 'num':
            return tok[1]
        raise ValueError('expressão não entendida: %r' % expr)

    def produto():
        valor = primario()
        while olhar() in (('op', '*'), ('op', '/')):
            op = consumir()[1]
            outro = primario()
            valor = valor * outro if op == '*' \
                else int(valor / outro) if outro else 0
        return valor

    def soma():
        valor = produto()
        while olhar() in (('op', '+'), ('op', '-'),
                          ('op', '|'), ('op', '&')):
            op = consumir()[1]
            outro = produto()
            if op == '+':
                valor += outro
            elif op == '-':
                valor -= outro
            elif op == '|':
                valor |= outro
            else:
                valor &= outro
        return valor

    valor = soma()
    if olhar() != ('op', '$'):
        raise ValueError('expressão não entendida: %r' % expr)
    return valor


def _montar_fonte_smps_original(texto):
    """Monta o stream de bytes SMPS do fonte .s original.
    -> (dados, ponteiros, rotulos): dados é bytearray com os
    bytes de ponteiro zerados; ponteiros[pos] = nome do rótulo
    alvo; rotulos[nome maiúsculo] = (pos, nome original)."""
    simbolos = _simbolos_smps_original()
    # aliases simples podem ser definidos depois do uso no
    # fonte (ex.: O equ HC no meio do canal de bateria):
    # pré-coleta NOME EQU OUTRO_SÍMBOLO conhecido
    for linha in texto.splitlines():
        m = re.match(r'^([A-Za-z_][\w]*)\s+(?:EQU|=)\s*'
                     r'([A-Za-z_][\w]*)\s*(?:;.*)?$',
                     linha.strip(), re.IGNORECASE)
        if m and m.group(1).upper() not in simbolos \
                and m.group(2).upper() in simbolos:
            simbolos[m.group(1).upper()] = \
                simbolos[m.group(2).upper()]
    macros = {}
    dados = bytearray()
    ponteiros = {}
    rotulos = {}
    alg_atual = [0]

    def emitir(valores):
        for v in valores:
            dados.append(v & 0xFF)

    def emitir_ptr(nome):
        ponteiros[len(dados)] = nome
        dados.extend(b'\x00\x00')

    def valores(args):
        return [_avaliar_expr(a, simbolos) for a in args]

    def processar(linha, profundidade=0):
        if profundidade > 8:
            raise ValueError('macro recursiva demais no fonte '
                             'SMPS original')
        linha = linha.split(';')[0].replace('\x1a', '')
        linha = re.sub(r'\s+\*.*$', '', linha).rstrip()
        if not linha.strip() or linha.strip().startswith('*'):
            return
        # rótulo com dois-pontos (pode vir comando depois)
        m = re.match(r'^([A-Za-z_][\w]*):\s*(.*)$', linha)
        if m and not linha[0].isspace():
            rotulos[m.group(1).upper()] = (len(dados),
                                           m.group(1))
            linha = m.group(2)
            if not linha.strip():
                return
        partes = linha.strip().split(None, 1)
        palavra = partes[0]
        resto = partes[1].strip() if len(partes) > 1 else ''
        chave = palavra.upper()
        # definição: NOME EQU expr / NOME = expr / NOME equ $
        if resto and resto.split(None, 1)[0].upper() in (
                'EQU', '=', 'SET'):
            expr = resto.split(None, 1)[1].strip() \
                if len(resto.split(None, 1)) > 1 else ''
            if expr == '$':
                rotulos[chave] = (len(dados), palavra)
            else:
                simbolos[chave] = _avaliar_expr(expr, simbolos)
            return
        if not resto and chave not in macros and \
                chave not in ('ENDM', 'ENDIF'):
            # rótulo sozinho na linha
            rotulos[chave] = (len(dados), palavra)
            return
        args = [a.strip() for a in resto.split(',')] if resto \
            else []
        if chave in macros and chave not in (
                'TDW', 'JDW', 'DW', 'DB', 'DEFB', 'MCALL',
                'CNF', 'MD', 'RSAR', 'D1R', 'D2R', 'RRL',
                'TL', 'VDB', 'RDB'):
            params, corpo = macros[chave]
            for corpo_linha in corpo:
                expandida = corpo_linha
                for i, arg in enumerate(args, 1):
                    expandida = expandida.replace(
                        '%%%d' % i, arg)
                    if i <= len(params):
                        expandida = re.sub(
                            r'\b%s\b' % re.escape(params[i - 1]),
                            arg, expandida)
                processar(expandida, profundidade + 1)
            return
        if chave in ('INCLUDE', 'PUBLIC', 'LIST', 'END', 'ORG',
                     'SECTION', 'PAGE', 'TITLE'):
            return
        if chave in ('DB', 'DEFB'):
            emitir(valores(args))
        elif chave in ('TDW', 'JDW', 'DW'):
            emitir_ptr(args[0])
        elif chave == 'MCALL':
            emitir([0xF8])
            emitir_ptr(args[0])
        elif chave == 'CNF':
            alg, fb = valores(args[:2])
            alg_atual[0] = alg & 7
            emitir([alg + fb * 8])
        elif chave == 'MD':
            # HEGMCR.LIB: DB D1*10H+M1,D2*10H+M2 / D3*10H+M3,
            # D4*10H+M4 — operadores OP1..OP4 em ordem reta
            v = valores(args)
            emitir([v[1] * 16 + v[0], v[3] * 16 + v[2],
                    v[5] * 16 + v[4], v[7] * 16 + v[6]])
        elif chave == 'RSAR':
            v = valores(args)
            emitir([v[0] * 64 + v[1], v[2] * 64 + v[3],
                    v[4] * 64 + v[5], v[6] * 64 + v[7]])
        elif chave in ('D1R', 'D2R'):
            v = valores(args)
            emitir([v[0], v[1], v[2], v[3]])
        elif chave == 'RRL':
            v = valores(args)
            emitir([v[0] + v[1] * 16, v[2] + v[3] * 16,
                    v[4] + v[5] * 16, v[6] + v[7] * 16])
        elif chave == 'TL':
            v = valores(args)
            alg = alg_atual[0]
            carriers = CARRIERS.get(alg, (3,))
            emitir([v[i] | (0x80 if i in carriers else 0)
                    for i in range(4)])
        elif chave == 'VDB':
            # SONICMC.LIB: VDB MACRO / db %1,%3,%2,%4 — os
            # argumentos estão escritos OP1..OP4 e a macro do
            # assembler trocava OP2/OP3 p/ a ordem do driver
            # (OP1,OP3,OP2,OP4). Nosso stream é lido em
            # OP1..OP4 (ler_smps_original/_smps_voz_patch),
            # então emite reto. Emitir a troca da macro aqui
            # punha OP2/OP3 trocados no patch (164/403 vozes
            # do Sonic 2 na auditoria de 29/12/2026).
            emitir(valores(args))
        elif chave == 'RDB':
            # rDB MACRO / db %1,%2,%3,%4: argumentos já
            # escritos em ordem de driver OP1,OP3,OP2,OP4
            # (comentário do fonte: ";DT/MUL op1 op3 op2
            # op4"). Normaliza p/ OP1..OP4 trocando os
            # dois do meio.
            v = valores(args)
            if len(v) == 4:
                emitir([v[0], v[2], v[1], v[3]])
            else:
                emitir(v)
        else:
            raise ValueError('comando desconhecido no fonte '
                             'SMPS original: %s' % palavra)

    linhas = texto.splitlines()
    i = 0
    pilha_if = []
    while i < len(linhas):
        linha = linhas[i]
        i += 1
        limpa = linha.split(';')[0].strip()
        m = re.match(r'^([A-Za-z_][\w]*)\s+MACRO\b\s*(.*)$',
                     limpa, re.IGNORECASE)
        if m:
            corpo = []
            while i < len(linhas) and \
                    linhas[i].split(';')[0].strip().upper() \
                    != 'ENDM':
                corpo.append(linhas[i])
                i += 1
            i += 1                    # pula o ENDM
            params = [a.strip() for a in
                      m.group(2).split(',') if a.strip()]
            macros[m.group(1).upper()] = (params, corpo)
            continue
        m = re.match(r'^IF\s+(.+)$', limpa, re.IGNORECASE)
        if m:
            try:
                ativo = _avaliar_expr(m.group(1), simbolos) != 0
            except ValueError:
                ativo = True
            pilha_if.append(ativo)
            continue
        if limpa.upper() == 'ENDIF':
            if pilha_if:
                pilha_if.pop()
            continue
        if not all(pilha_if):
            continue
        processar(linha)
    return dados, ponteiros, rotulos


# ids DAC do driver Sonic 2 (os nomes do fonte original
# HT/MT/LT/CO* são de uma tabela anterior: $8C é mid tom,
# $8E floor tom, $8F-$91 claps no driver final)
_SMPS_ORIG_DAC = {0x81: 'kick', 0x82: 'snare', 0x83: 'clap',
                  0x84: 'perc', 0x85: 'tom', 0x86: 'tom_alto',
                  0x87: 'clap', 0x88: 'tom_alto', 0x89: 'tom',
                  0x8A: 'tom_baixo', 0x8B: 'tom_baixo',
                  0x8C: 'tom', 0x8D: 'tom_baixo',
                  0x8E: 'tom_baixo', 0x8F: 'clap',
                  0x90: 'clap', 0x91: 'clap'}


def _executar_canal_bytes(dados, ponteiros, rotulos, inicio,
                          fim, cab, divider, perdas,
                          expandir_ate_u=None):
    """Executa um canal do stream SMPS montado -> mesmo dict
    de _executar_canal_asm (notas em unidades, loop, pan,
    tempos)."""
    notas = []
    cursor = 0.0
    pc = inicio
    pilha = []
    contadores = {}
    voz = None
    pan = 64
    pan_eventos = [(0.0, 64)]
    vol_at = cab.get('vol', 0)
    transp_at = cab.get('transp', 0)
    fill = 0
    chan_div = divider
    last_dur = None
    atual = None
    sem_ataque = False
    expandiu = False
    loop_point_u = None
    loop_alvo = None
    tempos = []
    noise = False
    guarda = 0

    def escala():
        return chan_div / float(divider)

    def finalizar():
        nonlocal atual, cursor, sem_ataque
        if atual is None:
            return
        dur = atual['dur']
        if dur is None:
            dur = last_dur if last_dur is not None else 16
            if last_dur is None:
                perdas['duracao_inicial_assumida'] += 1
        dur_u = dur * escala()
        atual['fim_cursor_u'] = atual['ini_u'] + dur_u
        gate = dur
        if fill and atual['pitch'] is not None \
                and not atual.get('drum'):
            gate = min(dur, fill)
        atual['fim_u'] = atual['ini_u'] + gate * escala()
        cursor = atual['fim_cursor_u']
        if atual['pitch'] is not None:
            if atual.get('sem_ataque') and notas \
                    and notas[-1]['pitch'] == atual['pitch'] \
                    and abs(notas[-1]['fim_cursor_u']
                            - atual['ini_u']) < 1e-6 \
                    and not atual.get('drum'):
                notas[-1]['fim_u'] = atual['fim_u']
                notas[-1]['fim_cursor_u'] = atual['fim_cursor_u']
                perdas['tie_noattack_fundido'] += 1
            else:
                if atual.get('sem_ataque') and notas \
                        and not atual.get('drum'):
                    atual['vel'] = _clamp(atual['vel'] * 0.89,
                                          20, 127)
                    perdas['legato_noattack'] += 1
                notas.append(atual)
        atual = None

    def alvo_ptr(pos):
        nome = ponteiros.get(pos)
        if nome is None or nome.upper() not in rotulos:
            return None, nome
        return rotulos[nome.upper()][0], nome

    while 0 <= pc < fim and guarda < 3000000:
        guarda += 1
        b = dados[pc]
        pc += 1
        if b < 0x80:
            # duração: soma no evento atual e persiste; solta
            # estende a anterior (tie) ou avança como pausa
            if atual is not None:
                atual['dur'] = (atual['dur'] or 0) + b
                last_dur = b
            else:
                last_dur = b
                if sem_ataque and notas and abs(
                        notas[-1]['fim_cursor_u']
                        - cursor) < 1e-6:
                    notas[-1]['fim_u'] += b * escala()
                    notas[-1]['fim_cursor_u'] += b * escala()
                    perdas['tie_noattack_fundido'] += 1
                cursor += b * escala()
                sem_ataque = False
            continue
        if b < 0xE0:
            finalizar()
            if b == 0x80:
                atual = dict(ini_u=cursor, pitch=None, dur=None)
            elif cab['tipo'] == 'dac':
                tipo_drum = _SMPS_ORIG_DAC.get(b, 'perc')
                if b not in _SMPS_ORIG_DAC:
                    perdas['dac_desconhecido_%02x' % b] += 1
                atual = dict(ini_u=cursor,
                             pitch=DRUM[tipo_drum], dur=None,
                             vel=112, voz=None, pan=pan,
                             drum=tipo_drum)
                sem_ataque = False
            else:
                pitch = b - 0x75 + transp_at + (36 if cab['tipo'] == 'psg' else 0)  # idem
                vel = _vel_psg(vol_at) if cab['tipo'] == 'psg' \
                    else _vel_fm(vol_at)
                atual = dict(ini_u=cursor, pitch=pitch,
                             dur=None, vel=vel, voz=voz,
                             pan=pan, sem_ataque=sem_ataque)
                sem_ataque = False
            continue
        # comandos de coordenação $E0-$FF
        finalizar()
        if b == 0xE0:                       # pan
            v = dados[pc]
            pc += 1
            pan = {0x80: 16, 0x40: 112}.get(v & 0xC0, 64)
            if pan_eventos[-1][1] != pan:
                pan_eventos.append((cursor, pan))
        elif b == 0xE1:                     # detune fino
            pc += 1
            perdas['detune_smps_original'] += 1
        elif b == 0xE2:                     # timing flag
            pc += 1
            perdas['timing_flag_smps_original'] += 1
        elif b == 0xE3:                     # return
            if not pilha:
                break
            pc = pilha.pop()
        elif b == 0xE4:                     # item end / fade
            perdas['item_end_smps_original'] += 1
        elif b == 0xE5:                     # divider do canal
            chan_div = max(1, dados[pc])
            pc += 1
            perdas['chan_tempo_div'] += 1
        elif b in (0xE6, 0xEC):             # alter volume
            vol_at += _asm_signed(dados[pc])
            pc += 1
        elif b == 0xE7:                     # tie / no attack
            sem_ataque = True
            perdas['noattack'] += 1
        elif b == 0xE8:                     # note fill
            fill = dados[pc]
            pc += 1
        elif b == 0xE9:                     # bias (transpõe)
            transp_at += _asm_signed(dados[pc])
            pc += 1
        elif b == 0xEA:                     # tempo (delay)
            tempos.append((cursor, 'mod', dados[pc]))
            pc += 1
        elif b == 0xEB:                     # divider da música
            tempos.append((cursor, 'div', dados[pc]))
            pc += 1
        elif b == 0xEF:                     # voz FM
            voz = dados[pc]
            pc += 1
        elif b == 0xF0:                     # vibrato
            pc += 4
            perdas['modulacao_smps_original'] += 1
        elif b == 0xF1:
            perdas['modulacao_smps_original'] += 1
        elif b == 0xF2:                     # fim do canal
            break
        elif b == 0xF3:                     # noise PSG
            pc += 1
            noise = True
            perdas['psg_noise_form'] += 1
        elif b == 0xF4:
            perdas['modulacao_smps_original'] += 1
        elif b == 0xF5:                     # envelope PSG
            pc += 1
            perdas['envelope_psg'] += 1
        elif b == 0xF6:                     # jump (loop)
            alvo, nome = alvo_ptr(pc)
            pc += 2
            if alvo is None:
                perdas['jump_sem_rotulo'] += 1
                break
            if expandir_ate_u is None:
                if expandiu:
                    break
            elif cursor >= expandir_ate_u - 1.01:
                break
            if not expandiu:
                loop_point_u = cursor
                loop_alvo = nome
            expandiu = True
            pc = alvo
        elif b == 0xF7:                     # loop com contador
            conta = dados[pc + 1]
            alvo, _nome = alvo_ptr(pc + 2)
            pc += 4
            feitos = contadores.get(pc, 0)
            if alvo is not None and feitos + 1 < conta:
                contadores[pc] = feitos + 1
                pc = alvo
            else:
                contadores[pc] = 0
        elif b == 0xF8:                     # call
            alvo, _nome = alvo_ptr(pc)
            pc += 2
            if alvo is None:
                perdas['call_sem_rotulo'] += 1
                break
            pilha.append(pc)
            pc = alvo
        elif b in (0xF9, 0xFA, 0xFD):
            # sem parâmetro no fonte original (ex.: RRL_FM0_0FH
            # = $F9, pan FM0 do Sonic 1)
            perdas['comando_sem_parametro_%02x' % b] += 1
        elif b in (0xFB, 0xFC):
            perdas['comando_1param_%02x' % b] += 1
            pc += 1
        else:
            perdas['comando_desconhecido_%02x' % b] += 1
            # parâmetros desconhecidos: para não dessincronizar
            # o stream, encerra o canal aqui
            break
    finalizar()
    return dict(notas=notas, cursor_u=cursor,
                loop_point_u=loop_point_u, loop_alvo=loop_alvo,
                pan_eventos=pan_eventos, tempos=tempos,
                noise=noise)


def ler_smps_original(caminho, upb_forcado=None):
    texto = open(caminho, encoding='utf-8',
                 errors='replace').read()
    # includes do fonte original (HEGeq/HEGmcr/HEGtb.LIB):
    # só definições EQU/SET e macros, sem emitir tabelas
    import os
    defs = []
    for nome_inc in re.findall(r'(?im)^\s*include\s+(\S+)',
                               texto):
        pasta = os.path.dirname(os.path.abspath(caminho))
        alvo = None
        for cand in os.listdir(pasta):
            if cand.upper() == nome_inc.upper():
                alvo = os.path.join(pasta, cand)
                break
        if not alvo:
            continue
        linhas_inc = open(alvo, encoding='utf-8',
                          errors='replace').read().splitlines()
        j = 0
        while j < len(linhas_inc):
            l = linhas_inc[j].split(';')[0].strip()
            if re.match(r'^[A-Za-z_][\w]*\s+MACRO\b', l,
                        re.IGNORECASE):
                defs.append(linhas_inc[j]); j += 1
                while j < len(linhas_inc) and \
                        linhas_inc[j].split(';')[0].strip().upper() != 'ENDM':
                    defs.append(linhas_inc[j]); j += 1
                if j < len(linhas_inc):
                    defs.append(linhas_inc[j])
            elif re.match(r'^[A-Za-z_][\w]*\s+(EQU|SET|=)\s',
                          l, re.IGNORECASE):
                defs.append(linhas_inc[j])
            j += 1
    if defs:
        texto = '\n'.join(defs) + '\n' + texto
    dados, ponteiros, rotulos = _montar_fonte_smps_original(
        texto)
    if not ponteiros:
        raise ValueError('não é fonte SMPS original .s '
                         '(sem TDW/JDW de header/canais)')
    # header: ponteiro das vozes, DB n_fm/n_psg/divider/delay,
    # depois ponteiro + bias/volume por canal (PSG: +2)
    pos_voz = min(ponteiros)
    nome_voz = ponteiros[pos_voz]
    if nome_voz.upper() not in rotulos:
        raise ValueError('rótulo de vozes %s não encontrado'
                         % nome_voz)
    fim_dados = rotulos[nome_voz.upper()][0]
    pos = pos_voz + 2
    if pos + 4 > len(dados):
        raise ValueError('header SMPS original curto demais')
    n_fm, n_psg, divider, tempo = dados[pos:pos + 4]
    pos += 4
    if not (1 <= n_fm <= 7 and 0 <= n_psg <= 3
            and divider >= 1):
        raise ValueError('header SMPS original não reconhecido '
                         '(canais FM/PSG ou divider fora do '
                         'esperado)')
    cabecalhos = []
    for i in range(n_fm + n_psg):
        if pos not in ponteiros:
            raise ValueError('header SMPS original: canal %d '
                             'sem ponteiro' % i)
        nome = ponteiros[pos]
        transp = _asm_signed(dados[pos + 2])
        vol = dados[pos + 3]
        if i == 0:
            tipo = 'dac'
        elif i < n_fm:
            tipo = 'fm'
        else:
            tipo = 'psg'
        cab = dict(tipo=tipo, rotulo=nome, transp=transp,
                   vol=vol)
        if tipo == 'psg':
            cab['envelope'] = dados[pos + 5] \
                if pos + 5 < len(dados) else None
            pos += 6
        else:
            pos += 4
        cabecalhos.append(cab)
    vozes_raw = bytes(dados[fim_dados:])
    vozes = []
    for i in range(len(vozes_raw) // 25):
        patch = _smps_voz_patch(vozes_raw, i)
        if patch:
            vozes.append(patch)
    perdas = Counter()
    if len(vozes_raw) % 25:
        perdas['bytes_soltos_apos_vozes'] = len(vozes_raw) % 25

    def executar(cab, perdas_c, expandir_ate_u):
        if cab['rotulo'].upper() not in rotulos:
            return None
        return _executar_canal_bytes(
            dados, ponteiros, rotulos,
            rotulos[cab['rotulo'].upper()][0], fim_dados, cab,
            divider, perdas_c, expandir_ate_u=expandir_ate_u)

    brutos = _expandir_canais(cabecalhos, executar, perdas)
    if not any(res['notas'] for _c, res in brutos):
        raise ValueError('nenhuma nota no .s %s' % caminho)
    nome_base = os.path.basename(caminho).upper()
    jogo = 1 if nome_base.startswith('HEG') else 2
    return _montar_smps(
        brutos, vozes, jogo, divider, tempo, n_fm, n_psg, perdas,
        os.path.splitext(os.path.basename(caminho))[0],
        formato='smps-original', rotulo='SMPS original',
        driver=('SMPS 68k (fonte original)' if jogo == 1
                else 'SMPS Z80 (fonte original)'),
        upb_forcado=upb_forcado)



# ------------------------------------------------------------------
# Instrumentos exatos: banco SF2 com os patches FM originais +
# patches editáveis .opm. O .mid aponta banco/programa do SF2;
# o número do programa continua sendo o programa GM certo da voz,
# então num sintetizador GM comum (que ignora banco) a música soa
# com o instrumento GM correspondente, e com o SF2 soa com o
# patch YM2612 original renderizado.
# ------------------------------------------------------------------

_TABELA_SENO = [math.sin(2.0 * math.pi * i / 8192.0)
                for i in range(8192)]
_DETUNE_CENTS = (0, 4, 8, 12, 0, -4, -8, -12)
_PROFUNDIDADE_FM = 12.5     # radianos no TL=0 do modulador
# (1,9 deixava o FM quase seno puro, sem os harmônicos do
# chip; valor recalibrado contra stems VGM de GHZ/EHZ/CPZ/
# HPZ/ARZ, incluindo vozes fb7 alg 2/3/5 — ver CHANGELOG)
_FEEDBACK_ESCALA = 0.9      # ganho de feedback (ciclos) em fb=6
_ATAQUE_TAU_DIV = 128.0      # tau do ataque = T_decay/divisor
_T_DECAY_44 = 0.13         # s p/ decay de 96 dB na taxa efetiva 44


def _patch_chave(patch):
    """Chave/render do patch com TL de carrier normalizado:
    subtrai o menor TL de carrier de todos os carriers (o
    nível absoluto vai na velocity — ver lei de volume).
    Assim a mesma voz com volumes de driver diferentes
    (VGM) é um preset só, e o render não conta o volume
    duas vezes. TL de modulador (brilho) fica intacto."""
    alg, fb, ops = patch
    carriers = CARRIERS.get(alg, (3,))
    tl_min = min(ops[i][2] for i in carriers)
    ops_n = []
    for i, o in enumerate(ops):
        o = tuple(o[:10]) + (0,) * max(0, 10 - len(o))
        if i in carriers and tl_min:
            o = o[:2] + (o[2] - tl_min,) + o[3:]
        ops_n.append(o)
    return (alg, fb, tuple(ops_n))


def _tl_carrier_min(patch):
    alg, _fb, ops = patch
    return min(ops[i][2] for i in CARRIERS.get(alg, (3,)))


# Envelope YM2612 (tabela de taxas do chip): taxa efetiva
# = 2*Rate + (KC >> (3-RS)), KC = key code (bloco/nota,
# 0..31; aproximado do pitch: +4 por oitava). O gerador de
# envelope dobra a velocidade a cada +4 de taxa efetiva
# (shift do EG); decay completo (96 dB) na taxa efetiva
# 44 leva ~130 ms (âncora calibrada contra stems VGM:
# decay mais rápido apagava fundo/baixo). Ataque é
# exponencial em dB com constante de tempo =
# T_decay/128 (o EG soma fração da atenuação restante):
# AR18 ataca em ~10-25 ms e AR10 em ~150 ms
# (a fórmula anterior dava 437 ms p/ AR10, lento demais).
def _kc_do_pitch(pitch):
    return max(0, min(31, 6 + (pitch - 36) // 3))


def _taxa_efetiva(reg, rs, pitch):
    if reg <= 0:
        return 0
    return min(63, 2 * reg + (_kc_do_pitch(pitch) >> (3 - rs)))


def _t_decay_completo(taxa_ef):
    """Segundos p/ decair 96 dB na taxa efetiva dada."""
    if taxa_ef <= 0:
        return float('inf')
    return _T_DECAY_44 * (2.0 ** ((44 - taxa_ef) / 4.0))


def _taxa_db_s(taxa_ef):
    if taxa_ef <= 0:
        return 0.0
    return 96.0 / _t_decay_completo(taxa_ef)


def _env_op_db(op, t, pitch=60):
    """Atenuação (dB) do envelope de um operador no tempo t
    (s): ataque exponencial, decay D1R até SL (3 dB/passo,
    SL15 = silêncio) e decay secundário D2R contínuo, com
    rate scaling pela taxa efetiva do chip."""
    _dt, _mul, _tl, ar, dr, d2r, sl, _rr = op[:8]
    rs = op[8] if len(op) > 8 else 0
    if ar <= 0:
        return 96.0
    er_ar = _taxa_efetiva(ar, rs, pitch)
    if er_ar >= 62:
        att_ataque = 0.0
        t1 = t
    else:
        tau = _t_decay_completo(er_ar) / _ATAQUE_TAU_DIV
        att_ataque = 96.0 * math.exp(-t / tau)
        if att_ataque > 0.5:
            return att_ataque
        t1 = t - tau * math.log(96.0 / 0.5)
    sl_db = 93.0 if sl >= 15 else sl * 3.0
    taxa_d1 = _taxa_db_s(_taxa_efetiva(dr, rs, pitch))
    if sl_db > 0:
        if taxa_d1 <= 0:
            return 0.0       # DR=0: não sai do pico
        t_decay = sl_db / taxa_d1
        if t1 < t_decay:
            return taxa_d1 * t1
        t1 -= t_decay
    taxa_d2 = _taxa_db_s(_taxa_efetiva(d2r, rs, pitch))
    return min(96.0, sl_db + taxa_d2 * t1)


def _render_fm(patch, pitch, taxa=32000):
    # oversampling 2x + decimação com FIR curto: o FM profundo
    # gera harmônicos acima do Nyquist que dobravam de volta
    # como aspereza (aliasing) no render direto a 32 kHz
    amostras, li, lf, env_sf2 = _render_fm_interno(
        patch, pitch, taxa * 2)
    saida = []
    for i in range(0, len(amostras) - 2, 2):
        saida.append(0.25 * amostras[i] + 0.5 * amostras[i + 1]
                     + 0.25 * amostras[i + 2])
    return saida, li // 2, lf // 2, env_sf2


def _render_fm_interno(patch, pitch, taxa=64000):
    """Renderiza um patch FM exato numa nota. -> (amostras,
    loop_inicio, loop_fim, env_sf2). Loop só quando o nível
    audível do carrier mais alto sustenta de verdade (D2R
    lento); nesse caso o decay secundário que continua no
    chip vira envelope SF2 (hold+decay+sustain) sobre o
    loop, em vez de congelar o nível (86% das zonas
    congelavam na auditoria). Decay rápido: sample longo
    sem loop com o envelope assado."""
    alg, fb, ops = patch
    freq = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
    carriers = CARRIERS.get(alg, (3,))

    def att_carrier(t):
        return min(ops[i][2] * 0.75 + _env_op_db(ops[i], t, pitch)
                   for i in carriers)

    # carrier mais alto no sustain: taxa D2R dele manda
    i_alto = min(carriers,
                 key=lambda i: ops[i][2] * 0.75
                 + (93.0 if ops[i][6] >= 15 else ops[i][6] * 3.0))
    rs_alto = ops[i_alto][8] if len(ops[i_alto]) > 8 else 0
    taxa_d2r = _taxa_db_s(_taxa_efetiva(ops[i_alto][5],
                                        rs_alto, pitch))
    env_sf2 = None
    if att_carrier(1.2) < 50.0 and taxa_d2r <= 6.0:
        sustenta = True
        dur = 1.6
        if taxa_d2r > 1.0:
            # D2R continua sobre o loop: hold até o loop,
            # decay SF2 na taxa do D2R até -30 dB de sustain
            sustain_db = min(30.0, taxa_d2r * 5.0)
            env_sf2 = (int(round(math.log2(0.8) * 1200)),
                       int(round(math.log2(
                           sustain_db / taxa_d2r) * 1200)),
                       int(round(sustain_db * 100)))
    else:
        sustenta = False
        dur = 3.5
        t = 0.2
        while t < 3.5 and att_carrier(t) < 60.0:
            t += 0.1
        dur = max(0.4, min(3.5, t + 0.2))
    n = int(dur * taxa)
    # envelope e amplitude por operador, em blocos de 32 amostras
    bloco = 32
    envs = []
    for op in ops:
        tl_db = op[2] * 0.75
        amp = 10.0 ** (-tl_db / 20.0)
        env = []
        for i in range(0, n, bloco):
            db = _env_op_db(op, i / taxa, pitch)
            env.append(amp * (10.0 ** (-db / 20.0)))
        envs.append(env)
    fases = [0.0, 0.0, 0.0, 0.0]
    incs = []
    for op in ops:
        mul = 0.5 if op[1] == 0 else float(op[1])  # MUL=0 -> 0,5x
        cents = _DETUNE_CENTS[op[0] & 7]
        incs.append(freq * mul * (2.0 ** (cents / 1200.0)) / taxa)
    fb_gain = 0.0 if fb == 0 else \
        (2.0 ** (fb - 6)) * _FEEDBACK_ESCALA
    anterior1 = 0.0
    anterior2 = 0.0
    saida = [0.0] * n
    seno = _TABELA_SENO
    for i in range(n):
        b = i // bloco
        # saídas dos operadores com modulação de fase (ciclos)
        mod = [0.0, 0.0, 0.0, 0.0]
        if alg == 0:
            mod[1] = None  # preenchido em cadeia abaixo
        o = [0.0, 0.0, 0.0, 0.0]
        # op1 (com feedback pela média das 2 amostras
        # anteriores, como no chip)
        o[0] = envs[0][b] * seno[int((fases[0] + fb_gain
                                       * (anterior1 + anterior2)
                                       * 0.5) * 8192) & 8191]
        anterior2 = anterior1
        anterior1 = o[0]
        if alg == 0:
            o[1] = envs[1][b] * seno[int((fases[1] + _PROFUNDIDADE_FM
                                           * o[0] / 6.283185307)
                                          * 8192) & 8191]
            o[2] = envs[2][b] * seno[int((fases[2] + _PROFUNDIDADE_FM
                                           * o[1] / 6.283185307)
                                          * 8192) & 8191]
            o[3] = envs[3][b] * seno[int((fases[3] + _PROFUNDIDADE_FM
                                           * o[2] / 6.283185307)
                                          * 8192) & 8191]
        elif alg == 1:
            o[1] = envs[1][b] * seno[int(fases[1] * 8192) & 8191]
            m = _PROFUNDIDADE_FM * (o[0] + o[1]) / 6.283185307
            o[2] = envs[2][b] * seno[int((fases[2] + m) * 8192)
                                      & 8191]
            o[3] = envs[3][b] * seno[int((fases[3]
                                           + _PROFUNDIDADE_FM * o[2]
                                           / 6.283185307) * 8192)
                                      & 8191]
        elif alg == 2:
            o[1] = envs[1][b] * seno[int(fases[1] * 8192) & 8191]
            o[2] = envs[2][b] * seno[int((fases[2]
                                           + _PROFUNDIDADE_FM * o[1]
                                           / 6.283185307) * 8192)
                                      & 8191]
            m = _PROFUNDIDADE_FM * (o[0] + o[2]) / 6.283185307
            o[3] = envs[3][b] * seno[int((fases[3] + m) * 8192)
                                      & 8191]
        elif alg == 3:
            o[1] = envs[1][b] * seno[int((fases[1]
                                           + _PROFUNDIDADE_FM * o[0]
                                           / 6.283185307) * 8192)
                                      & 8191]
            o[2] = envs[2][b] * seno[int(fases[2] * 8192) & 8191]
            m = _PROFUNDIDADE_FM * (o[1] + o[2]) / 6.283185307
            o[3] = envs[3][b] * seno[int((fases[3] + m) * 8192)
                                      & 8191]
        elif alg == 4:
            o[1] = envs[1][b] * seno[int((fases[1]
                                           + _PROFUNDIDADE_FM * o[0]
                                           / 6.283185307) * 8192)
                                      & 8191]
            o[2] = envs[2][b] * seno[int(fases[2] * 8192) & 8191]
            o[3] = envs[3][b] * seno[int((fases[3]
                                           + _PROFUNDIDADE_FM * o[2]
                                           / 6.283185307) * 8192)
                                      & 8191]
        elif alg == 5:
            m = _PROFUNDIDADE_FM * o[0] / 6.283185307
            for k in (1, 2, 3):
                o[k] = envs[k][b] * seno[int((fases[k] + m) * 8192)
                                          & 8191]
        elif alg == 6:
            o[1] = envs[1][b] * seno[int((fases[1]
                                           + _PROFUNDIDADE_FM * o[0]
                                           / 6.283185307) * 8192)
                                      & 8191]
            o[2] = envs[2][b] * seno[int(fases[2] * 8192) & 8191]
            o[3] = envs[3][b] * seno[int(fases[3] * 8192) & 8191]
        else:
            for k in (1, 2, 3):
                o[k] = envs[k][b] * seno[int(fases[k] * 8192)
                                          & 8191]
        # soma dos carriers como no DAC do chip (sem teto por
        # preset: normalizar pelo pico destruía o balanço
        # entre vozes; escala global única)
        saida[i] = sum(o[k] for k in carriers) * 0.35
        for k in range(4):
            fases[k] += incs[k]
            if fases[k] >= 1.0:
                fases[k] -= int(fases[k])
    if sustenta:
        # loop em ciclos inteiros da fundamental, trecho final
        ciclos = max(1, int(round(freq * 0.8)))
        comp_loop = int(round(ciclos / freq * taxa))
        loop_fim = n
        loop_ini = max(0, n - comp_loop)
        # crossfade curto no início do loop p/ não clicar quando
        # o envelope ainda decai (D2R) entre fim e início
        fade = min(int(0.03 * taxa), comp_loop // 2,
                   loop_ini)
        for j in range(fade):
            w = j / fade
            saida[loop_ini + j] = (
                saida[loop_ini - comp_loop + j] * (1.0 - w)
                + saida[loop_ini + j] * w)
        return saida, loop_ini, loop_fim, env_sf2
    # corta o silêncio final
    ultimo = n
    while ultimo > 0 and abs(saida[ultimo - 1]) < 0.0003:
        ultimo -= 1
    return saida[:max(ultimo, taxa // 10)], 0, 0, None


def _render_quadrada(pitch, taxa=32000):
    """Quadrada PSG bandlimited (harmônicos ímpares 1/k até
    ~14 kHz): a quadrada crua aliasava e soava áspera/aguda
    demais comparada ao SN76489."""
    freq = 440.0 * (2.0 ** ((pitch - 69) / 12.0))
    n = taxa
    harmonicos = []
    k = 1
    while k * freq < 14000 and k <= 31:
        harmonicos.append((k, 1.0 / k))
        k += 2
    saida = []
    for i in range(n):
        fase = i * freq / taxa
        v = 0.0
        for k, amp in harmonicos:
            v += amp * math.sin(2.0 * math.pi * k * fase)
        saida.append(v * 0.42)
    ciclos = max(1, int(round(freq * 0.5)))
    comp = int(round(ciclos / freq * taxa))
    return saida, n - comp, n


def _render_ruido(dur=0.6, taxa=22050, decaimento=18.0):
    # LFSR estilo SN76489 (polinômio x^16+x^15+1), determinístico
    estado = 0xACE1
    saida = []
    anterior = 0.0
    for i in range(int(dur * taxa)):
        bit = ((estado >> 0) ^ (estado >> 2)) & 1
        estado = (estado >> 1) | (bit << 15)
        v = 0.7 if estado & 1 else -0.7
        v = v - anterior * 0.55      # realce de agudos simples
        anterior = v
        saida.append(v * math.exp(-decaimento * i / taxa))
    return saida


def _render_drum_sintetizado(tipo, taxa=22050):
    """Bateria sintetizada quando o sample original não é
    extraível da fonte (declarado na auditoria)."""
    if tipo in ('kick', 'tom', 'tom_alto', 'tom_baixo'):
        f0 = {'kick': 150.0, 'tom_alto': 220.0, 'tom': 165.0,
              'tom_baixo': 120.0}[tipo]
        dur = 0.35
        saida = []
        fase = 0.0
        for i in range(int(dur * taxa)):
            t = i / taxa
            f = f0 * (0.45 + 0.55 * math.exp(-t * 28.0))
            fase += f / taxa
            saida.append(math.sin(2 * math.pi * fase)
                         * math.exp(-t * 11.0) * 0.95)
        return saida
    if tipo == 'snare':
        ruido = _render_ruido(0.25, taxa, 16.0)
        return [r * 0.8 + math.sin(2 * math.pi * 190 * i / taxa)
                * math.exp(-i / taxa * 30.0) * 0.5
                for i, r in enumerate(ruido)]
    if tipo == 'clap':
        ruido = _render_ruido(0.35, taxa, 7.0)
        return [r * (0.35 + 0.65 * abs(math.sin(
            math.pi * i / taxa * 55.0))) for i, r in enumerate(ruido)]
    return _render_ruido(0.12 if tipo == 'hat_fechado' else 0.5,
                         taxa, 30.0 if tipo == 'hat_fechado'
                         else 9.0)


def _opm_texto(nome, patch):
    alg, fb, ops = patch
    linhas = ['@0 %s' % nome, 'LFO 0 0 0 0 0',
              'CH 64 %d %d 0 0 120 0' % (alg, fb)]
    for i, op in enumerate(ops):
        dt, mul, tl, ar, dr, d2r, sl, rr = op[:8]
        linhas.append('OP%d %d %d %d %d %d %d 0 %d %d 0 0'
                      % (i + 1, ar, dr, d2r, rr, sl, tl, mul, dt))
    return '\n'.join(linhas) + '\n'


def _release_timecents(preset):
    """Release do SF2 pelo carrier audível mais LENTO (menor
    RR entre carriers com TL < 60): usar o RR máximo cortava
    a cauda em ~0,03 s em 926 zonas. Taxa efetiva do RR no
    chip: 2*(2*RR+1) + rate scaling (pitch médio 60)."""
    if preset.get('tipo') == 'psg':
        return -5000
    if preset.get('tipo') != 'fm' or not preset.get('patch'):
        return -6000
    alg, _fb, ops = preset['patch']
    carriers = [i for i in CARRIERS.get(alg, (3,))
                if ops[i][2] < 60] or list(CARRIERS.get(alg, (3,)))
    rr = min(ops[i][7] for i in carriers)
    rs = ops[carriers[0]][8] if len(ops[carriers[0]]) > 8 else 0
    er = min(63, 2 * (2 * rr + 1)
             + (_kc_do_pitch(60) >> (3 - rs)))
    segundos = max(0.03, min(2.5, _t_decay_completo(er)))
    return int(round(math.log2(segundos) * 1200))


# Programas alternativos por programa GM preferido, do mais
# próximo ao mais distante dentro da família: cada voz exata
# ganha um programa ÚNICO em banco 0 (ver BancoExato).
_ALTERNATIVAS_GM = {
    4: [4, 5, 17, 16, 7, 6, 18],
    5: [5, 4, 17, 16, 7, 6, 18],
    16: [16, 17, 18, 20, 19, 4, 5],
    19: [19, 16, 17, 18, 20, 52, 53],
    33: [33, 34, 35, 38, 39, 36, 37],
    36: [36, 37, 33, 34, 38, 39, 35],
    38: [38, 39, 33, 34, 35, 36, 37],
    40: [40, 41, 42, 44, 48, 49, 50],
    46: [46, 45, 40, 41, 48, 14, 12],
    48: [48, 49, 50, 51, 40, 41, 52, 53, 89, 91],
    50: [50, 51, 48, 49, 89, 91, 52, 53, 40, 41],
    52: [52, 53, 54, 50, 51, 89, 92],
    54: [54, 53, 52, 50, 51, 89, 91],
    63: [63, 62, 61, 60, 59, 58, 57, 56],
    56: [56, 61, 62, 57, 59, 60, 63, 58],
    61: [61, 62, 63, 56, 57, 60, 59, 58],
    62: [62, 63, 61, 56, 57, 60, 59, 58],
    65: [65, 66, 67, 68, 71, 73],
    68: [68, 69, 70, 71, 65, 66, 73],
    71: [71, 68, 69, 70, 72, 73, 65],
    73: [73, 72, 74, 75, 76, 77, 78, 79, 71],
    80: [80, 81, 82, 84, 86, 87, 83, 85],
    81: [81, 80, 82, 84, 86, 87, 83, 85],
    89: [89, 88, 90, 91, 92, 93, 94, 95, 50, 51],
}
# Pool de emergência (família esgotada): nunca piano acústico
# 0-3, nunca FX/etnico; ordem por proximidade genérica synth.
_POOL_GM = [62, 63, 54, 53, 48, 49, 50, 51, 81, 82, 89, 91, 16, 17, 38, 39,
            56, 61, 73, 52, 53, 40, 41, 46, 4, 5, 33, 34,
            80, 84, 86, 88, 90, 92, 48, 49, 57, 60, 65, 71]


class BancoExato:
    """Banco de instrumentos exatos compartilhável entre músicas.

    Cada voz FM única vira um preset SF2 em BANCO 0 com
    PROGRAMA ÚNICO: o programa GM do instrumento original da
    voz (trompete=56, baixo synth=38, lead square=80...) e,
    quando outra voz já ocupou esse programa, o alternativo
    mais próximo da mesma família GM (metais 56->61->62...,
    cordas synth 50->51->48...). O MIDI exato só usa program
    change em banco 0 — sem bank select de variante.

    Por quê: bank select não é portável. O esquema anterior
    (programa GM + banco variante em CC32/LSB) divergia por
    player: o FluidSynth ignora o CC32 e usa só o CC0/MSB
    (medido em 29/12/2026: nota isolada banco LSB 1/2/3
    renderizou bit a bit igual ao banco 0), então o MP3 de
    prova saía sempre com a voz do banco 0, enquanto um
    player que honra o LSB tocava a variante — "no MP3 está
    uma coisa e no soundfont está outra" (Athrio). Codificar
    a variante no CC0 inverteria o problema (player estilo
    XG/LSB erraria). Programa único em banco 0 soa igual em
    qualquer player: com o SF2, cada voz é o patch YM2612
    original; sem o SF2, cai no instrumento GM da mesma
    família — nunca piano. Bateria: preset banco 128
    programa 0, canal 10 sem bank select (padrão GM).
    """

    def __init__(self, nome='MD2MIDI instrumentos exatos'):
        self.nome = nome
        self.presets = []       # dicts melódicos
        self._por_chave = {}
        self.drums = {}         # tecla -> dict(nome, amostras, taxa, origem)

    def _novo_preset(self, preset):
        preferido = preset['programa_gm'] & 0x7F
        if preferido < 4:
            preferido = 4    # nunca piano acústico GM
        usados = {p['programa'] for p in self.presets}
        candidatos = (_ALTERNATIVAS_GM.get(preferido,
                                           [preferido])
                      + _POOL_GM
                      + [p for p in range(4, 96)
                         if p not in (47, 55)])
        prog = next(p for p in candidatos if p not in usados)
        preset['banco'] = 0
        preset['programa'] = prog
        self.presets.append(preset)
        return preset['banco'], preset['programa']

    def registrar_fm(self, patch, programa_gm, nome,
                     pitch_min=None, pitch_max=None,
                     deslocamento=0):
        # chave = patch + programa GM: o mesmo patch em função
        # diferente (metais na melodia, piano elétrico na
        # harmonia) é preset separado em cada programa GM, p/
        # o fallback sem SF2 cair no instrumento certo daquela
        # função (antes dedup só por patch guardava o 1º GM)
        chave = ('fm', _patch_chave(patch), programa_gm)
        if chave in self._por_chave:
            p = self._por_chave[chave]
            if pitch_min is not None:
                p['pitch_min'] = pitch_min if \
                    p.get('pitch_min') is None else min(
                        p['pitch_min'], pitch_min)
                p['pitch_max'] = pitch_max if \
                    p.get('pitch_max') is None else max(
                        p['pitch_max'], pitch_max)
            return p['banco'], p['programa']
        p = dict(tipo='fm',
                 patch=(patch[0], patch[1],
                        tuple(tuple(o[:10]) + (0,) * max(
                            0, 10 - len(o)) for o in patch[2])),
                 patch_render=_patch_chave(patch),
                 programa_gm=programa_gm, nome=nome,
                 pitch_min=pitch_min, pitch_max=pitch_max,
                 deslocamento=deslocamento)
        banco_prog = self._novo_preset(p)
        self._por_chave[chave] = p
        return banco_prog

    def registrar_psg(self, programa_gm=80, nome='PSG quadrada',
                      pitch_min=None, pitch_max=None):
        chave = ('psg', programa_gm)
        if chave in self._por_chave:
            p = self._por_chave[chave]
            if pitch_min is not None:
                p['pitch_min'] = pitch_min if \
                    p.get('pitch_min') is None else min(
                        p['pitch_min'], pitch_min)
                p['pitch_max'] = pitch_max if \
                    p.get('pitch_max') is None else max(
                        p['pitch_max'], pitch_max)
            return p['banco'], p['programa']
        p = dict(tipo='psg', patch=None,
                 programa_gm=programa_gm, nome=nome,
                 pitch_min=pitch_min, pitch_max=pitch_max)
        banco_prog = self._novo_preset(p)
        self._por_chave[chave] = p
        return banco_prog

    def registrar_drum(self, tecla, nome, amostras=None,
                       taxa=22050, origem='sintetizado',
                       tipo='perc'):
        if tecla not in self.drums:
            self.drums[tecla] = dict(nome=nome, amostras=amostras,
                                     taxa=taxa, origem=origem,
                                     tipo=tipo)
        return tecla

    # -- SF2 ------------------------------------------------------
    def _amostras_preset(self, preset):
        """-> [(root, lo, hi, amostras, taxa, loop_ini,
        loop_fim, env_sf2)] com raízes centradas na faixa
        usada: nenhuma nota a mais de 6 semitons da raiz
        (envelope assado transpõe junto)."""
        if preset.get('pitch_min') is not None:
            lo_r = max(0, preset['pitch_min'])
            hi_r = min(127, preset['pitch_max'])
            if hi_r - lo_r <= 12:
                raizes = ((lo_r + hi_r) // 2,)
            else:
                lista = []
                r = lo_r + 6
                while r < hi_r - 6:
                    lista.append(r)
                    r += 12
                lista.append(hi_r - 6)
                raizes = tuple(sorted(set(lista)))
        else:
            raizes = (36, 48, 60, 72, 84)
        zonas = []
        for idx, root in enumerate(raizes):
            if preset['tipo'] == 'fm':
                # nota do MIDI vai na altura apresentada
                # (brass synth deslocado pelo MUL do carrier);
                # o sample renderiza na altura escrita do
                # chip e a raiz declarada acompanha o
                # deslocamento, então o som não muda
                amostras, li, lf, env_sf2 = _render_fm(
                    preset.get('patch_render', preset['patch']),
                    root - preset.get('deslocamento', 0))
                ganho = 1.0
            else:
                amostras, li, lf = _render_quadrada(root)
                env_sf2 = None
                # PSG no chip é mais baixo que FM; ganho
                # calibrado contra o stem PSG do VGM
                ganho = 0.45
            lo = 0 if idx == 0 else (raizes[idx - 1] + root) // 2 + 1
            hi = 127 if idx == len(raizes) - 1 else \
                (root + raizes[idx + 1]) // 2
            zonas.append((root, lo, hi,
                          [v * ganho for v in amostras],
                          32000, li, lf, env_sf2))
        return zonas

    def salvar_sf2(self, caminho):
        amostras_todas = []     # (nome, dados int16, taxa, root, li, lf)
        instrumentos = []       # (nome, [zonas])
        presets_sf = []         # (nome, banco, programa, inst_idx)
        for p in self.presets:
            zonas = []
            for root, lo, hi, dados, taxa, li, lf, env_sf2 in \
                    self._amostras_preset(p):
                nome_s = ('%s r%d' % (p['nome'], root))[:20]
                amostras_todas.append(
                    (nome_s, dados, taxa, root, li, lf))
                zonas.append((lo, hi, root,
                              len(amostras_todas) - 1, bool(lf),
                              _release_timecents(p),
                              p['tipo'], env_sf2))
            # nome de preset (20 chars): canal/voz/GM no
            # início, programa SF2 no fim — dá p/ identificar
            # a voz e o instrumento numa DAW
            nome_preset = ('%s p%03d' % (p['nome'],
                                         p['programa']))[:20]
            instrumentos.append((nome_preset, zonas))
            presets_sf.append((nome_preset, p['banco'],
                               p['programa'], len(instrumentos) - 1))
        if self.drums:
            zonas = []
            for tecla in sorted(self.drums):
                d = self.drums[tecla]
                dados = d['amostras']
                if dados is None:
                    dados = _render_drum_sintetizado(
                        d.get('tipo', 'perc'), d['taxa'])
                if d['origem'] == 'sintetizado':
                    pico = max((abs(v) for v in dados),
                               default=1.0) or 1.0
                    dados = [v * 0.7 / pico for v in dados]
                else:
                    # sample original: preserva o nível relativo
                    dados = [v * 0.55 for v in dados]
                amostras_todas.append(
                    (d['nome'][:20], dados, d['taxa'], tecla, 0, 0))
                zonas.append((tecla, tecla, tecla,
                              len(amostras_todas) - 1, False,
                              -2400, 'drum', None))
            instrumentos.append(('Bateria exata', zonas))
            presets_sf.append(('Bateria exata', 128, 0,
                               len(instrumentos) - 1))
        _escrever_sf2(caminho, self.nome, amostras_todas,
                      instrumentos, presets_sf)
        return caminho

    def salvar_patches(self, pasta):
        os.makedirs(pasta, exist_ok=True)
        indice = []
        for p in self.presets:
            if p['tipo'] != 'fm':
                continue
            nome_arq = re.sub(r'[^A-Za-z0-9_.-]+', '-',
                              p['nome']).strip('-') or 'voz'
            nome_arq = 'gm%03d-p%03d-%s.opm' % (
                p['programa_gm'], p['programa'], nome_arq)
            with open(os.path.join(pasta, nome_arq), 'w',
                      encoding='utf-8') as f:
                f.write(_opm_texto(p['nome'], p['patch']))
            indice.append(dict(arquivo=nome_arq, nome=p['nome'],
                               banco=p['banco'],
                               programa_gm=p['programa_gm'],
                               programa_sf2=p['programa'],
                               patch=dict(
                                   algoritmo=p['patch'][0],
                                   feedback=p['patch'][1],
                                   operadores=[
                                       dict(dt=o[0], mult=o[1],
                                            tl=o[2], ar=o[3],
                                            d1r=o[4], d2r=o[5],
                                            sl=o[6], rr=o[7])
                                       for o in p['patch'][2]])))
        with open(os.path.join(pasta, 'indice.json'), 'w',
                  encoding='utf-8') as f:
            json.dump(indice, f, ensure_ascii=False, indent=2)
        return indice


def _chunk_sf2(tag, dados):
    pad = b'\0' if len(dados) % 2 else b''
    return tag + struct.pack('<I', len(dados)) + dados + pad


def _lista_sf2(tipo, dados):
    return _chunk_sf2(b'LIST', tipo + dados)


def _texto_sf2(texto):
    """Texto INFO do SF2 terminado em \0 e com tamanho PAR:
    chunk ímpar faz leitores estritos (libinstpatch) recusarem
    o SF2 inteiro — 28/53 SF2 do pacote Sonic tinham INAM
    ímpar conforme o título da música."""
    dados = texto.encode()[:254] + b'\0'
    if len(dados) % 2:
        dados += b'\0'
    return dados


def _escrever_sf2(caminho, nome, amostras, instrumentos, presets):
    """SF2 mínimo e válido: presets -> instrumentos -> samples."""
    # sdta: samples int16 concatenados + 46 zeros de guarda
    smpl = bytearray()
    cabecalhos = []
    for nome_s, dados, taxa, root, li, lf in amostras:
        ini = len(smpl) // 2
        for v in dados:
            smpl += struct.pack('<h', _clamp(v * 32767, -32768,
                                             32767))
        fim = len(smpl) // 2
        smpl += b'\0' * 92
        cabecalhos.append((nome_s, ini, fim,
                           ini + li if lf else ini,
                           ini + lf if lf else ini,
                           taxa, root))
    # pdta
    phdr = bytearray()
    pbag = bytearray()
    pgen = bytearray()
    for nome_p, banco, programa, inst_idx in presets:
        phdr += struct.pack('<20sHHHIII', nome_p.encode()[:20]
                            .ljust(20, b'\0'), programa, banco,
                            len(pbag) // 4, 0, 0, 0)
        pbag += struct.pack('<HH', len(pgen) // 4, 0)
        pgen += struct.pack('<Hh', 41, inst_idx)  # instrument
    phdr += struct.pack('<20sHHHIII', b'EOP'.ljust(20, b'\0'),
                        0, 0, len(pbag) // 4, 0, 0, 0)
    pbag += struct.pack('<HH', len(pgen) // 4, 0)
    inst = bytearray()
    ibag = bytearray()
    igen = bytearray()
    imod = bytearray()
    # Moduladores padrão do SF2 declarados por zona
    # (velocity e CC7 -> atenuação, 960 cB côncavo =
    # atenuação -40*log10(v/127) dB, a lei quadrática do
    # GM). O volume do driver vai codificado uma vez só,
    # na velocity; CC7 fica em 127. Antes 200/400 cB com
    # velocity+CC7 codificando o mesmo volume comprimia e
    # duplicava a atenuação (auditoria 29/12/2026).
    mods_zona = [(0x0502, 48, 960),    # velocity -> attenuation
                 (0x0587, 48, 960)]    # CC7 -> attenuation
    for nome_i, zonas in instrumentos:
        inst += struct.pack('<20sH', nome_i.encode()[:20]
                            .ljust(20, b'\0'), len(ibag) // 4)
        for zona in zonas:
            lo, hi, root, s_idx, loop = zona[:5]
            release = zona[5] if len(zona) > 5 else -6000
            ibag += struct.pack('<HH', len(igen) // 4,
                                len(imod) // 10)
            for src, dest, quantia in mods_zona:
                imod += struct.pack('<HHhHH', src, dest, quantia,
                                    0, 0)
            igen += struct.pack('<HBB', 43, lo, hi)     # keyRange
            igen += struct.pack('<Hh', 58, root)        # rootKey
            igen += struct.pack('<Hh', 38, release)     # release
            # PSG: sem decay/sustain de envelope SF2 — o decay
            # fixo antigo (-3600 tc p/ -5 dB) apagava nota
            # longa de PSG; o gate do driver já está no MIDI
            # e o volume vai na velocity (2 dB/passo).
            if len(zona) > 7 and zona[7]:
                hold_tc, decay_tc, sustain_cb = zona[7]
                igen += struct.pack('<Hh', 35, hold_tc)
                igen += struct.pack('<Hh', 36, decay_tc)
                igen += struct.pack('<Hh', 37, sustain_cb)
            if loop:
                igen += struct.pack('<Hh', 54, 1)       # loop mode
            igen += struct.pack('<Hh', 53, s_idx)       # sampleID
    inst += struct.pack('<20sH', b'EOI'.ljust(20, b'\0'),
                        len(ibag) // 4)
    ibag += struct.pack('<HH', len(igen) // 4, len(imod) // 10)
    imod += b'\0' * 10                  # modulador terminal
    shdr = bytearray()
    for nome_s, ini, fim, li, lf, taxa, root in cabecalhos:
        shdr += struct.pack('<20sIIIIIBbHH',
                            nome_s.encode()[:20].ljust(20, b'\0'),
                            ini, fim, li, lf, taxa, root, 0, 0, 1)
    shdr += struct.pack('<20sIIIIIBbHH', b'EOS'.ljust(20, b'\0'),
                        0, 0, 0, 0, 0, 0, 0, 0, 0)
    info = b''.join([
        _chunk_sf2(b'ifil', struct.pack('<HH', 2, 1)),
        _chunk_sf2(b'isng', b'MD2MIDI\0'),
        _chunk_sf2(b'INAM', _texto_sf2(nome)),
        _chunk_sf2(b'IENG', _texto_sf2(AUTOR)),
        _chunk_sf2(b'ICMT', _texto_sf2(
                             'Instrumentos exatos extraídos da '
                             'fonte pelo MD2MIDI: patches FM '
                             'originais renderizados, PSG e '
                             'bateria. Cada preset fica no '
                             'programa GM do instrumento '
                             'original da voz, banco = variante '
                             'da voz naquele programa.')),
    ])
    pdta = b''.join([
        _chunk_sf2(b'phdr', bytes(phdr)),
        _chunk_sf2(b'pbag', bytes(pbag)),
        _chunk_sf2(b'pmod', b'\0' * 10),
        _chunk_sf2(b'pgen', bytes(pgen)),
        _chunk_sf2(b'inst', bytes(inst)),
        _chunk_sf2(b'ibag', bytes(ibag)),
        _chunk_sf2(b'imod', bytes(imod)),
        _chunk_sf2(b'igen', bytes(igen)),
        _chunk_sf2(b'shdr', bytes(shdr)),
    ])
    corpo = (b'sfbk' + _lista_sf2(b'INFO', info)
             + _lista_sf2(b'sdta', _chunk_sf2(b'smpl', bytes(smpl)))
             + _lista_sf2(b'pdta', pdta))
    with open(caminho, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', len(corpo)) + corpo)



# Vozes SMPS conhecidas -> programa GM, validadas canal a canal
# contra a referência VGM (Green Hill/Emerald Hill, fonte Hidden
# Palace x VGM dos jogos): chave = (sha1[:12] do patch
# normalizado _patch_chave, função). Hashes recalculados
# em 29/12/2026 após correção OP2/OP3 e normalização TL.
# A mesma voz pode ser metais na melodia e piano elétrico na
# harmonia; a função faz parte da correspondência.
VOZES_CONHECIDAS = {
    ('ab10079ce3e0', 'melodia'): (62, 'GHZ FM1 intro: metais synth (OST)'),
    ('ab10079ce3e0', 'harmonia'): (62, 'GHZ FM3 brass: metais synth (OST)'),
    ('667f95bac43b', 'melodia'): (54, 'GHZ FM1 melodia: voz synth (OST)'),
    ('ba086d32ccd7', 'melodia'): (62, 'GHZ FM1 bridge: metais synth (OST)'),
    ('ba086d32ccd7', 'harmonia'): (62, 'GHZ FM3-5 brass: metais synth (OST)'),
    ('b360f9cebd44', 'baixo'): (38, 'GHZ FM2/EHZ FM1: baixo synth'),
    ('5f1fbc6c090c', 'baixo'): (38, 'GHZ FM2: baixo synth'),
    ('19b2c3351bac', 'harmonia'): (62, 'GHZ FM3-5 brass: metais synth (OST)'),
    ('e8b91c3aa1d4', 'harmonia'): (54, 'GHZ FM4-5 pad: voz synth (OST)'),
    ('a4dbd982ae34', 'harmonia'): (48, 'GHZ FM3-4: cordas ensemble (OST)'),
    ('1de9e5e4f589', 'melodia'): (16, 'EHZ intro: órgão'),
    ('1de9e5e4f589', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('e09f7ffe8bd2', 'melodia'): (62, 'EHZ: metais (OST)'),
    ('e09f7ffe8bd2', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('e2998270902e', 'melodia'): (62, 'EHZ: metais (OST)'),
    ('e2998270902e', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('9bbbf95691dd', 'melodia'): (62, 'EHZ: metais (OST)'),
    ('3dcee6be83f7', 'melodia'): (62, 'EHZ: metais (OST)'),
    ('3dcee6be83f7', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('3778d72d8efb', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('ae88bf7328b6', 'contramelodia'): (48, 'EHZ: cordas ensemble (OST)'),
    ('227e2167723e', 'contramelodia'): (62, 'EHZ: metais (OST)'),
    # CPZ/ARZ/HPZ (29/12/2026): patches conferidos idênticos
    # aos registradores do VGM e GM validado por função +
    # render GM (TimGM) contra o VGM, como GHZ/EHZ.
    ('fe2fc5e6e7b6', 'harmonia'): (48, 'CPZ FM1: cordas ensemble (OST)'),
    ('32dd4d6e375d', 'harmonia'): (48, 'CPZ FM1: cordas ensemble (OST)'),
    ('47df58bdf8ff', 'harmonia'): (48, 'CPZ FM1: cordas ensemble (OST)'),
    ('b077d2685662', 'baixo'): (33, 'CPZ FM2: baixo elétrico'),
    ('fe2fc5e6e7b6', 'ritmica'): (62, 'CPZ FM3: metais synth (OST)'),
    ('7b08e8fdbade', 'ritmica'): (62, 'CPZ FM3: metais synth (OST)'),
    ('7792899b1797', 'harmonia'): (48, 'CPZ FM4: cordas ensemble (OST)'),
    ('7792899b1797', 'melodia'): (54, 'CPZ FM5 melodia: voz synth (OST)'),
    ('fe2fc5e6e7b6', 'melodia'): (54, 'CPZ FM5 melodia: voz synth (OST)'),
    ('ce44e4ab4dcc', 'baixo'): (38, 'ARZ FM1: baixo synth'),
    ('c618e04e1a77', 'contramelodia'): (48, 'ARZ FM2: cordas ensemble (OST)'),
    ('8edc356abf5d', 'contramelodia'): (48, 'ARZ FM2: cordas ensemble (OST)'),
    ('c618e04e1a77', 'melodia'): (54, 'ARZ FM3 melodia: voz synth (OST)'),
    ('8edc356abf5d', 'melodia'): (62, 'ARZ FM3: metais (OST)'),
    ('729705ca7954', 'harmonia'): (48, 'ARZ FM4: cordas ensemble (OST)'),
    ('957e36ed8f29', 'harmonia'): (48, 'ARZ FM4: cordas ensemble (OST)'),
    ('c618e04e1a77', 'harmonia'): (48, 'ARZ FM4: cordas ensemble (OST)'),
    ('ef2dbaba39fa', 'harmonia'): (48, 'ARZ FM5: cordas ensemble (OST)'),
    ('2e02102f7606', 'melodia'): (54, 'HPZ FM1 melodia: voz synth (OST)'),
    ('896e55b914a5', 'baixo'): (38, 'HPZ FM2: baixo synth'),
    ('1f2e2bc8d809', 'harmonia'): (48, 'HPZ FM3: cordas ensemble (OST)'),
    ('2e02102f7606', 'contramelodia'): (16, 'HPZ FM4: órgão'),
    ('29b38e3b4045', 'harmonia'): (48, 'HPZ FM5: cordas ensemble (OST)'),
}

def programa_gm_da_voz(patch, canal, nome_ins=''):
    """Programa GM da voz FM pela apresentação na OST
    (aproximação Masa's Demo), função do canal e assinatura
    do patch. VGM só p/ notas/estrutura."""
    hash_patch = hashlib.sha1(
        repr(_patch_chave(patch)).encode()).hexdigest()[:12]
    conhecida = VOZES_CONHECIDAS.get(
        (hash_patch, canal.get('funcao')))
    if conhecida:
        prog, descricao = conhecida
        return prog, ('voz conhecida pela apresentação na OST/Masa demo: '
                      + descricao)
    dica = _dica(nome_ins, _DICAS_FAMILIA)
    if dica and FAMILIA_PROGRAMA.get(dica) is not None:
        prog_dica = FAMILIA_PROGRAMA[dica]
        if prog_dica < 4:
            # piano acústico GM nunca: patch FM "piano" é
            # piano elétrico do chip
            prog_dica = 4
        return prog_dica, (
            'nome do instrumento "%s" manda' % nome_ins)
    prog, _familia, motivo = _gm_por_patch_funcao(
        patch, canal.get('funcao'))
    return prog, motivo


def extrair_dac_vgm(caminho):
    """Extrai os samples DAC originais de um .vgm/.vgz: segmentos
    do bloco PCM tocados via seek+play, com a taxa real de cada
    hit. -> [dict(inicio_seg, offset, amostras float, taxa)]"""
    raw = open(caminho, 'rb').read()
    if raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    if raw[:4] != b'Vgm ':
        raise ValueError('não é VGM: %s' % caminho)
    data_off = struct.unpack_from('<I', raw, 0x34)[0]
    pos = 0x34 + data_off if data_off else 0x40
    bloco = b''
    seek = 0
    tempo = 0            # amostras a 44100 Hz
    segmentos = []
    atual = None
    while pos < len(raw):
        cmd = raw[pos]
        pos += 1
        if cmd == 0x66:
            break
        elif cmd == 0x67:
            tipo = raw[pos + 1]
            tam = struct.unpack_from('<I', raw, pos + 2)[0]
            if tipo == 0:
                bloco = raw[pos + 6:pos + 6 + tam]
            pos += 6 + tam
        elif cmd == 0xE0:
            seek = struct.unpack_from('<I', raw, pos)[0]
            pos += 4
            atual = None
        elif 0x80 <= cmd <= 0x8F:
            espera = cmd & 0x0F
            if seek < len(bloco):
                if atual is None or atual['offset_fim'] != seek:
                    atual = dict(inicio_seg=tempo / 44100.0,
                                 offset=seek, offset_fim=seek,
                                 bytes=bytearray(), esperas=[])
                    segmentos.append(atual)
                atual['bytes'].append(bloco[seek])
                atual['esperas'].append(espera)
                atual['offset_fim'] = seek + 1
            seek += 1
            tempo += espera
        elif cmd == 0x61:
            tempo += struct.unpack_from('<H', raw, pos)[0]
            pos += 2
            atual = None
        elif cmd == 0x62:
            tempo += 735
            atual = None
        elif cmd == 0x63:
            tempo += 882
            atual = None
        elif 0x70 <= cmd <= 0x7F:
            tempo += (cmd & 0x0F) + 1
        elif cmd in (0x52, 0x53):
            pos += 2
        elif cmd == 0x50:
            pos += 1
        elif cmd == 0x4F:
            pos += 1
        elif cmd in (0x51, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
                     0x5A, 0x5B, 0x5C, 0x5D, 0x5E, 0x5F):
            pos += 2
        elif cmd in (0xA0, 0xB0, 0xB1, 0xB2, 0xB3, 0xB4, 0xB5,
                     0xB6, 0xB7, 0xB8, 0xB9, 0xBA, 0xBB, 0xBC,
                     0xBD, 0xBE, 0xBF, 0xC0, 0xC1, 0xC2, 0xC3,
                     0xC4, 0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCA,
                     0xCB, 0xCC, 0xCD, 0xCE, 0xCF, 0xD0, 0xD1,
                     0xD2, 0xD3, 0xD4, 0xD5, 0xD6, 0xD7, 0xD8,
                     0xD9, 0xDA, 0xDB, 0xDC, 0xDD, 0xDE, 0xDF):
            pos += 2 if cmd < 0xC0 else 3
        elif cmd in (0x90, 0x91, 0x92, 0x93, 0x94, 0x95):
            pos += {0x90: 4, 0x91: 4, 0x92: 5, 0x93: 10,
                    0x94: 1, 0x95: 4}[cmd]
        else:
            break
    saida = []
    for seg in segmentos:
        dados = seg['bytes']
        if len(dados) < 32:
            continue
        dur = sum(seg['esperas']) / 44100.0
        taxa = int(round(len(dados) / dur)) if dur else 8000
        saida.append(dict(
            inicio_seg=seg['inicio_seg'], offset=seg['offset'],
            amostras=[(b - 128) / 128.0 for b in dados],
            taxa=max(4000, min(44100, taxa))))
    return saida


# ------------------------------------------------------------------
# Montagem final + auditoria + CLI (espelho do MID2MD)
# ------------------------------------------------------------------

def converter(entrada, saida, titulo=None, bpm_forcado=None,
              compasso_forcado=None, unidades_forcadas=None,
              banco_exato=None, exatos=False):
    ext = os.path.splitext(entrada)[1].lower()
    if ext == '.fur':
        musica = ler_fur(entrada)
    elif ext in ('.vgm', '.vgz'):
        musica = ler_vgm(entrada)
    elif ext == '.bin':
        musica = ler_smps(entrada)
    elif ext == '.asm':
        musica = ler_smps2asm(entrada,
                              upb_forcado=unidades_forcadas)
    elif ext == '.s':
        musica = ler_smps_original(
            entrada, upb_forcado=unidades_forcadas)
    else:
        raise ValueError('entrada não suportada: %s (use .fur, '
                         '.vgm, .vgz, .bin SMPS, .asm '
                         'SMPS2ASM ou .s SMPS original)' % ext)
    canais = [c for c in musica['canais'] if c['notas']]
    if not canais:
        raise ValueError('nenhuma nota encontrada em %s' % entrada)
    bpm = bpm_forcado or musica['bpm']
    compasso = compasso_forcado or musica['compasso']
    titulo = titulo or musica['titulo']
    classificar(canais, musica['duracao_beats'])
    for c in canais:
        ajustar_instrumento(c)
    # Balanço apresentado na OST/Masa's Demo (Athrio,
    # 29/12/2026; conferido contra o álbum oficial Sonic
    # 1&2 Soundtrack 2011, Disc 1 Mega Drive + Disc 2
    # Masa's Demo): baixo presente, Square Lead PSG abaixo
    # da melodia, fundo de harmonia/ensemble audível — na
    # v0.9.0 o centroide dos renders ficava 450-650 Hz
    # contra 690-1000 Hz das demos e a energia abaixo de
    # 120 Hz do baixo ficava abaixo da demo em GHZ/EHZ/CPZ.
    # Ganhos por função, em dB:
    _GANHO_FUNCAO_DB = {'baixo': 8.0, 'melodia': 3.0,
                        'contramelodia': 2.0, 'harmonia': 3.0,
                        'ritmica': 2.0, 'arpejo': 2.0}
    for c in canais:
        if c.get('bateria'):
            continue
        if c['tipo'] == 'psg':
            ganho_db = -10.0
        elif c.get('funcao') in _GANHO_FUNCAO_DB:
            ganho_db = _GANHO_FUNCAO_DB[c['funcao']]
        else:
            continue
        for n in c['notas']:
            att = -40.0 * math.log10(max(1, n['vel']) / 127.0)
            n['vel'] = _vel_de_atenuacao_db(att - ganho_db)
    exatos = exatos or banco_exato is not None
    if not exatos:
        # MIDI GM: comprime a faixa de atenuação (fator 0,5)
        # p/ o balanço sobreviver num font GM comum, onde
        # baixo synth soa muito mais alto e cordas/piano
        # elétrico bem mais baixos que no chip. O MIDI exato
        # mantém a atenuação verdadeira em dB.
        for c in canais:
            if c.get('bateria'):
                continue
            for n in c['notas']:
                att = -40.0 * math.log10(max(1, n['vel']) / 127.0)
                n['vel'] = _vel_de_atenuacao_db(4.5 + att * 0.5)
    if exatos and banco_exato is None:
        banco_exato = BancoExato(titulo)
    if exatos and any(c['tipo'] == 'psg' and not c.get('bateria')
                      for c in canais):
        # PSG quadrada reserva o programa 80 (lead square)
        # antes das vozes FM, p/ não cair no alternativo
        banco_exato.registrar_psg()
    if exatos:
        # Pré-registro dos presets exatos por uso: a voz mais
        # tocada de cada programa GM fica com o programa
        # exato (o Synth Brass principal no 62, não no
        # alternativo 61/63 só porque outra voz registrou
        # antes — feedback do Athrio, 29/12/2026); variantes
        # menos usadas caem no alternativo da família.
        contagem = {}
        for c in canais:
            if c.get('bateria') or c['tipo'] != 'fm':
                continue
            for n in c['notas']:
                patch = n.get('patch')
                voz = n.get('voz')
                if patch is None and voz is not None \
                        and c.get('vozes') \
                        and 0 <= voz < len(c['vozes']):
                    patch = c['vozes'][voz]
                if not patch:
                    continue
                prog, _motivo = programa_gm_da_voz(
                    patch, c, n.get('ins_nome', ''))
                desloc = _deslocamento_brass_synth(patch, prog)
                chave = (_patch_chave(patch), prog)
                rank = {'melodia': 0, 'contramelodia': 1,
                        'harmonia': 2, 'ritmica': 3,
                        'arpejo': 4}.get(c.get('funcao'), 5)
                item = contagem.setdefault(chave, dict(
                    patch=patch, prog=prog, desloc=desloc,
                    notas=0, rank=rank,
                    lo=n['pitch'] + desloc,
                    hi=n['pitch'] + desloc,
                    nome='%s v%s GM%d' % (
                        c['curto'],
                        ('%02X' % voz) if voz is not None
                        else 'FM', prog)))
                item['notas'] += 1
                item['rank'] = min(item['rank'], rank)
                item['lo'] = min(item['lo'],
                                 n['pitch'] + desloc)
                item['hi'] = max(item['hi'],
                                 n['pitch'] + desloc)
        # função manda (melodia fica com o programa exato,
        # pad de harmonia cai no alternativo), exceto brass
        # synth, onde todas as vozes são o mesmo instrumento
        # apresentado e quem manda é o uso
        for item in sorted(
                contagem.values(),
                key=lambda i: (0 if i['prog'] in (62, 63)
                               else i['rank'], -i['notas'])):
            banco_exato.registrar_fm(
                item['patch'], item['prog'], item['nome'],
                pitch_min=item['lo'], pitch_max=item['hi'],
                deslocamento=item['desloc'])
    # instrumento por voz: programa GM certo de cada voz usada
    # (troca de programa quando a voz muda) e, no modo exato,
    # preset SF2 banco 0 programa único por voz, patch original
    for c in canais:
        c['vozes_usadas'] = []
        if not c.get('bateria') and c['tipo'] == 'fm':
            # nível absoluto do carrier (TL mínimo) vai na
            # velocity; o sample do SF2 é normalizado
            # (_patch_chave) p/ não contar volume duas vezes
            for n in c['notas']:
                patch_n = n.get('patch')
                if patch_n is None and n.get('voz') is not None \
                        and c.get('vozes') \
                        and 0 <= n['voz'] < len(c['vozes']):
                    patch_n = c['vozes'][n['voz']]
                if patch_n:
                    extra_db = _tl_carrier_min(patch_n) * 0.75
                    if extra_db:
                        n['vel'] = _clamp(
                            n['vel'] * (10.0 ** (-extra_db / 40.0)),
                            1, 127)
        if c.get('bateria'):
            tipos = []
            for n in c['notas']:
                tipo = n.get('drum')
                if not tipo:
                    tipo = {v: k for k, v in DRUM.items()}.get(
                        n['pitch'], 'perc')
                    n['drum'] = tipo
                if tipo not in tipos:
                    tipos.append(tipo)
            c['tipos_bateria'] = tipos
            if exatos:
                c['bateria_exata'] = True
                for tipo in tipos:
                    tecla = DRUM.get(tipo, 75)
                    if c['tipo'] == 'noise':
                        banco_exato.registrar_drum(
                            tecla, 'PSG noise %s' % tipo,
                            amostras=[v * 0.45 for v in
                                      _render_ruido(
                                          0.12 if tipo
                                          == 'hat_fechado'
                                          else 0.5, 22050,
                                          30.0 if tipo
                                          == 'hat_fechado'
                                          else 9.0)],
                            origem='PSG noise (LFSR SN76489)',
                            tipo=tipo)
                    else:
                        banco_exato.registrar_drum(
                            tecla, 'DAC %s' % tipo, tipo=tipo)
            continue
        eventos = []
        vistos = {}
        notas_por_prog = Counter()
        faixa_voz = {}
        for n in c['notas']:
            chave_f = n.get('voz')
            if chave_f not in faixa_voz:
                faixa_voz[chave_f] = [n['pitch'], n['pitch']]
            else:
                faixa_voz[chave_f][0] = min(faixa_voz[chave_f][0],
                                            n['pitch'])
                faixa_voz[chave_f][1] = max(faixa_voz[chave_f][1],
                                            n['pitch'])
        for n in sorted(c['notas'], key=lambda x: x['ini']):
            patch = n.get('patch')
            voz = n.get('voz')
            if patch is None and voz is not None \
                    and c.get('vozes') \
                    and 0 <= voz < len(c['vozes']):
                patch = c['vozes'][voz]
            if c['tipo'] == 'psg':
                chave = ('psg',)
                if chave not in vistos:
                    faixa = faixa_voz.get(voz, [60, 72])
                    banco, prog = (
                        banco_exato.registrar_psg(
                            pitch_min=faixa[0], pitch_max=faixa[1])
                        if exatos else (0, 80))
                    vistos[chave] = (banco, prog, 0)
                    c['vozes_usadas'].append(dict(
                        voz='PSG', banco=banco, programa_sf2=prog,
                        programa_gm=80,
                        instrumento=NOMES_GM[80]))
            elif patch:
                chave = (_patch_chave(patch),
                         n.get('ins_nome', ''))
                if chave not in vistos:
                    prog, motivo = programa_gm_da_voz(
                        patch, c, n.get('ins_nome', ''))
                    nome_voz = '%s v%s GM%d' % (
                        c['curto'],
                        ('%02X' % voz) if voz is not None
                        else 'FM', prog)
                    prog_gm = prog
                    desloc = _deslocamento_brass_synth(
                        patch, prog_gm)
                    faixa = faixa_voz.get(voz, [48, 72])
                    banco, prog = (banco_exato.registrar_fm(
                        patch, prog_gm, nome_voz,
                        pitch_min=faixa[0] + desloc,
                        pitch_max=faixa[1] + desloc,
                        deslocamento=desloc)
                        if exatos else (0, prog_gm))
                    vistos[chave] = (banco, prog, desloc)
                    if desloc:
                        motivo += (
                            '; nota +%d semitons p/ oitava '
                            'apresentada (carrier MUL do '
                            'patch)' % desloc)
                    c['vozes_usadas'].append(dict(
                        voz=voz, banco=banco, programa_sf2=prog,
                        programa_gm=prog_gm,
                        instrumento=NOMES_GM[prog_gm],
                        deslocamento_semitons=desloc,
                        motivo=motivo,
                        patch=dict(algoritmo=patch[0],
                                   feedback=patch[1])))
            else:
                chave = ('sem-patch',)
                if chave not in vistos:
                    vistos[chave] = (0, c.get('programa', 80), 0)
            banco, prog, desloc = vistos[chave]
            if desloc:
                # altura apresentada (ver
                # _deslocamento_brass_synth); clamp só p/
                # não sair do MIDI em nota extrema
                n['pitch'] = _clamp(n['pitch'] + desloc, 0, 127)
            prog_gm_nota = next(
                (v['programa_gm'] for v in c['vozes_usadas']
                 if v.get('programa_sf2') == prog
                 and v.get('banco') == banco), prog)
            notas_por_prog[prog_gm_nota] += 1
            if not eventos or eventos[-1][1:] != (banco, prog):
                eventos.append((max(0.0, n['ini'] - 0.001),
                                banco, prog))
        if eventos:
            c['eventos_programa'] = eventos
            # programa dominante continua no campo clássico
            c['programa'] = notas_por_prog.most_common(1)[0][0]
    # canais MIDI: melódicos fora do 10, bateria no 10 (uma
    # trilha por canal de origem, como pedido)
    livres = [c for c in range(16) if c != 9]
    for c in canais:
        if c.get('bateria'):
            c['canal_midi'] = 9
            c['programa'] = None
            instrumento = 'Bateria GM'
        else:
            c['canal_midi'] = livres.pop(0) if livres else 0
            instrumento = NOMES_GM[c['programa']]
        c['nome_trilha'] = '%s %s - %s' % (
            c['curto'], c['funcao'], instrumento)
        c['volume'] = 127   # CC7 fixo; volume na velocity
    escrever_midi(saida, titulo, bpm, compasso, canais,
                  tempos=(musica.get('tempos')
                          if not bpm_forcado else None))
    auditoria = dict(
        ferramenta='MD2MIDI',
        entrada=os.path.basename(entrada),
        saida=os.path.basename(saida),
        titulo=titulo, autor=AUTOR,
        fonte=musica['fonte'],
        andamento=dict(bpm=round(bpm, 2),
                       forcado=bool(bpm_forcado),
                       compasso='%d/%d' % compasso,
                       compasso_motivo='estimado/declarado; '
                                       'use --compasso p/ forçar'),
        duracao_beats=round(musica['duracao_beats'], 2),
        canais=[dict(
            canal_origem=c['nome'], tipo=c['tipo'],
            funcao=c['funcao'], motivo_funcao=c['motivo'],
            familia=c.get('familia'),
            programa_gm=c.get('programa'),
            instrumento=(NOMES_GM[c['programa']]
                         if c.get('programa') is not None
                         else 'Bateria GM (canal 10)'),
            motivo_instrumento=c.get('motivo_patch', c['motivo']),
            confianca=c.get('confianca'),
            canal_midi=c['canal_midi'] + 1,
            pan=c.get('pan', 64), notas=len(c['notas']),
            vozes_usadas=c.get('vozes_usadas', []),
            tipos_bateria=c.get('tipos_bateria', []),
            stats=c['stats']) for c in canais],
        instrumentos_exatos=dict(
            ativo=bool(exatos),
            banco_sf2=(banco_exato.nome if exatos else None),
            presets=(len(banco_exato.presets) if exatos else 0),
            bateria=(dict((str(k), dict(
                nome=v['nome'], origem=v['origem']))
                for k, v in banco_exato.drums.items())
                if exatos else {})),
        notas_total=sum(len(c['notas']) for c in canais),
        perdas=dict(musica['perdas']),
        limites=[
            ('Com o SF2 exato carregado, cada voz FM soa com o '
             'patch original renderizado (preset no programa GM '
             'do instrumento original, banco = variante da voz; '
             'multisample por oitava, envelope longo e pitch '
             'bend são aproximações do sample). Sem o SF2, o '
             'mesmo MIDI exato soa num player GM comum com o '
             'instrumento GM original de cada voz (o programa '
             'já é esse instrumento); o MIDI GM separado é a '
             'versão com balanço comprimido p/ font GM comum.'
             if exatos else
             'Sem --instrumentos-exatos, cada voz FM vira o '
             'programa GM correspondente à função e à '
             'assinatura do patch; o timbre exato vai no SF2 '
             'do modo exato.'),
            'Efeitos de tracker/driver sem equivalente MIDI são '
            'contados em "perdas", não fingidos.',
            'DualPCM mistura 2 canais PCM num DAC só: no .vgm a '
            'separação kick/snare é heurística pela forma de onda; '
            'no .fur os canais vêm separados.',
            'Andamento/compasso são estimados da grade e '
            'declarados; confira com --bpm/--compasso se souber.',
        ] + musica.get('limites_extra', []))
    return auditoria


# ------------------------------------------------------------------
# Seleção dos melhores presets de um SF2 p/ o MIDI convertido
# (treino do Athrio, 29/12/2026, a partir da Green Hill STH):
# o preset certo é escolhido por voz/função/fase a partir do
# NOME do preset dentro do SF2 (como no Polyphone: jogo + fase
# + instrumento, ex. "S1 GHZ Choir"), sem forçar o timbre de
# uma música nas outras — sem preset nomeado da fase, vence a
# família/timbre mais próximo medido pelo programa GM da voz.
# Correções de registro/volume aprendidas no ouvido dele:
# - arpejo da intro (cadeia rápida desde o tick 0) com preset
#   Marimba/Chime nomeado da fase usa esse preset, não brass,
#   só no trecho crescente até o pico (Green Hill FM1/FM3
#   tick 0-1920, pico 88 em 1,6 s); o trecho decrescente
#   depois do pico (FM1 88-84 repetindo do tick 2040, o
#   "0:01" do Athrio) e o arpejo PSG decrescente (PSG2
#   84-83-81-79 do tick 1920) ficam no square PSG nomeado;
# - dobra de harmonia em uníssono com voz synth junto da
#   melodia (ex. Green Hill FM4+FM5 voz 4 do tick 31230,
#   0:25, segundo choir) vira as Strings nomeadas da fase
#   uma oitava acima da escrita (veredito do Athrio:
#   79-86; duas oitavas, 91-98, soou fino demais);
# - note-off usa a altura transposta do note-on (pilha por
#   canal+altura): nota que cruza a fronteira do arpejo da
#   intro (Green Hill FM1 88 no tick 5040, off no 5160)
#   desligava transposta e ficava presa o trecho inteiro;
# - square PSG com respiro: gate de 65% nas notas longas
#   do preset square (sustentação contínua sem articulação
#   soava nota presa a partir dos 0:04 da Green Hill, com
#   PSG1/PSG2 no volume do baixo), note-off forçado antes
#   de troca de preset e fechamento de nota sem note-off;
# - brass synth acima de 76 desce uma oitava (estava uma
#   oitava acima do normal na Green Hill);
# - voz synth de harmonia/contramelodia sobe uma oitava
#   (o choir de fundo estava uma oitava abaixo; a melodia já
#   vai na oitava apresentada e ganha presença);
# - strings e choir ganham velocity dentro do canal (perdiam
#   p/ brass/baixo no mesmo canal e não se ouviam).
# ------------------------------------------------------------------

def ler_presets_sf2(caminho):
    """Presets (banco/programa/nome) do cabeçalho phdr do SF2."""
    d = open(caminho, 'rb').read()
    i = d.find(b'phdr')
    if i < 0:
        raise ValueError('SF2 sem phdr: %s' % caminho)
    size = struct.unpack('<I', d[i + 4:i + 8])[0]
    out = []
    for k in range(size // 38):
        off = i + 8 + k * 38
        nome = d[off:off + 20].split(b'\x00')[0].decode(
            'latin1').strip()
        prog, bank = struct.unpack('<HH', d[off + 20:off + 24])
        if nome and nome != 'EOP' and set(nome) != {'-'}:
            out.append(dict(banco=bank, programa=prog, nome=nome))
    return out


def _palavras_instrumento(gm):
    tabela = [
        (range(0, 6), ['Piano']), ([6], ['Harpsichord']),
        ([7], ['Clavinet']), (range(8, 16), ['Marimba', 'Chime']),
        (range(16, 20), ['Organ']),
        (range(20, 24), ['Accordion', 'Harmonica']),
        (range(24, 32), ['Guitar']), (range(32, 40), ['Bass']),
        ([40, 41], ['Violin']), ([42, 43], ['Bass']),
        ([44, 45], ['Strings', 'Pizzicato']), ([46], ['Harp']),
        ([47], ['Timpani']), (range(48, 52), ['Strings', 'Saw']),
        ([52, 53, 54, 85], ['Choir']), ([55], ['Orch Hit']),
        ([56], ['Trumpet']), ([57], ['Trombone']), ([58], ['Tuba']),
        ([59], ['Mute Trumpet', 'Trumpet']), ([60], ['Trombone']),
        ([61, 62, 63], ['Brass']), (range(64, 68), ['Sax']),
        ([68], ['Strings']), ([69], ['Sax']), ([70], ['Strings']),
        ([71], ['Flute']), ([72], ['Lead']),
        ([73], ['Organ', 'Flute']), ([74, 75, 77], ['Flute']),
        ([76, 79, 80], ['Square']), ([78], ['Whistle']),
        ([81, 82, 83, 84], ['Lead', 'Square', 'Trumpet']),
        ([86, 87, 88], ['Chime', 'Brass']),
        ([89, 90], ['Brass', 'Strings']),
        (range(91, 96), ['Lead', 'Choir']),
        (range(96, 104), ['Chime', 'Lead', 'Guitar']),
        ([104, 105], ['Banjo', 'Sitar']),
        ([106, 107], ['Koto', 'Harpsichord']),
        (range(108, 112), ['Marimba', 'Lead', 'Violin']),
        (range(112, 116), ['Chime', 'SteelDrum', 'Click']),
        ([116], ['Timpani']), ([117, 118], ['Tom', 'Syn Drum']),
        ([119], ['Cymbal']), (range(120, 128), ['Noise', 'Chime']),
    ]
    if gm is None:
        return []
    for rng, ws in tabela:
        if gm in rng:
            return ws
    return []


def escolher_preset_sf2(presets, jogo, tokens, gm, funcao,
                        canal_origem, ordem_variante=0):
    """Melhor preset p/ uma voz: nome (jogo+fase+instrumento)
    manda; sem nome da fase, família/programa mais próximo."""
    if canal_origem.startswith('PSG') and gm == 80:
        nome = ('PSG Square1' if canal_origem == 'PSG1'
                else 'PSG Square2')
        for p in presets:
            if p['nome'] == nome:
                return p, 'nome PSG do canal'
    ws = _palavras_instrumento(gm)
    cand = []
    for p in presets:
        nome = p['nome']
        if p['banco'] == 128:
            continue
        s = 0
        motivos = []
        jogo_preset = nome.split()[0] if nome.split() else ''
        if jogo and jogo_preset == jogo:
            s += 50
            motivos.append('jogo')
        elif jogo_preset in ('S3', 'SK', 'S3DB'):
            s -= 60
        elif jogo_preset in ('S1', 'S2'):
            s += 5
        else:
            s += 20
        fase = any(
            re.search(r'(?<![A-Z0-9])' + re.escape(t)
                      + r'(?![A-Z0-9])', nome)
            or re.search(r'(?<![A-Z0-9])' + re.escape(t) + r'\d',
                         nome)
            for t in tokens)
        instr = next((w for w in ws
                      if w.lower() in nome.lower()), None)
        if instr:
            s += 90
            motivos.append('instrumento ' + instr)
        if fase and instr:
            s += 120
            motivos.append('fase')
        elif fase:
            s += 10
        if '2P' in nome and not any('2P' in t for t in tokens):
            s -= 25
        if p['programa'] == gm:
            s += 35
            motivos.append('programa GM')
        if p['banco'] == 0:
            s += 5
        cand.append((s, -p['banco'], -p['programa'], p,
                     '+'.join(motivos)))
    cand.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
    topo = cand[0][0]
    empatados = [c for c in cand if c[0] == topo]
    if len(empatados) > 1 and 'fase' in empatados[0][4]:
        empatados.sort(key=lambda c: c[3]['nome'])
        esc = empatados[min(ordem_variante, len(empatados) - 1)]
    else:
        esc = cand[0]
    return esc[3], esc[4] or 'familia mais proxima'


def _preset_arpejo_nomeado(presets, jogo, tokens):
    cand = [p for p in presets
            if p['nome'].split() and p['nome'].split()[0] == jogo
            and any(t in p['nome'].split() for t in tokens)
            and any(w in p['nome'] for w in ('Marimba', 'Chime'))]
    if not cand:
        return None
    cand.sort(key=lambda p: (0 if 'Marimba' in p['nome'] else 1,
                             p['banco'], p['programa']))
    return cand[0]


def _parse_midi_generico(caminho):
    d = open(caminho, 'rb').read()
    if d[:4] != b'MThd':
        raise ValueError('MIDI invalido: %s' % caminho)
    hlen = struct.unpack('>I', d[4:8])[0]
    header = d[:8 + hlen]
    ppq = struct.unpack('>H', d[12:14])[0]
    pos = 8 + hlen
    tracks = []
    while pos < len(d):
        typ = d[pos:pos + 4]
        ln = struct.unpack('>I', d[pos + 4:pos + 8])[0]
        chunk = d[pos + 8:pos + 8 + ln]
        pos += 8 + ln
        if typ != b'MTrk':
            continue
        evs = []
        i = tick = status = 0
        while i < len(chunk):
            delta = 0
            while True:
                b = chunk[i]
                i += 1
                delta = (delta << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            tick += delta
            if chunk[i] >= 0x80:
                status = chunk[i]
                i += 1
            if status == 0xFF:
                meta = chunk[i]
                i += 1
                ln2 = 0
                while True:
                    b = chunk[i]
                    i += 1
                    ln2 = (ln2 << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                evs.append([tick, bytes([0xFF, meta])
                            + _vlq(ln2) + chunk[i:i + ln2]])
                i += ln2
            elif status in (0xF0, 0xF7):
                ln2 = 0
                while True:
                    b = chunk[i]
                    i += 1
                    ln2 = (ln2 << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                evs.append([tick, bytes([status]) + _vlq(ln2)
                            + chunk[i:i + ln2]])
                i += ln2
            else:
                n = 1 if (status & 0xF0) in (0xC0, 0xD0) else 2
                evs.append([tick, bytes([status])
                            + chunk[i:i + n]])
                i += n
        tracks.append(evs)
    return header, ppq, tracks


def _escrever_midi_generico(caminho, header, tracks):
    out = bytearray(header)
    for evs in tracks:
        evs = sorted(evs, key=lambda e: e[0])
        chunk = bytearray()
        last = 0
        for tick, data in evs:
            chunk += _vlq(tick - last) + data
            last = tick
        out += b'MTrk' + struct.pack('>I', len(chunk)) + chunk
    with open(caminho, 'wb') as f:
        f.write(out)


def _rms_ativo_db(caminho_wav):
    """RMS ativo mediano (dBFS) em janelas de 50 ms."""
    w = wave.open(caminho_wav)
    raw = w.readframes(w.getnframes())
    canais = w.getnchannels()
    w.close()
    a = array.array('h')
    a.frombytes(raw[:len(raw) - len(raw) % 2])
    if canais > 1:
        mono = [sum(a[i:i + canais]) / canais
                for i in range(0, len(a) - canais + 1, canais)]
    else:
        mono = list(a)
    win = 2205
    rms = []
    for i in range(0, len(mono) - win, win):
        seg = mono[i:i + win]
        r = math.sqrt(sum(x * x for x in seg) / len(seg)) / 32768
        if r > 0.003:
            rms.append(r)
    if not rms:
        return None
    rms.sort()
    return 20 * math.log10(rms[len(rms) // 2])


def _balancear_presets(dst, auditoria, caminho_sf2):
    """Balanço medido por stem (mesma lei do pacote STH):
    renderiza cada canal sozinho com o SF2 no FluidSynth,
    alvo = RMS do baixo - 6 dB, baixo -6 dB e os restantes
    sobem via velocity (lei ~40log10). Sem FluidSynth no
    PATH, devolve None e o MIDI fica sem balanço medido."""
    if not caminho_sf2 or not shutil.which('fluidsynth'):
        return None
    header, _ppq, tracks = _parse_midi_generico(dst)
    funcao_canal = {}
    for c in auditoria.get('canais', []):
        funcao_canal.setdefault(c['canal_midi'], c['funcao'])
    canais = sorted({(d[0] & 0x0F) + 1
                     for evs in tracks for _t, d in evs
                     if d[0] < 0xF0 and (d[0] & 0xF0) == 0x90
                     and d[2] > 0})
    rms = {}
    with tempfile.TemporaryDirectory() as td:
        for canal in canais:
            tr = [[e for e in evs
                   if e[1][0] >= 0xF0
                   or ((e[1][0] & 0x0F) + 1) == canal]
                  for evs in tracks]
            tmp = os.path.join(td, 'stem%d.mid' % canal)
            wav = tmp + '.wav'
            _escrever_midi_generico(tmp, header, tr)
            r = subprocess.run(
                ['fluidsynth', '-ni', '-g', '0.8', '-r', '44100',
                 '-F', wav, caminho_sf2, tmp],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.path.exists(wav):
                db = _rms_ativo_db(wav)
                if db is not None:
                    rms[canal] = db
    if not rms:
        return None
    baixos = [db for c, db in rms.items()
              if funcao_canal.get(c) == 'baixo']
    referencia = max(baixos) if baixos else max(rms.values())
    alvo = referencia - 6.0
    ganhos = {}
    for c, db in rms.items():
        if funcao_canal.get(c) == 'baixo' and baixos:
            ganhos[c] = -6.0
        else:
            ganhos[c] = max(-12.0, min(24.0, alvo - db))
    for evs in tracks:
        for e in evs:
            d = e[1]
            if (d[0] & 0xF0) == 0x90 and d[2] > 0:
                g = ganhos.get((d[0] & 0x0F) + 1)
                if g:
                    escala = 10 ** (g / 40)
                    e[1] = bytes([d[0], d[1], max(
                        1, min(127, round(d[2] * escala)))])
    _escrever_midi_generico(dst, header, tracks)
    return dict(referencia_baixo_db=round(referencia, 1),
                alvo_db=round(alvo, 1),
                canais={str(c): dict(
                    funcao=funcao_canal.get(c),
                    rms_antes_db=round(rms[c], 1),
                    ganho_db=round(ganhos[c], 1))
                    for c in sorted(rms)})


def mapear_midi_presets(src, dst, auditoria, presets, jogo=None,
                        tokens=(), caminho_sf2=None):
    """Reescreve o MIDI convertido p/ os melhores presets do
    SF2 (CC0=banco do preset + program change), com as
    correções de registro/volume do cabeçalho desta seção.
    Devolve as linhas de decisão p/ auditoria."""
    tokens = list(tokens or ())
    header, ppq, tracks = _parse_midi_generico(src)
    # notas por (canal, programa) p/ detectar arpejo da intro,
    # direção do arpejo PSG e dobra de choir em uníssono
    notas_cp = {}
    notas_pitch = {}
    for evs in tracks:
        prog_atual = {}
        for tick, data in sorted(evs, key=lambda e: e[0]):
            st = data[0]
            if (st & 0xF0) == 0xC0:
                prog_atual[(st & 0x0F) + 1] = data[1]
            elif (st & 0xF0) == 0x90 and data[2] > 0:
                canal = (st & 0x0F) + 1
                chave = (canal, prog_atual.get(canal))
                notas_cp.setdefault(chave, []).append(tick)
                notas_pitch.setdefault(chave, []).append(
                    (tick, data[1]))
    arp = _preset_arpejo_nomeado(presets, jogo, tokens)
    intro_ate = {}
    if arp:
        for (canal, prog), ticks in notas_cp.items():
            ticks.sort()
            if not ticks or ticks[0] > ppq // 2:
                continue
            fim = ticks[0]
            for a, b in zip(ticks, ticks[1:]):
                if b - a <= ppq // 2:
                    fim = b
                else:
                    break
            # cadeia rápida desde o início = arpejo da intro
            if fim - ticks[0] >= 2 * ppq and len(
                    [t for t in ticks if t <= fim]) >= 12:
                intro_ate[(canal, prog)] = fim
    # pico do arpejo da intro: crescente até o pico usa
    # Marimba/Chime; o decrescente depois do pico (padrão
    # pico-queda repetindo, ex. Green Hill FM1 88-84 do tick
    # 2040) usa square PSG nomeado. Só com subida real antes
    # do pico — intro que já nasce no pico (Sky Chase) fica
    # inteira no preset nomeado.
    intro_pico = {}
    square_intro = None
    if arp and intro_ate:
        for chave, fim in intro_ate.items():
            notas = sorted(n for n in notas_pitch.get(chave, [])
                           if n[0] <= fim)
            if len(notas) < 20:
                continue
            pico_pitch = max(p for _t, p in notas)
            pico_tick = next(t for t, p in notas
                             if p == pico_pitch)
            antes = [n for n in notas if n[0] < pico_tick]
            depois = [n for n in notas if n[0] > pico_tick]
            if (len(antes) < 6 or len(depois) < 8
                    or pico_pitch - notas[0][1] < 4
                    or pico_tick < 2 * ppq):
                continue
            descidas = sum(1 for a, b in zip(depois, depois[1:])
                           if b[1] < a[1])
            subidas = sum(1 for a, b in zip(depois, depois[1:])
                          if b[1] > a[1])
            if descidas and descidas >= 0.8 * max(subidas, 1):
                intro_pico[chave] = pico_tick
        if intro_pico:
            square_intro, _motivo_sq = escolher_preset_sf2(
                presets, jogo, tokens, 80, 'arpejo', 'PSG1')
    # dobra de choir em uníssono: vozes de harmonia GM54 em
    # canais diferentes tocando as mesmas notas (tick+altura)
    # junto da melodia = segundo choir; vira Strings nomeadas
    dobras_choir = set()
    vozes_choir = []
    for canal in auditoria['canais']:
        if canal['funcao'] == 'melodia':
            continue
        for v in canal.get('vozes_usadas') or []:
            if v['programa_gm'] == 54:
                chave = (canal['canal_midi'], v['programa_sf2'])
                notas = set(notas_pitch.get(chave, []))
                if len(notas) >= 8:
                    vozes_choir.append((chave, notas))
    for i, (chave_a, notas_a) in enumerate(vozes_choir):
        for chave_b, notas_b in vozes_choir[i + 1:]:
            if chave_a[0] == chave_b[0]:
                continue
            comum = len(notas_a & notas_b)
            if comum >= 8 and comum >= 0.8 * min(
                    len(notas_a), len(notas_b)):
                dobras_choir.add(chave_a)
                dobras_choir.add(chave_b)
    mapa = {}
    linhas = []
    contagem = {}
    for canal in auditoria['canais']:
        vozes = canal.get('vozes_usadas') or []
        if not vozes:
            continue
        gaps = None
        for v in vozes:
            chave_var = (canal['canal_origem'], v['programa_gm'])
            ordem = contagem.get(chave_var, 0)
            contagem[chave_var] = ordem + 1
            preset, motivo = escolher_preset_sf2(
                presets, jogo, tokens, v['programa_gm'],
                canal['funcao'], canal['canal_origem'], ordem)
            # arpejo PSG denso: crescente usa Marimba/Chime
            # nomeado da fase; decrescente fica no square PSG
            # nomeado (Green Hill PSG2 84-83-81-79 do tick
            # 1920, depois do crescente inicial da intro)
            ticks = notas_cp.get(
                (canal['canal_midi'], v['programa_sf2']), [])
            if (arp and canal['canal_origem'].startswith('PSG')
                    and 'noise' not in canal['canal_origem']
                    and len(ticks) > 8):
                gaps = sorted(b - a for a, b in zip(
                    sorted(ticks), sorted(ticks)[1:]))
                gap = gaps[len(gaps) // 2] if gaps else None
                if canal['funcao'] == 'arpejo' or (
                        gap is not None and gap <= 0.75 * ppq):
                    notas = sorted(notas_pitch.get(
                        (canal['canal_midi'],
                         v['programa_sf2']), []))
                    sobe = sum(1 for a, b in zip(notas, notas[1:])
                               if b[1] > a[1])
                    desce = sum(1 for a, b in zip(notas, notas[1:])
                                if b[1] < a[1])
                    if desce > sobe:
                        motivo = (
                            'arpejo PSG decrescente (%d descidas '
                            'x %d subidas, gap mediano %s ticks, '
                            'desde tick %d) -> square PSG '
                            'nomeado, nao Marimba'
                            % (desce, sobe, gap,
                               notas[0][0] if notas else 0))
                    else:
                        preset = arp
                        motivo = ('arpejo PSG crescente (gap '
                                  'mediano %s ticks) -> preset '
                                  'nomeado da fase' % gap)
            # segundo choir em uníssono junto da melodia vira
            # as Strings nomeadas da fase uma oitava acima da
            # escrita (Green Hill 0:25; veredito do Athrio:
            # 79-86, nao 91-98 fino demais)
            dobra_strings = False
            if (canal['canal_midi'],
                    v['programa_sf2']) in dobras_choir:
                preset_str, _motivo_str = escolher_preset_sf2(
                    presets, jogo, tokens, 48, canal['funcao'],
                    canal['canal_origem'], ordem)
                if 'Strings' in preset_str['nome']:
                    preset = preset_str
                    dobra_strings = True
                    motivo = ('dobra de choir em unissono junto '
                              'da melodia (segundo choir) -> '
                              'Strings nomeadas da fase uma '
                              'oitava acima da escrita')
            semi = 0
            if dobra_strings:
                semi = 12
                motivo += ('; +12 semitons (strings uma oitava '
                           'acima da escrita)')
            elif v['programa_gm'] == 54:
                # melodia e fundo: choir na oitava apresentada
                # (carrier MUL=2 do patch; sem isto o choir
                # soava uma oitava abaixo do normal)
                semi = 12
                motivo += ('; +12 semitons (choir na oitava '
                           'apresentada)')
            ganho_vel = 1.0
            if 'Strings' in preset['nome']:
                ganho_vel = 2.0
                motivo += '; velocity x2 (strings audiveis)'
            elif 'Choir' in preset['nome']:
                ganho_vel = 1.5
                motivo += '; velocity x1.5 (choir presente)'
            elif 'Marimba' in preset['nome'] or 'Chime' in preset['nome']:
                ganho_vel = 1.8
                motivo += '; velocity x1.8 (arpejo presente)'
            elif 'Brass' in preset['nome']:
                ganho_vel = 0.85
                motivo += '; velocity x0.85 (brass no volume certo)'
            mapa[(canal['canal_midi'], v['programa_sf2'])] = dict(
                preset=preset, semi=semi, ganho_vel=ganho_vel,
                gm=v['programa_gm'])
            linhas.append(dict(
                canal_origem=canal['canal_origem'],
                funcao=canal['funcao'], voz=v['voz'],
                programa_gm=v['programa_gm'],
                instrumento=v.get('instrumento'),
                preset_sf2='%03d-%03d %s' % (
                    preset['banco'], preset['programa'],
                    preset['nome']),
                transposicao_semitons=semi, motivo=motivo))
    if arp and intro_ate:
        linhas.append(dict(
            canal_origem='intro', funcao='arpejo', voz='-',
            programa_gm=None, instrumento='Arpejo da intro',
            preset_sf2='%03d-%03d %s' % (
                arp['banco'], arp['programa'], arp['nome']),
            transposicao_semitons=0,
            motivo='arpejo da intro (cadeia rapida desde o '
                   'tick 0) -> preset nomeado da fase no '
                   'crescente: '
                   + ', '.join('canal %d prog %s ate tick %d'
                               % (c, p, f)
                               for (c, p), f in
                               sorted(intro_ate.items()))
                   + ('; decrescente depois do pico -> square '
                      'PSG nomeado (%s): ' % square_intro['nome']
                      + ', '.join(
                          'canal %d prog %s pico tick %d'
                          % (c, p, t)
                          for (c, p), t in
                          sorted(intro_pico.items()))
                      if square_intro else '')))
    for evs in tracks:
        novos = []
        prog_atual = {}
        preset_atual = {}
        # altura transposta de cada note-on, p/ o note-off
        # desligar a mesma nota (fronteira de intro/programa)
        pilha_notas = {}
        for tick, data in sorted(evs, key=lambda e: e[0]):
            st = data[0]
            canal = (st & 0x0F) + 1
            if (st & 0xF0) == 0xB0 and data[1] in (0, 32):
                continue
            if (st & 0xF0) == 0xC0:
                prog_atual[canal] = data[1]
                item = mapa.get((canal, data[1]))
                if item and canal != 10:
                    preset = item['preset']
                    novos.append([tick, bytes(
                        [0xB0 | (canal - 1), 0, preset['banco']])])
                    novos.append([tick, bytes(
                        [st, preset['programa']])])
                    preset_atual[canal] = preset
                    continue
            if (st & 0xF0) in (0x80, 0x90):
                item = mapa.get((canal, prog_atual.get(canal)))
                if item:
                    pitch, vel = data[1], data[2]
                    # arpejo da intro: crescente ate o pico no
                    # Marimba/Chime nomeado, decrescente depois
                    # do pico no square PSG nomeado, depois
                    # volta ao preset da voz
                    chave_intro = (canal, prog_atual.get(canal))
                    fim_intro = intro_ate.get(chave_intro)
                    pico_intro = intro_pico.get(chave_intro)
                    if ((st & 0xF0) == 0x90 and data[2] > 0
                            and fim_intro is not None):
                        if tick > fim_intro:
                            alvo_intro = item['preset']
                        elif (square_intro is not None
                                and pico_intro is not None
                                and tick > pico_intro):
                            alvo_intro = square_intro
                        elif arp:
                            alvo_intro = arp
                        else:
                            alvo_intro = item['preset']
                        if preset_atual.get(canal) != alvo_intro:
                            novos.append([tick, bytes(
                                [0xB0 | (canal - 1), 0,
                                 alvo_intro['banco']])])
                            novos.append([tick, bytes(
                                [0xC0 | (canal - 1),
                                 alvo_intro['programa']])])
                            preset_atual[canal] = alvo_intro
                    eh_on = (st & 0xF0) == 0x90 and vel > 0
                    pilha = pilha_notas.setdefault(
                        (canal, pitch), [])
                    if not eh_on and pilha:
                        # note-off: mesma altura do note-on,
                        # mesmo cruzando fronteira de intro
                        pitch = pilha.pop(0)
                    else:
                        semi = item['semi']
                        # brass synth alto desce uma oitava
                        # (fora do arpejo da intro, que soa
                        # na altura escrita no Marimba/square)
                        if (item['gm'] in (61, 62, 63)
                                and pitch >= 77
                                and preset_atual.get(canal) != arp
                                and not (square_intro is not None
                                         and preset_atual.get(
                                             canal) == square_intro
                                         and fim_intro is not None
                                         and tick <= fim_intro)):
                            semi -= 12
                        pitch = max(0, min(127, pitch + semi))
                        if eh_on:
                            pilha.append(pitch)
                    if (st & 0xF0) == 0x90 and vel > 0:
                        ganho = item['ganho_vel']
                        if preset_atual.get(canal) == arp:
                            ganho = 1.8
                        elif (square_intro is not None
                                and preset_atual.get(canal)
                                == square_intro
                                and fim_intro is not None
                                and tick <= fim_intro):
                            # square PSG no teto: sem isto o
                            # decrescente sumia sob a Marimba
                            ganho = 3.0
                        vel = max(1, min(127, round(vel * ganho)))
                    data = bytes([st, pitch, vel])
                elif (st & 0xF0) == 0x80 or (
                        (st & 0xF0) == 0x90 and data[2] == 0):
                    pilha = pilha_notas.get((canal, data[1]))
                    if pilha:
                        data = bytes([st, pilha.pop(0), data[2]])
            novos.append([tick, data])
        evs[:] = novos
    # Pós-processo anti-nota-presa (veredito Green Hill
    # 0:04): square PSG sustenta sem articulação e soa
    # nota presa; gate de 65% nas notas square longas,
    # note-off forçado antes de troca de preset e
    # fechamento de qualquer nota sem note-off.
    nome_preset = {(p['banco'], p['programa']): p['nome']
                   for p in presets}
    for evs in tracks:
        ordenados = sorted(evs, key=lambda e: e[0])
        banco_atual = {}
        prog_atual = {}
        ativas = {}  # (canal, altura) -> [(tick_on, nome)]
        fechadas_forcado = {}
        novos = []
        ultimo_tick = ordenados[-1][0] if ordenados else 0
        for tick, data in ordenados:
            st = data[0]
            canal = (st & 0x0F) + 1
            if (st & 0xF0) == 0xB0 and data[1] == 0:
                banco_atual[canal] = data[2]
            elif (st & 0xF0) == 0xC0:
                for (c, altura), pilha in list(ativas.items()):
                    if c != canal:
                        continue
                    for _on, _nome in pilha:
                        novos.append([tick, bytes(
                            [0x80 | (canal - 1), altura, 64])])
                        fechadas_forcado[(canal, altura)] = (
                            fechadas_forcado.get(
                                (canal, altura), 0) + 1)
                    pilha.clear()
                prog_atual[canal] = data[1]
            elif (st & 0xF0) == 0x90 and data[2] > 0:
                nome = nome_preset.get(
                    (banco_atual.get(canal, 0),
                     prog_atual.get(canal)), '')
                ativas.setdefault((canal, data[1]),
                                  []).append((tick, nome))
            elif (st & 0xF0) == 0x80 or (
                    (st & 0xF0) == 0x90 and data[2] == 0):
                pilha = ativas.get((canal, data[1]))
                if pilha:
                    on, nome = pilha.pop(0)
                    if 'Square' in nome and tick - on >= 180:
                        tick = on + max(60, int(
                            (tick - on) * 0.65))
                elif fechadas_forcado.get((canal, data[1])):
                    fechadas_forcado[(canal, data[1])] -= 1
                    continue  # off já forçado na troca
            novos.append([tick, data])
        for (canal, altura), pilha in ativas.items():
            for _on, _nome in pilha:
                novos.append([ultimo_tick + ppq // 4, bytes(
                    [0x80 | (canal - 1), altura, 64])])
        evs[:] = novos
    _escrever_midi_generico(dst, header, tracks)
    balanco = _balancear_presets(dst, auditoria, caminho_sf2)
    if balanco:
        linhas.append(dict(
            canal_origem='balanco', funcao='balanco', voz='-',
            programa_gm=None, instrumento='Balanco por stem',
            preset_sf2='-', transposicao_semitons=0,
            motivo=('balanco medido por stem no FluidSynth: '
                    'alvo %.1f dB (baixo %.1f - 6), ganhos %s'
                    % (balanco['alvo_db'],
                       balanco['referencia_baixo_db'],
                       {c: v['ganho_db'] for c, v in
                        balanco['canais'].items()}))))
    return linhas


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='md2midi',
        description='MD2MIDI: música de Mega Drive (.fur/.vgm/'
                    '.vgz/.bin SMPS/.asm SMPS2ASM/.s SMPS '
                    'original) -> .mid '
                    'formato 1, uma '
                    'trilha por canal, com classificação por '
                    'função e instrumento GM mais próximo. '
                    'O inverso do MID2MD.')
    ap.add_argument('entrada',
                    help='arquivo .fur, .vgm, .vgz, .bin (SMPS), '
                    '.asm (SMPS2ASM Sonic 1/2) ou .s (fonte '
                    'SMPS original)')
    ap.add_argument('-o', '--saida', default=None,
                    help='arquivo .mid de saída (padrão: '
                         '<nome>-md2midi.mid ao lado da entrada)')
    ap.add_argument('--titulo', default=None,
                    help='título gravado no .mid')
    ap.add_argument('--bpm', type=float, default=None,
                    help='força o andamento em vez do estimado')
    ap.add_argument('--unidades-por-seminima', type=int,
                    default=None,
                    help='força unidades SMPS por semínima '
                         '(.asm/.s; p/ grade ambígua, ex.: '
                         'delay zerado no fonte)')
    ap.add_argument('--compasso', default=None,
                    help='força o compasso, ex.: 4/4, 3/4, 6/8')
    ap.add_argument('--sem-auditoria', action='store_true',
                    help='não grava o auditoria.json ao lado')
    ap.add_argument('--instrumentos-exatos', action='store_true',
                    help='gera SF2 com os patches FM originais '
                    '(preset no programa GM do instrumento '
                    'original, banco = variante da voz), MIDI GM '
                    'separado (-gm.mid) e patches .opm ao lado')
    ap.add_argument('--sf2', default=None,
                    help='caminho do .sf2 exato (padrão: '
                    '<nome>-exatos.sf2)')
    ap.add_argument('--patches', default=None,
                    help='pasta dos patches .opm (padrão: '
                    '<nome>-patches/)')
    ap.add_argument('--soundfont', '--presets-sf2',
                    dest='presets_sf2', default=None,
                    help='SF2 de presets nomeados (ex.: STH.sf2): '
                    'gera <nome>-presets.mid com o melhor preset '
                    'por voz/função/fase, lido do nome do preset')
    ap.add_argument('--jogo', default=None,
                    help='jogo p/ preset nomeado (ex.: S1, S2)')
    ap.add_argument('--zona', default=None,
                    help='zona/fase p/ preset nomeado (ex.: GHZ); '
                    'várias separadas por vírgula')
    args = ap.parse_args(argv)
    saida = args.saida
    if not saida:
        base, _ext = os.path.splitext(args.entrada)
        saida = base + '-md2midi.mid'
    compasso = None
    if args.compasso:
        num, den = args.compasso.split('/')
        compasso = (int(num), int(den))
    banco_exato = None
    if args.instrumentos_exatos or args.sf2 or args.patches:
        banco_exato = BancoExato(
            os.path.splitext(os.path.basename(saida))[0])
    try:
        auditoria = converter(
            args.entrada, saida, titulo=args.titulo,
            bpm_forcado=args.bpm, compasso_forcado=compasso,
            unidades_forcadas=args.unidades_por_seminima,
            banco_exato=banco_exato)
    except (ValueError, OSError) as e:
        print('MD2MIDI: %s' % e, file=sys.stderr)
        return 1
    if args.presets_sf2:
        presets = ler_presets_sf2(args.presets_sf2)
        caminho_presets = (os.path.splitext(saida)[0]
                           + '-presets.mid')
        linhas = mapear_midi_presets(
            saida, caminho_presets, auditoria, presets,
            jogo=args.jogo,
            tokens=[t.strip() for t in (args.zona or '').split(',')
                    if t.strip()],
            caminho_sf2=args.presets_sf2)
        auditoria['presets_sf2'] = dict(
            arquivo=os.path.basename(args.presets_sf2),
            jogo=args.jogo, zona=args.zona,
            midi=os.path.basename(caminho_presets),
            decisoes=linhas)
        print('MD2MIDI: presets -> %s (%d decisões)'
              % (caminho_presets, len(linhas)))
    if not args.sem_auditoria:
        caminho_aud = os.path.splitext(saida)[0] + '-auditoria.json'
        with open(caminho_aud, 'w', encoding='utf-8') as f:
            json.dump(auditoria, f, ensure_ascii=False, indent=2)
    if banco_exato is not None:
        caminho_sf2 = args.sf2 or (
            os.path.splitext(saida)[0] + '-exatos.sf2')
        banco_exato.salvar_sf2(caminho_sf2)
        pasta_patches = args.patches or (
            os.path.splitext(saida)[0] + '-patches')
        banco_exato.salvar_patches(pasta_patches)
        caminho_gm = os.path.splitext(saida)[0] + '-gm.mid'
        converter(args.entrada, caminho_gm, titulo=args.titulo,
                  bpm_forcado=args.bpm, compasso_forcado=compasso,
                  unidades_forcadas=args.unidades_por_seminima)
        print('MD2MIDI: SF2 exato -> %s (%d presets, %d drums); '
              'patches .opm -> %s; MIDI GM -> %s'
              % (caminho_sf2, len(banco_exato.presets),
                 len(banco_exato.drums), pasta_patches,
                 caminho_gm))
    print('MD2MIDI: %s -> %s (%d notas, %d trilhas, %.1f BPM)'
          % (args.entrada, saida, auditoria['notas_total'],
             len(auditoria['canais']),
             auditoria['andamento']['bpm']))
    for c in auditoria['canais']:
        print('  %-28s %-14s %s' % (c['canal_origem'], c['funcao'],
                                    c['instrumento']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
