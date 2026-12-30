# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller da GUI Qt do MD2MIDI (Windows/Linux/macOS, sem console).
Uso: pip install pyinstaller -r requirements-gui.txt  # PySide6<6.10: base de CPU antiga, sem AVX && pyinstaller packaging/md2midi-gui.spec
Gera dist/MD2MIDI-GUI (.exe no Windows). O mesmo executável roda a CLI
com --cli, que é como a GUI converte em processo separado.
"""
import os
raiz = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(raiz, 'md2midi_gui.py')], pathex=[raiz],
             binaries=[], datas=[], hiddenimports=['md2midi'],
             hookspath=[], runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
          name=os.environ.get('MD2MIDI_GUI_NAME', 'MD2MIDI-GUI'),
          debug=False, bootloader_ignore_signals=False, strip=False,
          upx=False, console=False, disable_windowed_traceback=False,
          argv_emulation=False, target_arch=None,
          codesign_identity=None, entitlements_file=None)
