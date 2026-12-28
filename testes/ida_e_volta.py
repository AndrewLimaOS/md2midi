#!/usr/bin/env python3
"""Métricas de ida e volta MID2MD <-> MD2MIDI.

Compara um MIDI original com o MIDI recuperado pelo MD2MIDI a
partir do arranjo Mega Drive (.fur/.vgz/.bin): melodia, baixo e
bateria por tipo, com precisão/recall de (onset em semicolcheia,
pitch). Uso interno de teste; não faz parte do programa.
"""
import json
import struct
import sys
from collections import Counter, defaultdict


def ler_midi(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'MThd'
    _fmt, ntr, ppq = struct.unpack_from('>HHH', data, 8)
    pos = 14
    notas = []
    bpm = None
    for _ in range(ntr):
        assert data[pos:pos + 4] == b'MTrk'
        tam = struct.unpack_from('>I', data, pos + 4)[0]
        corpo = data[pos + 8:pos + 8 + tam]
        pos += 8 + tam
        tick = 0
        i = 0
        status = 0
        abertas = {}
        while i < len(corpo):
            delta = 0
            while True:
                b = corpo[i]; i += 1
                delta = (delta << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            tick += delta
            if corpo[i] & 0x80:
                status = corpo[i]; i += 1
            if status == 0xFF:
                tipo = corpo[i]; i += 1
                tam_m = 0
                while True:
                    b = corpo[i]; i += 1
                    tam_m = (tam_m << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                if tipo == 0x51:
                    micros = int.from_bytes(corpo[i:i + 3], 'big')
                    bpm = 60_000_000 / micros
                i += tam_m
            elif status in (0xF0, 0xF7):
                tam_m = 0
                while True:
                    b = corpo[i]; i += 1
                    tam_m = (tam_m << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                i += tam_m
            else:
                hi = status & 0xF0
                ch = status & 15
                n_bytes = 1 if hi in (0xC0, 0xD0) else 2
                d = corpo[i:i + n_bytes]
                i += n_bytes
                if hi == 0x90 and d[1] > 0:
                    abertas[(ch, d[0])] = tick
                elif hi in (0x80, 0x90):
                    ini = abertas.pop((ch, d[0]), tick)
                    notas.append(dict(canal=ch, pitch=d[0],
                                      ini=ini / ppq,
                                      fim=tick / ppq))
    return notas, bpm


def chave(n):
    return (round(n['ini'] * 4), n['pitch'])


def pr(original, recuperado):
    a = Counter(map(chave, original))
    b = Counter(map(chave, recuperado))
    acertos = sum((a & b).values())
    return dict(original=sum(a.values()),
                recuperado=sum(b.values()), acertos=acertos,
                precisao=round(acertos / max(1, sum(b.values())), 3),
                recall=round(acertos / max(1, sum(a.values())), 3))


def comparar(original_path, recuperado_path, canais_orig):
    """canais_orig: dict função -> lista de canais MIDI originais
    (melodia/baixo); bateria é sempre o canal 10."""
    orig, bpm_o = ler_midi(original_path)
    rec, bpm_r = ler_midi(recuperado_path)
    # funções no recuperado vêm da auditoria ao lado
    aud_path = recuperado_path.replace('.mid', '-auditoria.json')
    aud = json.load(open(aud_path))
    funcao_por_canal = {}
    for c in aud['canais']:
        funcao_por_canal.setdefault(c['canal_midi'] - 1,
                                    []).append(c['funcao'])
    resultado = {'bpm_original': bpm_o, 'bpm_recuperado': bpm_r}
    for funcao, canais in canais_orig.items():
        o = [n for n in orig if n['canal'] in canais]
        r = [n for n in rec
             if funcao in funcao_por_canal.get(n['canal'], [])]
        resultado[funcao] = pr(o, r)
    # bateria por tipo GM
    o = [n for n in orig if n['canal'] == 9]
    r = [n for n in rec if n['canal'] == 9]
    resultado['bateria_total'] = pr(o, r)
    for nome, pitches in (('kick', {35, 36}), ('snare', {38, 40}),
                          ('hat', {42, 44, 46}),
                          ('tom', {41, 43, 45, 47, 48, 50})):
        oo = [dict(n, pitch=0) for n in o if n['pitch'] in pitches]
        rr = [dict(n, pitch=0) for n in r if n['pitch'] in pitches]
        if oo or rr:
            resultado['bateria_' + nome] = pr(oo, rr)
    # melódicas todas (sem bateria)
    resultado['melodicas'] = pr(
        [n for n in orig if n['canal'] != 9],
        [n for n in rec if n['canal'] != 9])
    return resultado


if __name__ == '__main__':
    print(json.dumps(comparar(sys.argv[1], sys.argv[2],
                              {'melodia': [0], 'baixo': [2]}),
                     ensure_ascii=False, indent=2))
