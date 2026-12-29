"""Dados da aba "Previdência" da página Prefeitura (data/processed/previdencia/). Issue #59."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED

PASTA = DATA_PROCESSED / "previdencia"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def carregar(pasta: Path = PASTA) -> dict:
    if not (pasta / "suplemento.csv").exists():
        return {}
    return {"suplemento": pd.read_csv(pasta / "suplemento.csv"), "crp": pd.read_csv(pasta / "crp.csv"),
            "meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))}


def valor(sup: pd.DataFrame, tema: str, contem: str):
    """Valor do indicador do tema cujo nome contém o trecho (exatamente um; "=" no início pede o nome exato)."""
    if contem.startswith("="):
        r = sup[(sup["tema"] == tema) & (sup["indicador"] == contem[1:])]
    else:
        r = sup[(sup["tema"] == tema) & sup["indicador"].str.contains(contem, regex=False)]
    if len(r) != 1:
        raise KeyError(f"{tema}: esperava 1 indicador com '{contem}', achei {len(r)}")
    v = r["valor"].iloc[0]
    try:
        return float(v)
    except ValueError:
        return v


def origem(sup: pd.DataFrame, tema: str) -> str:
    """Planilha de origem do tema (dentro do zip do Suplemento)."""
    return sup.loc[sup["tema"] == tema, "arquivo"].iloc[0]


def indicadores(sup: pd.DataFrame) -> dict:
    v = lambda t, c: valor(sup, t, c)  # noqa: E731
    return {
        "ativos": v("segurados", "SEGURADOS ATIVOS"), "aposentados": v("segurados", "=APOSENTADOS"),
        "pensionistas": v("segurados", "=PENSIONISTAS"), "segurados": v("segurados", "TOTAL DE SEGURADOS"),
        "fonte_segurados": v("segurados", "=FONTE"),
        "ativos_rpps": v("resultado_atuarial", "J - ATIVOS"), "provisoes": v("resultado_atuarial", "L - PROVISÕES"),
        "resultado_atuarial": v("resultado_atuarial", "M - RESULTADO"),
        "ano_atuarial": v("resultado_atuarial", "FONTE UTILIZADA"),
        "cobertura_concedidos": 100 * v("cobertura", "E - COBERTURA"),
        "cobertura_total": 100 * v("cobertura", "F - COBERTURA"),
        "receitas": v("resultado_financeiro", "RECEITAS TOTAIS"), "despesas": v("resultado_financeiro", "DESPESAS TOTAIS"),
        "resultado_financeiro": v("resultado_financeiro", "RESULTADO FINANCEIRO"),
        "aba_financeiro": sup.loc[sup["tema"] == "resultado_financeiro", "aba"].iloc[0],
        "contrib_segurados": v("contribuicoes", "=RECEITA DE CONTRIBUIÇÕES SEGURADOS"),
        "contrib_patronais": v("contribuicoes", "=RECEITA DE CONTRIBUIÇÕES PATRONAIS"),
        "contrib_total": v("contribuicoes", "RECEITA TOTAL"),
    }


def _tabela(sup: pd.DataFrame, tema: str, linhas: dict) -> pd.DataFrame:
    return pd.DataFrame({"item": list(linhas), "valor": [valor(sup, tema, c) for c in linhas.values()]})


def contribuicoes_por_ano(sup: pd.DataFrame) -> pd.DataFrame:
    e = sup[(sup["tema"] == "evolucao_contribuicoes") & sup["indicador"].str.fullmatch(r"\d{4}")]
    t = pd.DataFrame({"ano": e["indicador"].astype(int), "valor": e["valor"].astype(float)}).sort_values("ano")
    t["variacao"] = 100 * t["valor"].pct_change()
    return t.sort_values("ano", ascending=False, ignore_index=True)


def remuneracao_e_idade(sup: pd.DataFrame) -> pd.DataFrame:
    grupos = {"Servidores ativos": ("SEGURADOS ATIVOS", "SERVIDORES ATIVOS /"),
              "Aposentados": ("/ APOSENTADOS", "=APOSENTADOS /"), "Pensionistas": ("/ PENSIONISTAS", "=PENSIONISTAS /")}
    linhas = []
    for g, (rem, idade) in grupos.items():
        linhas.append({"grupo": g, "remuneracao": valor(sup, "remuneracao_media", rem),
                       "idade_mulheres": valor(sup, "idade_media", f"{idade} IDADE MÉDIA MULHERES"),
                       "idade_homens": valor(sup, "idade_media", f"{idade} IDADE MÉDIA HOMENS")})
    return pd.DataFrame(linhas)


def aplicacoes(sup: pd.DataFrame) -> pd.DataFrame:
    """Onde estão os recursos do regime (DAIR de dezembro), só as linhas com valor."""
    itens = {"Renda fixa": "RENDA FIXA", "Renda variável e investimentos estruturados": "RENDA VARIÁVEL",  # nome da planilha
             "Investimentos estruturados": "=INVESTIMENTOS ESTRUTURADOS",
             "Investimentos no exterior": "INVESTIMENTOS NO EXTERIOR", "Disponibilidades financeiras": "DISPONIBILIDADES",
             "Imóveis": "IMÓVEIS", "Fundos imobiliários": "FUNDOS IMOBILIÁRIOS",
             "Empréstimos consignados": "EMPRÉSTIMOS CONSIGNADOS",
             "Demais ativos": "DEMAIS ATIVOS"}
    t = _tabela(sup, "parcelamento", itens)
    t = t[t["valor"] > 0].sort_values("valor", ascending=False, ignore_index=True)
    total = valor(sup, "parcelamento", "TOTAL ESTIMADO")
    return t.assign(pct=100 * t["valor"] / total)


def fmt_base(base: str) -> str:
    a, m = base.split("-")
    return f"{MESES[int(m) - 1]}/{a}"


def crp_atual(crp: pd.DataFrame) -> pd.Series:
    return crp.sort_values("base").iloc[-1]


def crp_mudancas(crp: pd.DataFrame) -> pd.DataFrame:
    """Períodos seguidos com a mesma situação do CRP (do mais recente para o mais antigo)."""
    c = crp.sort_values("base").reset_index(drop=True)
    grupo = (c["situacao"] != c["situacao"].shift()).cumsum()
    p = c.groupby(grupo).agg(de=("base", "first"), ate=("base", "last"), meses=("base", "size"),
                             situacao=("situacao", "first"))
    return p.iloc[::-1].reset_index(drop=True)
