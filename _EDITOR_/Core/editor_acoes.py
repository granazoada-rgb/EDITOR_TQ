# 📁 _EDITOR_/Core/editor_acoes.py
"""
_EditorAcoesMixin — ações de teclado e manipulação de texto do CodeEditor.
Parte 1 de 3 do split do Editor.
"""
import re
from PySide6.QtWidgets import QTextEdit, QApplication
from PySide6.QtGui import (
    QColor, QTextCharFormat, QTextCursor, QKeySequence, QTextBlockFormat
)
from PySide6.QtCore import Qt, QMimeData
from _CONFIGURA_ import FONTE_EDITOR_MIN, FONTE_EDITOR_MAX, FONTE_EDITOR_PADRAO
_PARES      = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
_FECHADORES = set(_PARES.values())

_MIME_LINHA = "application/x-hein-line-copy"

def _fonte_padrao() -> int:
    """Lê o tamanho de fonte do configurar.json. Retorna fallback se indisponível."""
    try:
        from _CONFIGURA_.gerenciador_configurar import config_global

        return int(config_global().obter("editor", "tamanho_fonte", FONTE_EDITOR_PADRAO))

    except Exception:

        return FONTE_EDITOR_PADRAO

def _clipboard_e_linha() -> bool:
    """
    Retorna True se o clipboard foi preenchido por um Ctrl+C/X de linha inteira
    do hein. O marcador vive dentro do QMimeData — qualquer outro app que
    escreva no clipboard não inclui esse MIME type, então a detecção é automática.
    """

    return QApplication.clipboard().mimeData().hasFormat(_MIME_LINHA)

def _clipboard_texto_linha() -> str:
    """Retorna o texto do clipboard quando ele contém uma linha inteira."""

    return QApplication.clipboard().mimeData().text()

class _EditorAcoesMixin:
    """Mixin com todas as ações de teclado e manipulação de texto."""

    # ══════════════════════════════════════════════════════════════════
    # Eventos de teclado
    # ══════════════════════════════════════════════════════════════════

    def keyPressEvent(self, event):
        key            = event.key()
        mod            = event.modifiers()
        ctrl           = mod == Qt.ControlModifier
        alt            = mod == Qt.AltModifier
        ctrl_alt       = mod == (Qt.ControlModifier | Qt.AltModifier)
        ctrl_shift     = mod == (Qt.ControlModifier | Qt.ShiftModifier)
        ctrl_alt_shift = mod == (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier)
        shift          = mod == Qt.ShiftModifier
        texto          = event.text()

        if self._autocomplete.interceptar_tecla(event):

            return

        limite = getattr(self, '_limite_linha', 0)
        if limite > 0 and texto and texto not in ('\n', '\r') and not (mod & Qt.ControlModifier):
            cursor = self.textCursor()
            if not cursor.hasSelection() and cursor.block().length() - 1 >= limite:

                return

        self._multi_cursor.ao_tecla(event)

        if key == Qt.Key_Escape:
            if self._multi_cursor.esta_ativo():
                self._multi_cursor.cancelar()

                return

            if self._painel_busca and self._painel_busca.isVisible():
                self._painel_busca.fechar()

                return

        if event.matches(QKeySequence.Find):
            self._abrir_busca()

            return

        if key == Qt.Key_H and ctrl:
            self._abrir_substituicao()

            return

        if key == Qt.Key_F12:
            self._ir_definicao.ir_para_definicao()

            return

        if key == Qt.Key_Left and alt:
            self._ir_definicao.voltar()

            return

        if key == Qt.Key_Equal and ctrl:
            self.aumentar_fonte(); return
        if key == Qt.Key_Minus and ctrl:
            self.diminuir_fonte(); return
        if key == Qt.Key_0 and ctrl:
            self.resetar_fonte(); return

        if key == Qt.Key_Up   and alt: self.mover_linha_cima();  return
        if key == Qt.Key_Down and alt: self.mover_linha_baixo(); return

        if key == Qt.Key_Up   and ctrl_alt: self.adicionar_cursor_acima();  return
        if key == Qt.Key_Down and ctrl_alt: self.adicionar_cursor_abaixo(); return
        if key == Qt.Key_D    and ctrl:     self.selecionar_proxima_ocorrencia(); return

        if key == Qt.Key_L and ctrl_alt:
            self.selecionar_todas_ocorrencias()

            return

        if key == Qt.Key_Plus  and ctrl_alt: self.recolher_bloco(); return
        if key == Qt.Key_Minus and ctrl_alt: self.expandir_bloco(); return

        if key == Qt.Key_Plus  and ctrl_alt_shift: self.recolher_tudo(); return
        if key == Qt.Key_Minus and ctrl_alt_shift: self.expandir_tudo(); return

        if key == Qt.Key_Slash and ctrl:
            self.comentar_linha(); return

        if key == Qt.Key_K and ctrl_shift: self.deletar_linha();  return
        if key == Qt.Key_D and ctrl_shift: self.duplicar_linha(); return

        if key == Qt.Key_C and ctrl:
            cursor = self.textCursor()
            if not cursor.hasSelection():
                self._copiar_linha_inteira()

                return

            super().keyPressEvent(event)

            return

        if key == Qt.Key_X and ctrl:
            cursor = self.textCursor()
            if not cursor.hasSelection():
                self._recortar_linha_inteira()

                return

            super().keyPressEvent(event)

            return

        # FIX 5: Enter usa cursor.insertText dentro de editBlock para preservar Undo
        if key in (Qt.Key_Return, Qt.Key_Enter):
            cursor = self.textCursor()
            linha  = cursor.block().text()[:cursor.positionInBlock()]
            indent = self.auto_indent.processar_enter(cursor, linha)
            cursor.beginEditBlock()
            cursor.insertText("\n" + indent)
            cursor.endEditBlock()
            self.setTextCursor(cursor)

            return

        if key == Qt.Key_Tab:
            cursor = self.textCursor()
            if cursor.hasSelection():
                self._indentar_selecao(cursor, True)
            else:
                self.insertPlainText("    ")

            return

        if key == Qt.Key_Backtab:
            self._indentar_selecao(self.textCursor(), False)

            return

        # FIX 1 (MIME): Ctrl+V detecta linha-inteira via MIME type proprietário.
        # Qualquer cópia de outro app não inclui _MIME_LINHA → paste normal automático.
        if key == Qt.Key_V and ctrl:
            cursor = self.textCursor()
            if not cursor.hasSelection() and _clipboard_e_linha():
                texto_clip = _clipboard_texto_linha()
                cursor.movePosition(QTextCursor.EndOfLine)
                # FIX 6: remove só o último \n, preserva newlines intencionais do meio
                clip = texto_clip[:-1] if texto_clip.endswith("\n") else texto_clip
                cursor.insertText("\n" + clip)
                self.setTextCursor(cursor)

                return

            super().keyPressEvent(event)

            return

        # FIX 2: triple-quote só dispara quando NÃO há seleção ativa.
        # Com seleção, cai no bloco _PARES que faz o auto-surround corretamente.
        if texto == '"':
            cursor = self.textCursor()
            if not cursor.hasSelection():
                pos = cursor.position()
                doc = self.toPlainText()
                # Caso 1: cursor logo após "" sem "" à frente → inicia triple → """|"""
                if pos >= 2 and doc[pos-2:pos] == '""' and not (pos < len(doc) and doc[pos] == '"'):
                    cursor.insertText('""""')
                    cursor.movePosition(QTextCursor.PreviousCharacter, QTextCursor.MoveAnchor, 3)
                    self.setTextCursor(cursor)

                    return

                # Caso 2: já tem """" à frente — completa para """"""
                if pos >= 2 and doc[pos-2:pos] == '""' and doc[pos:pos+2] == '""':
                    cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor, 2)
                    cursor.removeSelectedText()
                    cursor.insertText('"""')
                    cursor.movePosition(QTextCursor.PreviousCharacter, QTextCursor.MoveAnchor, 3)
                    self.setTextCursor(cursor)

                    return

        if texto in _PARES:
            fechador = _PARES[texto]
            cursor   = self.textCursor()
            if cursor.hasSelection():
                sel = cursor.selectedText()
                cursor.insertText(texto + sel + fechador)
            else:
                pos = cursor.position()
                doc = self.toPlainText()
                if texto == fechador and pos < len(doc) and doc[pos] == fechador:
                    cursor.movePosition(QTextCursor.NextCharacter)
                    self.setTextCursor(cursor)
                else:
                    self.insertPlainText(texto + fechador)
                    cursor = self.textCursor()
                    cursor.movePosition(QTextCursor.PreviousCharacter)
                    self.setTextCursor(cursor)
            if texto == "(":
                self._autocomplete.ao_parentese_aberto()
            else:
                self._autocomplete.ao_tecla_pressionada()

            return

        if texto in _FECHADORES:
            cursor = self.textCursor()
            pos    = cursor.position()
            doc    = self.toPlainText()
            if pos < len(doc) and doc[pos] == texto:
                cursor.movePosition(QTextCursor.NextCharacter)
                self.setTextCursor(cursor)
                if texto == ")":
                    self._autocomplete.ao_parentese_fechado()

                return

        if key == Qt.Key_Backspace and not self.textCursor().hasSelection():
            cursor = self.textCursor()
            pos    = cursor.position()
            doc    = self.toPlainText()
            if 0 < pos < len(doc) and _PARES.get(doc[pos - 1]) == doc[pos]:
                cursor.deletePreviousChar()
                cursor.deleteChar()

                return

        super().keyPressEvent(event)

        if texto == ",":
            self._autocomplete.ao_parentese_aberto()
        elif texto and (texto.isalnum() or texto in ("_", ".")):
            self._autocomplete.ao_tecla_pressionada()
        elif key == Qt.Key_Backspace:
            self._autocomplete.ao_tecla_pressionada()
        else:
            self._autocomplete.fechar()

    # ══════════════════════════════════════════════════════════════════
    # Copiar / Recortar linha inteira (sem seleção)
    # FIX 1 (MIME): clipboard recebe MIME type proprietário junto com o texto.
    # Qualquer app externo que sobrescreva o clipboard não inclui esse tipo →
    # detecção automática sem nenhum estado interno no editor.
    # ══════════════════════════════════════════════════════════════════

    def _copiar_linha_inteira(self):
        cursor = self.textCursor()
        texto  = cursor.block().text() + "\n"
        mime   = QMimeData()
        mime.setText(texto)
        mime.setData(_MIME_LINHA, b"1")
        QApplication.clipboard().setMimeData(mime)

    def _recortar_linha_inteira(self):
        cursor = self.textCursor()
        texto  = cursor.block().text() + "\n"
        mime   = QMimeData()
        mime.setText(texto)
        mime.setData(_MIME_LINHA, b"1")
        QApplication.clipboard().setMimeData(mime)
        cursor.beginEditBlock()
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.removeSelectedText()
        if not cursor.atEnd():
            cursor.deleteChar()
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    # ══════════════════════════════════════════════════════════════════
    # Tamanho de fonte
    # ══════════════════════════════════════════════════════════════════

    def aumentar_fonte(self):
        self._tamanho_fonte = min(self._tamanho_fonte + 1, FONTE_EDITOR_MAX)
        self._aplicar_fonte()

    def diminuir_fonte(self):
        self._tamanho_fonte = max(self._tamanho_fonte - 1, FONTE_EDITOR_MIN)
        self._aplicar_fonte()

    def resetar_fonte(self):
        self._tamanho_fonte = _fonte_padrao()
        self._aplicar_fonte()

    def atualizar_fonte(self, tamanho: int):
        self._tamanho_fonte = max(FONTE_EDITOR_MIN, min(FONTE_EDITOR_MAX, tamanho))
        self._aplicar_fonte()

    # ══════════════════════════════════════════════════════════════════
    # Mover linhas
    # ══════════════════════════════════════════════════════════════════

    def mover_linha_cima(self):  self._trocar_linha(-1)
    def mover_linha_baixo(self): self._trocar_linha(1)
    def _trocar_linha(self, direcao: int):
        cursor      = self.textCursor()
        bloco_atual = cursor.block()
        coluna      = cursor.positionInBlock()

        if direcao == -1 and bloco_atual.blockNumber() == 0:

            return

        if direcao == 1 and not bloco_atual.next().isValid():

            return

        bloco_alvo  = bloco_atual.previous() if direcao == -1 else bloco_atual.next()
        texto_atual = bloco_atual.text()
        texto_alvo  = bloco_alvo.text()

        cursor.beginEditBlock()
        c_atual = QTextCursor(bloco_atual)
        c_atual.movePosition(QTextCursor.StartOfBlock)
        c_atual.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        c_atual.insertText(texto_alvo)
        c_alvo = QTextCursor(bloco_alvo)
        c_alvo.movePosition(QTextCursor.StartOfBlock)
        c_alvo.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        c_alvo.insertText(texto_atual)
        cursor.endEditBlock()

        numero_destino = bloco_atual.blockNumber() + direcao
        bloco_destino  = self.document().findBlockByNumber(numero_destino)
        novo_cursor    = QTextCursor(bloco_destino)
        novo_cursor.movePosition(
            QTextCursor.NextCharacter, QTextCursor.MoveAnchor,
            min(coluna, max(0, bloco_destino.length() - 1))
        )
        self.setTextCursor(novo_cursor)

    # ══════════════════════════════════════════════════════════════════
    # Múltiplos cursores / seleções
    # ══════════════════════════════════════════════════════════════════

    def adicionar_cursor_acima(self):  self._adicionar_cursor_na_direcao(-1)
    def adicionar_cursor_abaixo(self): self._adicionar_cursor_na_direcao(1)
    def _adicionar_cursor_na_direcao(self, direcao: int):
        cursor   = self.textCursor()
        bloco    = cursor.block()
        coluna   = cursor.positionInBlock()
        alvo     = bloco.previous() if direcao == -1 else bloco.next()
        if not alvo.isValid():

            return

        pos_alvo = alvo.position() + min(coluna, max(0, alvo.length() - 1))
        sel = QTextEdit.ExtraSelection()
        sel.cursor = QTextCursor(self.document())
        sel.cursor.setPosition(pos_alvo)
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#264f78"))
        sel.format = fmt
        extras = [s for s in self.extraSelections()
                if not s.format.boolProperty(QTextCharFormat.FullWidthSelection)]
        self.setExtraSelections(extras + [sel])

    def selecionar_proxima_ocorrencia(self):
        cursor = self.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.WordUnderCursor)
            self.setTextCursor(cursor)

            return

        texto = cursor.selectedText()
        if not texto:

            return

        pos_atual = cursor.selectionStart()
        novo = self.document().find(texto, cursor)

        if novo.isNull():
            novo = self.document().find(texto, QTextCursor(self.document()))

        if not novo.isNull() and novo.selectionStart() != pos_atual:
            self.setTextCursor(novo)

    def selecionar_todas_ocorrencias(self):
        cursor = self.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.WordUnderCursor)
        texto = cursor.selectedText()
        if not texto:

            return

        doc    = self.document()
        busca  = QTextCursor(doc)
        selecoes = []
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#4a90d9"))
        fmt.setForeground(QColor("#ffffff"))

        while True:
            encontrado = doc.find(texto, busca)
            if encontrado.isNull():
                break
            sel = QTextEdit.ExtraSelection()
            sel.cursor = encontrado
            sel.format = fmt
            selecoes.append(sel)
            busca = encontrado

        if not selecoes:

            return

        self.setExtraSelections(selecoes)
        self.setTextCursor(selecoes[0].cursor)

    # ══════════════════════════════════════════════════════════════════
    # Edição de linha
    # ══════════════════════════════════════════════════════════════════

    def comentar_linha(self):
        cursor = self.textCursor()
        inicio = self.document().findBlock(cursor.selectionStart())
        fim    = self.document().findBlock(cursor.selectionEnd())
        todas_comentadas = all(
            self.document().findBlockByNumber(n).text().lstrip().startswith("#")
            for n in range(inicio.blockNumber(), fim.blockNumber() + 1)
            if self.document().findBlockByNumber(n).text().strip()
        )
        cursor.beginEditBlock()
        bloco = inicio
        while True:
            texto    = bloco.text()
            c        = QTextCursor(bloco)
            stripped = texto.lstrip()
            espacos  = len(texto) - len(stripped)
            c.setPosition(bloco.position() + espacos)
            if todas_comentadas:
                if stripped.startswith("# "):
                    c.deleteChar(); c.deleteChar()
                elif stripped.startswith("#"):
                    c.deleteChar()
            else:
                c.insertText("# ")
            if bloco == fim:
                break
            bloco = bloco.next()
        cursor.endEditBlock()

    def deletar_linha(self):
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.removeSelectedText()
        if cursor.atBlockStart() and not cursor.atStart():
            cursor.deletePreviousChar()
        cursor.endEditBlock()
        self.setTextCursor(cursor)

    def duplicar_linha(self):
        cursor    = self.textCursor()
        bloco     = cursor.block()
        texto     = bloco.text()
        coluna    = cursor.positionInBlock()
        cursor.beginEditBlock()
        fim_bloco = QTextCursor(bloco)
        fim_bloco.movePosition(QTextCursor.EndOfBlock)
        fim_bloco.insertText("\n" + texto)
        cursor.endEditBlock()
        novo        = self.document().findBlockByNumber(bloco.blockNumber() + 1)
        novo_cursor = QTextCursor(novo)
        novo_cursor.movePosition(
            QTextCursor.NextCharacter, QTextCursor.MoveAnchor,
            min(coluna, novo.length() - 1)
        )
        self.setTextCursor(novo_cursor)

    # ══════════════════════════════════════════════════════════════════
    # Highlight da linha atual
    # ══════════════════════════════════════════════════════════════════

    def _destacar_linha_atual(self):
        if not hasattr(self, "_cor_linha_ativa"):

            return

        selecao = QTextEdit.ExtraSelection()
        selecao.format = QTextCharFormat()
        selecao.format.setBackground(self._cor_linha_ativa)
        selecao.format.setProperty(QTextCharFormat.FullWidthSelection, True)
        selecao.cursor = self.textCursor()
        selecao.cursor.clearSelection()

        from PySide6.QtGui import QTextFormat
        lint = getattr(self, '_selecoes_lint', [])
        outros = [s for s in self.extraSelections()
                if not s.format.boolProperty(QTextCharFormat.FullWidthSelection)
                and not s.format.property(QTextFormat.UserProperty + 100)]
        self.setExtraSelections(lint + outros + [selecao])
        self._atualizar_sticky_scroll()

    # ══════════════════════════════════════════════════════════════════
    # Indentação de bloco
    # FIX 4: restaura a seleção após indentar/desindentar o bloco.
    # Usa números de bloco (estáveis após edição) para recriar a seleção.
    # ══════════════════════════════════════════════════════════════════

    def _indentar_selecao(self, cursor: QTextCursor, aumentar: bool):
        inicio   = self.document().findBlock(cursor.selectionStart())
        fim      = self.document().findBlock(cursor.selectionEnd())
        n_inicio = inicio.blockNumber()
        n_fim    = fim.blockNumber()

        cursor.beginEditBlock()
        bloco = inicio
        while True:
            texto = bloco.text()
            c     = QTextCursor(bloco)
            c.movePosition(QTextCursor.StartOfBlock)
            if aumentar:
                c.insertText("    ")
            else:
                espacos = len(texto) - len(texto.lstrip())
                for _ in range(min(4, espacos)):
                    c.deleteChar()
            if bloco == fim:
                break
            bloco = bloco.next()
        cursor.endEditBlock()

        b_inicio = self.document().findBlockByNumber(n_inicio)
        b_fim    = self.document().findBlockByNumber(n_fim)
        novo     = QTextCursor(self.document())
        novo.setPosition(b_inicio.position())
        novo.setPosition(b_fim.position() + max(0, b_fim.length() - 1), QTextCursor.KeepAnchor)
        self.setTextCursor(novo)
