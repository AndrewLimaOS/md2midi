#!/bin/sh
# MD2MIDI - arraste um .fur/.vgm/.vgz/.bin SMPS para este arquivo
exec python3 "$(dirname "$0")/md2midi.py" "$@"
