# 📁 _EDITOR_/Ui/metricas_editor.py
# -*- coding: utf-8 -*-
from _CONFIGURA_ import (
    LARGURA_GUITER,    # zona breakpoints/bookmarks
     LARGURA_PAD_ESQ,       # padding esquerdo do número
     LARGURA_SETA,  # seta de code folding
    LARGURA_GIT,   # barra git
     LARGURA_PAD_DIR,       # padding direito do número
)

from _LOG_.log import log

_ARQ          = "metricas_editor.py"

class MetricasEditor:
    def __init__(self, editor):
        self.editor = editor

    def largura_area_numeros(self) -> int:
        digitos       = len(str(max(1, self.editor.blockCount())))
        largura_digit = self.editor.fontMetrics().horizontalAdvance('0')
        base = (LARGURA_GUITER
                + LARGURA_PAD_ESQ
                + largura_digit * digitos
                + LARGURA_SETA
                + LARGURA_GIT
                + LARGURA_PAD_DIR)

        return base

    def atualizar_margem(self, topo: int | None = None):
        """Recalcula e aplica as margens do viewport.

        topo: altura do StickyScroll em pixels (margem superior do viewport).
              Se None, detecta automaticamente a partir de editor._sticky.
        """
        if topo is None:
            sticky = getattr(self.editor, '_sticky', None)
            topo = sticky.height() if sticky and sticky.isVisible() else 0
        largura = self.largura_area_numeros()
        self.editor.setViewportMargins(largura, topo, 0, 0)
        self.editor.area_numeros.setGeometry(
            0, 0, largura, self.editor.height()
        )
