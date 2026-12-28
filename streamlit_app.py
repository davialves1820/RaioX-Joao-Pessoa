"""Ponto de entrada do Streamlit (Community Cloud procura este arquivo na raiz)."""

import importlib
from pathlib import Path

import streamlit as st

import src.config

# O Streamlit Cloud reaproveita o processo entre os deploys e nem sempre recarrega módulos já
# importados: depois de um push que acrescenta uma constante em src/config.py, o processo antigo
# continua com a versão velha e o app quebra com ImportError (aconteceu no deploy da página da
# Câmara). Recarregar o config, que só tem constantes, a cada execução evita depender de um reboot.
importlib.reload(src.config)

from src.app import app, camara, despesas, prefeitura, servicos, tema  # noqa: E402

ESTATICO = Path(__file__).parent / "static"
st.set_page_config(page_title="Raio-X dos Bairros de João Pessoa", page_icon=str(ESTATICO / "favicon.png"),
                   layout="wide")
# marca no canto do menu do topo (versão clara ou escura do nome; o ícone é o mesmo nos dois temas)
st.logo(str(ESTATICO / ("logo-escuro.svg" if tema.atual()["tipo"] == "dark" else "logo.svg")),
        icon_image=str(ESTATICO / "logo-icone.svg"), size="large")
st.navigation(
    [
        st.Page(app.main, title="Bairros e população", url_path="bairros", default=True),
        st.Page(servicos.main, title="Serviços e acesso", url_path="servicos"),
        st.Page(despesas.main, title="Para onde vai o dinheiro", url_path="dinheiro"),
        st.Page(prefeitura.main, title="Prefeitura", url_path="prefeitura"),
        st.Page(camara.main, title="Câmara Municipal", url_path="camara"),
    ],
    position="top",
).run()
tema.rodape()
