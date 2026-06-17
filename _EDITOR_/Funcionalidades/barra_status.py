# 📁 _EDITOR_/Funcionalidades/barra_status.py
"""
📁 _PAINEL_INFERIOR_/barra_status.py
Barra de status inteligente — mostra linha/coluna, encoding,
tipo do arquivo, tamanho do arquivo e modo de indentação.
Atualiza em tempo real conforme o editor muda.
"""
import os
from _LOG_.log import log
from PySide6.QtWidgets import QStatusBar, QLabel, QWidget, QHBoxLayout, QFrame

class BarraStatusInteligente(QStatusBar):
    """
    Barra de status completa para a IDE hein.
    Substitui o statusBar() padrão do QMainWindow.

    Informações exibidas (da esquerda para direita):
        [mensagem geral]  ...  [Ln X, Col Y] [encoding] [tipo] [tamanho] [indentação]
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizeGripEnabled(True)
        self._editor_atual = None
        self._construir_ui()

    # ------------------------------------------------------------------
    # Construção
    # ------------------------------------------------------------------

    # ⚠️  função grande (86 linhas)
    def _construir_ui(self):
        self.setStyleSheet("""
            QStatusBar {
                background-color: #0d0d0d;
                color: #555;
                border-top: 1px solid #1a1a1a;
                font-family: 'Consolas';
                font-size: 12px;
            }
            QStatusBar::item {
                border: none;
            }
        """)

        estilo_label = """
            QLabel {
                color: #666;
                padding: 0 10px;
                font-size: 12px;
                font-family: 'Consolas';
            }
            QLabel:hover {
                color: #4a90d9;
            }
        """

        estilo_separador = """
            QFrame {
                color: #222;
                background-color: #222;
            }
        """

        # Widgets do lado direito (ordem: direita → esquerda)
        self._label_indentacao = QLabel("Espaços: 4")
        self._label_indentacao.setStyleSheet(estilo_label)
        self._label_indentacao.setToolTip("Tipo e tamanho de indentação")

        self._label_tipo = QLabel("Python")
        self._label_tipo.setStyleSheet(estilo_label)
        self._label_tipo.setToolTip("Tipo do arquivo")

        self._label_encoding = QLabel("UTF-8")
        self._label_encoding.setStyleSheet(estilo_label)
        self._label_encoding.setToolTip("Encoding do arquivo")

        self._label_tamanho = QLabel("")
        self._label_tamanho.setStyleSheet(estilo_label)
        self._label_tamanho.setToolTip("Tamanho do arquivo")

        self._label_posicao = QLabel("Ln 1, Col 1")
        self._label_posicao.setStyleSheet("""
            QLabel {
                color: #4a90d9;
                padding: 0 10px;
                font-size: 12px;
                font-family: 'Consolas';
                font-weight: bold;
            }
        """)
        self._label_posicao.setToolTip("Linha e coluna do cursor")

        self._label_selecao = QLabel("")
        self._label_selecao.setStyleSheet(estilo_label)
        self._label_selecao.setToolTip("Caracteres selecionados")

        def separador():
            s = QFrame()
            s.setFrameShape(QFrame.VLine)
            s.setStyleSheet(estilo_separador)
            s.setFixedWidth(1)

            return s

        # Adiciona na barra (addPermanentWidget = lado direito)
        self.addPermanentWidget(self._label_selecao)
        self.addPermanentWidget(separador())
        self.addPermanentWidget(self._label_posicao)
        self.addPermanentWidget(separador())
        self.addPermanentWidget(self._label_encoding)
        self.addPermanentWidget(separador())
        self.addPermanentWidget(self._label_tipo)
        self.addPermanentWidget(separador())
        self.addPermanentWidget(self._label_tamanho)
        self.addPermanentWidget(separador())
        self.addPermanentWidget(self._label_indentacao)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def conectar_editor(self, editor):
        """Conecta a barra ao editor ativo."""
        if self._editor_atual:
            try:
                self._editor_atual.cursorPositionChanged.disconnect(self._atualizar_posicao)
                self._editor_atual.textChanged.disconnect(self._atualizar_tamanho)
                self._editor_atual.selectionChanged.disconnect(self._atualizar_selecao)
            except RuntimeError:
                pass

        self._editor_atual = editor

        if editor:
            editor.cursorPositionChanged.connect(self._atualizar_posicao)
            editor.textChanged.connect(self._atualizar_tamanho)
            editor.selectionChanged.connect(self._atualizar_selecao)
            self._atualizar_tudo(editor)
        else:
            self._resetar()

    # ⚠️  função grande (74 linhas)
    def atualizar_arquivo(self, caminho: str):
        """Chamado quando um arquivo é aberto ou salvo."""
        if not caminho:
            self._label_tipo.setText("Sem título")
            self._label_encoding.setText("UTF-8")
            self._label_tamanho.setText("")

            return

        # Tipo do arquivo
        ext = os.path.splitext(caminho)[1].lower()
        mapa_tipo = {
            ".py":    "Python",
            ".js":    "JavaScript",
            ".ts":    "TypeScript",
            ".html":  "HTML",
            ".css":   "CSS",
            ".json":  "JSON",
            ".md":    "Markdown",
            ".txt":   "Texto",
            ".sh":    "Shell",
            ".bat":   "Batch",
            ".yaml":  "YAML",
            ".yml":   "YAML",
            ".toml":  "TOML",
            ".ini":   "INI",
            ".cfg":   "Config",
            ".xml":   "XML",
            ".sql":   "SQL",
            ".rs":    "Rust",
            ".go":    "Go",
            ".cpp":   "C++",
            ".c":     "C",
            ".h":     "Header",
            ".java":  "Java",
            ".kt":    "Kotlin",
            ".rb":    "Ruby",
            ".php":   "PHP",
            ".cs":    "C#",
        }
        tipo = mapa_tipo.get(ext, ext.lstrip(".").upper() if ext else "Texto")
        self._label_tipo.setText(tipo)

        # Tamanho
        try:
            tamanho = os.path.getsize(caminho)
            if tamanho < 1024:
                self._label_tamanho.setText(f"{tamanho} B")
            elif tamanho < 1024 * 1024:
                self._label_tamanho.setText(f"{tamanho / 1024:.1f} KB")
            else:
                self._label_tamanho.setText(f"{tamanho / (1024*1024):.1f} MB")
        except OSError:
            self._label_tamanho.setText("")

        # Encoding (detecta BOM)
        try:
            with open(caminho, "rb") as f:
                inicio = f.read(4)
            if inicio.startswith(b"\xff\xfe\x00\x00"):
                enc = "UTF-32 LE"
            elif inicio.startswith(b"\x00\x00\xfe\xff"):
                enc = "UTF-32 BE"
            elif inicio.startswith(b"\xff\xfe"):
                enc = "UTF-16 LE"
            elif inicio.startswith(b"\xfe\xff"):
                enc = "UTF-16 BE"
            elif inicio.startswith(b"\xef\xbb\xbf"):
                enc = "UTF-8 BOM"
            else:
                enc = "UTF-8"
            self._label_encoding.setText(enc)
        except OSError:
            self._label_encoding.setText("UTF-8")

    # ------------------------------------------------------------------
    # Atualizações internas
    # ------------------------------------------------------------------

    def _atualizar_tudo(self, editor):
        self._atualizar_posicao()
        self._atualizar_tamanho()
        self._atualizar_selecao()
        self._atualizar_indentacao(editor)
        if editor.file_path:
            self.atualizar_arquivo(editor.file_path)

    def _atualizar_posicao(self):
        if not self._editor_atual:

            return

        cursor = self._editor_atual.textCursor()
        linha = cursor.blockNumber() + 1
        coluna = cursor.positionInBlock() + 1
        self._label_posicao.setText(f"Ln {linha}, Col {coluna}")

    def _atualizar_tamanho(self):
        if not self._editor_atual:

            return

        # characterCount() é O(1) — evita alocar o arquivo inteiro a cada tecla
        tamanho = max(0, self._editor_atual.document().characterCount() - 1)
        if tamanho < 1024:
            self._label_tamanho.setText(f"{tamanho} B")
        else:
            self._label_tamanho.setText(f"{tamanho / 1024:.1f} KB")

    def _atualizar_selecao(self):
        if not self._editor_atual:
            self._label_selecao.setText("")

            return

        cursor = self._editor_atual.textCursor()
        if cursor.hasSelection():
            selecionado = cursor.selectedText()
            chars = len(selecionado)
            linhas = selecionado.count("\u2029") + 1  # Qt usa \u2029 para quebra
            if linhas > 1:
                self._label_selecao.setText(f"({linhas} linhas, {chars} chars)")
            else:
                self._label_selecao.setText(f"({chars} chars)")
        else:
            self._label_selecao.setText("")

    def _atualizar_indentacao(self, editor):
        """Detecta se o arquivo usa tabs ou espaços."""
        codigo = editor.toPlainText()
        tabs = sum(1 for linha in codigo.splitlines() if linha.startswith("\t"))
        espacos = sum(1 for linha in codigo.splitlines() if linha.startswith("    "))
        if tabs > espacos:
            self._label_indentacao.setText("Tabs")
        else:
            self._label_indentacao.setText("Espaços: 4")

    def _resetar(self):
        self._label_posicao.setText("Ln 1, Col 1")
        self._label_encoding.setText("UTF-8")
        self._label_tipo.setText("—")
        self._label_tamanho.setText("")
        self._label_selecao.setText("")
        self._label_indentacao.setText("Espaços: 4")
