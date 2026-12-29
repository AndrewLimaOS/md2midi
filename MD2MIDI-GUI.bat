@echo off
rem MD2MIDI GUI (Qt/PySide6) - Windows
where pyw >nul 2>nul
if %errorlevel%==0 (start "" pyw "%~dp0md2midi_gui.py" %*) else (start "" pythonw "%~dp0md2midi_gui.py" %*)
