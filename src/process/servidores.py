"""Servidores do Executivo de João Pessoa: folha de pessoal declarada ao TCE-PB, só em números agregados. Issue #54.

Entradas: data/raw/tce_pb/servidores-AAAA.zip (src/collect/tce_pb.py) e, para a conferência,
data/raw/siconfi/rgf-executivo-AAAA-q3.json (src/collect/siconfi.py).

Cada linha da folha é um vínculo em um mês (quem tem duas matrículas aparece duas vezes), com o valor bruto do mês
(`valor_vantagem`, sem separar rubricas; dezembro inclui o 13º). A Câmara fica de fora: tem página própria.

Saídas (data/processed/servidores/):
- mensal.csv: por mês, unidade gestora e tipo de vínculo: vínculos, pessoas, total bruto e mediana do valor.
- cargos_ano.csv: por ano, unidade gestora, tipo de vínculo e cargo: pessoas, vínculos-mês, total e mediana. Só
  cargos com pelo menos MIN_PESSOAS pessoas no ano; os demais somados em "Outros cargos".
  Em qualquer das duas tabelas, um grupo com menos de MIN_PESSOAS pessoas fica sem total e sem mediana
  (`valor_omitido`), para não revelar o que uma pessoa recebe.
- conferencia_rgf.csv: total anual da folha (ativos e inativos) frente ao RGF do Executivo (SICONFI).
- metadados.json

Nenhum nome, CPF ou matrícula sai daqui. "Pessoas" conta pares distintos de CPF mascarado e nome dentro de cada
grupo; os dois campos são descartados depois da contagem.

Uso: python -m src.process.servidores
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW
from src.process.despesas_regras import centavos, normalizar

RAW_TCE = DATA_RAW / "tce_pb"
RAW_SICONFI = DATA_RAW / "siconfi"
SAIDA = DATA_PROCESSED / "servidores"
UG_CAMARA = "101095"
MIN_PESSOAS = 5
OUTROS_CARGOS = "Outros cargos"
VINCULOS = {
    "EFETIVO": "Efetivos", "EFETIVOS": "Efetivos",
    "COMISSIONADO": "Comissionados", "CARGO COMISSIONADO": "Comissionados",
    "CONTRATACAO POR EXCEPCIONAL INTERESSE PUBLICO": "Contratados por tempo determinado",
    "ELETIVO": "Eletivos", "ELETIVOS": "Eletivos",
    "A DISPOSICAO": "Cedidos de outros órgãos",
    "FUNCAO DE CONFIANCA": "Função de confiança",
    "INATIVOS/PENSIONISTAS": "Inativos e pensionistas", "INATIVOS / PENSIONISTAS": "Inativos e pensionistas",
}
INATIVOS = "Inativos e pensionistas"
# Nomes curtos das unidades gestoras (o nome oficial vai junto nos arquivos)
UG_CURTO = {
    "201095": "Prefeitura (administração direta)",
    "301095": "STTrans",
    "302095": "IPM (previdência)",
    "303095": "Instituto Cândida Vargas",
    "304095": "Emlur",
    "603095": "Funjope",
    "609095": "Fundo de Assistência Social",
    "610095": "Fundo Municipal de Saúde",
}
# Contas do RGF Anexo 01 comparáveis com a folha (coluna "TOTAL (ÚLTIMOS 12 MESES)", de 2018 em diante)
RGF_ATIVOS = "Vencimentos, Vantagens e Outras Despesas Variáveis"
RGF_INATIVOS = "Pessoal Inativo e Pensionistas"
# Até 2019 o RGF do Executivo quase não trazia inativos (R$ 3 mi): a previdência entrava de outra forma. A
# comparação dos inativos só vale de 2020 em diante.
ANO_INICIAL_INATIVOS_RGF = 2020


def cargo_sem_codigo(descricao: str) -> str:
    """'04021621 - COMISSIONADOS DAS-2' → 'COMISSIONADOS DAS-2' (o código muda de um ano para outro)."""
    return re.sub(r"^\s*\d+\s*-\s*", "", str(descricao)).strip() or "Sem descrição"


def vinculo(tipo: str) -> str:
    return VINCULOS.get(normalizar(tipo), "Outros")


def ler_ano(ano: int) -> pd.DataFrame:
    with zipfile.ZipFile(RAW_TCE / f"servidores-{ano}.zip") as z, z.open(z.namelist()[0]) as f:
        df = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
    df = df[df["codigo_unidade_gestora"] != UG_CAMARA].copy()
    df["valor_c"] = df["valor_vantagem"].map(centavos)
    df["vinculo"] = df["tipo_cargo"].map(vinculo)
    df["cargo"] = df["descricao_cargo"].map(cargo_sem_codigo)
    # identificador só para contar pessoas: CPF já mascarado na fonte + nome; descartado no fim
    df["pessoa"] = df["cpf_cnpj"].fillna("") + "|" + df["nome_servidor"].fillna("").str.strip()
    df["ano"] = ano
    return df[["ano", "ano_mes", "codigo_unidade_gestora", "descricao_unidade_gestora", "vinculo", "cargo",
               "pessoa", "valor_c"]]


def _agregar(df: pd.DataFrame, chaves: list[str]) -> pd.DataFrame:
    g = df.groupby(chaves, as_index=False).agg(vinculos=("valor_c", "size"), pessoas=("pessoa", "nunique"),
                                               total_c=("valor_c", "sum"), mediana_c=("valor_c", "median"))
    g["total"] = g.pop("total_c") / 100
    g["mediana"] = (g.pop("mediana_c") / 100).round(2)
    return g


def omitir_pequenos(g: pd.DataFrame) -> pd.DataFrame:
    """Grupos com menos de MIN_PESSOAS pessoas ficam sem valores: o total de 1 a 4 pessoas revela o que cada uma
    recebe."""
    g = g.copy()
    g["valor_omitido"] = g["pessoas"] < MIN_PESSOAS
    g.loc[g["valor_omitido"], ["total", "mediana"]] = float("nan")
    return g


def mensal(df: pd.DataFrame) -> pd.DataFrame:
    return _agregar(df, ["ano_mes", "codigo_unidade_gestora", "descricao_unidade_gestora", "vinculo"])


def cargos_ano(df: pd.DataFrame) -> pd.DataFrame:
    chaves = ["ano", "codigo_unidade_gestora", "vinculo", "cargo"]
    pessoas = df.groupby(chaves)["pessoa"].nunique()
    pequenos = pessoas[pessoas < MIN_PESSOAS].index
    df = df.copy()
    idx = pd.MultiIndex.from_frame(df[chaves])
    df.loc[idx.isin(pequenos), "cargo"] = OUTROS_CARGOS
    return omitir_pequenos(_agregar(df, chaves).rename(columns={"vinculos": "vinculos_mes"}))


def rgf(ano: int) -> dict | None:
    f = RAW_SICONFI / f"rgf-executivo-{ano}-q3.json"
    if not f.exists():
        return None
    it = pd.DataFrame(json.loads(f.read_text(encoding="utf-8"))["items"])
    it = it[(it["anexo"] == "RGF-Anexo 01") & it["coluna"].str.startswith("TOTAL (ÚLTIMOS 12 MESES)")]
    if it.empty:
        return None
    v = it.groupby("conta")["valor"].first()
    if RGF_ATIVOS not in v:
        return None
    return {"rgf_ativos": float(v[RGF_ATIVOS]), "rgf_inativos": float(v.get(RGF_INATIVOS, float("nan"))),
            "arquivo_rgf": f"siconfi/{f.name}"}


def conferencia(men: pd.DataFrame) -> pd.DataFrame:
    m = men.assign(ano=men["ano_mes"].str[:4].astype(int), inativo=men["vinculo"] == INATIVOS)
    linhas = []
    for ano, g in m.groupby("ano"):
        r = rgf(ano)
        if r is None:
            continue
        meses = g["ano_mes"].nunique()
        linha = {"ano": ano, "meses_na_folha": meses, "ugs_na_folha": g["codigo_unidade_gestora"].nunique(),
                 "folha_ativos": g.loc[~g["inativo"], "total"].sum(), "folha_inativos": g.loc[g["inativo"], "total"].sum(),
                 **r}
        linha["dif_ativos_pct"] = 100 * (linha["folha_ativos"] / linha["rgf_ativos"] - 1)
        comparavel = ano >= ANO_INICIAL_INATIVOS_RGF and linha["rgf_inativos"] > 0
        linha["dif_inativos_pct"] = 100 * (linha["folha_inativos"] / linha["rgf_inativos"] - 1) if comparavel \
            else float("nan")
        linha["completo"] = meses == 12
        linhas.append(linha)
    return pd.DataFrame(linhas)


def ugs_faltando(men: pd.DataFrame) -> dict[str, list[str]]:
    """Meses em que falta alguma unidade gestora presente no mês anterior (folha ainda não enviada ao TCE-PB, ou
    órgão que deixou de existir: o painel avisa nos dois casos)."""
    por_mes = men.groupby("ano_mes")["codigo_unidade_gestora"].agg(set).sort_index()
    faltando, anterior = {}, None
    for mes, ugs in por_mes.items():
        if anterior is not None and anterior - ugs:
            faltando[mes] = sorted(anterior - ugs)
        anterior = ugs
    return faltando


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    anos = sorted(int(re.search(r"(\d{4})", f.name)[1]) for f in RAW_TCE.glob("servidores-*.zip"))
    df = pd.concat([ler_ano(a) for a in anos], ignore_index=True)
    men, car = mensal(df), cargos_ano(df)
    conf = conferencia(men)  # com os valores completos: totais anuais de todo o Executivo
    men = omitir_pequenos(men)
    men.to_csv(SAIDA / "mensal.csv", index=False)
    car.to_csv(SAIDA / "cargos_ano.csv", index=False)
    conf.to_csv(SAIDA / "conferencia_rgf.csv", index=False)
    meses_por_ano = men.groupby(men["ano_mes"].str[:4])["ano_mes"].nunique()
    ugs = men.drop_duplicates("codigo_unidade_gestora").set_index("codigo_unidade_gestora")["descricao_unidade_gestora"]
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": anos,
        "ultimo_mes": men["ano_mes"].max(),
        "meses_ausentes": sorted(set(f"{a}{m:02d}" for a in anos for m in range(1, 13)
                                     if f"{a}{m:02d}" <= men["ano_mes"].max()) - set(men["ano_mes"])),
        "meses_por_ano": meses_por_ano.to_dict(),
        "ugs_faltando_no_mes": ugs_faltando(men),
        "ultimo_mes_completo": max(m for m in men["ano_mes"].unique() if m not in ugs_faltando(men)),
        "unidades_gestoras": {c: {"nome": n, "curto": UG_CURTO.get(c, n)} for c, n in sorted(ugs.items())},
        "regras": {
            "valor": "valor bruto do mês de cada vínculo, como declarado na folha (valor_vantagem); dezembro inclui o 13º",
            "pessoas": "pares distintos de CPF mascarado e nome em cada grupo; nenhum dos dois é guardado",
            "cargos": f"cargos com menos de {MIN_PESSOAS} pessoas no ano somados em \"{OUTROS_CARGOS}\"",
            "valor_omitido": f"grupos com menos de {MIN_PESSOAS} pessoas ficam sem total e sem mediana",
            "camara": "a Câmara Municipal fica de fora (página própria)",
            "rgf": f"comparação com '{RGF_ATIVOS}' e '{RGF_INATIVOS}' do RGF Anexo 01 (3º quadrimestre, 12 meses); "
                   f"inativos só de {ANO_INICIAL_INATIVOS_RGF} em diante",
        },
        "arquivos_brutos": {k: v for k, v in manifest.items()
                            if k.startswith("tce_pb/servidores-") or (k.startswith("siconfi/rgf-executivo-")
                                                                     and k.endswith("-q3.json"))},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Folha de {anos[0]} a {meta['ultimo_mes']}: {len(men)} linhas mensais, {len(car)} linhas de cargos; "
          f"meses ausentes: {meta['meses_ausentes']}")
    print(conf[["ano", "meses_na_folha", "dif_ativos_pct", "dif_inativos_pct"]].round(1).to_string(index=False))


if __name__ == "__main__":
    main()
