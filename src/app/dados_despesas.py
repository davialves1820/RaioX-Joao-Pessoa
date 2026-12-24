"""Carga e funções de apoio da página de despesas (sem dependência do Streamlit)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from src.config import ANOS_INCOMPLETOS_DESPESAS, DATA_PROCESSED
from src.process.despesas_regras import normalizar

PASTA = DATA_PROCESSED / "despesas"

# Modalidades de licitação para o gráfico: no máximo 7 categorias, em ordem fixa
ORDEM_LICITACAO = [
    "Pregão", "Concorrência", "Dispensa", "Inexigibilidade",
    "Adesão a ata de registro de preços", "Outras modalidades", "Sem licitação",
]
_OUTRAS = {"Chamada pública", "Credenciamento", "Licitação internacional", "Tomada de preços",
           "Convite", "Concurso", "Outras"}

GRUPO_PESSOAL = "Pessoal e Encargos Sociais"


def carregar(pasta: Path = PASTA) -> dict:
    return {
        "cubo": pd.read_parquet(pasta / "despesas_cubo.parquet"),
        "orgaos": pd.read_parquet(pasta / "orgaos.parquet"),
        "credores": pd.read_parquet(pasta / "credores_pj.parquet"),
        "bairros": pd.read_csv(pasta / "bairros_citados.csv", dtype={"cd_bairro": str}),
        "cobertura": pd.read_csv(pasta / "bairros_cobertura.csv"),
        "populacao": pd.read_csv(pasta / "populacao.csv"),
        "validacao": pd.read_csv(pasta / "validacao_siconfi.csv"),
        "meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8")),
        **_receitas(pasta.parent / "receitas"),
        **_contas(pasta.parent / "contas"),
    }


def _contas(pasta: Path) -> dict:
    """Prestação de contas do Executivo (src/process/contas.py); vazio se ainda não foi processada."""
    if not (pasta / "indicadores.csv").exists():
        return {}
    return {
        "contas": pd.read_csv(pasta / "indicadores.csv"),
        "contas_meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8")),
    }


def _receitas(pasta: Path) -> dict:
    """Receitas (src/process/receitas.py); vazio se ainda não foram processadas."""
    if not (pasta / "receitas_cubo.parquet").exists():
        return {}
    return {
        "receitas": pd.read_parquet(pasta / "receitas_cubo.parquet"),
        "receitas_validacao": pd.read_csv(pasta / "validacao_siconfi.csv"),
        "receitas_meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8")),
    }


# --- Prestação de contas do Executivo (RGF e RREO)

def contas_por_ano(ind: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por ano: o último RGF publicado (3º quadrimestre, ou o mais recente do ano corrente) e o RREO do
    ano (6º bimestre, ou o último publicado)."""
    def ultimo(rel: str) -> pd.DataFrame:
        r = ind[ind["relatorio"] == rel].copy()
        r["_n"] = r["periodo"].str.extract(r"(\d)").astype(int)
        r = r.sort_values(["ano", "_n"]).groupby("ano").tail(1).set_index("ano")
        return r.drop(columns=["_n", "relatorio"])
    rgf = ultimo("RGF")[["periodo", "pessoal_pct", "pessoal_valor", "pessoal_base", "limite_maximo_pct",
                         "limite_prudencial_pct", "limite_alerta_pct", "divida_pct", "divida_valor",
                         "divida_inconsistente", "rcl", "arquivo"]].add_prefix("rgf_")
    rreo = ultimo("RREO")[["periodo", "saude_pct", "educacao_pct", "fundeb_pct", "fundeb_minimo_pct",
                           "primario_valor", "primario_meta", "arquivo"]].add_prefix("rreo_")
    return rgf.join(rreo, how="outer").reset_index()


def situacao_pessoal(pct: float, alerta: float, prudencial: float, maximo: float) -> str:
    if pct > maximo:
        return "Acima do limite máximo"
    if pct > prudencial:
        return "Acima do limite prudencial"
    if pct > alerta:
        return "Acima do limite de alerta"
    return "Dentro do limite"


def situacao_minimo(pct: float, minimo: float) -> str:
    if pd.isna(pct):
        return "não informado no relatório"
    return "Acima do mínimo" if pct >= minimo else "Abaixo do mínimo"


# --- Receitas ("De onde vem o dinheiro")

GRUPOS_RECEITA = ["Impostos e taxas próprios", "Transferências", "Operações de crédito", "Outras receitas"]


def receitas_filtradas(rec: pd.DataFrame, sem_intra: bool) -> pd.DataFrame:
    """Sem as receitas intraorçamentárias (repasses entre órgãos municipais) quando sem_intra."""
    return rec[~rec["intra"]] if sem_intra else rec


def receitas_do_ano(rec: pd.DataFrame, ano: int, col: str) -> pd.DataFrame:
    """Itens de receita do ano, do maior para o menor, sem as deduções (que vêm à parte)."""
    a = rec[(rec["ano"] == ano) & ~rec["deducao"]]
    t = a.groupby(["grupo", "item"], as_index=False)[col].sum().rename(columns={col: "valor"})
    t = t[t["valor"] > 0].sort_values("valor", ascending=False, ignore_index=True)
    t["pct"] = 100 * t["valor"] / t["valor"].sum()
    return t


def receitas_por_ano(rec: pd.DataFrame, col: str) -> pd.DataFrame:
    """Por ano: receita (sem deduções), deduções, líquida, e quanto é de cada grupo; a parte de transferências
    é sobre a receita sem empréstimos."""
    r = rec[~rec["deducao"]].pivot_table(index="ano", columns="grupo", values=col, aggfunc="sum", fill_value=0)
    r = r.reindex(columns=GRUPOS_RECEITA, fill_value=0)
    out = pd.DataFrame(index=r.index)
    out["receita"] = r.sum(axis=1)
    out["deducoes"] = -rec[rec["deducao"]].groupby("ano")[col].sum().reindex(r.index, fill_value=0)
    out["liquida"] = out["receita"] - out["deducoes"]
    for g in GRUPOS_RECEITA:
        out[g] = r[g]
    sem_credito = out["receita"] - out["Operações de crédito"]
    out["pct_transferencias"] = 100 * out["Transferências"] / sem_credito
    out["pct_proprios"] = 100 * out["Impostos e taxas próprios"] / sem_credito
    return out.reset_index()


def coluna(metrica: str, corrigido: bool) -> str:
    """'empenhado' ou 'pago', nominal ou corrigido pelo IPCA."""
    if metrica not in ("empenhado", "pago"):
        raise ValueError(metrica)
    return f"{metrica}_corrigido" if corrigido else metrica


def filtrar(cubo: pd.DataFrame, poder: str = "Todos", sem_intra: bool = True) -> pd.DataFrame:
    """Filtra por poder (Todos/Executivo/Legislativo) e tira as transferências entre órgãos do município."""
    df = cubo
    if poder != "Todos":
        df = df[df["poder"] == poder]
    if sem_intra:
        df = df[~df["intra"]]
    return df


def status_ano(ano: int, meta: dict) -> str | None:
    """'incompleto', 'parcial' ou None."""
    if ano in ANOS_INCOMPLETOS_DESPESAS:
        return "incompleto"
    if meta.get("ano_parcial") == ano:
        return "parcial"
    return None


def anos_comparaveis(ano: int, meta: dict) -> bool:
    return status_ano(ano, meta) is None


def meses_de_pico(df: pd.DataFrame, col: str, meta: dict) -> tuple[pd.Series, list[int]]:
    """Quantos anos completos tiveram cada mês como o de maior valor (mês -> nº de anos), e os anos usados."""
    anos = sorted(a for a in df["ano"].unique() if anos_comparaveis(int(a), meta))
    mensal = df[df["ano"].isin(anos)].groupby(["ano", "mes"])[col].sum().unstack()
    return mensal.idxmax(axis=1).value_counts(), [int(a) for a in anos]


def gasto_por_funcao(cubo: pd.DataFrame, populacao: pd.DataFrame, meta: dict,
                     funcoes=("Saúde", "Educação"), col: str = "empenhado_corrigido") -> pd.DataFrame:
    """Valor empenhado (corrigido pelo IPCA) e por habitante de cada função, por ano completo.

    Sem as transferências entre órgãos do município (dupla contagem). Anos incompletos ou em
    andamento ficam de fora; anos sem população oficial (2023) ficam sem valor por habitante.
    """
    df = filtrar(cubo, "Todos", sem_intra=True)
    df = df[df["funcao"].isin(funcoes) & df["ano"].map(lambda a: anos_comparaveis(int(a), meta))]
    tot = df.groupby(["ano", "funcao"])[col].sum().unstack("funcao").reindex(columns=list(funcoes))
    pop = populacao.set_index("ano")["populacao"].reindex(tot.index)
    out = tot.join(tot.div(pop, axis=0).round(2).add_suffix(" por habitante"))
    return out.rename_axis("ano")


def total_por_ano(df: pd.DataFrame, col: str) -> pd.Series:
    return df.groupby("ano")[col].sum()


def por_habitante(totais: pd.Series, populacao: pd.DataFrame) -> pd.Series:
    """Valor por habitante; anos sem população oficial (ex.: 2023) ficam vazios."""
    pop = populacao.set_index("ano")["populacao"]
    return (totais / pop.reindex(totais.index)).round(2)


def variacao_pct(totais: pd.Series, ano: int, meta: dict) -> float | None:
    """Variação em relação ao ano anterior, só entre anos completos."""
    anterior = ano - 1
    if anterior not in totais.index or ano not in totais.index:
        return None
    if not (anos_comparaveis(ano, meta) and anos_comparaveis(anterior, meta)):
        return None
    return float(100 * (totais[ano] / totais[anterior] - 1))


def grupo_licitacao(grupo_modalidade: pd.Series) -> pd.Series:
    return grupo_modalidade.where(~grupo_modalidade.isin(_OUTRAS), "Outras modalidades")


def participacao_licitacao(df: pd.DataFrame, col: str, sem_pessoal: bool = True) -> pd.DataFrame:
    """Participação (%) de cada modalidade no valor de cada ano."""
    if sem_pessoal:
        df = df[df["grupo_natureza"] != GRUPO_PESSOAL]
    t = (
        df.assign(modalidade=grupo_licitacao(df["grupo_modalidade"]))
        .pivot_table(index="ano", columns="modalidade", values=col, aggfunc="sum", fill_value=0)
        .reindex(columns=ORDEM_LICITACAO, fill_value=0)
    )
    return (100 * t.div(t.sum(axis=1), axis=0)).round(2)


def ranking_fornecedores(
    credores: pd.DataFrame, anos: tuple[int, int], col: str, n: int = 15, incluir_publicos: bool = False
) -> pd.DataFrame:
    """Empresas (CNPJ) que mais receberam no período. Pessoas físicas nunca entram."""
    df = credores[credores["ano"].between(*anos)]
    if not incluir_publicos:
        df = df[~df["entidade_publica"]]
    return (
        df.groupby(["cnpj", "cnpj_formatado", "nome_credor"], as_index=False)[col].sum()
        .sort_values(col, ascending=False)
        .head(n)
        .reset_index(drop=True)
    )


def buscar_credores(credores: pd.DataFrame, termo: str, limite: int = 30) -> pd.DataFrame:
    """Empresas cujo nome ou CNPJ contém o termo (sem acentos, maiúsculas e pontuação indiferentes)."""
    termo = (termo or "").strip()
    if len(termo) < 3:
        return credores.iloc[0:0][["cnpj", "cnpj_formatado", "nome_credor"]]
    nomes = credores.drop_duplicates("cnpj")[["cnpj", "cnpj_formatado", "nome_credor"]]
    digitos = re.sub(r"\D", "", termo)
    if len(digitos) >= 3 and len(digitos) >= len(termo.replace(" ", "")) - 4:
        achados = nomes[nomes["cnpj"].str.contains(digitos, regex=False)]
    else:
        achados = nomes[nomes["nome_credor"].map(normalizar).str.contains(normalizar(termo), regex=False)]
    return achados.sort_values("nome_credor").head(limite).reset_index(drop=True)


def resumo_credor(credores: pd.DataFrame, cnpj: str, col: str) -> dict:
    df = credores[credores["cnpj"] == cnpj]
    return {
        "total": float(df[col].sum()),
        "n_empenhos": int(df["n_empenhos"].sum()),
        "por_ano": df.groupby("ano")[col].sum(),
        "por_orgao": df.groupby("cod_ug")[col].sum().sort_values(ascending=False),
        "arquivos": sorted(df["arquivo_origem"].unique()),
    }


# --- por órgão (2022 em diante)

_MINUSCULAS = {"a", "as", "o", "os", "e", "de", "da", "das", "do", "dos", "em", "na", "no", "nas", "nos", "para",
               "ao", "aos", "à", "com", "sob"}
_SIGLA_UNIDADE = re.compile(r"^(.+) - AÇÕES DE GOVERNO$")


def titulo(texto: str) -> str:
    """'FUNDO MUNICIPAL DE SAÚDE' -> 'Fundo Municipal de Saúde'. Siglas (IPM, ICV, FUNJOPE...) ficam em maiúsculas."""
    partes = re.split(r"(\s+|-|,)", texto)
    out = []
    for i, p in enumerate(partes):
        palavra = p.strip("….")
        if not palavra.strip() or not palavra.isalpha():
            out.append(p)
        elif palavra.isupper() and len(palavra) <= 4 and palavra.lower() not in _MINUSCULAS and not any(
                c in "AEIOUÁÉÍÓÚÂÊÔÃÕ" for c in palavra):
            out.append(p)  # sigla sem vogal (ex.: "LGBT")
        elif palavra.isupper() and palavra in _SIGLAS_CONHECIDAS:
            out.append(p)
        elif palavra.lower() in _MINUSCULAS and out:
            out.append(p.lower())
        else:
            out.append(p.capitalize())
    return "".join(out)


# siglas que aparecem nos nomes das unidades orçamentárias de 2022 em diante
_SIGLAS_CONHECIDAS = {"IPM", "ICV", "FUNJOPE", "FUNDURB", "FUMTUR", "PROGEM", "LGBT", "JP", "UGP"}


def nome_unidade(nome: str) -> str:
    """Nome da unidade para o gráfico: 'SEDEC - AÇÕES DE GOVERNO' -> 'Ações de governo (SEDEC)'."""
    m = _SIGLA_UNIDADE.match(nome)
    if not m:
        return titulo(nome)
    return f"Ações de governo ({m[1] if ' ' not in m[1] else titulo(m[1])})"


def rotulo_orgao(nome: str, sigla) -> str:
    return f"{nome} ({sigla})" if isinstance(sigla, str) and sigla else nome


def resumo_orgaos(df: pd.DataFrame, ano: int, col: str) -> pd.DataFrame:
    """Valor de cada órgão no ano, participação e a área (função) em que ele mais gasta."""
    a = df[df["ano"] == ano]
    tot = a.groupby(["cod_orgao", "orgao", "orgao_sigla"], dropna=False)[col].sum()
    tot = tot[tot > 0].sort_values(ascending=False)
    por_funcao = a.groupby(["cod_orgao", "funcao"])[col].sum()
    linhas = []
    for (cod, nome, sigla), v in tot.items():
        f = por_funcao.loc[cod].sort_values(ascending=False)
        linhas.append({"cod_orgao": cod, "orgao": nome, "sigla": sigla, "valor": float(v),
                       "pct": float(100 * v / tot.sum()), "area_principal": f.index[0],
                       "pct_area_principal": float(100 * f.iloc[0] / f.sum())})
    return pd.DataFrame(linhas)


def orgaos_da_area(df: pd.DataFrame, ano: int, col: str, funcao: str) -> pd.DataFrame:
    """Quanto de uma área (função) cada órgão empenhou no ano, do maior para o menor."""
    a = df[(df["ano"] == ano) & (df["funcao"] == funcao)]
    t = a.groupby(["cod_orgao", "orgao", "orgao_sigla"], dropna=False)[col].sum()
    t = t[t > 0].sort_values(ascending=False)
    out = t.reset_index().rename(columns={col: "valor", "orgao_sigla": "sigla"})
    out["pct"] = 100 * out["valor"] / out["valor"].sum() if len(out) else []
    return out


# --- formatação pt-BR


def fmt_reais(v: float) -> str:
    """R$ abreviado: 'R$ 4,86 bi', 'R$ 123,4 mi', 'R$ 12,3 mil', 'R$ 950'."""
    if v is None or pd.isna(v):
        return "—"
    a = abs(v)
    sinal = "−" if v < 0 else ""
    for lim, suf, casas in [(1e9, "bi", 2), (1e6, "mi", 1), (1e3, "mil", 1)]:
        if a >= lim:
            n = f"{a / lim:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")
            return f"{sinal}R$ {n} {suf}"
    return f"{sinal}R$ {a:,.0f}".replace(",", ".")


def fmt_reais_inteiro(v: float) -> str:
    """R$ com centavos: 'R$ 1.234.567,89'."""
    if v is None or pd.isna(v):
        return "—"
    s = f"{abs(v):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if v < 0 else "") + "R$ " + s


# --- frases-resumo (texto calculado dos dados, para a leitura rápida de cada aba)


def fmt_pct(v: float, casas: int = 0) -> str:
    return f"{v:.{casas}f}%".replace(".", ",")


def lista_pt(itens: list[str]) -> str:
    """['a', 'b', 'c'] -> 'a, b e c'."""
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


def resumo_areas(df: pd.DataFrame, ano: int, col: str, n: int = 3) -> str:
    """Ex.: 'Saúde (27%), Educação (22%) e Administração (14%) somaram 63% do valor.'"""
    f = df[df["ano"] == ano].groupby("funcao")[col].sum().sort_values(ascending=False)
    if f.sum() <= 0:
        return ""
    pct = 100 * f / f.sum()
    top = [f"{a} ({fmt_pct(p)})" for a, p in pct.head(n).items()]
    return f"{lista_pt(top)} somaram {fmt_pct(pct.head(n).sum())} do valor."


def resumo_licitacao(part: pd.DataFrame, ano: int) -> str:
    """Ex.: 'pregão 33%, concorrência 21% e sem licitação 25%'."""
    if ano not in part.index:
        return ""
    linha = part.loc[ano].sort_values(ascending=False)
    top = [f"{m.lower()} ({fmt_pct(p)})" for m, p in linha.head(3).items() if p > 0]
    return lista_pt(top)


def fatia_do_ranking(credores: pd.DataFrame, rk: pd.DataFrame, anos: tuple[int, int], col: str,
                     incluir_publicos: bool = False) -> float:
    """% do valor de todas as empresas do período que ficou com as empresas do ranking."""
    df = credores[credores["ano"].between(*anos)]
    if not incluir_publicos:
        df = df[~df["entidade_publica"]]
    total = df[col].sum()
    return float(100 * rk[col].sum() / total) if total else 0.0
