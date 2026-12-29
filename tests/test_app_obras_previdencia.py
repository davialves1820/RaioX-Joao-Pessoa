"""Testes das funções das abas Obras e Previdência (Prefeitura) e Orçado × executado (Dinheiro). Issue #59."""

import pandas as pd
import pytest

from src.app import dados_obras as dob
from src.app import dados_orcamento as dor
from src.app import dados_previdencia as dpv


@pytest.fixture(scope="module")
def ob():
    return dob.carregar()


@pytest.fixture(scope="module")
def pv():
    return dpv.carregar()


@pytest.fixture(scope="module")
def orc():
    return dor.carregar()


# --- obras

def test_orgaos_com_nome_curto(ob):
    assert set(ob["obras"]["orgao"]) <= set(dob.ORGAOS)


def test_tipo_rotulo():
    assert dob.tipo_rotulo("AMPLIACAO,REFORMA") == "Ampliação, reforma"
    assert dob.tipo_rotulo("NOVA_CONSTRUCAO") == "Construção"
    assert dob.tipo_rotulo("CONSTRUCAO,NOVA_CONSTRUCAO") == "Construção"
    assert dob.tipo_rotulo(None) == ""


def test_filtros_somam_o_total(ob):
    o = ob["obras"]
    andamento = dob.filtrar(o, "Em andamento")
    finalizadas = dob.filtrar(o, "Finalizadas")
    assert len(andamento) + len(finalizadas) == len(o)
    assert dob.resumo(o)["em_andamento"] == len(andamento)
    assert dob.por_situacao(o)["obras"].sum() == len(o)
    assert dob.por_localizacao(o)["obras"].sum() == len(o)


def test_filtro_de_bairro_e_busca(ob):
    o = ob["obras"]
    b = dob.por_bairro(o).iloc[0]
    assert len(dob.filtrar(o, bairro=b["nm_bairro"])) == b["obras"]
    n = o["numero_obra"].iloc[0]
    assert n in set(dob.filtrar(o, busca=n)["numero_obra"])
    assert dob.filtrar(o, busca="escola").shape[0] > 0


def test_atencao():
    o = pd.DataFrame({"situacao": ["Paralisada", "Em Execução Normal", "Atrasada", "Em Execução Normal"],
                      "medido": [0, 200, 150, 50], "valor_atualizado": [100, 100, 100, 100]})
    a = dob.atencao(o)
    assert a["motivo"].tolist() == ["situação declarada: paralisada", "medido acima do valor atualizado",
                                    "situação declarada: atrasada; medido acima do valor atualizado"]


def test_detalhe_da_obra(ob):
    o = ob["obras"]
    oid = int(o.loc[o["empenhos"] > 0, "id"].iloc[0])
    e = dob.empenhos_da_obra(ob, oid)
    assert abs(e["empenhado"].sum() - o.set_index("id").loc[oid, "empenhado"]) < 0.01
    assert not e["credor"].str.contains(r"\d{11}").any()
    m = dob.medicoes_da_obra(ob, oid)
    assert abs(m["valor"].sum() - o.set_index("id").loc[oid, "medido"]) < 0.01


# --- previdência

def test_indicadores(pv):
    i = dpv.indicadores(pv["suplemento"])
    assert i["ativos"] + i["aposentados"] + i["pensionistas"] == i["segurados"]
    assert abs(i["receitas"] - i["despesas"] - i["resultado_financeiro"]) < 1
    assert abs(i["contrib_segurados"] + i["contrib_patronais"] - i["contrib_total"]) < 1
    assert 0 < i["cobertura_total"] <= i["cobertura_concedidos"]


def test_tabelas_da_previdencia(pv):
    s = pv["suplemento"]
    assert len(dpv.remuneracao_e_idade(s)) == 3
    ap = dpv.aplicacoes(s)
    assert (ap["valor"] > 0).all() and abs(ap["pct"].sum() - 100) < 0.01
    c = dpv.contribuicoes_por_ano(s)
    assert c["ano"].is_monotonic_decreasing and c["ano"].min() == 2020
    assert c.iloc[0]["valor"] == dpv.indicadores(s)["contrib_total"]


def test_valor_exige_um_indicador(pv):
    with pytest.raises(KeyError):
        dpv.valor(pv["suplemento"], "contribuicoes", "RECEITA DE CONTRIBUIÇÕES SEGURADOS")


def test_crp(pv):
    crp = pv["crp"]
    m = dpv.crp_mudancas(crp)
    assert m["meses"].sum() == len(crp)
    assert m.iloc[0]["ate"] == dpv.crp_atual(crp)["base"]
    assert dpv.fmt_base("2026-03") == "mar/2026"


def test_mudancas_do_crp():
    crp = pd.DataFrame({"base": ["2024-01", "2024-02", "2024-03", "2024-04"],
                        "situacao": ["CRP administrativo", "CRP judicial", "CRP judicial", "CRP administrativo"]})
    m = dpv.crp_mudancas(crp)
    assert m[["de", "ate", "meses"]].values.tolist() == [["2024-04", "2024-04", 1], ["2024-02", "2024-03", 2],
                                                        ["2024-01", "2024-01", 1]]


# --- orçamento

def test_orcamento_do_ano(orc):
    f = dor.do_ano(orc["orcamento"], 2025)
    assert f["dotacao_atualizada"].is_monotonic_decreasing
    assert (f["pct_empenhado"].dropna() >= 0).all()
    assert set(f.loc[f["aviso"] != "", "funcao"]) == set()
    f21 = dor.do_ano(orc["orcamento"], 2021)
    assert set(f21.loc[f21["aviso"] != "", "funcao"]) == {"Previdência Social", "Legislativa"}


def test_maiores_variacoes(orc):
    g, p = dor.maiores_variacoes(orc["orcamento"], 2025)
    assert (g["diferenca"] > 0).all() and (p["diferenca"] < 0).all()
    assert len(g) <= 5 and len(p) <= 5
    assert (g["dotacao_inicial"] >= 1e6).all()


def test_ano_a_ano(orc):
    a = dor.ano_a_ano(orc["orcamento_total"])
    assert a["ano"].is_monotonic_decreasing and a["ano"].is_unique
