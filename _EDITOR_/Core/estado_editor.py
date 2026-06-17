# 📁 _EDITOR_/Core/estado_editor.py

class EstadoEditor:
    def __init__(self):
        self.caminho_arquivo = None
        self.texto_original = ""

    def definir_caminho(self, caminho):
        self.caminho_arquivo = caminho

    def definir_texto_original(self, texto):
        self.texto_original = texto

    def foi_modificado(self, texto_atual):

        return texto_atual != self.texto_original
