# 📁 _EDITOR_/Funcionalidades/realce_sintaxe_json.py
"""
Realce de sintaxe para arquivos JSON.
Chaves (property names) → cor de chave_json.
Valores string → cor de string.
"""
from PySide6.QtCore import QRegularExpression
from PySide6.QtGui  import QSyntaxHighlighter, QTextCharFormat, QColor, QFont

class RealceSintaxeJSON(QSyntaxHighlighter):
    def __init__(self, documento, tema: dict = None):
        super().__init__(documento)
        self._regras: list = []
        self.aplicar_tema(tema or {})

    def aplicar_tema(self, tema: dict):
        sintaxe = tema.get("editor", {}).get("sintaxe", {})

        def cor(chave, fallback="#e0e0e0") -> QColor:
            valor = sintaxe.get(chave, fallback)
            if isinstance(valor, str) and len(valor) == 9 and valor.startswith("#"):
                valor = valor[:7]

            return QColor(valor)

        def fmt(qcor, negrito=False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(qcor)
            if negrito:
                f.setFontWeight(QFont.Bold)

            return f

        self._regras = []

        # 1. Todas as strings → verde
        self._regras.append((
            QRegularExpression(r'"([^"\\]*(\\.[^"\\]*)*)"'),
            fmt(cor("string", "#05962B")), 0
        ))

        # 2. Chaves JSON (antes do :) → laranja, sobrescreve regra 1
        self._regras.append((
            QRegularExpression(r'"([^"\\]*(\\.[^"\\]*)*)"(?=\s*:)'),
            fmt(cor("chave_json", "#CE9178"), negrito=True), 0
        ))

        # 3. Números
        self._regras.append((
            QRegularExpression(r':\s*(-?\d+\.?\d*(?:[eE][+-]?\d+)?)'),
            fmt(cor("numero", "#0057FF")), 1
        ))

        # 4. Booleanos e null
        self._regras.append((
            QRegularExpression(r'\b(true|false|null)\b'),
            fmt(cor("palavra_chave", "#B86A12")), 0
        ))

        # 5. Pontuação { } [ ] , :
        self._regras.append((
            QRegularExpression(r'[{}\[\],:]'),
            fmt(cor("pontuacao", "#abb2bf")), 0
        ))

        self.rehighlight()

    def highlightBlock(self, texto: str):
        for regra in self._regras:
            expressao, fmto, grupo = regra
            it = expressao.globalMatch(texto)
            while it.hasNext():
                match = it.next()
                inicio  = match.capturedStart(grupo)
                tamanho = match.capturedLength(grupo)
                if inicio >= 0 and tamanho > 0:
                    self.setFormat(inicio, tamanho, fmto)
