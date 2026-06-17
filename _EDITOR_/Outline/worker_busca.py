# 📁 _EDITOR_/Outline/worker_busca.py
# -*- coding: utf-8 -*-
import os

from PySide6.QtCore import Signal, QObject
_IGNORAR = {".venv", "__pycache__", ".git", ".hein", "node_modules",
            ".mypy_cache", ".pytest_cache", "dist", "build"}

_EXT_BUSCA = {
    ".py", ".json", ".txt", ".md", ".yaml", ".yml",
    ".html", ".htm", ".xml", ".csv", ".ini", ".toml",
}

_MODO_OUTLINE = "OUTLINE"
_MODO_TAREFAS = "TAREFAS"

class _WorkerBusca(QObject):
    resultado = Signal(list)
    concluido = Signal()

    def __init__(self, projeto_path: str, termo: str, modo: str):
        super().__init__()
        self._projeto = projeto_path
        self._termo   = termo.lower()
        self._modo    = modo
        self._parar   = False

    def parar(self):
        self._parar = True

    def executar(self):
        if not self._projeto or not os.path.isdir(self._projeto):
            self.concluido.emit()

            return

        resultados = []
        for raiz, pastas, arquivos in os.walk(self._projeto):
            pastas[:] = [p for p in pastas if p not in _IGNORAR]

            if self._parar:
                break

            for nome_arq in arquivos:
                if self._parar:
                    break

                caminho_abs = os.path.join(raiz, nome_arq)
                ext = os.path.splitext(nome_arq)[1].lower()

                if self._modo == _MODO_TAREFAS:
                    if ext != ".py":
                        continue
                else:
                    if ext not in _EXT_BUSCA:
                        continue

                try:
                    with open(caminho_abs, "r", encoding="utf-8", errors="ignore") as f:
                        for num, linha in enumerate(f, 1):
                            if self._parar:
                                break
                            if self._termo in linha.lower():
                                caminho_rel = os.path.relpath(caminho_abs, self._projeto)
                                resultados.append((
                                    caminho_rel,
                                    caminho_abs,
                                    num,
                                    linha.rstrip()
                                ))
                except Exception:
                    pass

        if not self._parar:
            self.resultado.emit(resultados)
        self.concluido.emit()
