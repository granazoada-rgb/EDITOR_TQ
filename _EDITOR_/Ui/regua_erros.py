# -*- coding: utf-8 -*-

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtWidgets import QWidget

from _CONFIGURA_ import LARGURA_ERRO
from _LOG_.log import log


class ReguaErros(QWidget):
    """
    Régua de diagnósticos lateral — mostra erros, git, busca, cursor e breakpoints.
    """
    LARGURA = LARGURA_ERRO

    def __init__(self, editor):
        super().__init__(editor)
        self._editor       = editor
        self._erros:       dict[int, str] = {}
        self._git:         dict[int, str] = {}
        self._busca:       list[int]      = []
        self._breakpoints: set[int]       = set()

        self.setFixedWidth(self.LARGURA)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

        try:
            from _CONFIGURA_.gerenciador_tema import tema_global
            _t = tema_global()

            self.cor_fundo = _t.qcolor("editor.fundo_calha", "#020202")

            self._COR_GIT = {
                "added": _t.qcolor("editor.git_adicionado", "#4ec994"),
                "modified": _t.qcolor("editor.git_modificado", "#e5c07b"),
                "deleted": _t.qcolor("editor.git_deletado", "#e06c75"),
            }

        except Exception:
            self.cor_fundo = QColor("#020202")

            self._COR_GIT = {
                "added": QColor("#4ec994"),
                "modified": QColor("#e5c07b"),
                "deleted": QColor("#e06c75"),
            }

    def set_erros(self, erros: dict[int, str]):
        if erros != self._erros:
            log.info(
                "regua_erros.py",
                "set_erros",
                f"regua recebeu {len(erros)}"
            )

        self._erros = erros
        self.update()
    def set_git_changes(self, mudancas: dict[int, str]):
        self._git = mudancas
        self.update()

    def set_busca(self, ocorrencias: list[int]):
        self._busca = list(ocorrencias)
        self.update()

    def set_breakpoints(self, bp: set[int]):
        self._breakpoints = set(bp)
        self.update()

    def _linha_em_y(self, y: float) -> int:
        total = max(1, self._editor.document().blockCount())
        h = max(1, self.height())

        linha = int(round(y / h * total)) + 1

        return max(1, min(linha, total))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            linha = self._linha_em_y(event.position().y())
            self._editor.ir_para_linha(linha)

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        log.info(
            "regua_erros.py",
            "paintEvent",
            f"Desenhando {len(self._erros)} erros"
        )
        painter = QPainter(self)
        painter.fillRect(self.rect(), self.cor_fundo)

        total = max(1, self._editor.document().blockCount())
        h = self.height()
        w = self.LARGURA

        def _y(linha: int) -> int:
            return int((linha - 1) / total * h)

        def _alt(linha: int) -> int:
            return max(3, int(h / total))

        for linha, tipo in self._git.items():
            cor = self._COR_GIT.get(tipo)
            if not cor:
                continue

            y = _y(linha)
            alt = 4 if tipo == "deleted" else _alt(linha)

            painter.fillRect(0, y, 5, alt, cor)

        painter.setPen(QPen(QColor("#FFB86C"), 1))
        painter.setBrush(Qt.NoBrush)

        for linha in self._busca:
            y = _y(linha)
            painter.drawRect(5, y, w - 6, 3)

        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setBrush(QBrush(QColor("#FF5555")))
        painter.setPen(Qt.NoPen)

        for linha in self._breakpoints:
            y = _y(linha)
            cx = w // 2
            painter.drawEllipse(cx - 3, y + 1, 6, 6)

        painter.setRenderHint(QPainter.Antialiasing, False)

        for linha, tipo in self._erros.items():
            log.info(
                    "regua_erros.py",
                    "paintEvent",
                    f"Erro linha={linha} tipo={tipo}"
                )
            cor = QColor("#FF4444") if tipo == "error" else QColor("#FFD700")
            y = _y(linha)

            painter.fillRect(5, y, w - 5, 4, cor)

        linha_cursor = self._editor.textCursor().blockNumber() + 1
        y_cur = _y(linha_cursor)

        painter.setPen(QPen(QColor(255, 255, 255, 80), 1))
        painter.drawLine(0, y_cur, w, y_cur)

        painter.end()
