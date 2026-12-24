"""Regras de classificação das receitas do TCE-PB (src/process/receitas.py).

O código da natureza da receita mudou em 2018 (novo ementário), mas os dois primeiros dígitos, a origem,
seguem a mesma lógica nos dois períodos: 11 impostos, taxas e contribuições de melhoria; 12 contribuições;
13 patrimonial; 16 serviços; 17 transferências correntes; 19 outras correntes; 21 operações de crédito;
22 alienação de bens; 23 amortização de empréstimos; 24 transferências de capital. O primeiro dígito 7 ou 8
marca as receitas intraorçamentárias (de um órgão municipal para outro); 9, até 2019, as deduções.
Dentro de impostos e transferências, os itens saem da descrição, que é estável entre os períodos.
"""

from __future__ import annotations

import re

from src.process.despesas_regras import normalizar

GRUPOS = ["Impostos e taxas próprios", "Transferências", "Operações de crédito", "Outras receitas"]

# (grupo, item, regra na descrição normalizada); a primeira que casar vale, dentro da origem certa
_IMPOSTOS = [
    ("IPTU", r"PROPRIEDADE PREDIAL"),
    ("ISS", r"SERVICOS? DE QUALQUER NATUREZA|\bISSQN\b"),
    ("ITBI", r"TRANSM(?:ISSAO|\.?)? .{0,12}INTER ?VIVOS|\bITBI\b"),
    ("IR retido na fonte", r"IMPOSTO SOBRE A RENDA|RETIDO NAS? FONTES?|\bIRRF\b"),
    ("Taxas", r"\bTAXAS?\b"),
]
_TRANSFERENCIAS = [
    ("FPM", r"PARTICIPACAO DOS MUNICIPIOS|\bFPM\b"),
    ("FUNDEB", r"FUNDEB|FUNDO DE MANUTENCAO E DESENVOLVIMENTO DA EDUCACAO"),
    ("ICMS", r"\bICMS\b"),
    ("IPVA", r"\bIPVA\b"),
    ("SUS", r"\bSUS\b|SAUDE"),
]


def deducao(codigo: str, tipo_atualizacao: str) -> bool:
    """Dedução da receita: desde 2020 numa linha própria ("Dedução do Fundeb", "Outras deduções"...); até 2019,
    código iniciado em 9. Vem com valor negativo."""
    c = re.sub(r"\D", "", codigo if isinstance(codigo, str) else "")
    t = tipo_atualizacao if isinstance(tipo_atualizacao, str) else ""
    return "DEDU" in normalizar(t) or c[:1] == "9"


def origem(codigo: str) -> str:
    c = re.sub(r"\D", "", codigo if isinstance(codigo, str) else "")
    return c[:2]


def intraorcamentaria(codigo: str) -> bool:
    return re.sub(r"\D", "", codigo if isinstance(codigo, str) else "")[:1] in ("7", "8")


def classificar(codigo: str, descricao: str) -> tuple[str, str]:
    """(grupo, item) de uma receita, pelo código (sem os dígitos intra) e pela descrição."""
    c = re.sub(r"\D", "", codigo if isinstance(codigo, str) else "")
    if c[:1] in ("7", "8"):  # intra: 7 = correntes (1), 8 = capital (2)
        c = {"7": "1", "8": "2"}[c[0]] + c[1:]
    o = c[:2]
    d = normalizar(descricao if isinstance(descricao, str) else "")
    if o == "11":
        for item, regra in _IMPOSTOS:
            if re.search(regra, d):
                return "Impostos e taxas próprios", item
        return "Impostos e taxas próprios", "Outros tributos"
    # Até 2017, a dívida ativa e as multas e juros dos impostos ficavam em "outras receitas correntes" (19);
    # desde 2018, ficam dentro de cada imposto. Junta-se ao imposto, para a série não ter um degrau em 2018.
    if o == "19" and re.search(r"DIVIDA ATIVA|MULTAS E JUROS DE MORA", d):
        for item, regra in _IMPOSTOS:
            if re.search(regra, d):
                return "Impostos e taxas próprios", item
        if re.search(r"TRIBUTO", d):
            return "Impostos e taxas próprios", "Outros tributos"
    if o == "12" and re.search(r"ILUMINACAO PUBLICA", d):
        return "Impostos e taxas próprios", "Contribuição de iluminação pública"
    if o in ("17", "24"):
        for item, regra in _TRANSFERENCIAS:
            if re.search(regra, d):
                return "Transferências", item
        return "Transferências", "Outras transferências"
    if o == "21":
        return "Operações de crédito", "Operações de crédito"
    if o == "13":
        return "Outras receitas", "Rendimentos e receita patrimonial"
    if o == "12":
        return "Outras receitas", "Contribuições previdenciárias e outras"
    return "Outras receitas", "Demais receitas"
