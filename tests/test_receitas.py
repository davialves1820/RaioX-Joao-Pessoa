"""Testes das receitas (src/process/receitas.py e receitas_regras.py)."""

import json

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import receitas
from src.process.receitas_regras import GRUPOS, classificar, deducao, intraorcamentaria

P = DATA_PROCESSED / "receitas"

# Códigos e descrições reais dos arquivos do TCE-PB, do código antigo (até 2017) e do novo (2018 em diante)
CLASSIFICADAS = [
    ("11120200", "Imposto sobre a Propriedade Predial e Terr. Urbana", ("Impostos e taxas próprios", "IPTU")),
    ("11125003", "Imposto sobre a Propriedade Predial e Territorial Urbana - Dívida Ativa",
     ("Impostos e taxas próprios", "IPTU")),
    ("11145111", "Imposto sobre Serviços de Qualquer Natureza - ISSQN - Principal", ("Impostos e taxas próprios", "ISS")),
    ("11120800", "Imposto Transm Inter Vivos Bens Imóveis Dir.s/Imóv", ("Impostos e taxas próprios", "ITBI")),
    ("11125301", 'Impostos sobre Transmissão "Inter Vivos" de Bens Imóveis e de Direitos Reais sobre Imóveis - Principal',
     ("Impostos e taxas próprios", "ITBI")),
    ("11130311", "Imposto sobre a Renda - Retido na Fonte - Trabalho - Principal",
     ("Impostos e taxas próprios", "IR retido na fonte")),
    ("12415001", "Contribuição para o Custeio do Serviço de Iluminação Pública - Principal",
     ("Impostos e taxas próprios", "Contribuição de iluminação pública")),
    ("19319901", "Receita da Dívida Ativa de Outros Tributos – Principal", ("Impostos e taxas próprios", "Outros tributos")),
    ("17210102", "Cota-Parte do Fundo de Participação dos Municípios", ("Transferências", "FPM")),
    ("17215001", "Cota-Parte do ICMS - Principal", ("Transferências", "ICMS")),
    ("17580111", "Transferências de Recursos do Fundo de Manutenção e Desenvolvimento da Educação",
     ("Transferências", "FUNDEB")),
    ("17135021", "Transferências de Recursos do Bloco de Manutenção das Ações e Serviços Públicos de Saúde – "
                 "Atenção Especializada - Principal", ("Transferências", "SUS")),
    ("17145001", "Transferências do Salário-Educação - Principal", ("Transferências", "Outras transferências")),
    ("21299901", "Outras Operações de Crédito - Mercado Externo - Principal", ("Operações de crédito", "Operações de crédito")),
    ("13210101", "Remuneração de Depósitos Bancários - Principal", ("Outras receitas", "Rendimentos e receita patrimonial")),
    ("72150211", "Contribuição Patronal - Servidor Civil Ativo - Principal",
     ("Outras receitas", "Contribuições previdenciárias e outras")),
]


@pytest.mark.parametrize("codigo,descricao,esperado", CLASSIFICADAS)
def test_classificacao(codigo, descricao, esperado):
    assert classificar(codigo, descricao) == esperado


def test_intra_e_deducao():
    assert intraorcamentaria("72150211") and intraorcamentaria("8") and not intraorcamentaria("17215001")
    assert deducao("17215001", "Dedução do Fundeb") and deducao("9911212200", "Não Aplicável")
    assert not deducao("17215001", "Lançamento de Receita")
    assert classificar("17215001", float("nan")) == ("Transferências", "Outras transferências")


def test_bate_com_o_siconfi():
    val = pd.read_csv(P / "validacao_siconfi.csv")
    com = val.dropna(subset=["siconfi_liquida"])
    assert len(com) >= 11  # o Tesouro tem a declaração de 2014 em diante
    fora = com[com["diferenca_pct"].abs() > receitas.TOLERANCIA_PCT]
    assert set(fora["ano"]) <= set(receitas.EXCECOES_SICONFI), fora[["ano", "diferenca_pct"]]


def test_cubo_consistente():
    c = pd.read_parquet(P / "receitas_cubo.parquet")
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    val = pd.read_csv(P / "validacao_siconfi.csv").set_index("ano")
    assert set(c["grupo"]) <= set(GRUPOS)
    tot = c.groupby("ano")["valor"].sum()
    assert (tot - val["tce_liquida"]).abs().max() < 1
    assert c.loc[c["deducao"], "valor"].sum() < 0  # deduções vêm negativas
    assert sorted(c["ano"].unique()) == meta["anos"]
    # corrigido pelo IPCA: valores antigos crescem; o mês de referência fica igual
    antigos = c[(c["ano"] == 2015) & (c["valor"] > 0)]
    assert (antigos["valor_corrigido"] > antigos["valor"]).all()
