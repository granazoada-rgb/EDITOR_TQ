# 📁 _EDITOR_/Funcionalidades/multiplos_cursores.py
"""
📁 _EDITOR_/Funcionalidades/multiplos_cursores.py
Múltiplos cursores reais — Alt+Click adiciona cursores extras.
Cada cursor recebe o texto digitado simultaneamente.
Esc cancela todos os cursores extras.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor, QTextCharFormat, QColor, QKeySequence
from PySide6.QtWidgets import QTextEdit

class GerenciadorMultiplosCursores:
    """
    Gerencia múltiplos cursores no CodeEditor.

    Instanciar dentro do CodeEditor:
        self._multi_cursor = GerenciadorMultiplosCursores(self)

    Chamar nos eventos:
        mousePressEvent  → self._multi_cursor.ao_click(event)
        keyPressEvent    → self._multi_cursor.ao_tecla(event) antes do super()
    """

    def __init__(self, editor):
        self._editor = editor
        self._cursores_extras: list[QTextCursor] = []
        self._ativo = False

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def esta_ativo(self) -> bool:

        return self._ativo and bool(self._cursores_extras)

    def cancelar(self):
        """Esc — remove todos os cursores extras."""
        self._cursores_extras.clear()
        self._ativo = False
        self._atualizar_destaques()

    def ao_click(self, event) -> bool:
        """
        Alt+Click → adiciona cursor na posição clicada.
        Retorna True se o evento foi consumido.
        """
        if event.button() == Qt.LeftButton and event.modifiers() == Qt.AltModifier:
            cursor = self._editor.cursorForPosition(event.pos())
            # Evita duplicar cursor na mesma posição
            pos = cursor.position()
            for c in self._cursores_extras:
                if c.position() == pos:

                    return True

            novo = QTextCursor(cursor)
            self._cursores_extras.append(novo)
            self._ativo = True
            self._atualizar_destaques()

            return True

        return False

    # ⚠️  função grande (54 linhas)
    def ao_tecla(self, event) -> bool:
        """
        Processa tecla para todos os cursores extras.
        Retorna True se o evento foi consumido (há cursores ativos).
        """
        if not self.esta_ativo():

            return False

        key = event.key()
        texto = event.text()

        # Esc cancela
        if key == Qt.Key_Escape:
            self.cancelar()

            return True

        novos_cursores = []
        doc = self._editor.document()

        # Agrupa edições em um único bloco desfazível
        cursor_principal = self._editor.textCursor()
        cursor_principal.beginEditBlock()

        for cursor in self._cursores_extras:
            # Refresca cursor (posição pode ter mudado após edições anteriores)
            c = QTextCursor(doc)
            c.setPosition(cursor.position())

            if key == Qt.Key_Backspace:
                if not c.atStart():
                    c.deletePreviousChar()
            elif key == Qt.Key_Delete:
                if not c.atEnd():
                    c.deleteChar()
            elif key in (Qt.Key_Return, Qt.Key_Enter):
                c.insertText("\n")
            elif key == Qt.Key_Tab:
                c.insertText("    ")
            elif texto and texto.isprintable():
                c.insertText(texto)
            else:
                novos_cursores.append(cursor)
                continue

            novos_cursores.append(c)

        cursor_principal.endEditBlock()

        self._cursores_extras = novos_cursores
        self._atualizar_destaques()

        return False  # Deixa o editor principal também processar a tecla

    # ------------------------------------------------------------------
    # Visual — marcas nos cursores extras
    # ------------------------------------------------------------------

    def _atualizar_destaques(self):
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#4a90d9"))
        fmt.setForeground(QColor("#ffffff"))

        selecoes = []
        for c in self._cursores_extras:
            sel = QTextEdit.ExtraSelection()
            novo_cursor = QTextCursor(self._editor.document())
            novo_cursor.setPosition(c.position())
            # Seleciona 1 caractere para marcar visualmente (ou usa barra vertical)
            novo_cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
            sel.cursor = novo_cursor
            sel.format = fmt
            selecoes.append(sel)

        # Mantém os outros highlights existentes (linha ativa, busca)
        outros = [
            s for s in self._editor.extraSelections()
            if s.format.boolProperty(QTextCharFormat.FullWidthSelection)
               or not s.format.background().color().name().startswith("#4a90")
        ]
        self._editor.setExtraSelections(outros + selecoes)
