"""Dados da aba "Obras" da página Prefeitura (data/processed/obras/, src/process/obras.py). Issue #59."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.config import DATA_PROCESSED
from src.process.despesas_regras import normalizar

PASTA = DATA_PROCESSED / "obras"
TODOS = "Todos"
# Nomes curtos dos órgãos do GeoPB para filtros e tabelas
ORGAOS = {
    "Secretaria da Infra-Estrutura do Município de João Pessoa": "Seinfra (Infraestrutura)",
    "Fundo Municipal de Saúde de João Pessoa": "Fundo Municipal de Saúde",
    "Secretaria de Habitação Social do Município de João Pessoa": "Semhab (Habitação)",
    "Secretaria da Gestão Governamental e Articulação Política do Município de João Pessoa": "Seggov (Gestão Governamental)",
    "Câmara Municipal de João Pessoa": "Câmara Municipal",
    "Secretaria da Administração do Município de João Pessoa": "Sead (Administração)",
    "Secretaria Municipal de Planejamento de João Pessoa": "Seplan (Planejamento)",
    "Prefeitura Municipal de João Pessoa": "Prefeitura (gabinete)",
    "Secretaria da Educação e Cultura do Município de João Pessoa": "Sedec (Educação)",
}
TIPOS = {"NOVA_CONSTRUCAO": "construção", "CONSTRUCAO": "construção", "CONTINUACAO_CONSTRUCAO": "continuação de obra",
         "RECUPERACAO": "recuperação", "REFORMA": "reforma", "AMPLIACAO": "ampliação", "SERVICO": "serviço"}
# situações que pedem atenção (o órgão declarou), na ordem em que aparecem
ATENCAO = ["Paralisada", "Atrasada"]
FINALIZADAS = ("Finalizada por conclusão de construção", "Finalizada Administrativa ou Judicialmente")


def tipo_rotulo(tipo) -> str:
    """'AMPLIACAO,REFORMA' -> 'Ampliação, reforma' (o GeoPB aceita mais de um tipo por obra)."""
    if not isinstance(tipo, str) or not tipo:
        return ""
    partes = []
    for t in tipo.split(","):
        r = TIPOS.get(t.strip(), t.strip().replace("_", " ").lower())
        if r not in partes:
            partes.append(r)
    texto = ", ".join(partes)
    return texto[0].upper() + texto[1:]


def carregar(pasta: Path = PASTA) -> dict:
    if not (pasta / "obras.csv").exists():
        return {}
    o = pd.read_csv(pasta / "obras.csv", dtype={"numero_obra": str})
    o["orgao_curto"] = o["orgao"].map(ORGAOS).fillna(o["orgao"])
    o["tipo_rotulo"] = o["tipo"].map(tipo_rotulo)
    o["bairro"] = o["bairro"].fillna("")
    o["ano"] = o["numero_obra"].str[-4:].astype(int)
    o["pct_medido"] = (100 * o["medido"] / o["valor_atualizado"]).where(o["valor_atualizado"] > 0)
    return {
        "obras": o,
        "medicoes": pd.read_csv(pasta / "medicoes.csv", dtype={"numero_obra": str}),
        "empenhos": pd.read_csv(pasta / "empenhos.csv", dtype={"numero_obra": str, "documento": str}),
        "meta": json.loads((pasta / "metadados.json").read_text(encoding="utf-8")),
    }


def filtrar(o: pd.DataFrame, situacao=TODOS, orgao=TODOS, bairro=TODOS, busca: str = "") -> pd.DataFrame:
    if situacao == "Em andamento":
        o = o[~o["situacao"].isin(FINALIZADAS)]
    elif situacao == "Finalizadas":
        o = o[o["situacao"].isin(FINALIZADAS)]
    elif situacao != TODOS:
        o = o[o["situacao"] == situacao]
    if orgao != TODOS:
        o = o[o["orgao_curto"] == orgao]
    if bairro != TODOS:
        o = o[o["bairro"].str.split("; ").map(lambda b: bairro in b)]
    t = normalizar(busca.strip())
    if t:
        alvo = (o["descricao"].fillna("") + " " + o["endereco"].fillna("")).map(normalizar)
        o = o[alvo.str.contains(t, regex=False) | o["numero_obra"].eq(busca.strip())]
    return o


def resumo(o: pd.DataFrame) -> dict:
    return {
        "obras": len(o),
        "valor": float(o["valor_atualizado"].sum()),
        "medido": float(o["medido"].sum()),
        "empenhado": float(o["empenhado"].sum()),
        "pago": float(o["pago"].sum()),
        "em_andamento": int((~o["situacao"].isin(FINALIZADAS)).sum()),
        "atencao": int(o["situacao"].isin(ATENCAO).sum()),
        "sem_empenho": int((o["empenhos"] == 0).sum()),
    }


def por_situacao(o: pd.DataFrame) -> pd.DataFrame:
    return (o.groupby("situacao").agg(obras=("id", "size"), valor=("valor_atualizado", "sum"),
                                      medido=("medido", "sum"), pago=("pago", "sum"))
            .reset_index().sort_values("obras", ascending=False, ignore_index=True))


def por_localizacao(o: pd.DataFrame) -> pd.DataFrame:
    return (o.groupby("localizacao").agg(obras=("id", "size"), valor=("valor_atualizado", "sum"))
            .reset_index().sort_values("obras", ascending=False, ignore_index=True))


def por_bairro(o: pd.DataFrame) -> pd.DataFrame:
    """Obras por bairro, só as de localização precisa (uma obra em dois bairros conta nos dois)."""
    b = o[o["bairro"] != ""].assign(nm_bairro=lambda x: x["bairro"].str.split("; ")).explode("nm_bairro")
    return (b.groupby("nm_bairro").agg(obras=("id", "size"), valor=("valor_atualizado", "sum"),
                                       em_andamento=("situacao", lambda s: int((~s.isin(FINALIZADAS)).sum())))
            .reset_index().sort_values(["obras", "valor"], ascending=False, ignore_index=True))


def atencao(o: pd.DataFrame) -> pd.DataFrame:
    """Obras declaradas paradas ou atrasadas e obras com medição acima do valor atualizado."""
    parada = o["situacao"].isin(ATENCAO)
    acima = o["medido"] > o["valor_atualizado"] + 0.01
    motivo = pd.Series("", index=o.index)
    motivo[parada] = "situação declarada: " + o.loc[parada, "situacao"].str.lower()
    motivo[acima] = motivo[acima].where(motivo[acima] == "", motivo[acima] + "; ") + "medido acima do valor atualizado"
    return o[parada | acima].assign(motivo=motivo[parada | acima]).reset_index(drop=True)


def medicoes_da_obra(dados: dict, obra_id: int) -> pd.DataFrame:
    m = dados["medicoes"]
    return m[m["id"] == obra_id].sort_values("inicio", ascending=False, ignore_index=True)


def empenhos_da_obra(dados: dict, obra_id: int) -> pd.DataFrame:
    """Empenhos da obra somados por credor e ano (pessoa física e MEI já vêm sem nome)."""
    e = dados["empenhos"]
    e = e[e["id"] == obra_id]
    return (e.groupby(["ano", "credor", "documento"]).agg(empenhos=("numero_empenho", "size"),
                                                         empenhado=("empenhado", "sum"), pago=("pago", "sum"))
            .reset_index().sort_values(["ano", "empenhado"], ascending=[False, False], ignore_index=True))
