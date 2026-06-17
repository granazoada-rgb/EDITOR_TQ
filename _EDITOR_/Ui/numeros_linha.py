# 📁 _EDITOR_/Ui/numeros_linha.py
# -*- coding: utf-8 -*-
"""
Widget de numeração de linhas — calha completa da IDE hein.

Zonas (esquerda → direita):
  [BP/BM zone 10px] [PAD 8px] [número] [seta fold 14px] [git bar 5px] [PAD 3px] | código

Recursos:
  ✅ Números de linha (linha atual em negrito/azul)
  ✅ Code Folding — setas ▼▶ visíveis só no hover ou quando recolhidas
  ✅ Breakpoints — clique na zona esquerda → bolinha vermelha
  ✅ Bookmarks   — Ctrl+F2 toggle, F2 próximo, Shift+F2 anterior
  ✅ Git changes  — barra colorida mais larga na borda direita
  ✅ Erros/Avisos — indicados APENAS na ReguaErros (barra lateral direita)
  ✅ Hover        — fundo diferenciado ao passar o mouse
  ✅ Fold p/ .py .pyw .json .html .htm .xml .yaml .yml .js .ts .jsx .tsx .css .scss
"""
import os
import re
from .regua_erros import ReguaErros

from PySide6.QtCore    import Qt, Signal, QRect
from PySide6.QtGui     import QPainter, QFont, QColor, QCursor, QPen, QBrush
from PySide6.QtWidgets import QWidget
from _LOG_.log import log
from _CONFIGURA_ import (
    LARGURA_GUITER,     # zona breakpoints/bookmarks
    LARGURA_PAD_ESQ,    # padding esquerdo do número
    LARGURA_SETA,       # seta de code folding
    LARGURA_GIT,        # barra de mudanças git
    LARGURA_PAD_DIR,    # padding direito do número
    LARGURA_ERRO,       # largura da ReguaErros
)

_RE_FOLDABLE = re.compile(
    r"^\s*(def |async def |class |if |elif |else\s*:|for |while |try\s*:|"
    r"except|finally\s*:|with )"
)

_ARQ = "numeros_linha.py"

class AreaNumerosLinha(QWidget):
    """Calha completa com todos os indicadores visuais."""

    code_lens_clicado  = Signal(str, str, int)   # nome, arquivo, linha — emitido pelo overlay
    breakpoint_clicado = Signal(int)

    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

        # Cores — todas lidas do tema; cor_fundo, cor_texto e cor_texto_ativo
        # podem ser sobrescritas por Editor._configurar_tema após a construção (R2).
        try:
            from _CONFIGURA_.gerenciador_tema import tema_global
            _t = tema_global()
            self.cor_fundo        = _t.qcolor("editor.fundo_calha",        "#020202")
            self.cor_texto        = _t.qcolor("editor.numero_linha",        "#7094A1")
            self.cor_texto_ativo  = _t.qcolor("editor.numero_linha_ativo",  "#7B4F1D")
            self.cor_fundo_ativo  = _t.qcolor("editor.linha_ativa_fundo",   "#141414")
            self.cor_fundo_hover  = _t.qcolor("interface.fundo_item_hover", "#1a2e1a")
            self.cor_seta         = _t.qcolor("editor.numero_linha",        "#7094A1")
            self.cor_seta_hover   = _t.qcolor("editor.texto",               "#e0e0e0")
            self.cor_separador    = _t.qcolor("editor.fundo_calha",         "#020202")
            self.cor_git_added    = _t.qcolor("editor.git_adicionado",      "#4ec994")
            self.cor_git_modified = _t.qcolor("editor.git_modificado",      "#e5c07b")
            self.cor_git_deleted  = _t.qcolor("editor.git_deletado",        "#e06c75")
            self.cor_bp           = _t.qcolor("editor.erro",                "#e06c75")
        except Exception:
            self.cor_fundo        = QColor("#020202")
            self.cor_texto        = QColor("#7094A1")
            self.cor_texto_ativo  = QColor("#7B4F1D")
            self.cor_fundo_ativo  = QColor("#141414")
            self.cor_fundo_hover  = QColor("#1a2e1a")
            self.cor_seta         = QColor("#7094A1")
            self.cor_seta_hover   = QColor("#e0e0e0")
            self.cor_separador    = QColor("#020202")
            self.cor_git_added    = QColor("#4ec994")
            self.cor_git_modified = QColor("#e5c07b")
            self.cor_git_deleted  = QColor("#e06c75")
            self.cor_bp           = QColor("#e06c75")

        self._usages:      dict[int, int] = {}
        self._breakpoints: set[int]       = set()
        self._bookmarks:   set[int]       = set()
        self._erros:       dict[int, str] = {}
        self._git:         dict[int, str] = {}

        self._fold_rects: list = []

        self._hover_fold:  int = -1   # número do bloco (0-based) com fold visível
        self._hover_linha: int = -1   # número do bloco (0-based) sob o mouse

        self.setMouseTracking(True)

    # ══════════════════════════════════════════════════════════════════
    # API pública
    # ══════════════════════════════════════════════════════════════════

    def atualizar_usages(self, usages: dict[int, int]):
        self._usages = usages
        log.info(_ARQ, "atualizar_usages", f"{len(usages)} símbolos")
        if hasattr(self.editor, 'metricas'):
            self.editor.metricas.atualizar_margem()
        else:
            log.aviso(_ARQ, "atualizar_usages", "editor sem 'metricas'")
        self.update()
        self.editor.viewport().update()

    def set_erros(self, erros: dict[int, str]):
        self._erros = erros
        self.update()

    def set_git_changes(self, mudancas: dict[int, str]):
        self._git = mudancas
        self.update()

    def toggle_bookmark(self, linha_1based: int):
        if linha_1based in self._bookmarks:
            self._bookmarks.discard(linha_1based)
            log.info(_ARQ, "toggle_bookmark", f"removido: linha {linha_1based}")
        else:
            self._bookmarks.add(linha_1based)
            log.info(_ARQ, "toggle_bookmark", f"adicionado: linha {linha_1based}")
        self.update()

    def navegar_bookmark(self, direcao: int = 1):
        if not self._bookmarks:

            return

        linha_atual = self.editor.textCursor().blockNumber() + 1
        ordenados   = sorted(self._bookmarks)
        if direcao == 1:
            alvos = [l for l in ordenados if l > linha_atual]
            alvo  = alvos[0] if alvos else ordenados[0]
        else:
            alvos = [l for l in ordenados if l < linha_atual]
            alvo  = alvos[-1] if alvos else ordenados[-1]
        log.info(_ARQ, "navegar_bookmark", f"→ linha {alvo}")
        self.editor.ir_para_linha(alvo)

    # ══════════════════════════════════════════════════════════════════
    # Paint
    # ══════════════════════════════════════════════════════════════════

    def paintEvent(self, event):
        self._fold_rects.clear()
        painter = QPainter(self)

        painter.fillRect(event.rect(), self.cor_fundo)

        painter.setPen(self.cor_separador)
        painter.drawLine(self.width() - 1, event.rect().top(),
                         self.width() - 1, event.rect().bottom())

        linha_atual = self.editor.textCursor().blockNumber()

        fonte_num       = QFont(self.editor.font()); fonte_num.setBold(False)
        fonte_num_ativo = QFont(fonte_num);          fonte_num_ativo.setBold(True)

        # Fonte da seta derivada da fonte do editor — sem hardcode (R2).
        # +1pt em relação ao editor, mínimo 9pt, para boa visibilidade.
        _fnt_editor = self.editor.font()
        tam_seta    = max(9, _fnt_editor.pointSize() + 1)
        fonte_seta  = QFont(_fnt_editor.family(), tam_seta)

        x_num_inicio = LARGURA_GUITER + LARGURA_PAD_ESQ
        x_git        = self.width() - LARGURA_GIT
        x_seta       = x_git - LARGURA_PAD_DIR - LARGURA_SETA
        x_num_fim    = x_seta - LARGURA_PAD_DIR

        # Offset vertical do StickyScroll: o viewport começa h_sticky px abaixo
        # do topo do editor widget, mas o gutter começa em Y=0 do editor widget.
        # blockBoundingGeometry usa coords do viewport → precisa somar h_sticky.
        h_sticky = 0
        if hasattr(self.editor, '_sticky') and self.editor._sticky.isVisible():
            h_sticky = self.editor._sticky.height()

        # Extensão do arquivo — calculada uma vez por paintEvent
        ext    = self._extensao_atual(self.editor)
        bloco  = self.editor.firstVisibleBlock()
        numero = bloco.blockNumber()

        while bloco.isValid():
            # Posição real do bloco via blockBoundingGeometry (sem acumulação de drift).
            # Somamos h_sticky para converter coords do viewport → coords do gutter.
            geo          = self.editor.blockBoundingGeometry(bloco).translated(
                               self.editor.contentOffset())
            topo         = int(geo.top()) + h_sticky
            altura_bloco = int(geo.height())
            fundo        = topo + altura_bloco

            if topo > event.rect().bottom():
                break

            if bloco.isVisible() and fundo >= event.rect().top():
                l1    = numero + 1
                ativo = (numero == linha_atual)
                hover = (numero == self._hover_linha)
                texto = bloco.text()

                # Fundo: ativo tem prioridade sobre hover
                if ativo:
                    painter.fillRect(0, topo, self.width() - 1,
                                     altura_bloco, self.cor_fundo_ativo)
                elif hover:
                    painter.fillRect(0, topo, self.width() - 1,
                                     altura_bloco, self.cor_fundo_hover)

                # Barra git (borda direita)
                git_tipo = self._git.get(l1)
                if git_tipo == "added":
                    painter.fillRect(x_git, topo, LARGURA_GIT,
                                     altura_bloco, self.cor_git_added)
                elif git_tipo == "modified":
                    painter.fillRect(x_git, topo, LARGURA_GIT,
                                     altura_bloco, self.cor_git_modified)
                elif git_tipo == "deleted":
                    painter.fillRect(x_git, topo, LARGURA_GIT,
                                     3, self.cor_git_deleted)

                # Zona esquerda: breakpoint (sólido) > ghost hover > bookmark
                cx  = LARGURA_GUITER // 2
                cy  = topo + altura_bloco // 2
                if l1 in self._breakpoints:
                    r_bp = LARGURA_GUITER - 4
                    _cor_bp      = QColor(self.cor_bp); _cor_bp.setAlpha(255)
                    _cor_bp_brd  = QColor(self.cor_bp); _cor_bp_brd.setAlpha(180)
                    _cor_bp_brd  = _cor_bp_brd.lighter(130)
                    painter.setRenderHint(QPainter.Antialiasing, True)
                    painter.setBrush(QBrush(_cor_bp))
                    painter.setPen(QPen(_cor_bp_brd, 1))
                    painter.drawEllipse(cx - r_bp // 2, cy - r_bp // 2, r_bp, r_bp)
                    painter.setRenderHint(QPainter.Antialiasing, False)

                elif hover:
                    # Ghost breakpoint: indica que a zona é clicável
                    r_bp  = LARGURA_GUITER - 6
                    _ghost = QColor(self.cor_bp); _ghost.setAlpha(55)
                    painter.setRenderHint(QPainter.Antialiasing, True)
                    painter.setBrush(QBrush(_ghost))
                    painter.setPen(Qt.NoPen)
                    painter.drawEllipse(cx - r_bp // 2, cy - r_bp // 2, r_bp, r_bp)
                    painter.setRenderHint(QPainter.Antialiasing, False)

                elif l1 in self._bookmarks:
                    painter.setPen(QColor("#4a9eff"))
                    painter.setFont(fonte_seta)
                    painter.drawText(
                        QRect(0, topo, LARGURA_GUITER, altura_bloco),
                        Qt.AlignCenter, "◆"
                    )

                # Número de linha
                painter.setFont(fonte_num_ativo if ativo else fonte_num)
                painter.setPen(self.cor_texto_ativo if ativo else self.cor_texto)
                painter.drawText(
                    x_num_inicio, topo,
                    x_num_fim - x_num_inicio, altura_bloco,
                    Qt.AlignRight | Qt.AlignVCenter,
                    str(l1),
                )

                # Seta de dobramento — sempre visível; destaque no hover ou recolhida
                if self._es_dobravel(texto, ext):
                    recolhido  = self._bloco_recolhido(numero)
                    em_hover_f = (numero == self._hover_fold)
                    seta_char  = "▶" if recolhido else "▼"
                    cor_s      = self.cor_seta_hover if (em_hover_f or recolhido) else self.cor_seta
                    painter.setPen(cor_s)
                    painter.setFont(fonte_seta)
                    rect_seta = QRect(x_seta, topo, LARGURA_SETA, altura_bloco)
                    painter.drawText(rect_seta, Qt.AlignCenter, seta_char)
                    self._fold_rects.append((rect_seta, l1))

            bloco   = bloco.next()
            numero += 1

    # ══════════════════════════════════════════════════════════════════
    # Mouse
    # ══════════════════════════════════════════════════════════════════

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            pos = event.pos()
            l1  = self._y_para_linha(pos.y())

            # Zona de breakpoint (borda esquerda)
            if pos.x() <= LARGURA_GUITER:
                if l1 > 0:
                    if l1 in self._breakpoints:
                        self._breakpoints.discard(l1)
                        log.info(_ARQ, "mousePressEvent", f"breakpoint removido: linha {l1}")
                    else:
                        self._breakpoints.add(l1)
                        log.info(_ARQ, "mousePressEvent", f"breakpoint adicionado: linha {l1}")
                    self.breakpoint_clicado.emit(l1)
                    self.update()

                return

            # Seta de dobramento (clique na zona da seta)
            for rect, linha in self._fold_rects:
                if rect.contains(pos):
                    log.info(_ARQ, "mousePressEvent", f"fold clicado: linha {linha}")
                    if hasattr(self.editor, 'toggle_dobramento'):
                        self.editor.toggle_dobramento(linha)

                    return

            # Clique no número de linha → mover cursor para essa linha
            if l1 > 0:
                log.info(_ARQ, "mousePressEvent", f"navegar: linha {l1}")
                self.editor.ir_para_linha(l1)

                return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pos = event.pos()

        # Linha sob o mouse (para highlight e fold)
        nova_linha  = self._y_para_linha(pos.y())
        novo_bloco  = nova_linha - 1 if nova_linha > 0 else -1

        # Fold hover: linha é dobrável → seta aparece em toda a largura da linha
        novo_fold = -1
        if novo_bloco >= 0:
            bloco = self.editor.document().findBlockByNumber(novo_bloco)
            ext   = self._extensao_atual(self.editor)
            if bloco.isValid() and self._es_dobravel(bloco.text(), ext):
                novo_fold = novo_bloco

        # Cursor: mão na zona BP ou em linha dobrável
        if pos.x() <= LARGURA_GUITER or novo_fold >= 0:
            self.setCursor(QCursor(Qt.PointingHandCursor))
        else:
            self.setCursor(QCursor(Qt.ArrowCursor))

        mudou = False
        if novo_bloco != self._hover_linha:
            self._hover_linha = novo_bloco
            mudou = True
        if novo_fold != self._hover_fold:
            self._hover_fold = novo_fold
            mudou = True
        if mudou:
            self.update()

        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        """Limpa highlight e fold ao mouse sair da calha."""
        if self._hover_fold != -1 or self._hover_linha != -1:
            self._hover_fold  = -1
            self._hover_linha = -1
            self.update()
        self.setCursor(QCursor(Qt.ArrowCursor))
        super().leaveEvent(event)

    # ══════════════════════════════════════════════════════════════════
    # Utilitários
    # ══════════════════════════════════════════════════════════════════

    def _y_para_linha(self, y: int) -> int:
        """Converte posição Y (em pixels) no número de linha 1-based.
        Usa blockBoundingGeometry por bloco — sem acumulação de drift.

        Quando o StickyScroll está visível, setViewportMargins reserva
        h_sticky px no topo — o mesmo offset usado no paintEvent precisa
        ser aplicado aqui para que cliques do mouse batam na linha certa.
        """
        h_sticky = 0
        if hasattr(self.editor, '_sticky') and self.editor._sticky.isVisible():
            h_sticky = self.editor._sticky.height()

        bloco  = self.editor.firstVisibleBlock()
        numero = bloco.blockNumber()
        while bloco.isValid():
            geo   = self.editor.blockBoundingGeometry(bloco).translated(
                        self.editor.contentOffset())
            topo  = int(geo.top()) + h_sticky
            fundo = topo + int(geo.height())
            if topo <= y < fundo:

                return numero + 1

            if topo > y:
                break
            bloco  = bloco.next()
            numero += 1

        return -1

    def _bloco_recolhido(self, numero_bloco: int) -> bool:
        recolhidos = getattr(self.editor, '_blocos_recolhidos', set())
        if not recolhidos:

            return False

        bloco   = self.editor.document().findBlockByNumber(numero_bloco)
        proximo = bloco.next() if bloco.isValid() else None
        while proximo and proximo.isValid() and proximo.text().strip() == "":
            proximo = proximo.next()

        return bool(proximo and proximo.isValid()

                    and proximo.blockNumber() in recolhidos)

    @staticmethod
    def _extrair_nome(texto: str) -> str:
        m = re.match(r"^\s*(?:async\s+)?(?:def|class)\s+(\w+)", texto)

        return m.group(1) if m else ""

    @staticmethod
    def _extensao_atual(editor) -> str:
        """Retorna a extensão do arquivo aberto no editor (ex: '.py', '.json')."""
        caminho = getattr(editor, 'file_path', '') or ''

        return os.path.splitext(caminho)[1].lower()

    @staticmethod
    def _es_dobravel(texto: str, extensao: str) -> bool:
        """Retorna True se a linha pode iniciar um bloco dobrável.
        Cobre Python, JSON, HTML/XML, YAML e JS/TS/CSS."""
        if extensao in ('.py', '.pyw'):

            return bool(_RE_FOLDABLE.match(texto))

        if extensao == '.json':

            return texto.rstrip().endswith(('{', '['))

        if extensao in ('.html', '.htm', '.xml'):
            # Tag de abertura (não self-closing, não comentário, não DOCTYPE)

            return bool(re.match(r'^\s*<[a-zA-Z][^/!][^>]*(?<!/)>', texto))

        if extensao in ('.yaml', '.yml'):
            s = texto.rstrip()

            return bool(s) and s.endswith(':') and not s.lstrip().startswith('#')

        if extensao in ('.js', '.ts', '.jsx', '.tsx', '.css', '.scss', '.less'):

            return bool(re.match(

                r'^\s*(function\b|class\b|if\b|for\b|while\b|.*\{\s*$)', texto
            ))

        return False
