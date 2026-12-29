"""Testes do orçamento por função (src/process/orcamento.py)."""

import json

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import orcamento

P = DATA_PROCESSED / "orcamento"


@pytest.fixture(scope="module")
def fun():
    return pd.read_csv(P / "orcamento_funcao.csv")


@pytest.fixture(scope="module")
def tot():
    return pd.read_csv(P / "orcamento_total.csv")


def test_soma_das_funcoes_bate_com_o_total(fun, tot):
    s = fun.groupby("ano")[["dotacao_inicial", "dotacao_atualizada", "empenhado", "liquidado"]].sum()
    t = tot.set_index("ano")[s.columns]
    assert ((s - t).abs() <= orcamento.TOLERANCIA).all().all()


def test_funcoes_tem_nome_oficial(fun):
    assert set(fun["funcao"]) <= orcamento.NOMES_FUNCOES


def test_uma_linha_por_ano_e_funcao(fun):
    assert not fun.duplicated(["ano", "funcao"]).any()


# Inconsistências que já vêm assim no RREO publicado no SICONFI (mantidas como declaradas, ver docs/orcamento.md)
LIQUIDADO_MAIOR = {(2016, "Previdência Social"), (2021, "Previdência Social")}
EMPENHADO_MAIOR = {(2021, "Legislativa")}


def test_executado_nao_passa_do_autorizado(fun):
    # liquidado <= empenhado <= dotação atualizada (tolerância de centavos), fora as exceções conhecidas
    chave = list(zip(fun["ano"], fun["funcao"]))
    liq = fun[fun["liquidado"] > fun["empenhado"] + 1]
    emp = fun[fun["empenhado"] > fun["dotacao_atualizada"] + 1]
    assert set(zip(liq["ano"], liq["funcao"])) == LIQUIDADO_MAIOR
    assert set(zip(emp["ano"], emp["funcao"])) == EMPENHADO_MAIOR
    assert len(chave) == len(set(chave))


def test_anos_e_rastreio(tot):
    assert tot["ano"].min() <= 2015
    assert tot["ano"].is_unique
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert meta["arquivos_brutos"]
    assert all(k.startswith("siconfi/rreo-anexo-02-") for k in meta["arquivos_brutos"])
