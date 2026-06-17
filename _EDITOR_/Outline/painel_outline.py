# 📁 _EDITOR_/Outline/painel_outline.py
# -*- coding: utf-8 -*-
import ast
import json
import os
import re

from PySide6.QtCore    import Qt, Signal, QTimer, QThread
from PySide6.QtGui     import QColor
from PySide6.QtWidgets import (

    QWidget, QVBoxLayout, QHBoxLayout, QTreeWidget, QTreeWidgetItem,
    QSizePolicy, QLineEdit, QPushButton, QLabel
)
from _TRADUTION_.tradutor_erros import traduzir

from _CONFIGURA_ import (
    OUTLINE_LARGURA_MIN, OUTLINE_LARGURA_MAX, OUTLINE_TIMER_MS,
    FONTE_OUTLINE, TAMANHO_FONTE_OUTLINE,
    COR_OUTLINE_CLASSE, COR_OUTLINE_FUNCAO, COR_OUTLINE_METODO,
    COR_OUTLINE_METODO_PRIV, COR_OUTLINE_ARQUIVO, COR_OUTLINE_PASTA,
    COR_OUTLINE_CHAVE_JSON, COR_OUTLINE_OBJETO_JSON,
    COR_OUTLINE_TAG_XML, COR_OUTLINE_ITEM,
    COR_SINTAXE_VARIAVEL_ESPECIAL,
)
from _CONFIGURA_.gerenciador_tema import tema_global
from _LOG_.log import log
from .worker_busca     import _WorkerBusca, _MODO_OUTLINE, _MODO_TAREFAS
from .delegate_outline import _DelegateOutline
from .item_outline     import ItemOutline
_ARQ = "painel_outline.py"

# ── Helpers e thread para parsing Python em background ────────────────────────

def _formatar_args_py(args) -> str:
    nomes = [a.arg for a in args.args]
    if args.vararg:  nomes.append(f"*{args.vararg.arg}")
    if args.kwarg:   nomes.append(f"**{args.kwarg.arg}")

    return ", ".join(nomes)

def _nome_call_py(node) -> str:
    func = node.func
    if isinstance(func, ast.Name):

        return func.id

    if isinstance(func, ast.Attribute):
        if isinstance(func.value, ast.Name):

            return f"{func.value.id}.{func.attr}"

        return func.attr

    return ""

def _extrair_chamadas_py(no_func) -> list:
    chamadas, vistas = [], set()
    for sub in ast.walk(no_func):
        if sub is no_func:
            continue
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub is not no_func:
            continue
        if isinstance(sub, ast.Call):
            nome = _nome_call_py(sub)
            if nome and nome not in vistas:
                vistas.add(nome)
                chamadas.append({"texto": f"  └─ {nome}()", "linha": getattr(sub, "lineno", 0)})

    return chamadas

def _extrair_no_py(no, pai_tipo: str):
    if isinstance(no, ast.ClassDef):
        filhos = []
        for f in ast.iter_child_nodes(no):
            d = _extrair_no_py(f, "classe")
            if d:
                filhos.append(d)

        return {"tipo": "classe", "texto": f"class {no.name}", "linha": no.lineno,

                "filhos": filhos, "chamadas": []}
    if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
        prefix = "async def " if isinstance(no, ast.AsyncFunctionDef) else "def "
        tipo   = "metodo" if pai_tipo == "classe" else "funcao"
        if tipo == "metodo" and no.name.startswith("_"):
            tipo = "metodo_priv"

        return {"tipo": tipo,

                "texto": f"{prefix}{no.name}({_formatar_args_py(no.args)})",
                "linha": no.lineno, "filhos": [],
                "chamadas": _extrair_chamadas_py(no)}

    return None

class _ThreadOutlinePy(QThread):
    """Roda ast.parse() em background para não bloquear a UI."""
    concluido = Signal(list, str)   # (nos: list[dict], erro_msg: str)

    def __init__(self, codigo: str, caminho: str):
        super().__init__()
        self._codigo  = codigo
        self._caminho = caminho

    def run(self):
        try:
            arvore = ast.parse(self._codigo, filename=self._caminho or "<editor>")
        except SyntaxError as e:
            self.concluido.emit([], f"linha {e.lineno}: {e.msg}")

            return

        nos = []
        for n in ast.iter_child_nodes(arvore):
            d = _extrair_no_py(n, "")
            if d:
                nos.append(d)
        self.concluido.emit(nos, "")

class PainelOutline(QWidget):
    navegar_solicitado = Signal(str, int)
    navegar_para_linha = Signal(int)

    def __init__(self, parent=None, tema: dict = None):
        super().__init__(parent)
        self.setObjectName("PainelOutline")
        self.setMinimumWidth(OUTLINE_LARGURA_MIN)
        self.setMaximumWidth(OUTLINE_LARGURA_MAX)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)

        self._editor_atual   = None
        self._extensao_atual = ".py"
        self._tema           = tema or {}
        self._projeto_path   = ""
        self._modo_painel    = _MODO_OUTLINE

        self._thread_busca  : QThread | None = None
        self._worker_busca  : _WorkerBusca | None = None
        self._thread_outline: _ThreadOutlinePy | None = None
        self._hash_outline  : int = 0

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(OUTLINE_TIMER_MS)
        self._timer.timeout.connect(self._atualizar)

        self._timer_busca = QTimer(self)
        self._timer_busca.setSingleShot(True)
        self._timer_busca.setInterval(400)
        self._timer_busca.timeout.connect(self._executar_busca)

        self._construir_ui()
        self._aplicar_tema()

    # ──────────────────────────────────────────────────────────────
    # UI
    # ──────────────────────────────────────────────────────────────

    def _construir_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # campos ocultos — controlados pela BarraCentral
        self._input_busca = QLineEdit()
        self._input_busca.textChanged.connect(self._ao_digitar_busca)
        self._input_busca.hide()

        self._btn_outline = QPushButton()
        self._btn_outline.setCheckable(True)
        self._btn_outline.setChecked(True)
        self._btn_outline.clicked.connect(lambda: self._alternar_modo(_MODO_OUTLINE))

        self._btn_tarefas = QPushButton()
        self._btn_tarefas.setCheckable(True)
        self._btn_tarefas.setChecked(False)
        self._btn_tarefas.clicked.connect(lambda: self._alternar_modo(_MODO_TAREFAS))

        self._arvore = QTreeWidget()
        self._arvore.setHeaderHidden(True)
        self._arvore.setIndentation(14)
        self._arvore.setAnimated(True)
        self._arvore.setItemDelegate(_DelegateOutline(self._arvore))
        self._arvore.itemClicked.connect(self._ao_clicar_item)
        self._arvore.itemDoubleClicked.connect(self._ao_clicar_item)

        self._label_status = QLabel("")          # ← adiciona essa linha
        self._label_status.setObjectName("OutlineLabelStatus")
        self._label_status.setAlignment(Qt.AlignCenter)
        self._label_status.hide()

        layout.addWidget(self._arvore)
        layout.addWidget(self._label_status)

    # ──────────────────────────────────────────────────────────────
    # Alternância de modo
    # ──────────────────────────────────────────────────────────────

    def _alternar_modo(self, modo: str):
        self._modo_painel = modo
        self._btn_outline.setChecked(modo == _MODO_OUTLINE)
        self._btn_tarefas.setChecked(modo == _MODO_TAREFAS)

        if modo == _MODO_TAREFAS:
            self._input_busca.setText("LEMBRAR:")
            # _ao_digitar_busca dispara automaticamente via textChanged
        else:
            termo = self._input_busca.text().strip()
            if termo:
                self._executar_busca()
            else:
                self._atualizar()

    # ──────────────────────────────────────────────────────────────
    # Busca global
    # ──────────────────────────────────────────────────────────────

    def _ao_digitar_busca(self, texto: str):
        self._timer_busca.start()

    def _executar_busca(self):
        termo = self._input_busca.text().strip()
        log.info(_ARQ, "_executar_busca", f"termo='{termo}' projeto='{self._projeto_path}' modo={self._modo_painel}")

        if not termo:
            self._label_status.hide()
            self._atualizar()

            return

        if not self._projeto_path:
            log.aviso(_ARQ, "_executar_busca", "projeto_path vazio — busca abortada")
            self._label_status.setText("⚠ Nenhum projeto aberto.")
            self._label_status.show()

            return

        self._cancelar_busca()
        self._arvore.clear()
        self._label_status.setText("🔍 Buscando...")
        self._label_status.show()

        self._worker_busca = _WorkerBusca(self._projeto_path, termo, self._modo_painel)
        self._thread_busca = QThread()   # sem parent — controlamos ciclo de vida manualmente
        self._worker_busca.moveToThread(self._thread_busca)
        self._thread_busca.started.connect(self._worker_busca.executar)
        self._worker_busca.resultado.connect(self._ao_receber_resultado)
        self._worker_busca.concluido.connect(self._ao_busca_concluida)
        log.info(_ARQ, "_executar_busca", "thread iniciada")
        self._thread_busca.start()

    def _ao_busca_concluida(self):
        log.info(_ARQ, "_ao_busca_concluida", "worker concluiu — encerrando thread")
        thread = self._thread_busca
        self._thread_busca = None   # zera ANTES de chamar quit/wait — evita RuntimeError
        self._worker_busca = None
        if thread is not None:
            try:
                thread.quit()
                thread.wait(1000)
            except RuntimeError as e:
                log.aviso(_ARQ, "_ao_busca_concluida", f"thread já morta (ok): {e}")

    def _cancelar_busca(self):
        log.info(_ARQ, "_cancelar_busca", "cancelando busca anterior se existir")
        worker = self._worker_busca
        thread = self._thread_busca
        # zera refs ANTES de qualquer operação — evita acesso a objeto deletado
        self._worker_busca = None
        self._thread_busca = None

        if worker is not None:
            try:
                worker.parar()
            except Exception as e:
                log.aviso(_ARQ, "_cancelar_busca", f"erro ao parar worker: {e}")

        if thread is not None:
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(500)
            except RuntimeError as e:
                log.aviso(_ARQ, "_cancelar_busca", f"thread já deletada (ok): {e}")

    def _ao_receber_resultado(self, resultados: list):
        log.info(_ARQ, "_ao_receber_resultado", f"{len(resultados)} ocorrência(s)")
        self._arvore.clear()

        if not resultados:
            self._label_status.setText("Nenhum resultado encontrado.")
            self._label_status.show()

            return

        self._label_status.hide()

        t = tema_global()
        c_arquivo = t.cor("painel_outline.cor_arquivo", COR_OUTLINE_ARQUIVO)
        c_linha   = t.cor("editor.sintaxe.string",      COR_OUTLINE_CHAVE_JSON)

        por_arquivo: dict[str, list] = {}
        for caminho_rel, caminho_abs, num_linha, texto_linha in resultados:
            por_arquivo.setdefault(caminho_rel, []).append((caminho_abs, num_linha, texto_linha))

        for caminho_rel, ocorrencias in por_arquivo.items():
            nome_arq = os.path.basename(caminho_rel)
            pai = ItemOutline(f"{nome_arq}  ({len(ocorrencias)})", "", 0, "arquivo")
            pai.setForeground(0, QColor(c_arquivo))
            pai.setToolTip(0, caminho_rel)

            for caminho_abs, num_linha, texto_linha in ocorrencias:
                texto_item = f"{num_linha}:  {texto_linha.strip()}"
                filho = ItemOutline(texto_item, caminho_abs, num_linha, "item", pai)
                filho.setForeground(0, QColor(c_linha))

            pai.setExpanded(True)
            self._arvore.addTopLevelItem(pai)

        log.ok(_ARQ, "_ao_receber_resultado", f"{len(por_arquivo)} arquivo(s) com resultados")

    # ──────────────────────────────────────────────────────────────
    # Tema
    # ──────────────────────────────────────────────────────────────

    def _c(self, chave_propria: str, chave_fallback: str, default: str) -> str:
        t = tema_global()
        v = t.cor(f"painel_outline.{chave_propria}", "")
        if v:

            return v

        return t.cor(chave_fallback, default)

    def _aplicar_tema(self):
        fundo       = self._c("fundo",            "editor.fundo",             "#080808")
        texto       = self._c("texto",            "editor.texto",             "#c0c0c0")
        hover       = self._c("item_hover",       "editor.linha_ativa_fundo", "#1a1a2e")
        selecionado = self._c("item_selecionado", "editor.selecao",           "#264f78")
        borda       = self._c("borda",            "interface.borda",          "#222222")
        texto_fraco = self._c("texto_fraco",      "interface.texto_fraco",    "#888888")

        t = tema_global()
        btn_ativo   = t.cor("interface.borda_foco",       "#4a90d9")
        btn_inativo = t.cor("interface.fundo_item_hover", "#1a1a2e")
        btn_texto   = t.cor("interface.texto",            "#e0e0e0")
        input_fundo = t.cor("interface.fundo_item_hover", "#1a1a2e")
        input_borda = t.cor("interface.borda",            "#333333")

        try:
            from _CONFIGURA_.gerenciador_configurar import config_global
            _fonte = config_global().obter("outline", "fonte",          FONTE_OUTLINE)
            _pt    = int(config_global().obter("outline", "tamanho_fonte", TAMANHO_FONTE_OUTLINE))
        except Exception:
            _fonte = FONTE_OUTLINE
            _pt    = TAMANHO_FONTE_OUTLINE

        self._arvore.setStyleSheet(f"""
                    QTreeWidget {{
                        background: {fundo};
                        color: {texto};
                        border: none;
                        font-family: '{_fonte}';
                        font-size: {_pt}pt;
                    }}
                    QTreeWidget::item          {{ padding: 2px 4px; }}
                    QTreeWidget::item:hover    {{ background: {hover}; }}
                    QTreeWidget::item:selected {{ background: {selecionado}; color: #ffffff; }}
                """)
        self._label_status.setStyleSheet(f"""
            QLabel#OutlineLabelStatus {{
                color: {texto_fraco};
                font-family: '{_fonte}';
                font-size: {_pt}pt;
                padding: 8px;
            }}
        """)
        self.setStyleSheet(f"background: {fundo};")

    def atualizar_tema(self, tema: dict = None):
        if tema is not None:
            self._tema = tema
        self._aplicar_tema()
        self._atualizar()

    # ──────────────────────────────────────────────────────────────
    # Cores dos símbolos
    # ──────────────────────────────────────────────────────────────

    def _cor_tipo(self, tipo: str) -> QColor:
        t = tema_global()
        mapa = {
            "classe":      ("painel_outline.cor_classe",         "editor.sintaxe.palavra_chave",     COR_OUTLINE_CLASSE),
            "funcao":      ("painel_outline.cor_funcao",         "editor.sintaxe.funcao",            COR_OUTLINE_FUNCAO),
            "metodo":      ("painel_outline.cor_metodo",         "editor.sintaxe.funcao",            COR_OUTLINE_METODO),
            "metodo_priv": ("painel_outline.cor_metodo_privado", "editor.sintaxe.variavel_especial", COR_OUTLINE_METODO_PRIV),
            "arquivo":     ("painel_outline.cor_arquivo",        "editor.texto",                     COR_OUTLINE_ARQUIVO),
            "pasta":       ("painel_outline.cor_pasta",          "interface.texto_fraco",            COR_OUTLINE_PASTA),
            "chave":       ("painel_outline.cor_chave_json",     "editor.sintaxe.string",            COR_OUTLINE_CHAVE_JSON),
            "objeto":      ("painel_outline.cor_objeto_json",    "editor.sintaxe.numero",            COR_OUTLINE_OBJETO_JSON),
            "tag":         ("painel_outline.cor_tag_xml",        "editor.sintaxe.palavra_chave",     COR_OUTLINE_TAG_XML),
            "item":        ("painel_outline.cor_item",           "editor.sintaxe.pontuacao",         COR_OUTLINE_ITEM),
        }
        chave_tema, chave_fallback, hardcoded = mapa.get(
            tipo, ("painel_outline.cor_item", "editor.sintaxe.pontuacao", COR_OUTLINE_ITEM)
        )
        v = t.cor(chave_tema, "")
        if v:

            return QColor(v)

        v = t.cor(chave_fallback, "")
        if v:

            return QColor(v)

        return QColor(hardcoded)

    # ──────────────────────────────────────────────────────────────
    # API pública
    # ──────────────────────────────────────────────────────────────

    def conectar_editor(self, editor):
        if self._editor_atual:
            try:
                self._editor_atual.textChanged.disconnect(self._agendar_atualizacao)
            except RuntimeError:
                pass
        self._editor_atual = editor
        if editor and getattr(editor, "file_path", None):
            self._extensao_atual = os.path.splitext(editor.file_path)[1].lower()
        else:
            self._extensao_atual = ".py"
        if editor:
            editor.textChanged.connect(self._agendar_atualizacao)
            self._timer.start(200)
        else:
            self._arvore.clear()

    def set_editor(self, editor):
        self.conectar_editor(editor)

    def set_projeto(self, caminho: str):
        log.info(_ARQ, "set_projeto", f"projeto definido: '{caminho}'")
        self._projeto_path = caminho

    def atualizar(self):
        self._atualizar()

    # ──────────────────────────────────────────────────────────────
    # Atualização do outline
    # ──────────────────────────────────────────────────────────────

    def _agendar_atualizacao(self):
        if not self._input_busca.text().strip():
            self._timer.start()

    def _atualizar(self):
        if self._input_busca.text().strip():

            return

        self._arvore.clear()
        self._label_status.hide()

        if self._modo_painel == _MODO_TAREFAS:

            return

        if not self._editor_atual:

            return

        ext    = self._extensao_atual
        codigo = self._editor_atual.toPlainText()

        if ext == ".json":
            self._popular_arvore_dict(self._analisar_json(codigo))
        elif ext in (".xml", ".html", ".htm"):
            self._popular_arvore_dict(self._analisar_xml(codigo))
        elif ext in (".yml", ".yaml"):
            self._popular_arvore_dict(self._analisar_yaml(codigo))
        else:
            self._iniciar_thread_outline(codigo)

    # ──────────────────────────────────────────────────────────────
    # Python
    # ──────────────────────────────────────────────────────────────

    def _construir_arvore_python(self, codigo: str):
        caminho = getattr(self._editor_atual, "file_path", None) or ""
        try:
            arvore_ast = ast.parse(codigo, filename=caminho or "<editor>")
            self._label_status.hide()
        except SyntaxError as e:
            self._label_status.setText(f"⚠ linha {e.lineno}: {traduzir(e.msg)}")
            self._label_status.show()
            self._construir_arvore_python_regex(codigo, caminho)

            return

        for no in ast.iter_child_nodes(arvore_ast):
            self._adicionar_no(no, self._arvore.invisibleRootItem(), caminho, pai_tipo="")

    def _construir_arvore_python_regex(self, codigo: str, caminho: str):
        """Fallback com regex quando há SyntaxError — mantém outline visível."""
        for i, linha in enumerate(codigo.splitlines(), 1):
            m = re.match(r"^\s*(async\s+def|def|class)\s+(\w+)", linha)
            if not m:
                continue
            tipo_kw = m.group(1).strip()
            nome    = m.group(2)
            tipo    = "classe" if tipo_kw == "class" else "funcao"
            texto   = f"class {nome}" if tipo == "classe" else f"{tipo_kw} {nome}(...)"
            item    = ItemOutline(texto, caminho, i, tipo)
            item.setForeground(0, self._cor_tipo(tipo))
            self._arvore.addTopLevelItem(item)

    def _adicionar_no(self, no: ast.AST, pai: QTreeWidgetItem, caminho: str, pai_tipo: str):
        if isinstance(no, ast.ClassDef):
            texto = f"class {no.name}"
            item  = ItemOutline(texto, caminho, no.lineno, "classe", pai)
            item.setData(0, Qt.UserRole, "classe")
            item.setForeground(0, self._cor_tipo("classe"))
            for filho in ast.iter_child_nodes(no):
                self._adicionar_no(filho, item, caminho, pai_tipo="classe")
            item.setExpanded(True)

        elif isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args_txt = self._formatar_args(no.args)
            prefix   = "async def " if isinstance(no, ast.AsyncFunctionDef) else "def "
            tipo     = "metodo" if pai_tipo == "classe" else "funcao"
            if tipo == "metodo" and no.name.startswith("_"):
                tipo = "metodo_priv"
            texto = f"{prefix}{no.name}({args_txt})"
            item  = ItemOutline(texto, caminho, no.lineno, tipo, pai)
            item.setData(0, Qt.UserRole, tipo)
            item.setForeground(0, self._cor_tipo(tipo))
            self._adicionar_chamadas(no, item, caminho)
            if item.childCount() > 0:
                item.setExpanded(False)  # recolhido por padrão — usuário expande clicando

    def _adicionar_chamadas(self, no_func: ast.AST, pai: QTreeWidgetItem, caminho: str):
        """Popula filhos do item com as funções chamadas dentro do corpo."""
        t = tema_global()
        cor = t.cor("painel_outline.cor_chamada", "")
        if not cor:
            cor = t.cor("interface.texto_fraco", "#666666")

        vistas = set()
        for sub in ast.walk(no_func):
            # pula o próprio nó raiz
            if sub is no_func:
                continue
            # não entra em funções aninhadas
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub is not no_func:
                continue
            if isinstance(sub, ast.Call):
                nome_chamada = self._nome_da_call(sub)
                if not nome_chamada or nome_chamada in vistas:
                    continue
                vistas.add(nome_chamada)
                linha_call = getattr(sub, "lineno", 0)
                filho = ItemOutline(f"  └─ {nome_chamada}()", caminho, linha_call, "chamada", pai)
                filho.setForeground(0, QColor(cor))

    @staticmethod
    def _nome_da_call(node: ast.Call) -> str:
        """Extrai o nome legível de um ast.Call."""
        func = node.func
        if isinstance(func, ast.Name):

            return func.id

        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name):

                return f"{func.value.id}.{func.attr}"

            return func.attr

        return ""

    # ──────────────────────────────────────────────────────────────
    # Outros formatos
    # ──────────────────────────────────────────────────────────────

    def _analisar_json(self, codigo: str) -> list:
        try:

            return self._json_para_itens(json.loads(codigo))

        except json.JSONDecodeError:

            return self._analisar_json_regex(codigo)

    def _json_para_itens(self, dados, nome="raiz") -> list:
        itens = []
        if isinstance(dados, dict):
            pai = {"tipo": "objeto", "nome": nome, "linha": 1, "filhos": []}
            for chave, valor in dados.items():
                if isinstance(valor, (dict, list)):
                    pai["filhos"].extend(self._json_para_itens(valor, chave))
                else:
                    pai["filhos"].append({"tipo": "chave", "nome": chave, "valor": repr(valor)[:30], "linha": 1})
            itens.append(pai)
        elif isinstance(dados, list):
            for i, item in enumerate(dados[:50]):
                if isinstance(item, (dict, list)):
                    itens.extend(self._json_para_itens(item, f"[{i}]"))
                else:
                    itens.append({"tipo": "item", "nome": f"[{i}]", "valor": repr(item)[:50], "linha": 1})

        return itens

    def _analisar_json_regex(self, codigo: str) -> list:
        itens = []
        for i, linha in enumerate(codigo.splitlines(), 1):
            m = re.search(r'"(\w+)":', linha)
            if m:
                itens.append({"tipo": "chave", "nome": m.group(1), "valor": linha.strip(), "linha": i})

        return itens

    def _analisar_xml(self, codigo: str) -> list:
        itens = []
        for i, linha in enumerate(codigo.splitlines(), 1):
            m = re.match(r"^\s*<(\w+)", linha)
            if m and not re.match(r"^\s*</", linha):
                itens.append({"tipo": "tag", "nome": m.group(1), "linha": i})

        return itens

    def _analisar_yaml(self, codigo: str) -> list:
        itens = []
        for i, linha in enumerate(codigo.splitlines(), 1):
            m = re.match(r"^(\w+):", linha)
            if m:
                itens.append({"tipo": "chave", "nome": m.group(1), "valor": linha.strip(), "linha": i})
            elif linha.strip().startswith("-"):
                itens.append({"tipo": "item", "nome": linha.strip()[:30], "valor": "", "linha": i})

        return itens

    def _popular_arvore_dict(self, itens: list):
        caminho = getattr(self._editor_atual, "file_path", "") or ""
        for item in itens:
            tipo = item.get("tipo", "item")
            texto = (f"{{ {item['nome']} }}"                         if tipo == "objeto"
                     else f"{item['nome']}: {item.get('valor', '')}"  if tipo == "chave"
                     else f"<{item['nome']}>"                         if tipo == "tag"
                     else item.get("nome", "item"))
            item_arv = ItemOutline(texto, caminho, item.get("linha", 1), tipo)
            item_arv.setForeground(0, self._cor_tipo(tipo))
            for filho in item.get("filhos", []):
                self._adicionar_filho_dict(item_arv, filho, caminho)
            self._arvore.addTopLevelItem(item_arv)

    def _adicionar_filho_dict(self, pai, item: dict, caminho: str):
        tipo  = item.get("tipo", "item")
        texto = (f"{item['nome']}: {item.get('valor', '')}" if tipo == "chave"
                 else item.get("nome", "item"))
        filho = ItemOutline(texto, caminho, item.get("linha", 1), tipo, pai)
        filho.setForeground(0, self._cor_tipo(tipo))

    # ──────────────────────────────────────────────────────────────
    # Eventos
    # ──────────────────────────────────────────────────────────────

    # ──────────────────────────────────────────────────────────────
    # Outline Python — async (não bloqueia UI)
    # ──────────────────────────────────────────────────────────────

    def _iniciar_thread_outline(self, codigo: str):
        """Lança _ThreadOutlinePy; pula se o código não mudou."""
        h = hash(codigo)
        if h == self._hash_outline:

            return

        self._hash_outline = h
        if self._thread_outline and self._thread_outline.isRunning():
            self._thread_outline.quit()
            self._thread_outline.wait(200)
        caminho = getattr(self._editor_atual, "file_path", None) or ""
        self._thread_outline = _ThreadOutlinePy(codigo, caminho)
        self._thread_outline.concluido.connect(self._aplicar_arvore_python)
        self._thread_outline.start()

    def _aplicar_arvore_python(self, nos: list, erro_msg: str):
        """Recebe resultado do _ThreadOutlinePy e monta a árvore (roda na UI thread)."""
        self._arvore.clear()
        caminho = getattr(self._editor_atual, "file_path", None) or "" if self._editor_atual else ""
        if erro_msg:
            from _TRADUTION_.tradutor_erros import traduzir as _traduzir
            self._label_status.setText(f"⚠ {_traduzir(erro_msg)}")
            self._label_status.show()
            if self._editor_atual:
                self._construir_arvore_python_regex(self._editor_atual.toPlainText(), caminho)

            return

        self._label_status.hide()
        for nd in nos:
            self._adicionar_no_de_dados(nd, self._arvore.invisibleRootItem(), caminho)

    def _adicionar_no_de_dados(self, dados: dict, pai, caminho: str):
        """Cria QTreeWidgetItem a partir de um dicionário de dados."""
        tipo  = dados["tipo"]
        item  = ItemOutline(dados["texto"], caminho, dados["linha"], tipo, pai)
        item.setData(0, Qt.UserRole, tipo)
        item.setForeground(0, self._cor_tipo(tipo))
        for filho in dados.get("filhos", []):
            self._adicionar_no_de_dados(filho, item, caminho)
        cor = tema_global().cor("painel_outline.cor_chamada", "") or               tema_global().cor("interface.texto_fraco", "#666666")
        for ch in dados.get("chamadas", []):
            c = ItemOutline(ch["texto"], caminho, ch["linha"], "chamada", item)
            c.setForeground(0, QColor(cor))
        if tipo == "classe":
            item.setExpanded(True)
        elif dados.get("chamadas"):
            item.setExpanded(False)

    def _ao_clicar_item(self, item: QTreeWidgetItem, _coluna: int = 0):
        if not isinstance(item, ItemOutline) or item.linha <= 0:

            return

        if item.caminho_arquivo:
            self.navegar_solicitado.emit(item.caminho_arquivo, item.linha)
        self.navegar_para_linha.emit(item.linha)

    # ──────────────────────────────────────────────────────────────
    # Utilitários
    # ──────────────────────────────────────────────────────────────

    @staticmethod
    def _formatar_args(args: ast.arguments) -> str:
        nomes = [arg.arg for arg in args.args]
        if args.vararg:
            nomes.append(f"*{args.vararg.arg}")
        if args.kwarg:
            nomes.append(f"**{args.kwarg.arg}")

        return ", ".join(nomes)
