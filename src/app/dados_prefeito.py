"""Dados da página "Prefeitura": prefeito e vice (data/processed/prefeito/, src/process/prefeito.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED

PASTA = DATA_PROCESSED / "prefeito"
INICIO_MANDATO = 202501  # mandato 2025–2028, da eleição de 2024
FUNDOS = {"FUNDO PARTIDARIO": "Fundo Partidário", "FUNDO ESPECIAL": "Fundo Eleitoral"}
ORIGENS = ["Fundo Partidário", "Fundo Eleitoral", "Partido (outros recursos)", "Pessoas físicas",
           "Recursos próprios", "Outras origens"]


def carregar(pasta: Path = PASTA) -> dict:
    ler = lambda n: pd.read_csv(pasta / f"{n}.csv", dtype={"sq_candidato": str, "vice_sq_candidato": str})  # noqa: E731
    dados = {n: ler(n) for n in ["candidatos", "votos_zona", "campanha_receitas", "campanha_despesas", "bens",
                                 "mandato"]}
    dados["meta"] = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
    return dados


def chapa_eleita(cand: pd.DataFrame) -> pd.Series:
    e = cand[cand["resultado_2t"].eq("ELEITO") | cand["resultado_1t"].eq("ELEITO")]
    return e.iloc[0]


def periodos(mandato: pd.DataFrame, desde: int = INICIO_MANDATO) -> pd.DataFrame:
    """Períodos contínuos em que cada pessoa aparece em cada cargo na folha, do início do mandato em diante.

    Um mês ausente do arquivo do TCE-PB (sem folha de ninguém) não interrompe o período; um mês com folha em que
    a pessoa não aparece, sim."""
    m = mandato[mandato["ano_mes"] >= desde]
    meses = sorted(m["ano_mes"].unique())
    posicao = {a: i for i, a in enumerate(meses)}
    linhas = []
    for (cargo, nome), g in m.groupby(["cargo", "nome"]):
        idx = sorted(posicao[a] for a in g["ano_mes"].unique())
        inicio = anterior = idx[0]
        for i in idx[1:] + [None]:
            if i is None or i != anterior + 1:
                linhas.append({"cargo": cargo, "nome": nome, "de": meses[inicio], "ate": meses[anterior],
                               "meses": anterior - inicio + 1})
                inicio = i
            anterior = i
    ordem = {"Prefeito": 0, "Vice-prefeito": 1}
    out = pd.DataFrame(linhas, columns=["cargo", "nome", "de", "ate", "meses"])
    return out.sort_values(["cargo", "de"], key=lambda s: s.map(ordem) if s.name == "cargo" else s,
                           ignore_index=True)


def no_cargo(mandato: pd.DataFrame) -> dict:
    """Quem aparece como prefeito e como vice no último mês da folha (None se ninguém)."""
    ultimo = mandato["ano_mes"].max()
    m = mandato[mandato["ano_mes"] == ultimo]
    quem = {}
    for cargo in ("Prefeito", "Vice-prefeito"):
        g = m[m["cargo"] == cargo].sort_values("valor", ascending=False)
        quem[cargo] = g["nome"].iloc[0] if len(g) else None
    return {"mes": ultimo, **quem}


def resultado(cand: pd.DataFrame, votos: pd.DataFrame, turno: int) -> pd.DataFrame:
    """Votos de cada chapa no turno, com a parcela dos votos dados a candidatos (votos nominais)."""
    v = votos[votos["turno"] == turno].groupby("sq_candidato", as_index=False)["votos"].sum()
    r = v.merge(cand, on="sq_candidato")
    r["pct"] = 100 * r["votos"] / r["votos"].sum()
    r["situacao"] = r[f"resultado_{turno}t"]
    return r.sort_values("votos", ascending=False, ignore_index=True)


def por_zona(cand: pd.DataFrame, votos: pd.DataFrame, turno: int) -> pd.DataFrame:
    """Votos por zona (linhas) e candidato (colunas, pelo nome de urna)."""
    v = votos[votos["turno"] == turno]
    t = v.pivot_table(index="zona", columns="nome_urna", values="votos", aggfunc="sum", fill_value=0)
    ordem = v.groupby("nome_urna")["votos"].sum().sort_values(ascending=False).index
    return t[ordem].reset_index()


def origem(linha: pd.Series) -> str:
    if linha["origem"] == "Recursos de partido político":
        return FUNDOS.get(linha["fonte"], "Partido (outros recursos)")
    if linha["origem"] == "Recursos de pessoas físicas":
        return "Pessoas físicas"
    if linha["origem"] == "Recursos próprios":
        return "Recursos próprios"
    return "Outras origens"


def campanha(cand: pd.DataFrame, rec: pd.DataFrame, desp: pd.DataFrame) -> pd.DataFrame:
    """Receitas por origem e despesas contratadas de cada candidato a prefeito."""
    r = rec.assign(grupo=rec.apply(origem, axis=1))
    t = r.pivot_table(index="sq_candidato", columns="grupo", values="valor", aggfunc="sum", fill_value=0.0)
    t = t.reindex(columns=[o for o in ORIGENS if o in t.columns])
    t["receita_total"] = t.sum(axis=1)
    t["receita_estimavel"] = r[r["natureza"] == "ESTIMÁVEL"].groupby("sq_candidato")["valor"].sum()
    # número de doações (lançamentos), não de doadores: o mesmo doador pode ter feito doação em dinheiro e estimável
    t["doacoes_pf"] = r[r["grupo"] == "Pessoas físicas"].groupby("sq_candidato")["lancamentos"].sum()
    t["despesa_total"] = desp.groupby("sq_candidato")["valor"].sum()
    out = cand[["sq_candidato", "nome_urna", "partido"]].merge(t.reset_index(), on="sq_candidato", how="left")
    return out.fillna({c: 0 for c in out.columns if c not in ("sq_candidato", "nome_urna", "partido")}) \
              .sort_values("nome_urna", ignore_index=True)


def bens_resumo(bens: pd.DataFrame) -> pd.DataFrame:
    """Bens por tipo: quantidade e valor declarado."""
    return (bens.groupby("tipo", as_index=False).agg(itens=("valor", "size"), valor=("valor", "sum"))
            .sort_values("valor", ascending=False, ignore_index=True))
