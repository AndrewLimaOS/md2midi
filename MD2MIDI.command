#!/bin/sh
# MD2MIDI - arraste um .fur/.vgm/.vgz/.bin SMPS/.asm SMPS2ASM para este arquivo
exec python3 "$(dirname "$0")/md2midi.py" "$@"
