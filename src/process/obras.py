"""Processamento: obras públicas de João Pessoa (issue #59).

Entradas:
- data/raw/geopb/obras-jp.json, condicoes-jp.json, medicoes-jp.json (src/collect/geopb.py): as obras que os órgãos
  municipais cadastram no GeoPB do TCE-PB, com localização e medições;
- data/raw/tce_pb/despesas-AAAA.zip: os empenhos, que trazem o número da obra (campo numero_obra);
- data/processed/bairros_jp.geojson: os limites dos bairros.

Saídas em data/processed/obras/:
- obras.csv       uma linha por obra: cadastro do GeoPB, bairro(s) pela localização, soma das medições e dos
                  empenhos ligados pelo número da obra
- medicoes.csv    uma linha por medição (período e valor medido)
- empenhos.csv    os empenhos ligados a cada obra (credor só quando é empresa; CPF mascarado)
- metadados.json  regras, checagens e arquivos de origem

Uso: python -m src.process.obras
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re
import xml.etree.ElementTree as ET

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from src.collect.download import load_manifest
from src.collect.geopb import caminho_kml
from src.config import DATA_PROCESSED, DATA_RAW
from src.process.despesas import ler_ano
from src.process.despesas_regras import centavos, data_iso, mascarar_cpf, mascarar_cpf_no_texto, tipo_documento

RAW = DATA_RAW / "geopb"
SAIDA = DATA_PROCESSED / "obras"
BAIRROS = DATA_PROCESSED / "bairros_jp.geojson"
ANOS_EMPENHOS = range(2021, 2027)

# Unidade gestora (TCE-PB) de cada jurisdicionado do GeoPB. O número da obra se repete entre órgãos
# (ex.: 00012025 é uma obra da Seplan e outra da Câmara), então o empenho só é ligado à obra quando o número e
# a unidade gestora batem. Os órgãos da administração direta empenham pela Prefeitura (201095).
UG_PREFEITURA = "201095"
UG_POR_JURISDICIONADO = {
    "Fundo Municipal de Saúde de João Pessoa": "610095",
    "Câmara Municipal de João Pessoa": "101095|614095",  # a Câmara empenha pela própria UG ou pelo fundo especial
}

# Localização: só coordenada com pelo menos 4 casas decimais (cerca de 10 m) ou traçado KML
CASAS_MINIMAS = 4
VARIAS = re.compile(r"divers[ao]s|v[áa]rias (ruas|localidades)|v[áa]rios bairros", re.IGNORECASE)

# MEI traz o CPF do dono no nome: é tratado como pessoa física (sem nome)
_CPF_NO_NOME = re.compile(r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}")


def ug_da_obra(jurisdicionado: str) -> str:
    return UG_POR_JURISDICIONADO.get(jurisdicionado, UG_PREFEITURA)


def _num(v) -> float:
    if v is None or v == "":
        return np.nan
    return float(v)


# --- localização


def pontos_do_kml(texto: str | bytes) -> list[tuple[float, float]]:
    """(lon, lat) de todos os vértices de um KML."""
    try:
        raiz = ET.fromstring(texto)
    except ET.ParseError:
        return []
    out = []
    for el in raiz.iter():
        if el.tag.endswith("coordinates") and el.text:
            for trio in el.text.split():
                partes = trio.split(",")
                if len(partes) >= 2:
                    out.append((float(partes[0]), float(partes[1])))
    return out


def pontos_da_condicao(c: dict) -> list[tuple[float, float]]:
    """(lon, lat) informados numa condição: o ponto ou os vértices do traçado (KML baixado pela coleta)."""
    if c.get("latitude") not in (None, "") and c.get("longitude") not in (None, ""):
        return [(float(c["longitude"]), float(c["latitude"]))]
    if isinstance(c.get("kml"), dict):
        arq = DATA_RAW / caminho_kml(c)
        if not arq.exists():
            raise FileNotFoundError(f"falta {arq}: rode python -m src.collect.geopb")
        return pontos_do_kml(arq.read_bytes())
    return []


def casas_decimais(v) -> int:
    """Casas decimais de uma coordenada como o órgão a digitou ("-7.14" -> 2)."""
    t = str(v).strip()
    return len(t.split(".")[1]) if "." in t else 0


def localizar(condicoes: list[dict], endereco: str, bairros: gpd.GeoDataFrame) -> dict:
    """Bairro(s) da obra a partir da localização mais recente que seja precisa.

    Muitas obras trazem coordenada digitada com 2 casas decimais (cerca de 1 km de incerteza), pontos genéricos
    ou endereço "diversas ruas do município". Nesses casos o bairro não é atribuído: fica a situação da
    localização, sem estimar.
    """
    if VARIAS.search(endereco or ""):
        return {"bairro": "", "localizacao": "várias localidades", "lat": np.nan, "lon": np.nan}
    aproximada = None
    for c in sorted(condicoes, key=lambda c: c.get("createdAt") or "", reverse=True):
        pts = pontos_da_condicao(c)
        if not pts:
            continue
        kml = not (c.get("latitude") not in (None, "") and c.get("longitude") not in (None, ""))
        if not kml and min(casas_decimais(c["latitude"]), casas_decimais(c["longitude"])) < CASAS_MINIMAS:
            aproximada = aproximada or pts[0]
            continue
        nomes = []
        for lon, lat in pts:
            for n in bairros[bairros.contains(Point(lon, lat))]["nm_bairro"]:
                if n not in nomes:
                    nomes.append(n)
        lon = float(np.mean([p[0] for p in pts]))
        lat = float(np.mean([p[1] for p in pts]))
        if not nomes:
            return {"bairro": "", "localizacao": "fora dos limites dos bairros", "lat": lat, "lon": lon}
        return {"bairro": "; ".join(nomes), "localizacao": "traçado (KML)" if kml else "ponto",
                "lat": lat, "lon": lon}
    if aproximada:
        return {"bairro": "", "localizacao": "coordenada aproximada", "lat": np.nan, "lon": np.nan}
    return {"bairro": "", "localizacao": "sem localização", "lat": np.nan, "lon": np.nan}


# --- empenhos


def empenhos_de_obras() -> pd.DataFrame:
    frames = []
    for ano in ANOS_EMPENHOS:
        d = ler_ano(ano)
        d = d[d["numero_obra"].str.strip().str.strip("0") != ""]
        frames.append(d)
    d = pd.concat(frames, ignore_index=True)
    doc = d["cpf_cnpj"].str.strip()
    tipo = [tipo_documento(x, n) for x, n in zip(doc, d["nome_credor"])]
    nome = d["nome_credor"].str.strip()
    empresa = (pd.Series(tipo, index=d.index) == "PJ") & ~nome.str.contains(_CPF_NO_NOME)
    return pd.DataFrame({
        "numero_obra": d["numero_obra"].str.strip(),
        "cod_ug": d["codigo_unidade_gestora"].str.strip(),
        "ano": d["ano"],
        "arquivo_origem": d["arquivo_origem"],
        "numero_empenho": d["numero_empenho"].str.strip(),
        "data": d["data_empenho"].map(data_iso),
        "unidade_orcamentaria": d["descricao_unidade_orcamentaria"].str.strip(),
        "credor": np.where(empresa, nome.map(mascarar_cpf_no_texto), "pessoa física ou MEI (nome não exibido)"),
        "documento": np.where(empresa, doc, doc.map(mascarar_cpf)),
        "empenhado": d["valor_empenhado"].map(centavos) / 100,
        "liquidado": d["valor_liquidado"].map(centavos) / 100,
        "pago": d["valor_pago"].map(centavos) / 100,
    })


def ligar(obras: pd.DataFrame, emp: pd.DataFrame) -> pd.DataFrame:
    """Empenhos de cada obra: mesmo número de obra e unidade gestora compatível."""
    m = emp.merge(obras[["id", "numero_obra", "ug"]], on="numero_obra", how="inner")
    m = m[[bool(re.fullmatch(ug, c)) for ug, c in zip(m["ug"], m["cod_ug"])]]
    # se, mesmo assim, duas obras da mesma UG têm o mesmo número, o empenho não é atribuído a nenhuma
    dup = m.groupby(["numero_obra", "cod_ug"])["id"].transform("nunique") > 1
    return m[~dup].drop(columns=["ug"]), m[dup]


# --- principal


def montar() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    obras_raw = json.loads((RAW / "obras-jp.json").read_text(encoding="utf-8"))
    condicoes = json.loads((RAW / "condicoes-jp.json").read_text(encoding="utf-8"))
    medicoes = json.loads((RAW / "medicoes-jp.json").read_text(encoding="utf-8"))
    bairros = gpd.read_file(BAIRROS).to_crs(4326)

    linhas, meds = [], []
    for o in obras_raw:
        oid = str(o["id"])
        loc = localizar(condicoes.get(oid) or [], o.get("endereco") or "", bairros)
        for md in medicoes.get(oid) or []:
            meds.append({"id": int(oid), "numero_obra": o["numeroObra"], "medicao": md["id"],
                         "inicio": md.get("dataInicio"), "fim": md.get("dataFim"), "valor": _num(md.get("valor")),
                         "notas_fiscais": sum(1 for lq in md.get("liquidacoes") or [] if lq.get("numeroNotaFiscal"))})
        linhas.append({
            "id": int(oid),
            "numero_obra": o["numeroObra"],
            "orgao": o["nomeJurisdicionado"],
            "ug": ug_da_obra(o["nomeJurisdicionado"]),
            "descricao": re.sub(r"\s+", " ", o.get("descricao") or "").strip(),
            "tipo": o.get("tipoExecucao"),
            "situacao": o.get("situacao"),
            "endereco": re.sub(r"\s+", " ", o.get("endereco") or "").strip(),
            "valor_contratado": _num(o.get("valor")),
            "valor_atualizado": _num(o.get("valorAtualizado")),
            **loc,
        })
    obras = pd.DataFrame(linhas)
    med = pd.DataFrame(meds, columns=["id", "numero_obra", "medicao", "inicio", "fim", "valor", "notas_fiscais"])

    emp = empenhos_de_obras()
    lig, ambiguos = ligar(obras, emp)
    soma = lig.groupby("id")[["empenhado", "liquidado", "pago"]].sum()
    obras = obras.join(soma, on="id")
    obras[["empenhado", "liquidado", "pago"]] = obras[["empenhado", "liquidado", "pago"]].fillna(0.0)
    obras["empenhos"] = obras["id"].map(lig.groupby("id").size()).fillna(0).astype(int)
    obras["medido"] = obras["id"].map(med.groupby("id")["valor"].sum()).fillna(0.0)
    obras["medicoes"] = obras["id"].map(med.groupby("id").size()).fillna(0).astype(int)
    obras["ultima_medicao"] = obras["id"].map(med.groupby("id")["fim"].max())
    obras = obras.sort_values(["valor_atualizado", "id"], ascending=[False, True]).reset_index(drop=True)

    sem_obra = emp[~emp.set_index(["numero_obra", "cod_ug"]).index.isin(
        lig.set_index(["numero_obra", "cod_ug"]).index)]
    checagens = {
        "obras": len(obras),
        "localizacao": obras["localizacao"].value_counts().to_dict(),
        "obras_com_bairro": int(obras["bairro"].str.len().gt(0).sum()),
        "obras_com_mais_de_um_bairro": int(obras["bairro"].str.contains("; ").sum()),
        "medido_maior_que_valor_atualizado": obras.loc[obras["medido"] > obras["valor_atualizado"] + 0.01,
                                                       "numero_obra"].tolist(),
        "obras_com_empenho": int((obras["empenhos"] > 0).sum()),
        "numeros_repetidos_entre_orgaos": sorted(obras.loc[obras.duplicated("numero_obra", keep=False),
                                                           "numero_obra"].unique().tolist()),
        "empenhos_com_numero_de_obra": len(emp),
        "empenhos_ligados": len(lig),
        "empenhos_ambiguos_nao_atribuidos": len(ambiguos),
        "empenhos_sem_obra_no_geopb": len(sem_obra),
        "empenhos_sem_obra_valor": round(float(sem_obra["empenhado"].sum()), 2),
    }
    return obras.drop(columns=["ug"]), med, lig.drop(columns=["cod_ug"]), checagens


def main() -> None:
    for nome in ("obras-jp.json", "condicoes-jp.json", "medicoes-jp.json"):
        if not (RAW / nome).exists():
            raise SystemExit(f"Falta data/raw/geopb/{nome}: rode python -m src.collect.geopb")
    obras, med, lig, checagens = montar()
    SAIDA.mkdir(parents=True, exist_ok=True)
    obras.to_csv(SAIDA / "obras.csv", index=False)
    med.to_csv(SAIDA / "medicoes.csv", index=False)
    lig.sort_values(["id", "data", "numero_empenho"]).to_csv(SAIDA / "empenhos.csv", index=False)
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fonte": "TCE-PB: GeoPB (obras, localização e medições) e Sagres (empenhos com número da obra)",
        "anos_empenhos": [min(ANOS_EMPENHOS), max(ANOS_EMPENHOS)],
        "regras": {
            "obras": "obras de órgãos municipais de João Pessoa cadastradas no GeoPB (inclui a Câmara)",
            "ligacao": "empenho ligado à obra pelo número da obra (NNNNAAAA) e pela unidade gestora do órgão; "
                       "números repetidos dentro da mesma unidade gestora ficam sem atribuição",
            "bairro": "pela localização mais recente e precisa informada no GeoPB (ponto com 4+ casas decimais ou "
                      "vértices do traçado KML), dentro dos limites de data/processed/bairros_jp.geojson; sem "
                      "bairro quando a coordenada é aproximada (2 casas decimais, cerca de 1 km) ou o endereço diz "
                      "'diversas ruas/localidades'",
            "valores": "valores nominais, como declarados; medido = soma das medições lançadas no GeoPB",
            "credor": "nome só de empresa; pessoa física e MEI sem nome, CPF mascarado",
        },
        "checagens": checagens,
        "arquivos_brutos": {k: v for k, v in manifest.items()
                            if k.startswith("geopb/") or any(k == f"tce_pb/despesas-{a}.zip" for a in ANOS_EMPENHOS)},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str) + "\n",
                                          encoding="utf-8")
    print(f"[obras] {checagens['obras']} obras; {checagens['obras_com_bairro']} com bairro; "
          f"{checagens['obras_com_empenho']} com empenho ({checagens['empenhos_ligados']} empenhos ligados, "
          f"{checagens['empenhos_ambiguos_nao_atribuidos']} ambíguos, "
          f"{checagens['empenhos_sem_obra_no_geopb']} sem obra no GeoPB)")


if __name__ == "__main__":
    main()
