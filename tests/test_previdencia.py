"""Testes da previdência municipal (src/process/previdencia.py)."""

import json

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import previdencia as prev

P = DATA_PROCESSED / "previdencia"


@pytest.fixture(scope="module")
def sup():
    return pd.read_csv(P / "suplemento.csv")


@pytest.fixture(scope="module")
def crp():
    return pd.read_csv(P / "crp.csv")


def _valor(sup, tema, indicador):
    r = sup[(sup["tema"] == tema) & (sup["indicador"] == indicador)]
    assert len(r) == 1, (tema, indicador)
    return float(r["valor"].iloc[0])


def test_segurados_somam_o_total(sup):
    t = "segurados"
    soma = sum(_valor(sup, t, i) for i in ("SEGURADOS ATIVOS", "APOSENTADOS", "PENSIONISTAS"))
    assert soma == _valor(sup, t, "TOTAL DE SEGURADOS E BENEFICIÁRIOS")


def test_resultado_atuarial_confere(sup):
    r = sup[sup["tema"] == "resultado_atuarial"].set_index("indicador")["valor"]
    ativos = float(r[r.index.str.contains("J - ATIVOS")].iloc[0])
    prov = float(r[r.index.str.contains("L - PROVISÕES")].iloc[0])
    res = float(r[r.index.str.contains("M - RESULTADO")].iloc[0])
    assert abs((ativos - prov) - res) < 1


def test_serie_de_beneficios_fica_de_fora(sup):
    assert not sup["arquivo"].str.contains("DESPESA COM BENEF").any()


def test_todo_numero_tem_arquivo(sup):
    assert sup["arquivo"].str.startswith("suplemento-").all()
    assert sup["arquivo"].str.endswith(".xlsx").all()


def test_crp_um_por_mes(crp):
    assert crp["base"].is_unique
    assert crp["base"].str.fullmatch(r"20\d\d-(0[1-9]|1[0-2])").all()
    assert (crp["situacao"].str.len() > 0).all()
    assert set(crp["colunas"]) <= {"cabeçalho do PDF", "inferidas pela posição (cabeçalho do PDF sem texto)"}


def test_crp_adm_e_jud_nao_coexistem(crp):
    assert not (crp["adm"] & crp["jud"]).any()


def test_base_pelo_nome_do_arquivo():
    from pathlib import Path
    assert prev.base_do_pdf(Path("SituaodoCRPdosEstadoseCapitaisMai2023.pdf"), "") == ("2023-05", "nome do arquivo")
    assert prev.base_do_pdf(Path("x.pdf"), "Base: Março/2026")[0] == "2026-03"


def test_classe_das_colunas():
    assert prev._classe("CRP ADM") == "adm"
    assert prev._classe("JUD") == "jud"
    assert prev._classe("GESCON") == "jud_gescon"
    assert prev._classe("vencimento") == "baixa"
    assert prev._classe("Regularidade") == "pro_regularidade"
    assert prev._classe("Capital") is None


def test_metadados():
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert meta["suplemento"].startswith("suplemento-")
    assert any(k.startswith("previdencia/crp/") for k in meta["arquivos_brutos"])
