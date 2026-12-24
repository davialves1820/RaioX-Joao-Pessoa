"""Testes da prestação de contas do Executivo (src/process/contas.py)."""

import json

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import contas

P = DATA_PROCESSED / "contas"


@pytest.fixture(scope="module")
def ind():
    return pd.read_csv(P / "indicadores.csv")


def _fim(ind, rel):
    per = "3º quadrimestre" if rel == "RGF" else "6º bimestre"
    return ind[(ind["relatorio"] == rel) & (ind["periodo"] == per)].set_index("ano")


def test_pessoal_recalculado_bate_com_o_publicado(ind):
    r = ind[ind["relatorio"] == "RGF"].dropna(subset=["pessoal_pct"])
    assert len(r) >= 30
    calc = 100 * r["pessoal_valor"] / r["pessoal_base"]
    assert (calc - r["pessoal_pct"]).abs().max() < 0.01
    # limites da LRF: 54%, 95% e 90% disso
    assert set(r["limite_maximo_pct"]) == {54}
    assert set(r["limite_prudencial_pct"]) == {51.3}
    assert set(r["limite_alerta_pct"]) == {48.6}


def test_divida_consistente_fora_dos_marcados(ind):
    r = ind[(ind["relatorio"] == "RGF") & ~ind["divida_inconsistente"]].dropna(subset=["divida_pct", "divida_valor"])
    calc = 100 * r["divida_valor"] / r["rcl"]
    assert (calc - r["divida_pct"]).abs().max() <= contas.TOLERANCIA_DIVIDA_PP
    # os marcados são poucos e conhecidos: sinal trocado ou % de outra versão
    assert ind["divida_inconsistente"].sum() <= 6


def test_series_anuais_completas(ind):
    rgf, rreo = _fim(ind, "RGF"), _fim(ind, "RREO")
    anos = range(2015, 2026)
    assert all(a in rgf.index and pd.notna(rgf.loc[a, "pessoal_pct"]) for a in anos)
    assert all(a in rreo.index and pd.notna(rreo.loc[a, "saude_pct"]) and pd.notna(rreo.loc[a, "educacao_pct"])
               for a in anos)
    # valores conferidos na investigação (issue #56)
    assert rgf.loc[2025, "pessoal_pct"] == 47.47
    assert rreo.loc[2025, "saude_pct"] == 19.11 and rreo.loc[2025, "educacao_pct"] == 25.43
    # mínimo do FUNDEB: 60% até 2020, 70% desde 2021
    f = rreo["fundeb_minimo_pct"].dropna()
    assert set(f[f.index <= 2020]) == {60} and set(f[f.index >= 2021]) == {70}


def test_rcl_igual_nos_dois_relatorios(ind):
    """A RCL do RREO Anexo 14 (6º bimestre) é a mesma do RGF (3º quadrimestre) do ano."""
    rgf, rreo = _fim(ind, "RGF")["rcl"], _fim(ind, "RREO")["rcl"]
    anos = rreo.dropna().index.intersection(rgf.dropna().index).difference(list(contas.RCL_DIVERGENTE))
    assert len(anos) >= 8
    assert (rgf[anos] - rreo[anos]).abs().max() < 1


def test_metadados(ind):
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert set(meta["limites"]) >= {"pessoal", "divida", "saude", "educacao", "fundeb"}
    arquivos = set(meta["arquivos_brutos"])
    assert set(ind["arquivo"]) <= arquivos
