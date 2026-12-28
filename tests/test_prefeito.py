"""Testes do prefeito e vice (src/process/prefeito.py): eleição de 2024 no TSE e mandato na folha do TCE-PB."""

import json
import re

import pandas as pd
import pytest

from src.config import DATA_PROCESSED, DATA_RAW
from src.process import prefeito

P = DATA_PROCESSED / "prefeito"
TABELAS = ["candidatos", "votos_zona", "campanha_receitas", "campanha_despesas", "bens", "mandato"]


@pytest.fixture(scope="module")
def t():
    return {n: pd.read_csv(P / f"{n}.csv", dtype={"sq_candidato": str, "vice_sq_candidato": str}) for n in TABELAS}


@pytest.fixture(scope="module")
def meta():
    return json.loads((P / "metadados.json").read_text(encoding="utf-8"))


def _eleito(t):
    c = t["candidatos"]
    e = c[c["resultado_2t"].eq("ELEITO") | c["resultado_1t"].eq("ELEITO")]
    assert len(e) == 1
    return e.iloc[0]


def test_sem_cpf_titulo_email_nem_doador(t):
    for nome, df in t.items():
        cols = " ".join(df.columns).lower()
        for proibido in ("cpf", "titulo", "email", "doador_nome", "nm_doador", "descricao"):
            assert proibido not in cols, f"{nome}: coluna {proibido}"
    for f in P.glob("*.csv"):
        texto = f.read_text(encoding="utf-8")
        assert not re.search(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", texto), f"{f.name}: parece ter CPF"
        assert "@" not in texto, f"{f.name}: parece ter e-mail"


def test_chapa_eleita_e_resultado(t, meta):
    e = _eleito(t)
    assert e["resultado_1t"] == "2º TURNO" and e["resultado_2t"] == "ELEITO"
    assert pd.notna(e["vice_nome"])
    assert meta["chapa_eleita"]["prefeito"] == e["nome_urna"]
    v = t["votos_zona"]
    seg = v[v["turno"] == 2].groupby("sq_candidato")["votos"].sum()
    assert len(seg) == 2 and seg.idxmax() == e["sq_candidato"]
    assert set(v["zona"]) == {1, 64, 70, 76, 77}


def test_pessoas_fisicas_somadas(t):
    r = t["campanha_receitas"]
    assert {"doadores", "lancamentos", "valor"} <= set(r.columns)
    # uma linha por candidato, origem, fonte e natureza: nunca uma por doador
    assert not r.duplicated(["sq_candidato", "origem", "fonte", "natureza"]).any()
    assert (r["valor"] >= 0).all()


def test_bens_so_da_chapa_eleita(t):
    e = _eleito(t)
    assert set(t["bens"]["sq_candidato"]) <= {e["sq_candidato"], e["vice_sq_candidato"]}
    assert (t["bens"]["valor"] >= 0).all()


def test_mandato_bate_com_a_eleicao(t):
    """O eleito aparece como prefeito na folha desde o início do mandato (jan/2025)."""
    e = _eleito(t)
    m = t["mandato"]
    pref = m[(m["cargo"] == "Prefeito") & (m["ano_mes"] == 202501)]
    assert len(pref) == 1
    nome_folha = pref["nome"].iloc[0]
    assert nome_folha == e["nome"]
    # no máximo um prefeito por mês, salvo no mês de uma troca, quando os dois recebem
    por_mes = m[m["cargo"] == "Prefeito"].groupby("ano_mes")["nome"].nunique()
    assert por_mes.max() <= 2
    assert (por_mes == 2).sum() <= 1


RAW_OK = all((DATA_RAW / "tse" / f).exists() for f in ("receitas_candidatos_2024_PB.csv",
                                                       "votacao_candidato_munzona_2024_PB.csv"))


@pytest.mark.skipif(not RAW_OK, reason="arquivos brutos do TSE ausentes (python -m src.collect.tse)")
def test_totais_conferem_com_o_tse(t):
    """Totais por candidato iguais à soma direta dos arquivos do TSE."""
    assert t["campanha_receitas"].groupby("sq_candidato")["valor"].sum().round(2).to_dict() == \
        prefeito.campanha_receitas().groupby("sq_candidato")["valor"].sum().round(2).to_dict()
    v = pd.read_csv(DATA_RAW / "tse" / "votacao_candidato_munzona_2024_PB.csv", sep=";", encoding="latin1", dtype=str)
    v = v[(v["SG_UE"] == prefeito.MUNICIPIO_TSE) & (v["DS_CARGO"] == "Prefeito")]
    bruto = v.assign(q=v["QT_VOTOS_NOMINAIS"].astype(int)).groupby(["NR_TURNO", "SQ_CANDIDATO"])["q"].sum()
    proc = t["votos_zona"].groupby(["turno", "sq_candidato"])["votos"].sum()
    assert sorted(bruto.tolist()) == sorted(proc.tolist())
