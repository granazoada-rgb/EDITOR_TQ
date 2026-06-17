# 📁 _EDITOR_/Funcionalidades/busca_substituicao.py
"""
📁 _EDITOR_/Funcionalidades/busca_substituicao.py
Painel de busca e substituição integrado ao CodeEditor.
"""
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout,
    QLineEdit, QPushButton, QLabel, QCheckBox, QTextEdit
)
from PySide6.QtCore import Qt, QRegularExpression
from PySide6.QtGui import (
    QTextCursor, QTextDocument,
    QTextCharFormat, QColor
)

class PainelBuscaSubstituicao(QWidget):
    """
    Barra flutuante de busca/substituição.
    Deve ser filho do CodeEditor para ficar sobreposta a ele.

    Atalhos:
        Ctrl+F  → abre busca
        Ctrl+H  → abre busca + substituição
        Esc     → fecha
        Enter / F3 → próximo resultado
        Shift+F3   → resultado anterior
    """

    def __init__(self, editor):
        super().__init__(editor)
        self._editor = editor
        self._destaques: list = []
        self._resultado_atual = -1
        self._resultados: list = []

        self._construir_ui()
        self.hide()

    # ------------------------------------------------------------------
    # Construção da interface
    # ------------------------------------------------------------------

    # ⚠️  função grande (103 linhas)
    def _construir_ui(self):
        self.setObjectName("painel_busca")
        self.setStyleSheet("""
            #painel_busca {
                background-color: #1a1a2e;
                border: 1px solid #4a90d9;
                border-radius: 6px;
            }
            QLineEdit {
                background-color: #0d0d0d;
                color: #e0e0e0;
                border: 1px solid #333;
                border-radius: 3px;
                padding: 4px 8px;
                font-size: 13px;
                min-width: 200px;
            }
            QLineEdit:focus { border-color: #4a90d9; }
            QPushButton {
                background-color: #2a2a2a;
                color: #e0e0e0;
                border: 1px solid #333;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #3a3a3a; }
            QLabel { color: #888; font-size: 12px; }
            QCheckBox { color: #888; font-size: 12px; }
        """)

        layout_principal = QVBoxLayout(self)
        layout_principal.setContentsMargins(8, 6, 8, 6)
        layout_principal.setSpacing(4)

        # ── Linha de busca ──
        linha_busca = QHBoxLayout()
        linha_busca.setSpacing(4)

        self._campo_busca = QLineEdit()
        self._campo_busca.setPlaceholderText("Buscar...")
        self._campo_busca.textChanged.connect(self._buscar)
        self._campo_busca.returnPressed.connect(self._proximo)

        self._label_resultado = QLabel("0/0")

        btn_anterior = QPushButton("▲")
        btn_anterior.setFixedWidth(30)
        btn_anterior.setToolTip("Resultado anterior (Shift+F3)")
        btn_anterior.clicked.connect(self._anterior)

        btn_proximo = QPushButton("▼")
        btn_proximo.setFixedWidth(30)
        btn_proximo.setToolTip("Próximo resultado (F3)")
        btn_proximo.clicked.connect(self._proximo)

        self._chk_maiuscula = QCheckBox("Aa")
        self._chk_maiuscula.setToolTip("Diferenciar maiúsculas")
        self._chk_maiuscula.stateChanged.connect(self._buscar)

        self._chk_regex = QCheckBox(".*")
        self._chk_regex.setToolTip("Usar expressão regular")
        self._chk_regex.stateChanged.connect(self._buscar)

        btn_fechar = QPushButton("✕")
        btn_fechar.setFixedWidth(28)
        btn_fechar.setToolTip("Fechar (Esc)")
        btn_fechar.clicked.connect(self.fechar)

        linha_busca.addWidget(self._campo_busca)
        linha_busca.addWidget(self._label_resultado)
        linha_busca.addWidget(btn_anterior)
        linha_busca.addWidget(btn_proximo)
        linha_busca.addWidget(self._chk_maiuscula)
        linha_busca.addWidget(self._chk_regex)
        linha_busca.addStretch()
        linha_busca.addWidget(btn_fechar)

        layout_principal.addLayout(linha_busca)

        # ── Linha de substituição ──
        self._widget_substituicao = QWidget()
        linha_sub = QHBoxLayout(self._widget_substituicao)
        linha_sub.setContentsMargins(0, 0, 0, 0)
        linha_sub.setSpacing(4)

        self._campo_substituicao = QLineEdit()
        self._campo_substituicao.setPlaceholderText("Substituir por...")

        btn_substituir = QPushButton("Substituir")
        btn_substituir.clicked.connect(self._substituir)

        btn_substituir_tudo = QPushButton("Substituir tudo")
        btn_substituir_tudo.clicked.connect(self._substituir_tudo)

        linha_sub.addWidget(self._campo_substituicao)
        linha_sub.addWidget(btn_substituir)
        linha_sub.addWidget(btn_substituir_tudo)

        layout_principal.addWidget(self._widget_substituicao)
        self._widget_substituicao.hide()

        self.adjustSize()

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def abrir_busca(self):
        self._widget_substituicao.hide()
        self.show()
        self._reposicionar()
        self._campo_busca.setFocus()
        self._campo_busca.selectAll()

    def abrir_substituicao(self):
        self._widget_substituicao.show()
        self.show()
        self._reposicionar()
        self.adjustSize()
        self._campo_busca.setFocus()
        self._campo_busca.selectAll()

    def fechar(self):
        self._limpar_destaques()
        self.hide()
        self._editor.setFocus()

    # ------------------------------------------------------------------
    # Busca interna
    # ------------------------------------------------------------------

    # ⚠️  função grande (63 linhas)
    def _buscar(self):
        texto = self._campo_busca.text()
        self._limpar_destaques()
        self._resultados = []
        self._resultado_atual = -1

        if not texto:
            self._label_resultado.setText("0/0")

            return

        # Opções de busca
        flags = QTextDocument.FindFlags()
        if self._chk_maiuscula.isChecked():
            flags |= QTextDocument.FindCaseSensitively

        documento = self._editor.document()
        cursor = QTextDocument.FindFlags()

        # Formato de destaque
        fmt_normal = QTextCharFormat()
        fmt_normal.setBackground(QColor("#4a90d966"))  # azul translúcido

        fmt_ativo = QTextCharFormat()
        fmt_ativo.setBackground(QColor("#e09a4466"))  # laranja translúcido

        cursor_busca = QTextCursor(documento)

        if self._chk_regex.isChecked():
            expressao = QRegularExpression(texto)
            if not self._chk_maiuscula.isChecked():
                expressao.setPatternOptions(
                    QRegularExpression.CaseInsensitiveOption
                )
            while True:
                cursor_busca = documento.find(expressao, cursor_busca)
                if cursor_busca.isNull():
                    break
                self._resultados.append(QTextCursor(cursor_busca))
        else:
            while True:
                cursor_busca = documento.find(texto, cursor_busca, flags)
                if cursor_busca.isNull():
                    break
                self._resultados.append(QTextCursor(cursor_busca))

        # Aplica destaques
        seleções = []
        for cur in self._resultados:
            sel = QTextEdit.ExtraSelection()
            sel.cursor = cur
            sel.format = fmt_normal
            seleções.append(sel)

        self._editor.setExtraSelections(seleções)
        self._destaques = seleções

        total = len(self._resultados)
        self._label_resultado.setText(f"0/{total}" if total else "Não encontrado")

        if total:
            self._resultado_atual = 0
            self._ir_para_resultado(0)

    def _proximo(self):
        if not self._resultados:

            return

        self._resultado_atual = (self._resultado_atual + 1) % len(self._resultados)
        self._ir_para_resultado(self._resultado_atual)

    def _anterior(self):
        if not self._resultados:

            return

        self._resultado_atual = (self._resultado_atual - 1) % len(self._resultados)
        self._ir_para_resultado(self._resultado_atual)

    def _ir_para_resultado(self, indice: int):
        if not self._resultados:

            return

        cursor = self._resultados[indice]
        self._editor.setTextCursor(cursor)
        self._editor.ensureCursorVisible()

        total = len(self._resultados)
        self._label_resultado.setText(f"{indice + 1}/{total}")

    def _limpar_destaques(self):
        self._editor.setExtraSelections([])
        self._destaques = []

    # ------------------------------------------------------------------
    # Substituição
    # ------------------------------------------------------------------

    def _substituir(self):
        if not self._resultados or self._resultado_atual < 0:

            return

        novo = self._campo_substituicao.text()
        cursor = self._resultados[self._resultado_atual]
        cursor.insertText(novo)
        self._buscar()

    def _substituir_tudo(self):
        if not self._resultados:

            return

        novo = self._campo_substituicao.text()
        # Substitui de trás pra frente para preservar posições
        for cursor in reversed(self._resultados):
            cursor.insertText(novo)

        self._buscar()

    # ------------------------------------------------------------------
    # Reposicionamento
    # ------------------------------------------------------------------

    def _reposicionar(self):
        """Posiciona o painel no canto superior direito, sem sobrepor o outline."""
        margem = 10
        largura = self.sizeHint().width()
        outline_w = self._editor._outline.width() if hasattr(self._editor, '_outline') else 0
        x = self._editor.width() - outline_w - largura - margem
        self.move(x, margem)
        self.adjustSize()
