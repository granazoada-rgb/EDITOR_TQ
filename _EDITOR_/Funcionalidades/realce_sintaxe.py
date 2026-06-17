# 📁 _EDITOR_/Funcionalidades/realce_sintaxe.py
"""
📁 _EDITOR_/Funcionalidades/realce_sintaxe.py
Realce de sintaxe Python integrado ao sistema de temas hein.
"""
import re as _re
from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import (
    QSyntaxHighlighter, QTextCharFormat, QColor, QFont
)

class RealceSintaxePython(QSyntaxHighlighter):
    """
    Realce de sintaxe para Python.
    Lê as cores direto do dicionário de tema carregado pelo GerenciadorTema.
    """

    def __init__(self, documento, tema: dict = None):
        super().__init__(documento)
        self._regras = []
        self.aplicar_tema(tema or {})

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    # ⚠️  função grande (104 linhas)
    def aplicar_tema(self, tema: dict):
        """Reconstrói todas as regras com as cores do tema recebido."""
        sintaxe = tema.get("editor", {}).get("sintaxe", {})

        # 💡 fallback_opc = Literal["#e0e0e0"] ← defina os valores válidos
        def cor(chave, fallback="#e0e0e0"):
            valor = sintaxe.get(chave, fallback)
            # Remove canal alpha se vier em formato #RRGGBBAA
            if len(valor) == 9 and valor.startswith("#"):
                valor = valor[:7]

            return QColor(valor)

        self._regras = []

        # --- Palavras-chave Python ---
        fmt_kw = self._criar_formato(cor("palavra_chave"), negrito=True)
        palavras_chave = [
            "False", "None", "True", "and", "as", "assert", "async",
            "await", "break", "class", "continue", "def", "del", "elif",
            "else", "except", "finally", "for", "from", "global", "if",
            "import", "in", "is", "lambda", "nonlocal", "not", "or",
            "pass", "raise", "return", "try", "while", "with", "yield",
        ]
        for palavra in palavras_chave:
            padrao = QRegularExpression(rf"\b{palavra}\b")
            self._regras.append((padrao, fmt_kw))

        # --- Funções embutidas ---
        fmt_fn = self._criar_formato(cor("funcao"))
        builtins = [
            "abs", "all", "any", "bin", "bool", "breakpoint", "bytearray",
            "bytes", "callable", "chr", "classmethod", "compile", "complex",
            "delattr", "dict", "dir", "divmod", "enumerate", "eval", "exec",
            "filter", "float", "format", "frozenset", "getattr", "globals",
            "hasattr", "hash", "help", "hex", "id", "input", "int",
            "isinstance", "issubclass", "iter", "len", "list", "locals",
            "map", "max", "memoryview", "min", "next", "object", "oct",
            "open", "ord", "pow", "print", "property", "range", "repr",
            "reversed", "round", "set", "setattr", "slice", "sorted",
            "staticmethod", "str", "sum", "super", "tuple", "type", "vars",
            "zip",
        ]
        for fn in builtins:
            padrao = QRegularExpression(rf"\b{fn}\b(?=\s*\()")
            self._regras.append((padrao, fmt_fn))

        # --- Definição de funções e classes (nome após def/class) ---
        fmt_def = self._criar_formato(cor("funcao"), negrito=True)
        self._regras.append((
            QRegularExpression(r"\bdef\s+(\w+)"),
            fmt_def, 1  # grupo 1
        ))
        self._regras.append((
            QRegularExpression(r"\bclass\s+(\w+)"),
            self._criar_formato(cor("tipo"), negrito=True), 1
        ))

        # --- Decoradores ---
        fmt_dec = self._criar_formato(cor("atributo"))
        self._regras.append((QRegularExpression(r"@\w+"), fmt_dec))

        # --- Números ---
        fmt_num = self._criar_formato(cor("numero"))
        self._regras.append((
            QRegularExpression(r"\b(0x[\da-fA-F]+|0b[01]+|0o[0-7]+|\d+\.?\d*([eE][+-]?\d+)?)\b"),
            fmt_num
        ))

        # --- Strings simples e duplas (linha única) ---
        fmt_str = self._criar_formato(cor("string", "#ce9178"))
        self._regras.append((QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"'), fmt_str))
        self._regras.append((QRegularExpression(r"'[^'\\]*(\\.[^'\\]*)*'"), fmt_str))

        # --- f-strings ---
        # --- f-strings ---
        fmt_fstr = self._criar_formato(cor("string", "#ce9178"))
        fmt_fstr_var = self._criar_formato(cor("variavel", "#e0e0e0"))
        fmt_fstr_col = self._criar_formato(cor("pontuacao_colchete", "#e5c07b"))

        self._fmt_fstr_var = fmt_fstr_var
        self._fmt_fstr_col = fmt_fstr_col

        self._regras.append((QRegularExpression(r'f"[^"\\]*(\\.[^"\\]*)*"'), fmt_fstr))
        self._regras.append((QRegularExpression(r"f'[^'\\]*(\\.[^'\\]*)*'"), fmt_fstr))
        self._regras.append((QRegularExpression(r'\{[\w.]*\}'), fmt_fstr_var))
        self._regras.append((QRegularExpression(r'[{}]'), fmt_fstr_col))

        # --- Comentários ---
        estilo = sintaxe.get("comentario_estilo", "")
        fmt_com = self._criar_formato(
            cor("comentario"),
            italico=("italic" in estilo)
        )
        self._regras.append((QRegularExpression(r"#[^\n]*"), fmt_com))

        # --- self, cls ---
        fmt_self = self._criar_formato(cor("variavel_especial"), italico=True)
        self._regras.append((QRegularExpression(r"\bself\b"), fmt_self))
        self._regras.append((QRegularExpression(r"\bcls\b"), fmt_self))

        # atributos após ponto
        fmt_attr = self._criar_formato(cor("atributo"))

        self._regras.append((
            QRegularExpression(r"(?<=\.)[A-Za-z_][A-Za-z0-9_]*"),
            fmt_attr
        ))

        # --- Operadores ---
        fmt_op = self._criar_formato(cor("operador"))
        self._regras.append((
            QRegularExpression(r"[+\-*/%=<>!&|^~]+"), fmt_op
        ))

        # --- Pontuação ---
        fmt_pont = self._criar_formato(cor("pontuacao"))
        self._regras.append((
            QRegularExpression(r"[.,:;]"),
            fmt_pont
        ))

        # --- Parênteses ---
        fmt_parentese = self._criar_formato(cor("pontuacao_parentese"))
        self._regras.append((
            QRegularExpression(r"[\(\)]"),
            fmt_parentese
        ))

        # --- Colchetes ---
        fmt_colchete = self._criar_formato(cor("pontuacao_colchete"))
        self._regras.append((
            QRegularExpression(r"[\[\]]"),
            fmt_colchete
        ))

        # --- Chaves ---
        fmt_chave = self._criar_formato(cor("pontuacao_chave"))
        self._regras.append((
            QRegularExpression(r"[\{\}]"),
            fmt_chave
        ))

        # Triple-quotes standalone (docstring/comentário) → cor cinza do tema
        self._formato_string_multilinhas = self._criar_formato(
            cor("docstring", "#555555"), italico=True
        )
        # Triple-quotes dentro de expressão (print, =, etc.) → cor de string normal
        self._formato_triple_string = self._criar_formato(
            cor("string", "#05962B")
        )
        # Força re-highlight de todo documento
        self.rehighlight()

    # ------------------------------------------------------------------
    # Interno
    # ------------------------------------------------------------------

    @staticmethod
    def _criar_formato(cor: QColor, negrito=False, italico=False) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setForeground(cor)
        if negrito:
            fmt.setFontWeight(QFont.Bold)
        if italico:
            fmt.setFontItalic(True)

        return fmt

    def highlightBlock(self, texto: str):
        self.setCurrentBlockState(0)
        inicio_busca = 0
        abertura = QRegularExpression(r'("""|\'\'\')')
        _rangos_ml: list[tuple[int, int, object]] = []  # (inicio, fim, formato)

        estado_anterior = self.previousBlockState()
        if estado_anterior in (1, 2):
            # escolhe o formato do bloco anterior: 1=docstring cinza, 2=string verde
            fmt_cont = self._formato_string_multilinhas if estado_anterior == 1 else self._formato_triple_string
            match_fim = abertura.match(texto, 0)
            if match_fim.hasMatch():
                fim = match_fim.capturedStart() + 3
                _rangos_ml.append((0, fim, fmt_cont))
                inicio_busca = fim
                self.setCurrentBlockState(0)
            else:
                self.setFormat(0, len(texto), fmt_cont)
                self.setCurrentBlockState(estado_anterior)  # mantém o mesmo estado

                return

        while True:
            match = abertura.match(texto, inicio_busca)
            if not match.hasMatch():
                break
            inicio_ab = match.capturedStart()
            delim     = match.captured()

            # contexto: há conteúdo não-branco antes do """ nesta linha?
            texto_antes = texto[:inicio_ab].strip()
            fmt_ml = self._formato_triple_string if texto_antes else self._formato_string_multilinhas
            novo_estado = 2 if texto_antes else 1  # 2=string em expressão, 1=docstring

            match_fim = QRegularExpression(_re.escape(delim)).match(texto, inicio_ab + 3)
            if match_fim.hasMatch():
                fim = match_fim.capturedStart() + 3
                _rangos_ml.append((inicio_ab, fim, fmt_ml))
                inicio_busca = fim
            else:
                _rangos_ml.append((inicio_ab, len(texto), fmt_ml))
                self.setCurrentBlockState(novo_estado)
                break

        # ── Regras simples ────────────────────────────────────────────
        for regra in self._regras:
            if len(regra) == 3:
                expressao, fmt, grupo = regra
            else:
                expressao, fmt = regra
                grupo = 0
            it = expressao.globalMatch(texto)
            while it.hasNext():
                match = it.next()
                inicio = match.capturedStart(grupo)
                tamanho = match.capturedLength(grupo)
                self.setFormat(inicio, tamanho, fmt)

        for ini, fim, fmt in _rangos_ml:
            self.setFormat(ini, fim - ini, fmt)

            trecho = texto[ini:fim]

            for m in _re.finditer(r"\{[^{}]+\}", trecho):
                s = ini + m.start()
                e = ini + m.end()

                self.setFormat(s, e - s, self._fmt_fstr_var)
                self.setFormat(s, 1, self._fmt_fstr_col)
                self.setFormat(e - 1, 1, self._fmt_fstr_col)
