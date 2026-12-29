"""Dados da aba "Orçado × executado" da página do dinheiro (data/processed/orcamento/). Issue #59."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED

PASTA = DATA_PROCESSED / "orcamento"
VALORES = ["dotacao_inicial", "dotacao_atualizada", "empenhado", "liquidado"]
# Inconsistências que já vêm no RREO publicado (ver docs/orcamento.md); o painel avisa nessas linhas
INCONSISTENTES = {(2016, "Previdência Social"): "liquidado maior que o empenhado no relatório publicado",
                  (2021, "Previdência Social"): "liquidado maior que o empenhado no relatório publicado",
                  (2021, "Legislativa"): "empenhado maior que a dotação atualizada no relatório publicado"}


def carregar(pasta: Path = PASTA) -> dict:
    if not (pasta / "orcamento_funcao.csv").exists():
        return {}
    return {"orcamento": pd.read_csv(pasta / "orcamento_funcao.csv"),
            "orcamento_total": pd.read_csv(pasta / "orcamento_total.csv"),
            "orcamento_meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))}


def _pct(a, b):
    return (100 * a / b).where(b > 0)


def com_percentuais(df: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta a variação da dotação e quanto da dotação atualizada foi empenhado e liquidado."""
    return df.assign(
        variacao_dotacao=_pct(df["dotacao_atualizada"] - df["dotacao_inicial"], df["dotacao_inicial"]),
        pct_empenhado=_pct(df["empenhado"], df["dotacao_atualizada"]),
        pct_liquidado=_pct(df["liquidado"], df["dotacao_atualizada"]),
    )


def do_ano(fun: pd.DataFrame, ano: int) -> pd.DataFrame:
    """Funções do ano, da maior dotação atualizada para a menor, com o aviso de inconsistência da fonte."""
    f = com_percentuais(fun[fun["ano"] == ano]).sort_values("dotacao_atualizada", ascending=False)
    f["aviso"] = [INCONSISTENTES.get((a, n), "") for a, n in zip(f["ano"], f["funcao"])]
    return f.reset_index(drop=True)


def ano_a_ano(tot: pd.DataFrame) -> pd.DataFrame:
    return com_percentuais(tot).sort_values("ano", ascending=False).reset_index(drop=True)


def maiores_variacoes(fun: pd.DataFrame, ano: int, n: int = 5, minimo: float = 1e6) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Funções que mais ganharam e mais perderam dotação ao longo do ano (em R$), entre as de dotação relevante."""
    f = com_percentuais(fun[(fun["ano"] == ano) & (fun["dotacao_inicial"] >= minimo)])
    f = f.assign(diferenca=f["dotacao_atualizada"] - f["dotacao_inicial"])
    ganhos = f[f["diferenca"] > 0].nlargest(n, "diferenca")
    perdas = f[f["diferenca"] < 0].nsmallest(n, "diferenca")
    return ganhos.reset_index(drop=True), perdas.reset_index(drop=True)
