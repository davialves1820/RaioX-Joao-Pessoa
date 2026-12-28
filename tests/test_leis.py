"""Testes de src.process.leis (issue #58): leis do SAPL com origem e bairros citados."""

import json

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import camara_pedidos as cp
from src.process import leis as L

P = DATA_PROCESSED / "leis"


@pytest.fixture(scope="module")
def leitor():
    oficiais, _ = cp.carregar_bairros()
    return cp.padroes(oficiais), {**oficiais, **cp.VARIACOES}


@pytest.mark.parametrize("ementa, esperado", [
    ("DENOMINA PRAÇA X, LOCALIZADA NO BAIRRO DE MANGABEIRA, E DÁ OUTRAS PROVIDÊNCIAS.", ["Mangabeira"]),
    ("OBRA NO CRUZAMENTO ENTRE OS BAIRROS DE MANAÍRA E BESSA, E DÁ OUTRAS PROVIDÊNCIAS.", ["Bessa", "Manaíra"]),
    ("QUADRA LOCALIZADA NA RUA Y, BAIRRO DOS IPÊS, NO MUNICÍPIO DE JOÃO PESSOA.", ["Ipês"]),
    # sem a palavra "bairro" não conta: "bancários" aqui não é o bairro
    ("OBRIGA OS ESTABELECIMENTOS BANCÁRIOS A DISPONIBILIZAREM CAIXAS ADAPTADOS.", []),
    ("DECLARA A FEIRA DE JAGUARIBE PATRIMÔNIO CULTURAL IMATERIAL.", []),
    ("INSTITUI A COPA DE FUTEBOL DOS BAIRROS DO MUNICÍPIO DE JOÃO PESSOA.", []),
])
def test_bairros_citados(leitor, ementa, esperado):
    assert L.bairros_citados(ementa, *leitor) == esperado


def test_saidas():
    lei = pd.read_csv(P / "leis.csv")
    normas = pd.read_parquet(DATA_PROCESSED / "camara" / "normas.parquet")
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    # contagem igual à das normas do SAPL dos tipos escolhidos, sem duplicar na junção com as matérias
    assert len(lei) == normas["tipo"].isin(L.TIPOS).sum() == meta["leis"]
    assert lei["id_norma"].is_unique
    assert set(lei["tipo"]) == set(L.TIPOS)
    assert lei["link_sapl"].str.startswith("https://sapl.joaopessoa.pb.leg.br/").all()
    assert lei["origem"].notna().all()
    # medida provisória é do Executivo; uma no SAPL está sem autor registrado e fica assim (nada é inferido)
    assert lei.loc[lei["medida_provisoria"], "origem"].isin(["Executivo", "Sem autor registrado"]).all()
    assert lei["ano"].min() >= meta["ano_inicial"]
    lb = pd.read_csv(P / "leis_bairros.csv", dtype={"cd_bairro": str})
    assert lb["id_norma"].isin(lei["id_norma"]).all() and lb["cd_bairro"].notna().all()
    assert not lb.duplicated(["id_norma", "nm_bairro"]).any()
    assert all(k.startswith("camara_sapl/") for k in meta["arquivos_brutos"])
