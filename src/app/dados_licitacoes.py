"""Dados da aba "Licitações" da página Prefeitura (data/processed/licitacoes/, src/process/licitacoes.py). Issue #57."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED

PASTA = DATA_PROCESSED / "licitacoes"
TODOS = "Todos os órgãos"
# Empresário individual (inclui o MEI): a razão social é o nome da pessoa, então é tratado como pessoa física
# no painel (fora de rankings, buscas e listas; só somado)
INDIVIDUAL = "Empresario (Individual)"
ORDEM_GRUPOS = ["Pregão", "Concorrência", "Tomada de preços e convite", "Concurso", "Adesão a ata de registro de preços",
                "Credenciamento e chamada pública", "Dispensa", "Inexigibilidade",
                "Outras (licitação internacional, RDC)"]


def carregar(pasta: Path = PASTA) -> dict:
    t = {"codigo_unidade_gestora": str, "cnpj": str, "cnpj_a": str, "cnpj_b": str, "maior_cnpj": str,
         "cnae_principal": str}
    ler = lambda n: pd.read_csv(pasta / f"{n}.csv", dtype=t) if (pasta / f"{n}.csv").exists() else None  # noqa: E731
    dados = {n: ler(n) for n in ("licitacoes", "vencedores", "fornecedores", "grupos", "pares_mesma_licitacao",
                                  "concentracao", "dispensas_repetidas")}
    dados["meta"] = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
    f = dados["fornecedores"]
    nomeado = ~f["natureza_juridica"].eq(INDIVIDUAL) if "natureza_juridica" in f else pd.Series(True, f.index)
    dados["individuais"] = set(f.loc[~nomeado, "cnpj"])
    dados["empresas"] = f[nomeado].reset_index(drop=True)  # fornecedores que podem aparecer pelo nome
    v = dados["vencedores"]
    v["pessoa"] = v["pessoa_fisica"] | v["cnpj"].isin(dados["individuais"])
    return dados


def filtrar(df: pd.DataFrame, ano: int | None = None, orgao: str = TODOS) -> pd.DataFrame:
    if ano is not None:
        df = df[df["ano"] == ano]
    if orgao != TODOS:
        df = df[df["orgao"] == orgao]
    return df


def resumo(lic: pd.DataFrame) -> dict:
    direta = lic[lic["contratacao_direta"]]
    total = lic["valor"].sum()
    return {"licitacoes": len(lic), "valor": total, "vencedores": int(lic["vencedores"].sum()),
            "pct_direta": 100 * len(direta) / len(lic) if len(lic) else None,
            "pct_direta_valor": 100 * direta["valor"].sum() / total if total else None}


def por_modalidade(lic: pd.DataFrame) -> pd.DataFrame:
    g = (lic.groupby("grupo_modalidade")
         .agg(licitacoes=("id_licitacao", "size"), vencedores=("vencedores", "sum"), valor=("valor", "sum"))
         .reset_index())
    g["pct_valor"] = 100 * g["valor"] / g["valor"].sum() if g["valor"].sum() else None
    g["direta"] = g["grupo_modalidade"].isin(["Dispensa", "Inexigibilidade"])
    ordem = {v: i for i, v in enumerate(ORDEM_GRUPOS)}
    return g.sort_values("grupo_modalidade", key=lambda s: s.map(ordem).fillna(99), ignore_index=True)


def por_ano(lic: pd.DataFrame) -> pd.DataFrame:
    lic = lic.assign(valor_direta=lic["valor"].where(lic["contratacao_direta"], 0))
    g = (lic.groupby("ano")
         .agg(licitacoes=("id_licitacao", "size"), diretas=("contratacao_direta", "sum"), valor=("valor", "sum"),
              valor_direta=("valor_direta", "sum"), orgaos=("orgao", "nunique"))
         .reset_index())
    g["pct_direta"] = 100 * g["diretas"] / g["licitacoes"]
    g["pct_direta_valor"] = 100 * g["valor_direta"] / g["valor"].where(g["valor"] > 0)
    return g.sort_values("ano", ascending=False, ignore_index=True)


def maiores_fornecedores(venc: pd.DataFrame, forn: pd.DataFrame, n: int = 20) -> tuple[pd.DataFrame, dict]:
    """Empresas que mais venceram em valor. Pessoas físicas e empresários individuais (MEI) ficam fora do ranking
    e vêm só somados."""
    pj = venc[~venc["pessoa"]]
    pf = venc[venc["pessoa"]]
    total = venc["valor"].sum()
    g = (pj[pj["cnpj"].notna()].groupby("cnpj")
         .agg(licitacoes=("id_licitacao", "nunique"), valor=("valor", "sum")).reset_index()
         .sort_values("valor", ascending=False).head(n))
    info = forn.set_index("cnpj")
    for c in ("razao_social", "documento", "situacao_cadastral", "cnae_descricao", "consorcio"):
        if c in info:
            g[c] = g["cnpj"].map(info[c])
    g["pct_valor"] = 100 * g["valor"] / total if total else None
    return g.reset_index(drop=True), {"vitorias": len(pf), "vitorias_pf": int(pf["pessoa_fisica"].sum()),
                                      "valor": pf["valor"].sum(),
                                      "pct_valor": 100 * pf["valor"].sum() / total if total else None}


def procurar_fornecedor(forn: pd.DataFrame, texto: str) -> pd.DataFrame:
    t = texto.strip()
    if not t:
        return forn.iloc[0:0]
    digitos = "".join(ch for ch in t if ch.isdigit())
    if len(digitos) >= 8 and len(digitos) == len(t.replace(".", "").replace("/", "").replace("-", "")):
        return forn[forn["cnpj"].str.startswith(digitos)]
    nome = forn["razao_social"].fillna("") + " " + forn["nome_tce"].fillna("")
    return forn[nome.str.contains(t, case=False, regex=False)]


def vitorias(venc: pd.DataFrame, lic: pd.DataFrame, cnpj: str) -> pd.DataFrame:
    v = venc[venc["cnpj"] == cnpj][["id_licitacao", "valor"]]
    cols = ["id_licitacao", "data_homologacao", "orgao", "numero", "grupo_modalidade", "objeto", "protocolo_tce",
            "vencedores"]
    return (v.groupby("id_licitacao")["valor"].sum().reset_index().merge(lic[cols], on="id_licitacao")
            .sort_values("data_homologacao", ascending=False, ignore_index=True))


def grupo_da_empresa(grupos: pd.DataFrame | None, cnpj: str) -> pd.DataFrame | None:
    if grupos is None:
        return None
    g = grupos[grupos["cnpj"].str[:8] == cnpj[:8]]
    if g.empty:
        return None
    return grupos[grupos["grupo"] == g["grupo"].iloc[0]]


def pares(dados: dict, ano: int | None = None, orgao: str = TODOS) -> pd.DataFrame:
    p = dados["pares_mesma_licitacao"]
    if p is None or p.empty:
        return pd.DataFrame()
    lic = dados["licitacoes"][["id_licitacao", "ano", "orgao", "numero", "grupo_modalidade", "objeto",
                               "data_homologacao", "vencedores"]]
    ind = dados["individuais"]
    p = p[~p["cnpj_a"].isin(ind) & ~p["cnpj_b"].isin(ind)].merge(lic, on="id_licitacao")
    return filtrar(p, ano, orgao).sort_values(["data_homologacao", "grupo"], ascending=[False, True],
                                              ignore_index=True)


def concentracao(dados: dict, ano: int | None = None, orgao: str = TODOS) -> pd.DataFrame:
    c = filtrar(dados["concentracao"], ano, orgao).copy()
    c.loc[c["maior_cnpj"].isin(dados["individuais"]), "maior_nome"] = "Empresário individual"
    return c.sort_values("valor_empresas", ascending=False, ignore_index=True)


def dispensas(dados: dict, ano: int | None = None, orgao: str = TODOS) -> tuple[pd.DataFrame, int]:
    """Dispensas repetidas de empresas; as de empresários individuais só contadas."""
    d = filtrar(dados["dispensas_repetidas"], ano, orgao)
    ind = d["cnpj"].isin(dados["individuais"])
    return d[~ind].reset_index(drop=True), int(ind.sum())


def recentes(forn: pd.DataFrame, ano: int | None = None) -> pd.DataFrame:
    if "empresa_recente" not in forn:
        return forn.iloc[0:0]
    r = forn[forn["empresa_recente"].fillna(False).astype(bool)]
    if ano is not None:
        r = r[r["primeira_homologacao"].str[:4] == str(ano)]
    return r.sort_values("valor", ascending=False, ignore_index=True)
