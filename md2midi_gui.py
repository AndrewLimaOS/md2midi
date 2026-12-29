#!/usr/bin/env python3
"""MD2MIDI GUI (Qt/PySide6) — Windows, Linux e macOS.

Arraste um arquivo de música de Mega Drive (.fur/.vgm/.vgz/.bin SMPS/
.asm SMPS2ASM/.s), escolha instrumentos exatos ou SoundFont de presets
nomeados e converta sem terminal. A conversão roda o próprio
md2midi.py em processo separado (QProcess), então o log é o mesmo da
CLI e a auditoria fica ao lado da saída.

Uso:  python md2midi_gui.py [arquivo]
Requer: pip install PySide6   (a CLI continua só com a stdlib)
"""
import os
import sys

if '--cli' in sys.argv:  # executável congelado (PyInstaller) reusado como CLI
    sys.argv.remove('--cli')
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import md2midi
    sys.exit(md2midi.main(sys.argv[1:]))

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog,
                               QFormLayout, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QMainWindow,
                               QMessageBox, QPushButton, QPlainTextEdit,
                               QVBoxLayout, QWidget)

AQUI = os.path.dirname(os.path.abspath(__file__))
EXTS = ('.fur', '.vgm', '.vgz', '.bin', '.asm', '.s')


class Janela(QMainWindow):
    def __init__(self, arquivos=()):
        super().__init__()
        self.setWindowTitle('MD2MIDI — Mega Drive para MIDI')
        self.resize(760, 640)
        self.setAcceptDrops(True)
        self.proc = None
        self.saida_dir = ''

        central = QWidget()
        lay = QVBoxLayout(central)

        lay.addWidget(QLabel('Arraste arquivos .fur/.vgm/.vgz/.bin/.asm/.s '
                             'para cá, ou adicione:'))
        self.lista = QListWidget()
        lay.addWidget(self.lista)
        botoes = QHBoxLayout()
        for texto, fn in (('Adicionar arquivos…', self.adicionar),
                          ('Remover selecionado', self.remover),
                          ('Limpar', self.lista.clear)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            botoes.addWidget(b)
        lay.addLayout(botoes)

        opcoes = QGroupBox('Opções')
        form = QFormLayout(opcoes)
        self.exatos = QCheckBox(
            'Instrumentos exatos (SF2 com os patches FM originais + MIDI GM)')
        form.addRow('', self.exatos)
        self.soundfont = self._campo_arquivo(
            form, 'SoundFont de presets nomeados (opcional):',
            'SoundFont (*.sf2)')
        self.jogo = QLineEdit()
        self.jogo.setPlaceholderText('ex.: S1, S2')
        form.addRow('Jogo (preset nomeado):', self.jogo)
        self.zona = QLineEdit()
        self.zona.setPlaceholderText('ex.: GHZ')
        form.addRow('Zona/fase (preset nomeado):', self.zona)
        self.titulo = QLineEdit()
        form.addRow('Título (opcional):', self.titulo)
        self.saida_edit = self._campo_arquivo(form, 'Pasta de saída:', '',
                                              pasta=True)
        lay.addWidget(opcoes)

        acoes = QHBoxLayout()
        self.converter = QPushButton('Converter')
        self.converter.clicked.connect(self.rodar)
        acoes.addWidget(self.converter)
        self.abrir = QPushButton('Abrir pasta de saída')
        self.abrir.setEnabled(False)
        self.abrir.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(self.saida_dir)))
        acoes.addWidget(self.abrir)
        lay.addLayout(acoes)

        self.log = QPlainTextEdit(readOnly=True)
        lay.addWidget(self.log)
        self.setCentralWidget(central)
        for a in arquivos:
            self._por(a)

    def _campo_arquivo(self, form, rotulo, filtro, pasta=False):
        edit = QLineEdit()
        linha = QHBoxLayout()
        linha.addWidget(edit)
        b = QPushButton('…')
        def escolher():
            if pasta:
                caminho = QFileDialog.getExistingDirectory(self, rotulo)
            else:
                caminho, _ = QFileDialog.getOpenFileName(self, rotulo, '',
                                                         filtro)
            if caminho:
                edit.setText(caminho)
        b.clicked.connect(escolher)
        linha.addWidget(b)
        form.addRow(rotulo, linha)
        return edit

    def _por(self, caminho):
        if caminho.lower().endswith(EXTS) and \
                not self.lista.findItems(caminho, Qt.MatchFlag.MatchExactly):
            self.lista.addItem(caminho)

    def adicionar(self):
        caminhos, _ = QFileDialog.getOpenFileNames(
            self, 'Arquivos de entrada', '',
            'Mega Drive (*.fur *.vgm *.vgz *.bin *.asm *.s)')
        for c in caminhos:
            self._por(c)

    def remover(self):
        for item in self.lista.selectedItems():
            self.lista.takeItem(self.lista.row(item))

    def dragEnterEvent(self, evento):
        if evento.mimeData().hasUrls():
            evento.acceptProposedAction()

    def dropEvent(self, evento):
        for url in evento.mimeData().urls():
            self._por(url.toLocalFile())

    def comandos(self):
        """Uma conversão por arquivo da lista."""
        entradas = [self.lista.item(i).text()
                    for i in range(self.lista.count())]
        if not entradas:
            return None
        pasta = self.saida_edit.text().strip()
        self.saida_dir = pasta or os.path.dirname(entradas[0])
        comandos = []
        for entrada in entradas:
            nome = os.path.splitext(os.path.basename(entrada))[0]
            args = [entrada]
            if pasta:
                args += ['-o', os.path.join(pasta, nome + '-md2midi.mid')]
            if self.exatos.isChecked():
                args.append('--instrumentos-exatos')
            if self.soundfont.text().strip():
                args += ['--soundfont', self.soundfont.text().strip()]
            if self.jogo.text().strip():
                args += ['--jogo', self.jogo.text().strip()]
            if self.zona.text().strip():
                args += ['--zona', self.zona.text().strip()]
            if self.titulo.text().strip():
                args += ['--titulo', self.titulo.text().strip()]
            comandos.append(args)
        return comandos

    def rodar(self):
        self.fila = self.comandos()
        if self.fila is None:
            QMessageBox.warning(self, 'MD2MIDI',
                                'Adicione ao menos um arquivo.')
            return
        if self.saida_dir:
            os.makedirs(self.saida_dir, exist_ok=True)
        self.log.clear()
        self.converter.setEnabled(False)
        self.abrir.setEnabled(False)
        self._proximo()

    def _proximo(self):
        if not self.fila:
            self.converter.setEnabled(True)
            self.log.appendPlainText(f'\nPronto. Saída: {self.saida_dir}')
            self.abrir.setEnabled(os.path.isdir(self.saida_dir))
            return
        args = self.fila.pop(0)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(
            QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._ler_log)
        self.proc.finished.connect(lambda *_: self._proximo())
        if getattr(sys, 'frozen', False):
            programa, prefixo = sys.executable, ['--cli']
        else:
            programa = sys.executable
            prefixo = [os.path.join(AQUI, 'md2midi.py')]
        self.log.appendPlainText('$ ' + ' '.join([programa] + prefixo + args))
        self.proc.start(programa, prefixo + args)

    def _ler_log(self):
        dados = bytes(self.proc.readAllStandardOutput()).decode(
            'utf-8', 'replace')
        self.log.insertPlainText(dados)
        self.log.verticalScrollBar().setValue(
            self.log.verticalScrollBar().maximum())


def main(argv=None):
    app = QApplication(sys.argv if argv is None else argv)
    janela = Janela([a for a in app.arguments()[1:] if os.path.isfile(a)])
    janela.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
