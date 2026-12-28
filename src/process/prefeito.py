"""Prefeito e vice de João Pessoa: eleição de 2024 (TSE) e quem está no cargo (folha do TCE-PB). Issue #53.

Entradas: data/raw/tse/*_PB.csv (src/collect/tse.py) e data/raw/tce_pb/servidores-AAAA.zip (src/collect/tce_pb.py).

Saídas (data/processed/prefeito/):
- candidatos.csv: chapas para prefeito em 2024 (nome de urna, nome, partido, coligação, vice, votos e resultado
  em cada turno). Sem CPF, título ou e-mail.
- votos_zona.csv: votos por candidato, turno e zona eleitoral.
- campanha_receitas.csv: receitas de campanha por candidato e por origem (Fundo Partidário, Fundo Eleitoral,
  pessoas físicas, recursos próprios...). Pessoas físicas só somadas, com o número de doadores: sem nome nem CPF.
- campanha_despesas.csv: despesas contratadas por candidato e por tipo de gasto.
- bens.csv: bens declarados pela chapa eleita (tipo e valor; a descrição livre fica de fora, pode ter endereço).
- mandato.csv: quem recebeu como prefeito e como vice em cada mês, pela folha declarada ao TCE-PB (agentes
  eleitos aparecem com nome, como os vereadores).
- metadados.json

Uso: python -m src.process.prefeito
"""

from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW
from src.process.despesas_regras import centavos

RAW = DATA_RAW / "tse"
RAW_TCE = DATA_RAW / "tce_pb"
SAIDA = DATA_PROCESSED / "prefeito"
MUNICIPIO_TSE = "20516"  # código do TSE para João Pessoa (não é o do IBGE)
ANO = 2024
# Na folha o código do cargo muda de um ano para outro (04020101 era Conselheiro Tutelar até 2024 e virou
# Prefeito em 2025), então o cargo é reconhecido pela descrição.
CARGOS_FOLHA = {"PREFEITO": "Prefeito", "VICE-PREFEITO": "Vice-prefeito"}
# Origem das receitas de pessoas físicas no TSE: só entram somadas
ORIGEM_PF = "Recursos de pessoas físicas"


def _ler(nome: str) -> pd.DataFrame:
    return pd.read_csv(RAW / nome, sep=";", encoding="latin1", dtype=str)


def _reais(s: pd.Series) -> pd.Series:
    return s.map(centavos) / 100


def candidatos() -> pd.DataFrame:
    c = _ler(f"consulta_cand_{ANO}_PB.csv")
    c = c[(c["SG_UE"] == MUNICIPIO_TSE) & c["DS_CARGO"].isin(["PREFEITO", "VICE-PREFEITO"])]
    pref, vice = c[c["DS_CARGO"] == "PREFEITO"], c[c["DS_CARGO"] == "VICE-PREFEITO"]
    vice_da_chapa = vice.drop_duplicates("SQ_COLIGACAO").set_index("SQ_COLIGACAO")
    linhas = []
    for sq, g in pref.groupby("SQ_CANDIDATO"):
        p = g.sort_values("NR_TURNO").iloc[0]
        v = vice_da_chapa.loc[p["SQ_COLIGACAO"]] if p["SQ_COLIGACAO"] in vice_da_chapa.index else None
        turnos = g.set_index("NR_TURNO")["DS_SIT_TOT_TURNO"]
        linhas.append({
            "sq_candidato": sq, "numero": p["NR_CANDIDATO"], "nome_urna": p["NM_URNA_CANDIDATO"],
            "nome": p["NM_CANDIDATO"], "partido": p["SG_PARTIDO"], "coligacao": p["NM_COLIGACAO"],
            "composicao": p["DS_COMPOSICAO_COLIGACAO"],
            "vice_nome_urna": v["NM_URNA_CANDIDATO"] if v is not None else None,
            "vice_nome": v["NM_CANDIDATO"] if v is not None else None,
            "vice_partido": v["SG_PARTIDO"] if v is not None else None,
            "vice_sq_candidato": v["SQ_CANDIDATO"] if v is not None else None,
            "resultado_1t": turnos.get("1"), "resultado_2t": turnos.get("2"),
        })
    return pd.DataFrame(linhas)


def votos_zona() -> pd.DataFrame:
    v = _ler(f"votacao_candidato_munzona_{ANO}_PB.csv")
    v = v[(v["SG_UE"] == MUNICIPIO_TSE) & (v["DS_CARGO"] == "Prefeito")]
    out = v.assign(votos=v["QT_VOTOS_NOMINAIS"].astype(int)).groupby(
        ["NR_TURNO", "SQ_CANDIDATO", "NM_URNA_CANDIDATO", "NR_ZONA"], as_index=False)["votos"].sum()
    out.columns = ["turno", "sq_candidato", "nome_urna", "zona", "votos"]
    out["turno"] = out["turno"].astype(int)
    out["zona"] = out["zona"].astype(int)
    return out.sort_values(["turno", "zona", "votos"], ascending=[True, True, False], ignore_index=True)


def campanha_receitas() -> pd.DataFrame:
    r = _ler(f"receitas_candidatos_{ANO}_PB.csv")
    r = r[(r["SG_UE"] == MUNICIPIO_TSE) & (r["DS_CARGO"] == "Prefeito")].copy()
    r["valor_c"] = r["VR_RECEITA"].map(centavos)
    chaves = ["SQ_CANDIDATO", "NM_CANDIDATO", "DS_ORIGEM_RECEITA", "DS_FONTE_RECEITA", "DS_NATUREZA_RECEITA"]
    g = r.groupby(chaves, as_index=False).agg(valor_c=("valor_c", "sum"), lancamentos=("valor_c", "size"),
                                              doadores=("NR_CPF_CNPJ_DOADOR", "nunique"))
    g["valor"] = g.pop("valor_c") / 100
    g.columns = ["sq_candidato", "nome", "origem", "fonte", "natureza", "lancamentos", "doadores", "valor"]
    return g


def campanha_despesas() -> pd.DataFrame:
    d = _ler(f"despesas_contratadas_candidatos_{ANO}_PB.csv")
    d = d[(d["SG_UE"] == MUNICIPIO_TSE) & (d["DS_CARGO"] == "Prefeito")].copy()
    d["valor_c"] = d["VR_DESPESA_CONTRATADA"].map(centavos)
    g = d.groupby(["SQ_CANDIDATO", "NM_CANDIDATO", "DS_ORIGEM_DESPESA"], as_index=False).agg(
        valor_c=("valor_c", "sum"), lancamentos=("valor_c", "size"))
    g["valor"] = g.pop("valor_c") / 100
    g.columns = ["sq_candidato", "nome", "tipo", "lancamentos", "valor"]
    return g.sort_values(["sq_candidato", "valor"], ascending=[True, False], ignore_index=True)


def bens(sqs: list[str]) -> pd.DataFrame:
    b = _ler(f"bem_candidato_{ANO}_PB.csv")
    b = b[b["SQ_CANDIDATO"].isin(sqs)].copy()
    b["valor"] = _reais(b["VR_BEM_CANDIDATO"])
    return (b[["SQ_CANDIDATO", "NR_ORDEM_BEM_CANDIDATO", "DS_TIPO_BEM_CANDIDATO", "valor"]]
            .set_axis(["sq_candidato", "ordem", "tipo", "valor"], axis=1)
            .sort_values(["sq_candidato", "valor"], ascending=[True, False], ignore_index=True))


def mandato() -> pd.DataFrame:
    """Prefeito e vice de cada mês, pela folha da Prefeitura no TCE-PB (cargos "PREFEITO" e "VICE-PREFEITO")."""
    partes = []
    for f in sorted(RAW_TCE.glob("servidores-*.zip")):
        with zipfile.ZipFile(f) as z, z.open(z.namelist()[0]) as arq:
            df = pd.read_csv(arq, sep=";", dtype=str, encoding="utf-8-sig",
                             usecols=["descricao_unidade_gestora", "nome_servidor", "tipo_cargo", "descricao_cargo",
                                      "valor_vantagem", "ano_mes"])
        desc = df["descricao_cargo"].str.extract(r"^\d+ - (.+?)\s*$")[0]
        df = df[desc.isin(CARGOS_FOLHA) & (df["tipo_cargo"] == "Eletivos")].copy()
        df["cargo"] = desc[df.index].map(CARGOS_FOLHA)
        partes.append(df.assign(arquivo=f"tce_pb/{f.name}"))
    m = pd.concat(partes, ignore_index=True)
    m["valor"] = _reais(m["valor_vantagem"])
    m["nome_servidor"] = m["nome_servidor"].str.strip()
    m = m.groupby(["ano_mes", "cargo", "nome_servidor", "arquivo"], as_index=False)["valor"].sum()
    m.columns = ["ano_mes", "cargo", "nome", "arquivo", "valor"]
    return m.sort_values(["ano_mes", "cargo", "valor"], ascending=[True, True, False], ignore_index=True)


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    cand = candidatos()
    eleito = cand[cand["resultado_2t"].eq("ELEITO") | cand["resultado_1t"].eq("ELEITO")]
    assert len(eleito) == 1, "esperada uma chapa eleita"
    e = eleito.iloc[0]
    tabelas = {
        "candidatos": cand,
        "votos_zona": votos_zona(),
        "campanha_receitas": campanha_receitas(),
        "campanha_despesas": campanha_despesas(),
        "bens": bens([e["sq_candidato"], e["vice_sq_candidato"]]),
        "mandato": mandato(),
    }
    for nome, df in tabelas.items():
        df.to_csv(SAIDA / f"{nome}.csv", index=False)
    m = tabelas["mandato"]
    prefeito_atual = m[m["cargo"] == "Prefeito"].sort_values(["ano_mes", "valor"]).iloc[-1]
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "eleicao": ANO,
        "municipio_tse": MUNICIPIO_TSE,
        "chapa_eleita": {"prefeito": e["nome_urna"], "partido": e["partido"], "vice": e["vice_nome_urna"],
                         "vice_partido": e["vice_partido"], "coligacao": e["coligacao"]},
        "folha_ultimo_mes": m["ano_mes"].max(),
        "prefeito_na_folha": prefeito_atual["nome"],
        "regras": {
            "privacidade": "sem CPF, título ou e-mail dos candidatos; doadores pessoas físicas só somados, com o "
                           "número de doadores; bens sem a descrição livre",
            "bens": "valores declarados à Justiça Eleitoral, não um patrimônio auditado",
            "mandato": "quem recebeu como prefeito e vice em cada mês (folha do TCE-PB); a folha dá o mês, não o "
                       "dia da posse",
            "campanha": "prestação de contas final declarada ao TSE",
        },
        "arquivos_brutos": {k: v for k, v in manifest.items()
                            if k.startswith("tse/") or k.startswith("tce_pb/servidores-")},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Chapa eleita em {ANO}: {e['nome_urna']} ({e['partido']}) e {e['vice_nome_urna']} ({e['vice_partido']}); "
          f"prefeito na folha de {meta['folha_ultimo_mes']}: {meta['prefeito_na_folha']}")


if __name__ == "__main__":
    main()
