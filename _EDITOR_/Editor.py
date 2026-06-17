# 📁 _EDITOR_/Editor.py
"""
Editor completo — versão final hein.
Parte 3 de 3: classe principal CodeEditor (setup, tema, eventos, arquivo).

Ações de teclado / texto  → _EDITOR_/Core/editor_acoes.py
Dobramento + projeto       → _EDITOR_/Core/editor_dobramento.py
"""
import re as _re
import threading
from PySide6.QtWidgets import QPlainTextEdit, QFileDialog, QMessageBox,QTextEdit
from PySide6.QtGui     import QFont, QColor, QTextCursor, QPainter
from PySide6.QtCore    import Signal, QRect, QTimer, QObject, QEvent, Qt, QThread
from .Core.editor_acoes      import _EditorAcoesMixin, _fonte_padrao
from .Core.editor_dobramento import _EditorDobramentoMixin
from .Core.estado_editor     import EstadoEditor
from .Ui.numeros_linha       import AreaNumerosLinha, ReguaErros
from .Ui.metricas_editor     import MetricasEditor
from .Outline                import PainelOutline
from .Funcionalidades.auto_indentacao    import AutoIndentacao
from .Funcionalidades.realce_sintaxe     import RealceSintaxePython
from .Funcionalidades.busca_substituicao import PainelBuscaSubstituicao
from .Autocomplete.autocomplete          import GerenciadorAutocomplete
from .Funcionalidades.ir_para_definicao  import IrParaDefinicao
from .Funcionalidades.multiplos_cursores import GerenciadorMultiplosCursores
from .Funcionalidades.find_references    import FindReferences
from _CONFIGURA_ import FONTE_EDITOR, FONTE_EDITOR_PADRAO, FONTE_EDITOR_MIN, FONTE_EDITOR_MAX
from _CONFIGURA_.gerenciador_tema import tema_global
from _LOG_.log import log
_RE_DEF_CLASS_LENS = _re.compile(r"^\s*(def |async def |class )")

class _ThreadLint(QThread):
    """Roda AST + Pyflakes em background — não bloqueia a UI."""
    concluido = Signal(object, object) # (erros, mensagens)

    def __init__(self, codigo: str):
        super().__init__()
        self._codigo = codigo

    def run(self):
        import ast as _ast
        erros: dict = {}
        mensagens: dict = {}

        linhas_teste = self._codigo.splitlines()
        tentativas = 0
        while tentativas < 60:
            tentativas += 1
            try:
                _ast.parse("\n".join(linhas_teste))
                break
            except SyntaxError as e:
                linha = e.lineno or 1
                if linha < 1 or linha > len(linhas_teste):
                    break
                erros[linha] = "error"
                mensagens[linha] = f"\u2717  {e.msg}"
                linhas_teste[linha - 1] = ""

        if not erros:
            try:
                from pyflakes.checker import Checker
                from pyflakes import messages as pf_msgs
                tree = compile(self._codigo, "<editor>", "exec", _ast.PyCF_ONLY_AST)
                checker = Checker(tree, "<editor>")
                for msg in checker.messages:
                    l = msg.lineno
                    try:
                        texto = msg.message % msg.message_args
                    except Exception:
                        texto = str(msg)
                    mensagens[l] = texto
                    if isinstance(msg, (pf_msgs.UndefinedName, pf_msgs.UndefinedLocal)):
                        erros[l] = "error"
                    else:
                        erros.setdefault(l, "warning")
            except ImportError:
                pass
            except Exception:
                pass
        print("THREAD ERROS:", erros)
        self.concluido.emit(erros, mensagens)

def _ler_arquivo(caminho: str) -> tuple[str, str]:
    for enc in ('utf-8', 'utf-8-sig', 'cp1252', 'latin-1'):
        try:
            with open(caminho, 'r', encoding=enc) as f:

                return f.read(), enc

        except (UnicodeDecodeError, LookupError):
            continue
    with open(caminho, 'rb') as f:

        return f.read().decode('latin-1', errors='replace'), 'latin-1'

# ══════════════════════════════════════════════════════════════════════
# CodeLens Overlay — desenha "· N usos" inline após o texto da def/class
# ══════════════════════════════════════════════════════════════════════

class _CodeLensOverlay(QObject):
    """
    Instala eventFilter no viewport do editor.
    Desenha o label "· N usos" na mesma linha da def/class, após o texto.
    Clique e hover tratados pelo CodeEditor via checar_clique/checar_hover.
    """

    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self._editor = editor
        self._lens_rects: list = []   # (x1, y1, x2, y2, nome, arquivo, linha)
        editor.viewport().installEventFilter(self)

    # DEPOIS
    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        try:
            editor = self._editor
            if obj is not editor.viewport():

                return False

        except RuntimeError:

            return False

        if event.type() == QEvent.Paint:
            QPlainTextEdit.paintEvent(editor, event)
            self._desenhar(event)

            return True

        return False

    def checar_clique(self, pos) -> bool:
        """Retorna True se o clique foi num label CodeLens e abre Find References."""
        for x1, y1, x2, y2, nome, arquivo, linha in self._lens_rects:
            if x1 <= pos.x() <= x2 and y1 <= pos.y() <= y2:
                self._editor._find_refs.buscar_com_arquivo(nome, arquivo, linha)

                return True

        return False

    def checar_hover(self, pos):
        """Atualiza cursor só quando está em cima de um label CodeLens."""
        from PySide6.QtGui import QCursor
        em_lens = any(
            x1 <= pos.x() <= x2 and y1 <= pos.y() <= y2
            for x1, y1, x2, y2, *_ in self._lens_rects
        )
        if em_lens:
            self._editor.viewport().setCursor(QCursor(Qt.PointingHandCursor))
        elif getattr(self, '_estava_em_lens', False):
            self._editor.viewport().setCursor(QCursor(Qt.IBeamCursor))
        self._estava_em_lens = em_lens

    def _desenhar(self, event):
        editor  = self._editor
        painter = QPainter(editor.viewport())

        # Régua visual no limite de caracteres
        limite = getattr(editor, '_limite_linha', 0)
        if limite > 0:
            fm = editor.fontMetrics()
            x_regua = int(editor.contentOffset().x()) + fm.horizontalAdvance('a') * limite
            painter.setPen(QColor("#2a2a3a"))
            painter.drawLine(x_regua, 0, x_regua, editor.viewport().height())

        # ── Indent guides ─────────────────────────────────────────────
        fm_ig   = editor.fontMetrics()
        largura_espaco = fm_ig.horizontalAdvance(' ')
        try:
            from _CONFIGURA_.gerenciador_configurar import config_global
            tab_size = int(config_global().obter("editor", "tab_tamanho", 4))
        except Exception:
            tab_size = 4
        cor_guide = tema_global().qcolor("editor.guia_quebra_linha", "#2d3d2d")
        painter.setPen(cor_guide)

        bloco_ig = editor.firstVisibleBlock()
        geo_ig   = editor.blockBoundingGeometry(bloco_ig).translated(editor.contentOffset())
        topo_ig  = int(geo_ig.top())

        while bloco_ig.isValid() and topo_ig <= editor.viewport().height():
            altura_ig = int(editor.blockBoundingRect(bloco_ig).height())
            if bloco_ig.isVisible():
                texto_ig = bloco_ig.text()
                espacos  = len(texto_ig) - len(texto_ig.lstrip(' '))
                nivel    = int(espacos / tab_size)
                offset_x = int(editor.contentOffset().x())
                for n in range(nivel):
                    x_guide = offset_x + int(n * tab_size * largura_espaco)
                    painter.drawLine(x_guide, topo_ig, x_guide, topo_ig + altura_ig)
            topo_ig  += altura_ig
            bloco_ig  = bloco_ig.next()
        # ── fim indent guides ──────────────────────────────────────────

        usages = getattr(editor.area_numeros, '_usages', {})
        if not usages:
            self._lens_rects.clear()
            painter.end()

            return

        self._lens_rects.clear()

        #painter = QPainter(editor.viewport())
        fonte   = QFont("Consolas", 8)
        fonte.setItalic(True)
        painter.setFont(fonte)
        fm = painter.fontMetrics()

        cor_normal = QColor("#4a4a6a")
        cor_hover  = QColor("#8888aa")

        from PySide6.QtGui import QCursor
        mouse_pos = editor.viewport().mapFromGlobal(QCursor.pos())

        bloco  = editor.firstVisibleBlock()
        numero = bloco.blockNumber()
        geo    = editor.blockBoundingGeometry(bloco).translated(editor.contentOffset())
        topo   = int(geo.top())

        fm_editor = editor.fontMetrics()

        while bloco.isValid() and topo <= editor.viewport().height():
            altura = int(editor.blockBoundingRect(bloco).height())
            l1     = numero + 1
            texto  = bloco.text()

            if bloco.isVisible() and _RE_DEF_CLASS_LENS.match(texto) and l1 in usages:
                cnt   = usages[l1]
                label = f"  ·  {cnt} uso{'s' if cnt != 1 else ''}"

                largura_linha = fm_editor.horizontalAdvance(texto)
                x  = int(editor.contentOffset().x()) + largura_linha + 6
                y1 = topo
                y2 = topo + altura
                largura_label = fm.horizontalAdvance(label)
                x2 = x + largura_label

                em_hover = (x <= mouse_pos.x() <= x2 and y1 <= mouse_pos.y() <= y2)
                painter.setPen(cor_hover if em_hover else cor_normal)

                y_texto = topo + (altura + fm.ascent() - fm.descent()) // 2
                painter.drawText(x, y_texto, label)

                nome_fn = _extrair_nome_lens(texto)
                arquivo = getattr(editor, "file_path", None) or ""
                self._lens_rects.append((x, y1, x2, y2, nome_fn, arquivo, l1))

            topo   += altura
            bloco   = bloco.next()
            numero += 1

        painter.end()

def _extrair_nome_lens(texto: str) -> str:
    m = _re.match(r"^\s*(?:async\s+)?(?:def|class)\s+(\w+)", texto)

    return m.group(1) if m else ""

# ══════════════════════════════════════════════════════════════════════
# Worker — pip install em background
# ══════════════════════════════════════════════════════════════════════

class _ThreadInstalador(QThread):
    """Roda `pip install <modulo>` em QThread para não bloquear a UI."""
    concluido = Signal(bool, str)   # (sucesso, mensagem)
    progresso = Signal(str)         # linha de saída do pip em tempo real

    def __init__(self, executavel: str, modulo: str, parent=None):
        super().__init__(parent)
        self._executavel = executavel
        self._modulo     = modulo

    def run(self):
        import subprocess
        try:
            proc = subprocess.Popen(
                [self._executavel, "-m", "pip", "install", self._modulo],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True,
            )
            linhas = []
            for linha in proc.stdout:
                linha = linha.rstrip()
                if linha:
                    linhas.append(linha)
                    self.progresso.emit(linha)
            proc.wait(timeout=60)
            if proc.returncode == 0:
                self.concluido.emit(True,
                    f"'{self._modulo}' instalado com sucesso!\nReinicie a IDE para ativar.")
            else:
                saida_erro = "\n".join(linhas[-10:])[:400]
                self.concluido.emit(False, saida_erro)
        except Exception as e:
            self.concluido.emit(False, str(e))

# ══════════════════════════════════════════════════════════════════════
# CodeEditor
# ══════════════════════════════════════════════════════════════════════

class CodeEditor(_EditorAcoesMixin, _EditorDobramentoMixin, QPlainTextEdit):
    """Editor de código principal da IDE hein."""

    arquivo_salvo   = Signal(str)
    navegar_arquivo = Signal(str, int)  # (caminho_abs, linha) — vindo do outline busca global

    def __init__(self, parent=None, tema: dict = None):
        super().__init__(parent)

        self.file_path:    str | None = None
        self.original_text: str       = ""
        self._tamanho_fonte: int      = _fonte_padrao()
        self._encoding: str           = 'utf-8'
        self._salvando_internamente: bool = False
        self._caminho_projeto: str | None = None

        self.estado       = EstadoEditor()
        self.metricas     = MetricasEditor(self)
        self.auto_indent  = AutoIndentacao(self)
        self.area_numeros = AreaNumerosLinha(self)
        self._regua_erros = ReguaErros(self)
        self._regua_erros.show()

        tema_inicial = tema if tema else tema_global().dados()

        self._realce        = RealceSintaxePython(self.document(), tema_inicial)
        self._painel_busca  : PainelBuscaSubstituicao | None = None
        self._autocomplete  = GerenciadorAutocomplete(self)
        self._ir_definicao  = IrParaDefinicao(self)
        self._find_refs     = FindReferences(self)
        self._multi_cursor  = GerenciadorMultiplosCursores(self)
        self._blocos_recolhidos: set[int] = set()
        self._lens_overlay     = _CodeLensOverlay(self)

        self._erros_lint:      dict = {}
        self._erros_imports:   dict = {}
        self._mensagens_erros: dict = {}

        from .Funcionalidades.validador_imports import ValidadorImports
        self._validador_imports = ValidadorImports(self)
        self._validador_imports.erros_detectados.connect(self._ao_erros_imports)

        self._configurar()
        self._configurar_tema(tema_inicial)
    # ══════════════════════════════════════════════════════════════════
    # Configuração
    # ══════════════════════════════════════════════════════════════════

    def _configurar(self):
        # Adiciona no final do método _configurar():
        self.setFocusPolicy(Qt.ClickFocus)  # ← só recebe foco quando CLICADO, não automaticamente
        self._aplicar_fonte()
        try:
            from _CONFIGURA_.gerenciador_configurar import config_global
            self._limite_linha = int(config_global().obter("editor", "limite_caracteres_por_linha", 0))
            if config_global().obter("editor", "quebra_linha", False):
                self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
            else:
                self.setLineWrapMode(QPlainTextEdit.NoWrap)
        except Exception:
            self._limite_linha = 0
            self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.viewport().setMouseTracking(True)
        self.blockCountChanged.connect(self.metricas.atualizar_margem)
        self.updateRequest.connect(self._atualizar_area_numeros)

        self.cursorPositionChanged.connect(self._destacar_linha_atual)
        self.cursorPositionChanged.connect(self.area_numeros.update)
        self.metricas.atualizar_margem()

        self._outline = PainelOutline(parent=self)
        self._outline.navegar_para_linha.connect(self.ir_para_linha)
        self._outline.navegar_solicitado.connect(self.navegar_arquivo)  # repassa para MainWindow via TabWidget
        self._outline.conectar_editor(self)
        self._atualizar_geometria_outline()
        self._outline.show()
        self.area_numeros.code_lens_clicado.connect(self._find_refs.buscar_com_arquivo)
        self._destacar_linha_atual()

        # Sticky scroll
        from .Ui.sticky_scroll import StickyScroll
        self._sticky = StickyScroll(self)

        # Regua de diagnosticos — atualiza posicao do cursor em tempo real
        self.cursorPositionChanged.connect(self._regua_erros.update)

        # Lint em tempo real
        self._selecoes_lint: list = []
        self._thread_lint: _ThreadLint | None = None
        self._timer_lint = QTimer()
        self._timer_lint.setSingleShot(True)
        self._timer_lint.setInterval(800)
        self._timer_lint.timeout.connect(self._lint_rapido)
        self.textChanged.connect(self._timer_lint.start)

    def abrir_busca(self):
        pass

    def _ao_buscar_inline(self, termo: str):
        if not termo:

            return

        if self._painel_busca:
            self._painel_busca._campo_busca.setText(termo)
            self._painel_busca._buscar()

    def _ao_buscar_inline_anterior(self):
        if self._painel_busca:
            self._painel_busca._buscar_anterior()

    def _ao_buscar_projeto(self, termo: str):
        if hasattr(self, '_outline'):
            self._outline._input_busca.setText(termo)

    def _ao_buscar_lembrar(self, termo: str):
        if hasattr(self, '_outline'):
            self._outline._input_busca.setText(termo)

    def _aplicar_fonte(self):
        fonte = QFont(FONTE_EDITOR, self._tamanho_fonte)
        self.setFont(fonte)
        if hasattr(self, "metricas"):
            self.metricas.atualizar_margem()

    def _configurar_tema(self, tema: dict):
        def c(chave, fb="#e0e0e0"):
            partes = chave.split(".")
            nó = tema
            try:
                for p in partes:
                    nó = nó[p]
                v = str(nó)
                if len(v) == 9 and v.startswith("#"):
                    v = v[:7]

                return v

            except (KeyError, TypeError):

                return tema_global().cor(chave, fb)

        self.setStyleSheet(f"""
            QPlainTextEdit {{
                background-color: {c('editor.fundo', '#0d0d0d')};
                color: {c('editor.texto', '#e0e0e0')};
                selection-background-color: {c('editor.selecao', '#264f78')};
                border: none;
            }}
        """)
        self._cor_linha_ativa        = QColor(c("editor.linha_ativa_fundo", "#141414"))
        self._cor_numero_linha       = QColor(c("editor.numero_linha",       "#3a3a3a"))
        self._cor_numero_linha_ativo = QColor(c("editor.numero_linha_ativo", "#4a90d9"))
        self.area_numeros.cor_texto       = self._cor_numero_linha
        self.area_numeros.cor_texto_ativo = self._cor_numero_linha_ativo
        self.area_numeros.cor_fundo       = QColor(c("editor.fundo_calha", "#000000"))

    def atualizar_tema(self, tema: dict):
        self._configurar_tema(tema)
        self._realce.aplicar_tema(tema)

    def _trocar_realce_por_extensao(self, caminho: str):
        import os
        from .Funcionalidades.realce_sintaxe      import RealceSintaxePython
        from .Funcionalidades.realce_sintaxe_json import RealceSintaxeJSON
        ext  = os.path.splitext(caminho)[1].lower()
        tema = tema_global().dados()
        if ext == '.json' and not isinstance(self._realce, RealceSintaxeJSON):
            self._realce.setDocument(None)
            self._realce = RealceSintaxeJSON(self.document(), tema)
        elif ext != '.json' and not isinstance(self._realce, RealceSintaxePython):
            self._realce.setDocument(None)
            self._realce = RealceSintaxePython(self.document(), tema)

    def _lint_rapido(self):
        """Lança _ThreadLint em background — não bloqueia a UI."""
        if self._thread_lint and self._thread_lint.isRunning():
            self._thread_lint.quit()
            self._thread_lint.wait(200)
        self._thread_lint = _ThreadLint(self.toPlainText())
        self._thread_lint.concluido.connect(self._aplicar_resultados_lint)
        self._thread_lint.start()

    def _aplicar_resultados_lint(self, erros: dict, mensagens: dict):
        """Recebe resultados do _ThreadLint e aplica na UI (roda na UI thread)."""
        from PySide6.QtGui import QTextCharFormat, QColor, QTextCursor, QTextFormat
        self._mensagens_erros.update(mensagens)
        self._selecoes_lint = []
        for linha, valor in erros.items():
            tipo = valor[0] if isinstance(valor, tuple) else valor
            bloco = self.document().findBlockByNumber(linha - 1)
            if not bloco.isValid():
                continue
            sel = QTextEdit.ExtraSelection()
            fmt = QTextCharFormat()
            fmt.setUnderlineStyle(QTextCharFormat.WaveUnderline)
            fmt.setUnderlineColor(QColor("#e05252") if tipo == "error" else QColor("#e5c07b"))
            fmt.setProperty(QTextFormat.UserProperty + 100, True)
            sel.format = fmt
            sel.cursor = QTextCursor(bloco)
            sel.cursor.select(QTextCursor.LineUnderCursor)
            self._selecoes_lint.append(sel)
        # Aplica lint preservando waves do ValidadorImports e demais seleções
        from PySide6.QtGui import QTextFormat as _QTF
        _MARKER = _QTF.UserProperty + 100
        _preservar = [
            s for s in self.extraSelections()
            if s.format.underlineStyle() != QTextCharFormat.WaveUnderline
            or not s.format.property(_MARKER)
        ]
        self.setExtraSelections(_preservar + self._selecoes_lint)
        self._erros_lint = erros
        self._atualizar_gutter_erros()
        self._destacar_linha_atual()

    def _lint_pyflakes(self, codigo: str) -> dict:
        erros = {}
        try:
            import ast as _ast
            from pyflakes.checker import Checker
            from pyflakes import messages as pf_msgs
            tree = compile(codigo, "<editor>", "exec", _ast.PyCF_ONLY_AST)
            checker = Checker(tree, "<editor>")
            for msg in checker.messages:
                linha = msg.lineno
                try:
                    texto = msg.message % msg.message_args
                except Exception:
                    texto = str(msg)
                self._mensagens_erros[linha] = texto
                if isinstance(msg, (pf_msgs.UndefinedName, pf_msgs.UndefinedLocal)):
                    erros[linha] = "error"
                else:
                    erros.setdefault(linha, "warning")
        except ImportError:
            pass
        except Exception:
            pass

        return erros

    # ══════════════════════════════════════════════════════════════════
    # Eventos de mouse
    # ══════════════════════════════════════════════════════════════════

    def mousePressEvent(self, event):
        if self._multi_cursor.ao_click(event):

            return

        if self._ir_definicao.ao_click_mouse(event):

            return

        if event.button() == Qt.LeftButton:
            if self._lens_overlay.checar_clique(event.pos()):

                return

        self._autocomplete.fechar()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._ir_definicao.ao_mover_mouse(event)
        self._lens_overlay.checar_hover(event.pos())
        self._checar_tooltip_erro(event.pos())  # tooltip no texto do erro
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._ir_definicao._limpar_destaque_hover()
        super().leaveEvent(event)

    def _checar_tooltip_erro(self, pos):
        """Mostra tooltip em português ao passar o mouse sobre linha com erro."""
        from PySide6.QtWidgets import QToolTip
        from _TRADUTION_.tradutor_erros import traduzir
        cursor = self.cursorForPosition(pos)
        linha  = cursor.blockNumber() + 1
        erros  = {**self._erros_lint, **self._erros_imports}
        if linha in erros:
            msgs = getattr(self, '_mensagens_erros', {})
            tipo = erros[linha]
            raw  = msgs.get(linha) or ("⚠  Aviso" if tipo == "warning" else "SyntaxError")
            QToolTip.showText(self.viewport().mapToGlobal(pos), traduzir(raw), self.viewport())
        else:
            QToolTip.hideText()

    def closeEvent(self, event):
        try:
            self.viewport().removeEventFilter(self._lens_overlay)
        except RuntimeError:
            pass
        super().closeEvent(event)

    # ══════════════════════════════════════════════════════════════════
    # Resize / área de números / busca
    # ══════════════════════════════════════════════════════════════════

    def _atualizar_geometria_outline(self):
        from _CONFIGURA_ import OUTLINE_LARGURA_MIN
        largura = OUTLINE_LARGURA_MIN
        self._outline.setGeometry(self.width() - largura, 0, largura, self.height())
        self._outline.raise_()
        h_sticky = self._sticky.height() if hasattr(self, '_sticky') and self._sticky.isVisible() else 0
        self.setViewportMargins(self.metricas.largura_area_numeros(), h_sticky, largura + ReguaErros.LARGURA, 0)  # inclui regua

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.area_numeros.setGeometry(
            0, 0, self.metricas.largura_area_numeros(), self.height()
        )
        if hasattr(self, '_regua_erros'):
            from _CONFIGURA_ import OUTLINE_LARGURA_MIN
            x = self.width() - OUTLINE_LARGURA_MIN - ReguaErros.LARGURA
            self._regua_erros.setGeometry(x, 0, ReguaErros.LARGURA, self.height())
        self._atualizar_geometria_outline()
        if hasattr(self, '_regua_erros'):
            self._regua_erros.raise_()  # raise DEPOIS do outline — fica na frente

    def showEvent(self, event):
        super().showEvent(event)
        if self._painel_busca is None:
            self._painel_busca = PainelBuscaSubstituicao(self)

    def _atualizar_area_numeros(self, rect: QRect, dy: int):
        if dy:
            self.area_numeros.scroll(0, dy)
        else:
            self.area_numeros.update(0, rect.y(), self.area_numeros.width(), rect.height())

    def _abrir_busca(self): self.abrir_busca()
    def abrir_substituicao(self):
        if self._painel_busca is None:
            self._painel_busca = PainelBuscaSubstituicao(self)
        self._painel_busca.abrir_substituicao()

    def _abrir_substituicao(self): self.abrir_substituicao()
    def set_projeto(self, caminho: str):
        """Repassa o caminho do projeto para o outline (busca global)."""
        self._caminho_projeto = caminho
        if hasattr(self, '_outline'):
            self._outline.set_projeto(caminho)
        self._autocomplete.set_project_path(caminho)   # ← FALTA ISSO

    # ══════════════════════════════════════════════════════════════════
    # Navegação
    # ══════════════════════════════════════════════════════════════════

    def ir_para_linha(self, numero_linha: int):
        bloco = self.document().findBlockByNumber(numero_linha - 1)
        if bloco.isValid():
            cursor = QTextCursor(bloco)
            self.setTextCursor(cursor)
            self.setFocus()

            def _scroll_topo(b=bloco):
                h = self.fontMetrics().height()
                topo = int(
                    self.blockBoundingGeometry(b)
                    .translated(self.contentOffset())
                    .top()
                )
                self.verticalScrollBar().setValue(max(0, topo - 2 * h))

            QTimer.singleShot(0, _scroll_topo)

    # ══════════════════════════════════════════════════════════════════
    # Arquivo
    # ══════════════════════════════════════════════════════════════════

    def set_file_path(self, caminho: str):
        self.file_path     = caminho
        self.original_text = self.toPlainText()
        self.estado.definir_caminho(caminho)
        self.estado.definir_texto_original(self.original_text)

    def is_modified(self) -> bool:

        return self.toPlainText() != self.original_text

    def load_file(self, caminho: str) -> bool:
        try:
            conteudo, enc = _ler_arquivo(caminho)

            if conteudo == self.toPlainText():
                self._encoding = enc
                if self.file_path != caminho:
                    self.set_file_path(caminho)

                return True

            cursor_atual = self.textCursor()
            linha  = cursor_atual.blockNumber()
            coluna = cursor_atual.positionInBlock()

            # Desabilita undo/redo durante reload — reload do disco nao e desfeito pelo usuario
            self.document().setUndoRedoEnabled(False)
            try:
                doc_cursor = QTextCursor(self.document())
                doc_cursor.beginEditBlock()
                doc_cursor.select(QTextCursor.Document)
                doc_cursor.removeSelectedText()
                doc_cursor.insertText(conteudo)
                doc_cursor.endEditBlock()
            finally:
                self.document().setUndoRedoEnabled(True)

            novo_bloco = self.document().findBlockByNumber(linha)
            if novo_bloco.isValid():
                pos_alvo = novo_bloco.position() + min(coluna, max(0, novo_bloco.length() - 1))
            else:
                pos_alvo = 0
            novo_cursor = QTextCursor(self.document())
            novo_cursor.setPosition(pos_alvo)
            self.setTextCursor(novo_cursor)

            self._encoding = enc
            self.set_file_path(caminho)
            self._trocar_realce_por_extensao(caminho)  # troca para JSON se necessário
            if hasattr(self, '_outline'):
                self._outline.conectar_editor(self)
            QTimer.singleShot(500, self._atualizar_sticky_scroll)
            QTimer.singleShot(600, self._atualizar_code_lens)
            if caminho.endswith('.py') and hasattr(self, '_validador_imports'):
                QTimer.singleShot(900, self._validador_imports.verificar_agora)

            return True

        except Exception as e:
            QMessageBox.critical(None, "Erro ao abrir", str(e))

            return False

    def save_file(self, caminho: str = None) -> bool:
        if caminho is None:
            caminho = self.file_path
        if caminho is None:
            caminho, _ = QFileDialog.getSaveFileName(
                self, "Salvar Como", "",
                "Arquivos Python (*.py);;Todos os arquivos (*)"
            )
            if not caminho:

                return False

        # Captura conteudo na UI thread — toPlainText() nao e thread-safe
        conteudo = self.toPlainText()
        self._salvando_internamente = True
        self._encoding = 'utf-8'
        self.set_file_path(caminho)      # atualiza original_text imediatamente
        self.arquivo_salvo.emit(caminho)  # notifica UI (status bar, reindex) sem esperar disco

        # Escrita em daemon thread — nao bloqueia a UI thread
        def _gravar():
            try:
                with open(caminho, "w", encoding='utf-8') as f:
                    f.write(conteudo)
            except Exception as e:
                from _LOG_.log import log
                log.erro("Editor.py", "save_file._gravar", "falha na escrita", str(e))

        t = threading.Thread(target=_gravar, daemon=True)
        t.start()
        # Mantem flag True ate watcher processar o evento de mudanca do arquivo
        QTimer.singleShot(500, lambda: setattr(self, '_salvando_internamente', False))

        return True

    def _atualizar_code_lens(self):
        """Atualiza usages do CodeLens reusando o indexador da main_window."""
        caminho = getattr(self, "file_path", None)
        if not caminho:

            return

        try:
            idx = getattr(self.window(), "_indexador", None)
            if idx is None:

                return

            usages = idx.consultas.usages_por_arquivo(caminho)
            self.area_numeros.atualizar_usages(usages)
        except Exception:
            pass

    def _atualizar_sticky_scroll(self):
        if hasattr(self, '_sticky'):
            self._sticky._atualizar()

    def _ao_erros_imports(self, erros: dict):
        self._erros_imports = erros
        self._atualizar_gutter_erros()

    def _atualizar_gutter_erros(self):
        merged = {**self._erros_lint, **self._erros_imports}

        if merged:
            log.info(
                "Editor.py",
                "_atualizar_gutter_erros",
                f"gutter atualizado: {len(merged)}"
            )
        self.area_numeros.set_erros(merged)
        if hasattr(self, '_regua_erros'):
            self._regua_erros.set_erros(merged)


    def contextMenuEvent(self, event):
        from _UTILITARIOS_.hein_context_menu import heinContextMenu
        cur     = self.textCursor()
        tem_sel = cur.hasSelection()
        doc     = self.document()

        itens = [
            # ── Histórico ────────────────────────────────────────────
            ("Desfazer",              "mdi.undo",                    self.undo),
            ("Refazer",               "mdi.redo",                    self.redo),
            None,
            # ── Área de transferência ────────────────────────────────
            ("Recortar",              "mdi.content-cut",             self.cut),
            ("Copiar",                "mdi.content-copy",            self.copy),
            ("Colar",                 "mdi.content-paste",           self.paste),
            ("Deletar",               "mdi.delete-outline",          cur.removeSelectedText),
            None,
            ("Selecionar Tudo",       "mdi.select-all",              self.selectAll),
            None,
            # ── Manipulação de linhas ────────────────────────────────
            ("Comentar / Descomentar","mdi.comment-outline",         self.comentar_linha),
            ("Duplicar Linha",        "mdi.content-duplicate",       self.duplicar_linha),
            ("Deletar Linha",         "mdi.minus-box-outline",       self.deletar_linha),
            ("Mover Linha Acima",     "mdi.arrow-up-bold-outline",   self.mover_linha_cima),
            ("Mover Linha Abaixo",    "mdi.arrow-down-bold-outline", self.mover_linha_baixo),
            None,
            # ── Busca ────────────────────────────────────────────────
            ("Buscar",                "mdi.magnify",                 self.abrir_busca),
            ("Buscar e Substituir",   "mdi.find-replace",            self.abrir_substituicao),
            None,
            # ── Navegação ────────────────────────────────────────────
            ("Ir para Definição",     "mdi.arrow-right-circle-outline", self._ir_definicao.ir_para_definicao),
            ("Voltar Definição",      "mdi.arrow-left-circle-outline",  self._ir_definicao.voltar),
            None,
            # ── Dobramento ───────────────────────────────────────────
            ("Recolher Bloco",        "mdi.chevron-up",              self.recolher_bloco),
            ("Expandir Bloco",        "mdi.chevron-down",            self.expandir_bloco),
            None,
            # ── Execução ─────────────────────────────────────────────
            ("Executar Arquivo",      "mdi.play-circle-outline",     self._executar_via_mainwindow),
        ]

        # item de instalar módulo — aparece só quando está numa linha de import inválido
        cursor_pos  = self.cursorForPosition(event.pos())
        linha_texto = cursor_pos.block().text()
        modulo      = self._extrair_modulo_import(linha_texto)
        if modulo and not self._modulo_existe(modulo):
            itens.append(None)
            itens.append((
                f"Instalar '{modulo}' via pip",
                "mdi.package-variant",
                lambda m=modulo: self._instalar_modulo(m),
            ))

        menu = heinContextMenu(parent=self, itens=itens)

        # habilita/desabilita conforme estado
        menu.acao("Desfazer").setEnabled(doc.isUndoAvailable())
        menu.acao("Refazer").setEnabled(doc.isRedoAvailable())
        menu.acao("Recortar").setEnabled(tem_sel)
        menu.acao("Copiar").setEnabled(tem_sel)
        menu.acao("Deletar").setEnabled(tem_sel)

        menu.exec(event.globalPos())

    def _executar_via_mainwindow(self):
        """Sobe na hierarquia de widgets até encontrar a MainWindow e chama executar_codigo."""
        w = self.parent()
        while w is not None:
            if hasattr(w, "executar_codigo"):
                w.executar_codigo()

                return

            w = w.parent()

    @staticmethod
    def _extrair_modulo_import(linha: str):
        import re
        m = re.match(r"^\s*import\s+([\w.]+)", linha)
        if m:

            return m.group(1).split(".")[0]

        m = re.match(r"^\s*from\s+([\w.]+)\s+import", linha)
        if m:

            return m.group(1).split(".")[0]

        return None

    @staticmethod
    def _modulo_existe(nome: str) -> bool:
        import importlib.util
        try:

            return importlib.util.find_spec(nome) is not None

        except (ModuleNotFoundError, ValueError):

            return False

    def _instalar_modulo(self, modulo: str):
        import sys
        from PySide6.QtWidgets import QMessageBox
        resp = QMessageBox.question(
            self, "Instalar Módulo",
            f"Instalar '{modulo}' com pip?\n\n{sys.executable} -m pip install {modulo}",
            QMessageBox.Yes | QMessageBox.No,
        )
        if resp != QMessageBox.Yes:

            return

        sb = self.window().statusBar() if self.window() else None
        if sb:
            sb.showMessage(f"⏳ pip install {modulo}...")

        self._thread_pip = _ThreadInstalador(sys.executable, modulo, self)

        def _ao_progresso(linha: str):
            if sb:
                sb.showMessage(f"⏳ {linha[:120]}")

        def _ao_concluir(sucesso: bool, msg: str):
            if sb:
                sb.clearMessage()
            if sucesso:
                QMessageBox.information(self, "Instalado!", msg)
            else:
                QMessageBox.critical(self, "Erro", f"Falha:\n{msg}")

        self._thread_pip.progresso.connect(_ao_progresso)
        self._thread_pip.concluido.connect(_ao_concluir)
        self._thread_pip.start()
