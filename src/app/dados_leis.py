"""Dados da aba "Leis" da página Prefeitura (data/processed/leis/, src/process/leis.py). Issue #58."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED
from src.process.despesas_regras import normalizar

PASTA = DATA_PROCESSED / "leis"
TODOS = "Todos"
ORDEM_ORIGEM = ["Executivo", "Parlamentar", "Mesa Diretora", "Sem matéria coletada", "Sem autor registrado"]
ROTULO_ORIGEM = {"Parlamentar": "Vereadores", "Executivo": "Executivo (prefeito)", "Mesa Diretora": "Mesa Diretora",
                 "Sem matéria coletada": "Sem matéria coletada", "Sem autor registrado": "Sem autor registrado"}


def _numero(n) -> str:
    """Número da lei como o SAPL registra; só dígitos ganha o ponto de milhar (16059 -> 16.059)."""
    n = str(n).strip()
    return f"{int(n):,}".replace(",", ".") if n.isdigit() else n


def carregar(pasta: Path = PASTA) -> dict:
    leis = pd.read_csv(pasta / "leis.csv", dtype={"materia_sigla": str})
    bairros = pd.read_csv(pasta / "leis_bairros.csv", dtype={"cd_bairro": str})
    leis["origem_rotulo"] = leis["origem"].map(ROTULO_ORIGEM).fillna(leis["origem"])
    leis["materia"] = [f"{s} {int(n)}/{int(a)}" if isinstance(s, str) and pd.notna(n) and pd.notna(a) else ""
                       for s, n, a in zip(leis["materia_sigla"], leis["materia_numero"], leis["materia_ano"])]
    leis["lei"] = [f"{t} nº {_numero(n)}/{a}" for t, n, a in zip(leis["tipo"], leis["numero"], leis["ano"])]
    return {"leis": leis, "bairros": bairros,
            "meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))}


def filtrar(leis: pd.DataFrame, ano=TODOS, tipo=TODOS, origem=TODOS, busca: str = "") -> pd.DataFrame:
    if ano != TODOS:
        leis = leis[leis["ano"] == int(ano)]
    if tipo != TODOS:
        leis = leis[leis["tipo"] == tipo]
    if origem != TODOS:
        leis = leis[leis["origem_rotulo"] == origem]
    t = normalizar(busca.strip())
    if t:
        leis = leis[leis["ementa"].fillna("").map(normalizar).str.contains(t, regex=False)
                    | leis["numero"].astype(str).eq(busca.strip())]
    return leis


def resumo(leis: pd.DataFrame) -> dict:
    n = len(leis)
    ex = leis["origem"].eq("Executivo")
    return {"leis": n, "executivo": int(ex.sum()), "pct_executivo": 100 * ex.sum() / n if n else None,
            "vereadores": int(leis["origem"].eq("Parlamentar").sum()),
            "medidas_provisorias": int(leis["medida_provisoria"].sum())}


def por_ano(leis: pd.DataFrame) -> pd.DataFrame:
    t = pd.crosstab(leis["ano"], leis["origem"])
    t = t.reindex(columns=[o for o in ORDEM_ORIGEM if o in t.columns])
    t["total"] = t.sum(axis=1)
    mp = leis[leis["medida_provisoria"]].groupby("ano").size()
    t["medidas_provisorias"] = mp.reindex(t.index).fillna(0).astype(int)
    t["pct_executivo"] = 100 * t.get("Executivo", 0) / t["total"]
    return t.reset_index().sort_values("ano", ascending=False, ignore_index=True)


def por_bairro(dados: dict) -> pd.DataFrame:
    b = dados["bairros"].merge(dados["leis"][["id_norma", "ano"]], on="id_norma")
    return (b.groupby("nm_bairro").agg(leis=("id_norma", "nunique"), ultima=("ano", "max")).reset_index()
            .sort_values(["leis", "nm_bairro"], ascending=[False, True], ignore_index=True))


def leis_do_bairro(dados: dict, bairro: str) -> pd.DataFrame:
    ids = dados["bairros"].loc[dados["bairros"]["nm_bairro"] == bairro, "id_norma"]
    return dados["leis"][dados["leis"]["id_norma"].isin(ids)]


def emendas_lom(leis: pd.DataFrame) -> pd.DataFrame:
    return leis[leis["tipo"] == "Emenda à Lei Orgânica"]
