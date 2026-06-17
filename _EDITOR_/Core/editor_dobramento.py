# 📁 _EDITOR_/Core/editor_dobramento.py
"""
_EditorDobramentoMixin — dobramento de blocos e integração projeto/CodeLens.
Parte 2 de 3 do split do Editor.
"""
import re
from PySide6.QtGui  import QTextCursor, QTextBlockFormat
from PySide6.QtCore import QTimer

class _EditorDobramentoMixin:
    """Mixin com dobramento de código e integração com projeto e CodeLens."""

    # ══════════════════════════════════════════════════════════════════
    # Dobramento de blocos
    # ══════════════════════════════════════════════════════════════════

    def recolher_bloco(self):
        cursor     = self.textCursor()
        bloco      = cursor.block()
        nivel_base = self._nivel_indentacao(bloco.text())
        proximo    = bloco.next()
        while proximo.isValid():
            nivel = self._nivel_indentacao(proximo.text())
            if proximo.text().strip() == "":
                proximo = proximo.next(); continue
            if nivel <= nivel_base:
                break
            proximo.setVisible(False)
            self._blocos_recolhidos.add(proximo.blockNumber())
            proximo = proximo.next()
        self.document().markContentsDirty(0, self.document().characterCount())

    def expandir_bloco(self):
        cursor     = self.textCursor()
        bloco      = cursor.block()
        nivel_base = self._nivel_indentacao(bloco.text())
        proximo    = bloco.next()
        while proximo.isValid():
            if proximo.blockNumber() in self._blocos_recolhidos:
                proximo.setVisible(True)
                self._blocos_recolhidos.discard(proximo.blockNumber())
            nivel = self._nivel_indentacao(proximo.text())
            if proximo.text().strip() != "" and nivel <= nivel_base:
                break
            proximo = proximo.next()
        self.document().markContentsDirty(0, self.document().characterCount())

    def recolher_tudo(self):
        bloco = self.document().begin()
        while bloco.isValid():
            if re.match(r"^(def |class |async def )", bloco.text().lstrip()):
                self.setTextCursor(QTextCursor(bloco))
                self.recolher_bloco()
            bloco = bloco.next()

    def expandir_tudo(self):
        bloco = self.document().begin()
        while bloco.isValid():
            if bloco.blockNumber() in self._blocos_recolhidos:
                bloco.setVisible(True)
            bloco = bloco.next()
        self._blocos_recolhidos.clear()
        self.document().markContentsDirty(0, self.document().characterCount())

    def toggle_dobramento(self, linha_1based: int):
        """Alterna recolher/expandir no bloco da linha indicada (1-based)."""
        bloco = self.document().findBlockByNumber(linha_1based - 1)
        if not bloco.isValid():

            return

        # Preserva posição de scroll — setTextCursor dispara ensureCursorVisible
        # que jogaria o viewport pro centro; restauramos depois via QTimer.
        sb = self.verticalScrollBar()
        scroll_antes = sb.value()
        self.setTextCursor(QTextCursor(bloco))
        proximo = bloco.next()
        if proximo.isValid() and proximo.blockNumber() in self._blocos_recolhidos:
            self.expandir_bloco()
        else:
            self.recolher_bloco()
        QTimer.singleShot(0, lambda v=scroll_antes: sb.setValue(v))

    @staticmethod
    def _nivel_indentacao(texto: str) -> int:

        return len(texto) - len(texto.lstrip())

    # ══════════════════════════════════════════════════════════════════
    # Integração com projeto e CodeLens
    # ══════════════════════════════════════════════════════════════════

    def set_projeto(self, caminho: str):
        """Define o projeto ativo e agenda primeira atualização do CodeLens."""
        self._caminho_projeto = caminho
        QTimer.singleShot(500, self._atualizar_code_lens)

    def _atualizar_code_lens(self):
        """Lê usages do indexador e atualiza contadores na calha."""
        if not getattr(self, "file_path", None):

            return

        indexador = getattr(self.window(), "_indexador", None)
        if not indexador:

            return

        try:
            usages = indexador.consultas.usages_por_arquivo(self.file_path)
            self.area_numeros.atualizar_usages(usages)
        except Exception:
            pass
