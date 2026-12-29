"""Processamento: orçado × executado por função, do RREO Anexo 02 (SICONFI), de João Pessoa (issue #59).

Entrada (src/collect/siconfi.py): data/raw/siconfi/rreo-anexo-02-AAAA-bN.json, o 6º bimestre de cada ano
e o último bimestre publicado do ano corrente.

O Anexo 02 traz, por função e subfunção: dotação inicial (o que a LOA aprovou), dotação atualizada (depois
dos créditos adicionais e remanejamentos), despesa empenhada e liquidada até o bimestre. É o município
inteiro (Prefeitura, fundos, autarquias e Câmara), sem as despesas intraorçamentárias (pagamentos entre
órgãos do próprio município, que contariam duas vezes). Não há recorte por órgão nesta fonte.

Saídas em data/processed/orcamento/:
- orcamento_funcao.csv  ano, bimestre, ano_completo, funcao, dotacao_inicial, dotacao_atualizada,
                        empenhado, liquidado (R$ correntes, como declarados)
- orcamento_total.csv   o mesmo para o total do município (linha de total do anexo)
- metadados.json        arquivos de origem e a conferência da soma das funções com o total

Uso: python -m src.process.orcamento
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
from pathlib import Path

import pandas as pd

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW
from src.process.despesas import FUNCOES

RAW = DATA_RAW / "siconfi"
SAIDA = DATA_PROCESSED / "orcamento"
NOMES_FUNCOES = {v for k, v in FUNCOES.items() if k}
# prefixo do nome da coluna no anexo -> coluna de saída
COLUNAS = {
    "DOTAÇÃO INICIAL": "dotacao_inicial",
    "DOTAÇÃO ATUALIZADA": "dotacao_atualizada",
    "DESPESAS EMPENHADAS ATÉ O BIMESTRE": "empenhado",
    "DESPESAS LIQUIDADAS ATÉ O BIMESTRE": "liquidado",
}
# a soma das funções pode diferir do total por arredondamento de centavos no anexo
TOLERANCIA = 1.0


def _coluna(nome: str) -> str | None:
    for prefixo, saida in COLUNAS.items():
        if nome.startswith(prefixo):
            return saida
    return None


def ler_anexo(caminho: Path) -> tuple[pd.DataFrame, dict]:
    """Funções e total (exceto intraorçamentárias) de um arquivo do Anexo 02.

    As linhas vêm agrupadas por coluna e, dentro de cada coluna, na ordem do demonstrativo: o total
    exceto intra, as funções (cada uma seguida das subfunções) e depois o bloco intraorçamentário. O rótulo
    do bloco muda entre os anos (às vezes vem vazio), então o bloco intra é reconhecido pela linha de total.
    """
    ano, bim = map(int, re.search(r"(\d{4})-b(\d)", caminho.name).groups())
    itens = json.loads(caminho.read_text(encoding="utf-8"))["items"]
    valores: dict[tuple[str, str], float] = {}
    total: dict[str, float] = {}
    intra: set[str] = set()
    for it in itens:
        col = _coluna(it["coluna"])
        if col is None or col in intra:
            continue
        conta = it["conta"].strip()
        cabeca = conta.upper()
        if cabeca.startswith("DESPESAS (INTRA") or cabeca.startswith("DESPESAS INTRA"):
            intra.add(col)
            continue
        if cabeca.startswith("DESPESAS (EXCETO") and col not in total:
            total[col] = float(it["valor"] or 0)
        elif conta in NOMES_FUNCOES and (col, conta) not in valores:
            valores[(col, conta)] = float(it["valor"] or 0)
    if set(total) != set(COLUNAS.values()):
        raise ValueError(f"{caminho.name}: total do anexo sem as colunas {set(COLUNAS.values()) - set(total)}")
    df = (pd.Series(valores).rename_axis(["coluna", "funcao"]).unstack("coluna").reindex(columns=list(COLUNAS.values()))
          .fillna(0).reset_index())
    df.insert(0, "bimestre", bim)
    df.insert(0, "ano", ano)
    tot = {"ano": ano, "bimestre": bim, **total}
    return df, tot


def conferir(df: pd.DataFrame, tot: pd.DataFrame) -> list[dict]:
    """A soma das funções tem de bater com a linha de total do anexo, em cada coluna."""
    soma = df.groupby("ano")[list(COLUNAS.values())].sum()
    t = tot.set_index("ano")[list(COLUNAS.values())]
    dif = (soma - t).abs()
    ruins = dif[(dif > TOLERANCIA).any(axis=1)]
    if not ruins.empty:
        raise ValueError(f"soma das funções diferente do total do RREO Anexo 02:\n{ruins}")
    return [{"ano": int(a), "maior_diferenca": round(float(dif.loc[a].max()), 2)} for a in dif.index]


def main() -> None:
    arquivos = sorted(RAW.glob("rreo-anexo-02-*.json"))
    if not arquivos:
        raise SystemExit("Sem data/raw/siconfi/rreo-anexo-02-*.json: rode python -m src.collect.siconfi")
    partes, totais = [], []
    for f in arquivos:
        df, tot = ler_anexo(f)
        partes.append(df)
        totais.append(tot)
    df = pd.concat(partes, ignore_index=True)
    tot = pd.DataFrame(totais)
    conferencia = conferir(df, tot)
    for d in (df, tot):
        d.insert(2, "ano_completo", d["bimestre"] == 6)
    df = df[(df[list(COLUNAS.values())] != 0).any(axis=1)].sort_values(["ano", "dotacao_inicial"], ascending=[True, False])
    SAIDA.mkdir(parents=True, exist_ok=True)
    df.round(2).to_csv(SAIDA / "orcamento_funcao.csv", index=False)
    tot.round(2).to_csv(SAIDA / "orcamento_total.csv", index=False)
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fonte": "Tesouro Nacional, SICONFI, RREO Anexo 02 (despesa por função e subfunção), município de João Pessoa",
        "anos": [int(a) for a in sorted(df["ano"].unique())],
        "regras": {
            "escopo": "município inteiro (Prefeitura, fundos, autarquias e Câmara), exceto despesas intraorçamentárias",
            "valores": "R$ correntes, como declarados ao Tesouro; sem correção pela inflação",
            "ano_corrente": "o ano corrente usa o último bimestre publicado (empenhado e liquidado até ele)",
            "por_orgao": "não há dotação por órgão em formato aberto (a LOA no SAPL está digitalizada como imagem)",
        },
        "conferencia_total": conferencia,
        "arquivos_brutos": {k: v for k, v in manifest.items() if k.startswith("siconfi/rreo-anexo-02-")},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    ult = df[df["ano"] == df["ano"].max()]
    print(f"[orçamento] {len(df)} linhas, {df['ano'].min()}–{df['ano'].max()}; "
          f"{df['ano'].max()}: dotação inicial R$ {ult['dotacao_inicial'].sum() / 1e9:.2f} bi")


if __name__ == "__main__":
    main()
