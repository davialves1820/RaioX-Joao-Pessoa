"""Processa as receitas de João Pessoa declaradas ao TCE-PB (página "De onde vem o dinheiro", issue #55).

Entradas: data/raw/tce_pb/receitas-AAAA.zip (src/collect/tce_pb.py), data/raw/siconfi/dca-anexo-I-C-AAAA.json
(src/collect/siconfi.py) e, do processamento das despesas (que deve rodar antes), o IPCA e a população em
data/processed/despesas/ipca.csv e populacao.csv. Usa o mesmo mês de referência do IPCA das despesas.

Saídas (data/processed/receitas/):
- receitas_cubo.parquet: valor por ano, mês, órgão, grupo e item, separando receitas intraorçamentárias e
  deduções; nominal e corrigido pelo IPCA.
- validacao_siconfi.csv: receita líquida anual do TCE-PB frente à declarada ao Tesouro (DCA Anexo I-C).
- metadados.json

Regras (investigação na issue #55):
- Grupos e itens em src/process/receitas_regras.py: impostos e taxas próprios (IPTU, ISS, ITBI, IR retido na
  fonte, taxas, contribuição de iluminação pública), transferências (FPM, ICMS, FUNDEB, SUS, IPVA, outras),
  operações de crédito (empréstimos, mostrados à parte da arrecadação) e outras receitas.
- Receita líquida = receitas (com estornos e ajustes, que vêm negativos) menos as deduções (sobretudo a parte
  que vai para o FUNDEB). É o número que se compara com o Tesouro.
- Receitas intraorçamentárias (de um órgão municipal para outro, como a contribuição patronal ao IPM) ficam
  marcadas; o painel as deixa de fora por padrão, como faz com os repasses internos nas despesas.

Uso: python -m src.process.receitas
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import ANO_INICIAL_DESPESAS, DATA_PROCESSED, DATA_RAW
from src.process.despesas import fator_ipca
from src.process.despesas_regras import centavos
from src.process.receitas_regras import GRUPOS, classificar, deducao, intraorcamentaria

RAW_TCE = DATA_RAW / "tce_pb"
RAW_SICONFI = DATA_RAW / "siconfi"
DESPESAS = DATA_PROCESSED / "despesas"
SAIDA = DATA_PROCESSED / "receitas"

# Diferenças com o Tesouro já investigadas (issue #55); o teste aceita só estas fora da tolerância
EXCECOES_SICONFI = {
    2016: "dados incompletos no TCE-PB, como nas despesas desse ano",
    2020: "o TCE-PB tem R$ 9,9 milhões a menos de receita bruta que a declaração ao Tesouro; origem não identificada",
    2021: ("a declaração ao Tesouro traz como receita bruta o valor já líquido das deduções; o total do TCE-PB "
           "bate com essa receita bruta"),
}
TOLERANCIA_PCT = 0.1


def ler_receitas(anos: list[int]) -> pd.DataFrame:
    partes = []
    for ano in anos:
        caminho = RAW_TCE / f"receitas-{ano}.zip"
        if not caminho.exists():
            continue
        with zipfile.ZipFile(caminho) as z, z.open(z.namelist()[0]) as f:
            df = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
        partes.append(df.assign(ano_arquivo=ano))
    df = pd.concat(partes, ignore_index=True)
    classes = [classificar(c, d) for c, d in zip(df["codigo_receita"], df["descricao_receita"])]
    return pd.DataFrame({
        "ano": df["ano_arquivo"].astype(int),
        "mes": df["mes_ano"].str[:2].astype(int),
        "cod_ug": df["codigo_unidade_gestora"].str.strip(),
        "unidade_gestora": df["descricao_unidade_gestora"].str.strip(),
        "codigo_receita": df["codigo_receita"].str.strip(),
        "descricao_receita": df["descricao_receita"].fillna("").str.strip(),
        "grupo": [g for g, _ in classes],
        "item": [i for _, i in classes],
        "intra": df["codigo_receita"].map(intraorcamentaria),
        "deducao": [deducao(c, t) for c, t in zip(df["codigo_receita"], df["tipo_atualizacao_receita"])],
        "valor_c": df["valor"].map(centavos),
    })


def cubo(rec: pd.DataFrame, ipca: pd.DataFrame) -> pd.DataFrame:
    c = (rec.groupby(["ano", "mes", "cod_ug", "unidade_gestora", "grupo", "item", "intra", "deducao"], as_index=False)
         ["valor_c"].sum())
    fator, sem = fator_ipca(ipca, c["ano"], c["mes"])
    c["valor"] = (c["valor_c"] / 100).round(2)
    c["valor_corrigido"] = (c["valor_c"] / 100 * fator).round(2)
    c["ipca_sem_indice_do_mes"] = sem
    return c.drop(columns="valor_c")


def siconfi_liquida(ano: int) -> dict | None:
    caminho = RAW_SICONFI / f"dca-anexo-I-C-{ano}.json"
    if not caminho.exists():
        return None
    itens = [x for x in json.loads(caminho.read_text(encoding="utf-8"))["items"] if x["cod_conta"] == "TotalReceitas"]
    if not itens:
        return None
    bruta = sum(x["valor"] for x in itens if "Brutas" in x["coluna"])
    deducoes = sum(x["valor"] for x in itens if "Dedu" in x["coluna"])
    return {"siconfi_bruta": bruta, "siconfi_deducoes": deducoes, "siconfi_liquida": bruta - deducoes}


def validacao(c: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for ano, g in c.groupby("ano"):
        s = siconfi_liquida(int(ano))
        tce = g["valor"].sum()
        linha = {"ano": int(ano), "tce_liquida": round(tce, 2), "tce_deducoes": round(-g.loc[g["deducao"], "valor"].sum(), 2)}
        if s:
            linha |= {k: round(v, 2) for k, v in s.items()}
            linha["diferenca_pct"] = round(100 * (tce / s["siconfi_liquida"] - 1), 3)
        linha["observacao"] = EXCECOES_SICONFI.get(int(ano), "")
        linhas.append(linha)
    return pd.DataFrame(linhas)


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    anos = sorted(int(f.stem.split("-")[1]) for f in RAW_TCE.glob("receitas-*.zip"))
    anos = [a for a in anos if a >= ANO_INICIAL_DESPESAS]
    rec = ler_receitas(anos)
    ipca = pd.read_csv(DESPESAS / "ipca.csv")
    meta_desp = json.loads((DESPESAS / "metadados.json").read_text(encoding="utf-8"))
    c = cubo(rec, ipca)
    c.to_parquet(SAIDA / "receitas_cubo.parquet", index=False)
    val = validacao(c)
    val.to_csv(SAIDA / "validacao_siconfi.csv", index=False)

    ultimo = rec.loc[rec["ano"] == rec["ano"].max(), "mes"].max()
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": anos,
        "ultimo_mes": f"{rec['ano'].max()}-{int(ultimo):02d}",
        "ano_parcial": int(rec["ano"].max()),
        "anos_incompletos": {"2016": EXCECOES_SICONFI[2016]},
        "ipca": meta_desp["ipca"],
        "grupos": GRUPOS,
        "linhas": int(len(rec)),
        "excecoes_siconfi": {str(k): v for k, v in EXCECOES_SICONFI.items()},
        "tolerancia_siconfi_pct": TOLERANCIA_PCT,
        "regras": {
            "liquida": "receitas (com estornos e ajustes) menos as deduções; é o número comparado ao Tesouro",
            "intra": "receitas intraorçamentárias (códigos 7 e 8) marcadas; o painel as deixa de fora por padrão",
            "grupos": "pela origem da receita (dois primeiros dígitos do código) e, nos impostos e transferências, pela descrição",
            "divida_ativa": "até 2017, dívida ativa e multas de impostos vão para o imposto, como no código novo",
            "corrigido": f"IPCA até {meta_desp['ipca']['mes_referencia']}, o mesmo mês de referência das despesas",
        },
        "arquivos_brutos": {k: v for k, v in manifest.items()
                            if k.startswith(("tce_pb/receitas-", "siconfi/dca-anexo-I-C-"))},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(rec):,} linhas ({anos[0]}–{anos[-1]}); conferência com o SICONFI:")
    print(val[["ano", "tce_liquida", "siconfi_liquida", "diferenca_pct"]].to_string(index=False))


if __name__ == "__main__":
    main()
