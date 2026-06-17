# 📁 _EDITOR_/Autocomplete/autocomplete.py
# -*- coding: utf-8 -*-
# 📁 _EDITOR_/Autocomplete/autocomplete.py
"""
Autocomplete profissional para a IDE hein.

Worker roda no Python do hein (sys.executable).
O código do usuário vai em arquivo temporário — evita problemas
com aspas, chaves e caracteres especiais no JSON.
Pacotes do projeto do usuário são encontrados via autocomplete.json.
Snippets do usuário também vêm do autocomplete.json.
"""
import os
import sys
import json
import tempfile
import subprocess
import threading
from _LOG_.log import log
_ARQ = "autocomplete.py"
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QAbstractItemView, QLabel
from PySide6.QtCore    import Qt, Signal, QTimer, QThread
from PySide6.QtGui     import QFont, QColor
_WORKER_PATH  = os.path.join(os.path.dirname(__file__), "autocomplete_worker.py")
_PYTHON_hein = sys.executable

_RAIZ_hein  = os.path.dirname(os.path.dirname(__file__))
_CONFIG_PATH = os.path.join(_RAIZ_hein, "_CONFIGURA_", "autocomplete.json")

_ICONE = {
    "module":    "📦", "class":    "🔷", "instance":  "🔹",
    "function":  "🔵", "param":    "📌", "keyword":   "🔑",
    "statement": "📄", "import":   "📥", "path":      "📂",
    "property":  "⚙",  "snippet":  "✨",
}
_COR = {
    "module":    "#98c379", "class":    "#56b6c2", "instance":  "#e0e0e0",
    "function":  "#61afef", "param":    "#e5c07b", "keyword":   "#c678dd",
    "statement": "#abb2bf", "import":   "#98c379", "snippet":   "#e5c07b",
}

def _carregar_snippets() -> dict:
    try:
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            dados = json.load(f).get("snippets", {})

            return {k: v for k, v in dados.items() if not k.startswith("_")}

    except Exception:

        return {}

def _salvar_codigo_temp(codigo: str) -> str | None:
    """Salva o código em arquivo temporário e retorna o caminho."""
    try:
        tmp = tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", encoding="utf-8",
            delete=False, prefix="hein_ac_"
        )
        tmp.write(codigo)
        tmp.flush()
        tmp.close()

        return tmp.name

    except Exception:

        return None

# ══════════════════════════════════════════════════════════════════════════════
# WorkerSubprocess
# ══════════════════════════════════════════════════════════════════════════════

class WorkerSubprocess:
    def __init__(self, project_path: str):
        self._project_path = project_path
        self._proc         = None
        self._pronto       = False
        self._lock         = threading.Lock()

    def iniciar(self) -> bool:
        try:
            self._proc = subprocess.Popen(
                [_PYTHON_hein, "-X", "utf8", _WORKER_PATH],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True,
                encoding="utf-8", bufsize=1,
            )
            linha = self._proc.stdout.readline()
            if not linha:
                err = self._proc.stderr.read()
                log.erro(_ARQ, "iniciar", "Worker não respondeu", str(err))

                return False

            msg = json.loads(linha.strip())
            if msg.get("ready"):
                self._pronto = True
                log.ok(_ARQ, "iniciar", "Worker pronto", str(_PYTHON_hein))

                return True

            if msg.get("error") == "jedi_not_found":
                log.aviso(_ARQ, "iniciar", "Jedi não encontrado", f"Instale: {_PYTHON_hein} -m pip install jedi")

            return False

        except Exception as e:
            log.erro(_ARQ, "iniciar", "Falha ao iniciar worker", str(e))

            return False

    def consultar(self, payload: dict) -> dict | None:
        if not self._pronto or not self._proc:

            return None

        with self._lock:
            try:
                payload["project_path"] = self._project_path
                linha = json.dumps(payload, ensure_ascii=False) + "\n"
                self._proc.stdin.write(linha)
                self._proc.stdin.flush()
                resposta = self._proc.stdout.readline()
                if not resposta:
                    err = self._proc.stderr.read()
                    log.erro(_ARQ, "consultar", "Worker encerrou", str(err))
                    self._pronto = False

                    return None

                return json.loads(resposta.strip())

            except Exception as e:
                log.erro(_ARQ, "consultar", "Erro na consulta", str(e))
                self._pronto = False

                return None

    def encerrar(self):
        if self._proc:
            try:
                self._proc.terminate()
            except Exception:
                pass
            self._proc   = None
            self._pronto = False

# ══════════════════════════════════════════════════════════════════════════════
# _ConsultaThread
# ══════════════════════════════════════════════════════════════════════════════

class _ConsultaThread(QThread):
    resultado = Signal(dict, int)   # resposta + geração

    def __init__(self, worker: WorkerSubprocess, payload: dict,
                 geracao: int = 0, tmp_path: str | None = None):
        super().__init__()
        self._worker   = worker
        self._payload  = payload
        self._geracao  = geracao
        self._tmp_path = tmp_path

    def run(self):
        resposta = self._worker.consultar(self._payload)
        if self._tmp_path:
            try:
                os.remove(self._tmp_path)
            except Exception:
                pass
        if resposta:
            self.resultado.emit(resposta, self._geracao)

# ══════════════════════════════════════════════════════════════════════════════
# TooltipSignature
# ══════════════════════════════════════════════════════════════════════════════

class TooltipSignature(QLabel):
    def __init__(self, editor):
        super().__init__(editor)
        self._editor = editor
        self.setWindowFlags(Qt.ToolTip)
        self.setFont(QFont("Consolas", 10))
        self.setTextFormat(Qt.RichText)
        self.setStyleSheet("""
            QLabel {
                background-color: #1a1a2e;
                color: #e0e0e0;
                border: 1px solid #4a90d9;
                border-radius: 4px;
                padding: 4px 12px;
            }
        """)
        self.hide()

    def mostrar(self, signatures: list):
        if not signatures:
            self.hide()

            return

        sig    = signatures[0]
        nome   = sig.get("name", "")
        idx    = sig.get("index", -1)
        params = sig.get("params", [])
        partes = []
        for i, p in enumerate(params):
            np = p.get("name", "")
            if i == idx:
                partes.append(f'<b style="color:#e5c07b">{np}</b>')
            else:
                partes.append(f'<span style="color:#abb2bf">{np}</span>')
        self.setText(
            f'<span style="color:#61afef">{nome}</span>'
            f'({", ".join(partes)})'
        )
        self.adjustSize()
        ponto = self._editor.cursorRect().topLeft()
        ponto.setY(ponto.y() - self.height() - 6)
        self.move(self._editor.mapToGlobal(ponto))
        self.show()
        self.raise_()

    def fechar(self):
        self.hide()

# ══════════════════════════════════════════════════════════════════════════════
# ListaAutocomplete
# ══════════════════════════════════════════════════════════════════════════════

class ListaAutocomplete(QListWidget):
    sugestao_confirmada = Signal(str, int, str)

    def __init__(self, editor):
        super().__init__(editor)
        self._editor  = editor
        self._prefixo = ""
        self.setWindowFlags(Qt.ToolTip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setMaximumHeight(220)
        self.setMinimumWidth(260)
        self.setMaximumWidth(520)
        self.setFont(QFont("Consolas", 11))
        self.setStyleSheet("""
            QListWidget {
                background-color: #1a1a2e;
                color: #e0e0e0;
                border: 1px solid #4a90d9;
                border-radius: 4px;
                padding: 2px;
                outline: none;
            }
            QListWidget::item              { padding: 3px 8px; border-radius: 2px; }
            QListWidget::item:hover        { background-color: #264f78; }
            QListWidget::item:selected     { background-color: #2d5a8e; color: #ffffff; }
            QScrollBar:vertical            { width: 6px; background: transparent; }
            QScrollBar::handle:vertical    { background: #3a3a3a; border-radius: 3px; }
        """)
        self.itemClicked.connect(self._ao_clicar)
        self.hide()

    def mostrar_sugestoes(self, sugestoes: list, prefixo: str):
        self._prefixo = prefixo
        self.clear()
        for s in sugestoes:
            tipo  = s.get("type", "statement")
            icone = _ICONE.get(tipo, "•")
            assin = f"  {s['signature']}" if s.get("signature") else ""
            item  = QListWidgetItem(f"{icone}  {s['name']}{assin}")
            item.setData(Qt.UserRole,     s["name"])
            item.setData(Qt.UserRole + 1, tipo)
            item.setData(Qt.UserRole + 2, s.get("conteudo", ""))
            item.setToolTip(s.get("description", ""))
            item.setForeground(QColor(_COR.get(tipo, "#e0e0e0")))
            self.addItem(item)
        if self.count() == 0:
            self.hide()

            return

        self.setCurrentRow(0)
        ponto = self._editor.cursorRect().bottomLeft()
        self.move(self._editor.mapToGlobal(ponto))
        self.adjustSize()
        self.setFixedWidth(max(260, self.sizeHintForColumn(0) + 24))
        self.show()
        self.raise_()

    def fechar(self):
        self.hide()
        self.clear()

    def navegar(self, direcao: int):
        nova = max(0, min(self.count() - 1, self.currentRow() + direcao))
        self.setCurrentRow(nova)

    def confirmar(self):
        item = self.currentItem()
        if item:
            self.sugestao_confirmada.emit(
                item.data(Qt.UserRole),
                len(self._prefixo),
                item.data(Qt.UserRole + 1),
            )
            self.fechar()

    def _ao_clicar(self, item: QListWidgetItem):
        self.sugestao_confirmada.emit(
            item.data(Qt.UserRole),
            len(self._prefixo),
            item.data(Qt.UserRole + 1),
        )
        self.fechar()

# ══════════════════════════════════════════════════════════════════════════════
# GerenciadorAutocomplete
# ══════════════════════════════════════════════════════════════════════════════

class GerenciadorAutocomplete:
    """
    Ponto de entrada usado pelo Editor.
    Worker roda no .venv do hein.
    Código do usuário vai em arquivo temporário — sem problemas de encoding no JSON.
    Snippets e configuração de ambiente vêm do autocomplete.json.
    """

    def __init__(self, editor):
        self._editor       = editor
        self._lista        = ListaAutocomplete(editor)
        self._tooltip      = TooltipSignature(editor)
        self._project_path = None
        self._worker:  WorkerSubprocess | None = None
        self._threads: list = []  # mantém threads vivas até terminarem
        self._snippets: dict = _carregar_snippets()
        self._gen: int = 0  # descarta respostas de queries antigas

        self._lista.sugestao_confirmada.connect(self._inserir_sugestao)
        self._geracao = 0

        self._timer_complete = QTimer()
        self._timer_complete.setSingleShot(True)
        self._timer_complete.setInterval(300)
        self._timer_complete.timeout.connect(self._calcular_complete)

        self._timer_sig = QTimer()
        self._timer_sig.setSingleShot(True)
        self._timer_sig.setInterval(120)
        self._timer_sig.timeout.connect(self._calcular_signature)

    # ── Projeto ───────────────────────────────────────────────────────────────

    def set_project_path(self, path: str | None):
        if path == self._project_path:

            return

        self._project_path = path
        self._snippets = _carregar_snippets()
        if self._worker:
            self._worker.encerrar()
            self._worker = None
        if not path:

            return

        worker = WorkerSubprocess(path)
        if worker.iniciar():
            self._worker = worker
        else:
            log.erro(_ARQ, "set_projeto", "Worker não iniciou")

    # ── API pública ───────────────────────────────────────────────────────────

    def _tentar_reiniciar_worker(self):
        """Reinicia o worker em background se ele morreu. Não bloqueia a UI."""
        if self._worker and self._worker._pronto:

            return                          # está vivo, nada a fazer

        if getattr(self, '_reiniciando', False):

            return                          # restart já em andamento

        if not self._project_path:

            return

        if self._worker:
            self._worker.encerrar()
            self._worker = None
        self._reiniciando = True

        def _fazer():
            worker = WorkerSubprocess(self._project_path)
            if worker.iniciar():
                self._worker = worker
                log.ok(_ARQ, "_tentar_reiniciar_worker", "Worker reiniciado")
            else:
                log.erro(_ARQ, "_tentar_reiniciar_worker", "Worker não reiniciou")
            self._reiniciando = False

        threading.Thread(target=_fazer, daemon=True).start()

    # ── API pública ───────────────────────────────────────────────────────────

    def interceptar_tecla(self, event) -> bool:
        if not self._lista.isVisible():

            return False

        key = event.key()
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self._lista.confirmar()

            return True

        if key == Qt.Key_Escape:
            self.fechar()

            return True

        if key == Qt.Key_Up:
            self._lista.navegar(-1)

            return True

        if key == Qt.Key_Down:
            self._lista.navegar(1)

            return True

        return False

    def ao_tecla_pressionada(self):
        self._timer_complete.start()

    def ao_parentese_aberto(self):
        self._lista.fechar()
        self._timer_sig.start()

    def ao_parentese_fechado(self):
        self._tooltip.fechar()
        self._timer_sig.stop()

    def fechar(self):
        self._lista.fechar()
        self._tooltip.fechar()
        self._timer_complete.stop()
        self._timer_sig.stop()

    def esta_visivel(self) -> bool:

        return self._lista.isVisible()

    def navegar_cima(self):  self._lista.navegar(-1)
    def navegar_baixo(self): self._lista.navegar(1)
    def confirmar(self):     self._lista.confirmar()
    # ── Completions + Snippets ────────────────────────────────────────────────

    def _calcular_complete(self):
        cursor      = self._editor.textCursor()
        bloco_texto = cursor.block().text()
        coluna      = cursor.positionInBlock()
        char_antes  = bloco_texto[coluna - 1] if coluna > 0 else ""

        if char_antes in (" ", "\t", ")", "]", "}", ";"):
            self.fechar()

            return

        if char_antes == ",":
            self._timer_sig.start()
            self.fechar()

            return

        inicio = coluna
        while inicio > 0 and (bloco_texto[inicio - 1].isalnum() or bloco_texto[inicio - 1] == "_"):
            inicio -= 1
        prefixo = bloco_texto[inicio:coluna]

        snippets_filtrados = []
        if prefixo:
            for nome, conteudo in self._snippets.items():
                if nome.startswith(prefixo):
                    snippets_filtrados.append({
                        "name":        nome,
                        "type":        "snippet",
                        "description": conteudo[:80],
                        "signature":   "",
                        "conteudo":    conteudo,
                    })

        self._tentar_reiniciar_worker()
        if not self._worker or not self._worker._pronto:
            if snippets_filtrados:
                self._lista.mostrar_sugestoes(snippets_filtrados, prefixo)

            return

        # Salva o código em arquivo temporário
        codigo   = self._editor.toPlainText()
        tmp_path = _salvar_codigo_temp(codigo)

        payload = {
            "action":   "complete",
            "tmp_path": tmp_path,   # worker lê daqui
            "line":     cursor.blockNumber() + 1,
            "col":      coluna,
            "path":     getattr(self._editor, "file_path", None),
        }

        self._verificar_worker()
        self._geracao += 1
        gen = self._geracao
        self._threads = [t for t in self._threads if t.isRunning()]
        t = _ConsultaThread(self._worker, payload, gen, tmp_path)
        t.resultado.connect(
            lambda r, g, p=prefixo, s=snippets_filtrados: self._aplicar_completions(r, g, p, s)
        )
        self._threads.append(t)
        t.start()

    def _aplicar_completions(self, resposta: dict, geracao: int, prefixo: str, snippets: list):
        if geracao != self._geracao:

            return   # resposta antiga — descarta

        completions = resposta.get("completions", [])
        tudo = snippets + completions
        if tudo:
            self._lista.mostrar_sugestoes(tudo, prefixo)
        else:
            self._lista.fechar()

    # ── Signatures ────────────────────────────────────────────────────────────

    def _calcular_signature(self):
        self._tentar_reiniciar_worker()
        if not self._worker or not self._worker._pronto:

            return

        cursor   = self._editor.textCursor()
        codigo   = self._editor.toPlainText()
        tmp_path = _salvar_codigo_temp(codigo)

        payload = {
            "action":   "signatures",
            "tmp_path": tmp_path,
            "line":     cursor.blockNumber() + 1,
            "col":      cursor.positionInBlock(),
            "path":     getattr(self._editor, "file_path", None),
        }

        self._threads = [t for t in self._threads if t.isRunning()]
        t = _ConsultaThread(self._worker, payload, 0, tmp_path)
        t.resultado.connect(lambda r, g: self._tooltip.mostrar(r.get("signatures", [])))
        self._threads.append(t)
        t.start()

    # ── Inserção ──────────────────────────────────────────────────────────────
    def _verificar_worker(self):
        """Reinicia o worker Jedi se morreu."""
        if not self._project_path:

            return

        if self._worker and self._worker._pronto:

            return

        log.info(_ARQ, "_reiniciar_worker", "Worker morto ou ausente — reiniciando")
        if self._worker:
            self._worker.encerrar()
        w = WorkerSubprocess(self._project_path)
        self._worker = w if w.iniciar() else None

    def _inserir_sugestao(self, nome: str, tamanho_prefixo: int, tipo: str):
        cursor = self._editor.textCursor()
        for _ in range(tamanho_prefixo):
            cursor.deletePreviousChar()
        if tipo == "snippet":
            conteudo = self._snippets.get(nome, nome)
            cursor.insertText(conteudo)
        else:
            cursor.insertText(nome)
        self._editor.setTextCursor(cursor)
        self._editor.setFocus()

    def __del__(self):
        for t in self._threads:
            t.wait(300)
        if self._worker:
            self._worker.encerrar()
