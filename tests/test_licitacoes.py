"""Testes de src.process.licitacoes (issue #57): regras com dados de exemplo e os arquivos processados."""

import json
import re

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import licitacoes as L

P = DATA_PROCESSED / "licitacoes"
sem_saida = pytest.mark.skipif(not (P / "metadados.json").exists(), reason="data/processed/licitacoes ausente")
CPF_ABERTO = re.compile(r"(?<![\d*])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")


def _bruto(linhas):
    cab = ["codigo_unidade_gestora", "descricao_unidade_gestora", "numero_licitacao", "numero_protocolo_tce",
           "ano_licitacao", "modalidade", "objeto_licitacao", "data_homologacao", "nome_proponente",
           "cpf_cnpj_proponente", "valor_ofertado", "arquivo"]
    return pd.DataFrame([dict(zip(cab, linha)) for linha in linhas])


@pytest.fixture
def exemplo():
    ug, org = "201095", "Prefeitura"
    return L.vencedores(_bruto([
        (ug, org, "1/2024", "Doc 1", "2024", "Pregão (Lei Nº 14.133/2021)", "Compra", "10/03/2024",
         "ALFA LTDA", "11111111000191", "1.000,00", "x"),
        (ug, org, "1/2024", "Doc 1", "2024", "Pregão (Lei Nº 14.133/2021)", "Compra", "10/03/2024",
         "BETA LTDA", "22222222000191", "500,50", "x"),
        (ug, org, "1/2024", "Doc 1", "2024", "Pregão (Lei Nº 14.133/2021)", "Compra", "10/03/2024",
         "FULANO DE TAL", "12345678901", "10,00", "x"),
        # mesmo número, outro processo (outro protocolo): outra licitação
        (ug, org, "1/2024", "Doc 2", "2024", "Dispensa (Lei Nº 14.133/2021)", "Serviço", "01/04/2024",
         "GAMA ME 98765432100", "33333333000191", "200", "x"),
        (ug, org, "2/2024", "Doc 3", "2024", "Dispensa (Lei Nº 14.133/2021)", "Serviço", "02/04/2024",
         "GAMA ME 98765432100", "33333333000191", "200", "x"),
        (ug, org, "3/2024", "Doc 4", "2024", "Dispensa (Lei Nº 8.666/1993)", "Serviço", "03/04/2024",
         "GAMA ME 98765432100", "33333333000191", "200", "x"),
    ]))


def test_modalidades():
    assert L.grupo_modalidade("Pregão Eletrônico (Lei Nº 10.520/2002)") == "Pregão"
    assert L.grupo_modalidade("Dispensa COVID-19 (Art. 4º da Lei 13.979/2020)") == "Dispensa"
    assert L.grupo_modalidade("Inexigibilidade (Lei Nº 8.666/1993)") == "Inexigibilidade"
    assert L.grupo_modalidade("Credenciamento (Lei 8.666/1993)") == "Credenciamento e chamada pública"
    assert L.grupo_modalidade("Chamada Pública") == "Credenciamento e chamada pública"
    assert L.grupo_modalidade("Licitação Internacional (GN 2350-9)") == L.OUTRAS


def test_vencedores_e_licitacoes(exemplo):
    v = exemplo
    assert v["id_licitacao"].nunique() == 4  # o número "1/2024" se repete em dois processos
    pf = v[v["pessoa_fisica"]].iloc[0]
    assert pf["vencedor"] == "Pessoa física" and pf["documento"] == "***.456.789-**" and pf["cnpj"] == ""
    assert not v["vencedor"].str.contains(CPF_ABERTO).any()  # CPF no nome de MEI mascarado
    assert v["valor"].tolist()[:2] == [1000.0, 500.5]
    lic = L.licitacoes(v)
    pregao = lic[lic["grupo_modalidade"] == "Pregão"].iloc[0]
    assert pregao["vencedores"] == 3 and pregao["vencedores_pf"] == 1 and pregao["valor"] == pytest.approx(1510.5)
    assert lic["contratacao_direta"].sum() == 3


def test_dispensas_repetidas_e_concentracao(exemplo):
    d = L.dispensas_repetidas(exemplo)
    assert len(d) == 1 and d.iloc[0]["dispensas"] == 3 and d.iloc[0]["documento"] == "33.333.333/0001-91"
    c = L.concentracao(exemplo).iloc[0]
    assert c["fornecedores"] == 3 and c["maior_cnpj"] == "11111111000191"
    assert c["pct_maior"] == pytest.approx(100 * 1000 / 2100.5)
    assert c["valor_pf"] == 10.0  # pessoa física fora do ranking, só somada


def test_ligacoes_e_grupos(exemplo):
    socios = pd.DataFrame([
        # mesmo nome e mesmo CPF mascarado em ALFA e BETA: ligadas
        ("11111111", "2", "MARIA", "***111222**"), ("22222222", "2", "MARIA", "***111222**"),
        # mesmo nome, CPF mascarado diferente: outra pessoa
        ("33333333", "2", "MARIA", "***999888**"),
        # GAMA é sócia de uma empresa que não venceu nada: não liga ninguém
        ("44444444", "1", "GAMA ME", "33333333000191"),
    ], columns=["cnpj_basico", "identificador_socio", "nome_socio", "cnpj_cpf_socio"])
    lig = L.receita_ligacoes({"socios": socios}, {"11111111", "22222222", "33333333"})
    assert lig[["cnpj_basico_a", "cnpj_basico_b", "socios_em_comum"]].values.tolist() == [
        ["11111111", "22222222", 1]]
    forn = L.fornecedores(exemplo, None)
    g, grupo_de, arestas = L.grupos(forn, lig)
    assert set(g["cnpj"]) == {"11111111000191", "22222222000191"} and g["empresas_no_grupo"].eq(2).all()
    pares = L.pares_mesma_licitacao(exemplo, grupo_de, arestas)
    assert len(pares) == 1 and pares.iloc[0]["socios_em_comum"] == 1


def test_empresa_socia_de_outra():
    socios = pd.DataFrame([("22222222", "1", "ALFA LTDA", "11111111000191")],
                          columns=["cnpj_basico", "identificador_socio", "nome_socio", "cnpj_cpf_socio"])
    lig = L.receita_ligacoes({"socios": socios}, {"11111111", "22222222"})
    assert lig.iloc[0].to_dict() == {"cnpj_basico_a": "11111111", "cnpj_basico_b": "22222222",
                                     "socios_em_comum": 0, "uma_socia_da_outra": True}


@sem_saida
def test_saidas_sem_dados_pessoais():
    for f in P.glob("*.csv"):
        df = pd.read_csv(f, dtype=str)
        for c in df.columns:
            assert not df[c].fillna("").str.fullmatch(r"\d{11}").any(), (f.name, c)  # CPF só com dígitos
            if pd.to_numeric(df[c], errors="coerce").notna().sum() == df[c].notna().sum():
                continue  # coluna numérica (valores, contagens): o padrão de CPF com pontuação não se aplica
            assert not re.search(r"socio|cpf|endereco|telefone|email|logradouro", c), (f.name, c)
            assert not df[c].fillna("").str.contains(CPF_ABERTO).any(), (f.name, c)
    v = pd.read_csv(P / "vencedores.csv", dtype=str)
    assert (v.loc[v["pessoa_fisica"] == "True", "vencedor"] == "Pessoa física").all()
    forn = pd.read_csv(P / "fornecedores.csv", dtype={"cnpj": str})
    assert forn["cnpj"].str.fullmatch(r"\d{14}").all()  # só empresas


@sem_saida
def test_saidas_consistentes():
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    lic = pd.read_csv(P / "licitacoes.csv")
    v = pd.read_csv(P / "vencedores.csv")
    assert meta["anos"][0] == 2015 and len(lic) == meta["licitacoes"] and len(v) == meta["vencedores"]
    assert "101095" not in lic["codigo_unidade_gestora"].astype(str).tolist()  # Câmara fora
    assert lic["valor"].sum() == pytest.approx(v["valor"].sum())
    assert lic["vencedores"].sum() == len(v)
    assert all(k.startswith(("tce_pb/licitacoes-", "receita_cnpj/")) for k in meta["arquivos_brutos"])
