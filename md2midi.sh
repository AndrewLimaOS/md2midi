#!/bin/sh
exec python3 "$(dirname "$0")/md2midi.py" "$@"
