"""Testes das obras públicas (src/process/obras.py)."""

import json

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

from src.config import DATA_PROCESSED
from src.process import obras

P = DATA_PROCESSED / "obras"
LOCALIZACOES = {"ponto", "traçado (KML)", "coordenada aproximada", "várias localidades", "sem localização",
                "fora dos limites dos bairros"}


@pytest.fixture(scope="module")
def ob():
    return pd.read_csv(P / "obras.csv", dtype={"numero_obra": str})


@pytest.fixture(scope="module")
def emp():
    return pd.read_csv(P / "empenhos.csv", dtype={"numero_obra": str, "documento": str})


@pytest.fixture(scope="module")
def med():
    return pd.read_csv(P / "medicoes.csv", dtype={"numero_obra": str})


def test_uma_linha_por_obra(ob):
    assert ob["id"].is_unique
    assert ob["numero_obra"].str.fullmatch(r"\d{8}").all()


def test_bairro_so_com_localizacao_precisa(ob):
    assert set(ob["localizacao"]) <= LOCALIZACOES
    com = ob["bairro"].fillna("").str.len() > 0
    assert set(ob.loc[com, "localizacao"]) <= {"ponto", "traçado (KML)"}
    assert ob.loc[ob["localizacao"].isin(["ponto", "traçado (KML)"]), "bairro"].notna().all()


def test_bairros_existem_na_malha(ob):
    nomes = set(gpd.read_file(obras.BAIRROS)["nm_bairro"])
    citados = {b for v in ob["bairro"].dropna() for b in v.split("; ")}
    assert citados <= nomes


def test_somas_batem_com_as_tabelas_de_detalhe(ob, emp, med):
    e = emp.groupby("id")["empenhado"].sum()
    assert (ob.set_index("id")["empenhado"].reindex(e.index) - e).abs().max() < 0.01
    m = med.groupby("id")["valor"].sum()
    assert (ob.set_index("id")["medido"].reindex(m.index) - m).abs().max() < 0.01
    assert (ob["pago"] <= ob["empenhado"] + 0.01).all()


def test_empenho_ligado_a_uma_obra_so(emp):
    assert emp.groupby(["arquivo_origem", "numero_empenho", "unidade_orcamentaria"])["id"].nunique().max() == 1


def test_pessoa_fisica_sem_nome_e_cpf_mascarado(emp):
    pf = emp["credor"] == "pessoa física ou MEI (nome não exibido)"
    assert emp.loc[pf, "documento"].str.fullmatch(r"\*\*\*\.(\d{3}|\*{3})\.(\d{3}|\*{3})-\*\*").all()
    assert emp.loc[~pf, "documento"].str.fullmatch(r"\d{14}").all()
    assert not emp.loc[~pf, "credor"].str.contains(r"\d{11}").any()


def test_ug_da_obra():
    assert obras.ug_da_obra("Secretaria da Infra-Estrutura do Município de João Pessoa") == obras.UG_PREFEITURA
    assert obras.ug_da_obra("Fundo Municipal de Saúde de João Pessoa") == "610095"


def test_casas_decimais_e_varias():
    assert obras.casas_decimais("-7.14") == 2
    assert obras.casas_decimais(-7.123456) == 6
    assert obras.VARIAS.search("DIVERSAS RUAS DO MUNICÍPIO")
    assert not obras.VARIAS.search("RUA AFONSO CAMPOS, 111, CENTRO")


def test_localizar_nao_estima():
    b = gpd.GeoDataFrame({"nm_bairro": ["A"]}, geometry=[Point(-34.88, -7.12).buffer(0.05)], crs=4326)
    ponto = {"latitude": "-7.1234", "longitude": "-34.8812", "createdAt": "2025-01-01"}
    grosso = {"latitude": "-7.12", "longitude": "-34.88", "createdAt": "2025-02-01"}
    assert obras.localizar([ponto], "RUA X", b)["bairro"] == "A"
    # a mais recente é grosseira: usa a anterior, precisa
    assert obras.localizar([ponto, grosso], "RUA X", b)["bairro"] == "A"
    assert obras.localizar([grosso], "RUA X", b)["localizacao"] == "coordenada aproximada"
    assert obras.localizar([ponto], "DIVERSAS RUAS", b)["localizacao"] == "várias localidades"
    assert obras.localizar([], "RUA X", b)["localizacao"] == "sem localização"


def test_metadados():
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert any(k.startswith("geopb/") for k in meta["arquivos_brutos"])
    assert meta["checagens"]["empenhos_ligados"] > 0
