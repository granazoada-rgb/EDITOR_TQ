# 📁 _EDITOR_/Ui/sticky_scroll.py
import re

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QColor
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout

from _CONFIGURA_.gerenciador_tema import tema_global
_RE_CONTEXTO = re.compile(r"^\s*(async\s+def|def|class)\s+(\w+)")

class StickyScroll(QWidget):
    def __init__(self, editor):
        super().__init__(editor)          # filho do editor, não do viewport
        self._editor = editor
        self._labels: list[QLabel] = []

        t = tema_global().dados()
        fundo = t.get("editor", {}).get("fundo", "#0d0d0d")
        borda = t.get("interface", {}).get("borda", "#1e1e1e")
        self.setAttribute(Qt.WA_StyledBackground, True)
        r = int(fundo[1:3], 16)
        g = int(fundo[3:5], 16)
        b = int(fundo[5:7], 16)
        from _CONFIGURA_ import CINZA_ESCURO
        self.setStyleSheet(f"""
                    StickyScroll {{
                        background-color: rgba({r},{g},{b},220);
                        border-top: none;
                        border-left: none;
                        border-right: none;
                        border-bottom: 2px solid {CINZA_ESCURO};
                    }}
                """)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(8, 2, 8, 2)
        self._layout.setSpacing(0)
        self.hide()
        self._ultima_linha_visivel: int = -1
        editor.cursorPositionChanged.connect(self._atualizar)
        editor.updateRequest.connect(lambda rect, dy: self._reposicionar())
        editor.verticalScrollBar().valueChanged.connect(self._ao_rolar)

    def _reposicionar(self):
        # Cobre a largura total do editor (incluindo a calha) — igual ao VS Code.
        # Como é filho do editor (não do viewport), usamos editor.width().
        self.setGeometry(0, 0, self._editor.width(), self.height())
        self.raise_()

    def _atualizar(self):
        editor = self._editor
        if not editor.isVisible():

            return

        if editor.document().blockCount() <= 1 and not editor.toPlainText().strip():

            return

        linha_atual = editor.firstVisibleBlock().blockNumber()
        if linha_atual == self._ultima_linha_visivel:

            return  # posição de scroll não mudou — pula recálculo

        self._ultima_linha_visivel = linha_atual

        contextos = []
        bloco = editor.document().findBlockByNumber(0)
        ultimo_indent = -1

        while bloco.isValid() and bloco.blockNumber() < linha_atual:
            texto = bloco.text()
            m = _RE_CONTEXTO.match(texto)
            if m:
                indent = len(texto) - len(texto.lstrip())
                entrada = (indent, texto.strip(), bloco.blockNumber())
                if indent > ultimo_indent:
                    contextos.append(entrada)
                    ultimo_indent = indent
                else:
                    contextos = [c for c in contextos if c[0] < indent]
                    contextos.append(entrada)
                    ultimo_indent = indent
            bloco = bloco.next()

        # limpa labels antigos
        while self._layout.count():
            item = self._layout.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
                w.deleteLater()
        self._labels.clear()

        if not contextos:
            self.hide()
            self._editor.metricas.atualizar_margem(topo=0)
            self._editor._atualizar_geometria_outline()

            return

        fonte = QFont(editor.font())
        fonte.setPointSize(max(8, editor.font().pointSize() + 1))

        sintaxe = tema_global().dados().get("editor", {}).get("sintaxe", {})
        cor_kw  = sintaxe.get("palavra_chave", "#c678dd")
        cor_fn  = sintaxe.get("funcao", "#61afef")
        cor_txt = sintaxe.get("variavel", "#e0e0e0")

        for indent, texto, num in contextos[:3]:
            m2   = _RE_CONTEXTO.match(texto)
            kw   = m2.group(1) if m2 else ""
            nome = m2.group(2) if m2 else texto
            resto = texto[len(kw) + len(nome):] if m2 else ""
            pad  = '  ' * (indent // 4)

            lbl = QLabel()
            lbl.setFont(fonte)
            cor_nome = cor_kw if kw.strip() == "class" else cor_fn
            lbl.setText(f'{pad}<span style="color:{cor_kw}">{kw} </span>'
                        f'<span style="color:{cor_nome}">{nome}</span>'
                        f'<span style="color:{cor_txt}">{resto}</span>')
            lbl.setTextFormat(Qt.RichText)
            lbl.setStyleSheet("background: transparent; padding: 1px 0; border: none;")
            lbl.setCursor(Qt.PointingHandCursor)
            lbl.setToolTip(f"Ir para linha {num + 1}")
            def _clicar(e, n=num):
                # ir_para_linha agora usa scroll-to-top (não centerCursor),
                # portanto não precisamos mais esconder o StickyScroll antes
                # de navegar — o widget atualiza sozinho via cursorPositionChanged.
                self._editor.ir_para_linha(n + 1)
            lbl.mousePressEvent = _clicar
            self._layout.addWidget(lbl)
            self._labels.append(lbl)

        self._reposicionar()
        self.setVisible(True)
        self.raise_()

        def _pos_mostrar():
            self.adjustSize()
            self._reposicionar()
            self.raise_()
            # Reserva h_sticky px no topo do viewport (margem superior) —
            # isso é o que alinha o gutter, impede "linhas apagando" e faz
            # centerCursor() funcionar corretamente, como o VS Code faz.
            self._editor.metricas.atualizar_margem(topo=self.height())
            self._editor._atualizar_geometria_outline()

        QTimer.singleShot(0, _pos_mostrar)
        editor.viewport().update()

    def _ao_rolar(self):
        if self._editor.isVisible():
            self._atualizar()
