"""Leis municipais (SAPL da Câmara), vistas pela Prefeitura: origem de cada lei e bairros citados. Issue #58.

Entradas (já geradas por src/process/camara.py a partir do SAPL, de ANO_INICIAL_CAMARA em diante):
- data/processed/camara/normas.parquet: normas jurídicas (tipo, número, data, ementa, matéria de origem, links);
- data/processed/camara/projetos.parquet e materias.parquet: matérias com autores e origem
  (Parlamentar, Executivo, Mesa Diretora...).

Saídas (data/processed/leis/):
- leis.csv: uma linha por lei ordinária, lei complementar ou emenda à Lei Orgânica, com a matéria de origem
  (sigla, número, ano), a origem e os autores, e os links para o texto oficial e para o SAPL;
- leis_bairros.csv: uma linha por lei e bairro citado na ementa (ver BAIRROS abaixo);
- metadados.json

Origem: a da matéria que virou a lei, como o SAPL registra o autor. "Executivo" reúne projetos do prefeito e
medidas provisórias (MP). Lei sem matéria coletada (matéria anterior a ANO_INICIAL_CAMARA) fica "Sem matéria
coletada": nada é inferido.

BAIRROS: só conta o bairro que vem logo depois da palavra "bairro" ("no bairro de Mangabeira", "entre os bairros
de Manaíra e Bessa"). Sem essa exigência, o leitor de bairros dos pedidos dos vereadores achava bairros em
palavras comuns ("estabelecimentos bancários" virava o bairro Bancários). Bairros fora da lista oficial (Novais,
Colinas do Sul...) e grafias erradas ficam de fora.

Uso: python -m src.process.leis
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pandas as pd

from src.config import ANO_INICIAL_CAMARA, DATA_PROCESSED
from src.process import camara_pedidos as cp
from src.process.despesas_regras import normalizar

ENTRADA = DATA_PROCESSED / "camara"
SAIDA = DATA_PROCESSED / "leis"
TIPOS = ["Lei", "Lei Complementar", "Emenda à Lei Orgânica"]
SEM_MATERIA = "Sem matéria coletada"
# trecho que começa em "bairro(s)" e vai até a próxima pontuação ou expressão de lugar
_TRECHO_BAIRRO = re.compile(r"\bBAIRROS?\b.{0,80}?(?=[,;.(]|\bN[OE]STE?\b|\bNESTA\b|\bNO MUNICIPIO\b|\bDA CIDADE\b"
                            r"|\bEM JOAO PESSOA\b|$)")


def bairros_citados(ementa: str, pats, nomes: dict) -> list[str]:
    t = normalizar(ementa or "")
    return sorted({b for m in _TRECHO_BAIRRO.finditer(t) for b in cp.casar(m[0], pats, nomes)})


def leis(normas: pd.DataFrame, projetos: pd.DataFrame, materias: pd.DataFrame) -> pd.DataFrame:
    lei = normas[normas["tipo"].isin(TIPOS)].copy()
    cols = ["id_materia", "sigla", "numero", "ano", "origem", "autores"]
    mat = pd.concat([projetos[cols], materias[cols]]).drop_duplicates("id_materia")
    mat = mat.rename(columns={"sigla": "materia_sigla", "numero": "materia_numero", "ano": "materia_ano"})
    lei = lei.merge(mat, on="id_materia", how="left")
    lei["origem"] = lei["origem"].fillna(SEM_MATERIA)
    lei["autores"] = lei["autores"].fillna("")
    lei["medida_provisoria"] = lei["materia_sigla"].eq("MP")
    lei["data"] = pd.to_datetime(lei["data"]).dt.strftime("%Y-%m-%d")
    cab = ["id_norma", "tipo", "numero", "ano", "data", "ementa", "origem", "medida_provisoria", "autores",
           "id_materia", "materia_sigla", "materia_numero", "materia_ano", "link_texto", "link_sapl"]
    return lei[cab].sort_values(["data", "id_norma"], ascending=False, ignore_index=True)


def leis_bairros(lei: pd.DataFrame) -> pd.DataFrame:
    oficiais, codigos = cp.carregar_bairros()
    nomes = {**oficiais, **cp.VARIACOES}
    pats = cp.padroes(oficiais)
    linhas = [{"id_norma": r.id_norma, "nm_bairro": b, "cd_bairro": codigos[b]}
              for r in lei.itertuples() for b in bairros_citados(r.ementa, pats, nomes)]
    return pd.DataFrame(linhas, columns=["id_norma", "nm_bairro", "cd_bairro"])


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    normas = pd.read_parquet(ENTRADA / "normas.parquet")
    lei = leis(normas, pd.read_parquet(ENTRADA / "projetos.parquet"), pd.read_parquet(ENTRADA / "materias.parquet"))
    lb = leis_bairros(lei)
    lei.to_csv(SAIDA / "leis.csv", index=False)
    lb.to_csv(SAIDA / "leis_bairros.csv", index=False)
    meta_camara = json.loads((ENTRADA / "metadados.json").read_text(encoding="utf-8"))
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ano_inicial": ANO_INICIAL_CAMARA,
        "ultima_data": lei["data"].max(),
        "leis": len(lei),
        "por_tipo": lei["tipo"].value_counts().to_dict(),
        "por_origem": lei["origem"].value_counts().to_dict(),
        "leis_com_bairro": int(lb["id_norma"].nunique()),
        "regras": {
            "tipos": TIPOS,
            "origem": "autor da matéria que virou a lei, como registrado no SAPL; Executivo inclui medidas "
                      f"provisórias; '{SEM_MATERIA}' quando a matéria é anterior a {ANO_INICIAL_CAMARA}",
            "bairros": "só o bairro oficial logo depois da palavra 'bairro' na ementa",
        },
        "fontes": {
            "normas": "data/processed/camara/normas.parquet (SAPL, norma/normajuridica)",
            "materias": "data/processed/camara/projetos.parquet e materias.parquet (SAPL, autoria)",
            "bairros": "data/processed/indicadores_bairros.csv (nomes oficiais)",
        },
        "arquivos_brutos": {k: v for k, v in meta_camara.get("arquivos_brutos", {}).items()
                            if re.search(r"normas-|materias-|autoria|autores", k)},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(lei)} leis ({meta['por_tipo']}); origem: {meta['por_origem']}; "
          f"{meta['leis_com_bairro']} citam bairro")


if __name__ == "__main__":
    main()
