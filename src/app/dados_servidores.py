"""Dados da aba "Servidores" da página Prefeitura (data/processed/servidores/, src/process/servidores.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED

PASTA = DATA_PROCESSED / "servidores"
INATIVOS = "Inativos e pensionistas"
COMISSIONADOS = "Comissionados"
ORDEM_VINCULOS = ["Efetivos", "Comissionados", "Contratados por tempo determinado", "Função de confiança",
                  "Eletivos", "Cedidos de outros órgãos", "Inativos e pensionistas"]


def carregar(pasta: Path = PASTA) -> dict:
    tipos = {"ano_mes": str, "codigo_unidade_gestora": str}
    dados = {
        "mensal": pd.read_csv(pasta / "mensal.csv", dtype=tipos),
        "cargos": pd.read_csv(pasta / "cargos_ano.csv", dtype=tipos),
        "rgf": pd.read_csv(pasta / "conferencia_rgf.csv"),
        "meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8")),
    }
    curto = {c: u["curto"] for c, u in dados["meta"]["unidades_gestoras"].items()}
    for k in ("mensal", "cargos"):
        dados[k]["orgao"] = dados[k]["codigo_unidade_gestora"].map(curto)
    return dados


def _ordem(s: pd.Series) -> pd.Series:
    return s.map({v: i for i, v in enumerate(ORDEM_VINCULOS)}).fillna(len(ORDEM_VINCULOS))


def resumo_mes(men: pd.DataFrame, ano_mes: str) -> dict:
    """Totais do mês. O total em reais soma só os grupos com valor (os de menos de 5 pessoas ficam de fora)."""
    m = men[men["ano_mes"] == ano_mes]
    ativos = m[m["vinculo"] != INATIVOS]
    return {
        "vinculos": int(m["vinculos"].sum()),
        "vinculos_ativos": int(ativos["vinculos"].sum()),
        "vinculos_inativos": int(m.loc[m["vinculo"] == INATIVOS, "vinculos"].sum()),
        "total": float(m["total"].sum()),
        "total_omitido": bool(m["valor_omitido"].any()),
        "pct_comissionados": 100 * ativos.loc[ativos["vinculo"] == COMISSIONADOS, "vinculos"].sum()
        / ativos["vinculos"].sum(),
    }


def por_vinculo(men: pd.DataFrame, ano_mes: str) -> pd.DataFrame:
    """Vínculos, total e mediana por tipo de vínculo no mês, somando os órgãos.

    A mediana de cada órgão não se soma; a do conjunto fica de fora e aparece por órgão."""
    m = men[men["ano_mes"] == ano_mes]
    g = m.groupby("vinculo", as_index=False).agg(vinculos=("vinculos", "sum"), total=("total", "sum"),
                                                 omitido=("valor_omitido", "any"))
    g["pct"] = 100 * g["vinculos"] / g["vinculos"].sum()
    return g.sort_values("vinculo", key=_ordem, ignore_index=True)


def por_orgao(men: pd.DataFrame, ano_mes: str) -> pd.DataFrame:
    """Por órgão no mês: vínculos ativos, inativos, comissionados e peso dos comissionados entre os ativos."""
    m = men[men["ano_mes"] == ano_mes]
    linhas = []
    for orgao, g in m.groupby("orgao"):
        ativos = g[g["vinculo"] != INATIVOS]
        com = ativos.loc[ativos["vinculo"] == COMISSIONADOS, "vinculos"].sum()
        linhas.append({"orgao": orgao, "ativos": int(ativos["vinculos"].sum()),
                       "comissionados": int(com),
                       "pct_comissionados": 100 * com / ativos["vinculos"].sum() if ativos["vinculos"].sum() else None,
                       "inativos": int(g.loc[g["vinculo"] == INATIVOS, "vinculos"].sum()),
                       "total": g["total"].sum(min_count=1), "omitido": bool(g["valor_omitido"].any())})
    return pd.DataFrame(linhas).sort_values("orgao", ignore_index=True)


def detalhe_orgao(men: pd.DataFrame, ano_mes: str, orgao: str) -> pd.DataFrame:
    m = men[(men["ano_mes"] == ano_mes) & (men["orgao"] == orgao)]
    return m.sort_values("vinculo", key=_ordem, ignore_index=True)


def por_ano(men: pd.DataFrame) -> pd.DataFrame:
    """Por ano e tipo de vínculo: média de vínculos por mês e total pago no ano, com o número de meses na folha."""
    m = men.assign(ano=men["ano_mes"].str[:4].astype(int))
    mes = m.groupby(["ano", "ano_mes", "vinculo"], as_index=False).agg(vinculos=("vinculos", "sum"),
                                                                    total=("total", "sum"))
    g = mes.groupby(["ano", "vinculo"], as_index=False).agg(media_vinculos=("vinculos", "mean"),
                                                            total=("total", "sum"))
    meses = m.groupby("ano")["ano_mes"].nunique().rename("meses")
    return g.merge(meses, on="ano")


def tabela_anual(men: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por ano: vínculos médios por mês (ativos e inativos), total do ano e meses na folha."""
    a = por_ano(men)
    ativos = a[a["vinculo"] != INATIVOS].groupby("ano").agg(ativos=("media_vinculos", "sum"),
                                                            total_ativos=("total", "sum"))
    com = a[a["vinculo"] == COMISSIONADOS].set_index("ano")["media_vinculos"].rename("comissionados")
    ina = a[a["vinculo"] == INATIVOS].set_index("ano")[["media_vinculos", "total"]] \
        .rename(columns={"media_vinculos": "inativos", "total": "total_inativos"})
    t = ativos.join(com).join(ina).join(a.groupby("ano")["meses"].first()).reset_index()
    t["pct_comissionados"] = 100 * t["comissionados"] / t["ativos"]
    return t.sort_values("ano", ascending=False, ignore_index=True)


def cargos(car: pd.DataFrame, ano: int, orgao: str | None = None, busca: str = "") -> pd.DataFrame:
    c = car[car["ano"] == ano]
    if orgao:
        c = c[c["orgao"] == orgao]
    if busca:
        c = c[c["cargo"].str.contains(busca, case=False, regex=False)]
    return c.sort_values(["orgao", "cargo"], ignore_index=True)
