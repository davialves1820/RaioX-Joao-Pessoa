"""Testes das funções da página "Prefeitura" (src/app/dados_prefeito.py)."""

import pandas as pd
import pytest

from src.app import dados_prefeito as d


@pytest.fixture(scope="module")
def dados():
    return d.carregar()


def test_periodos_e_quem_esta_no_cargo():
    m = pd.DataFrame({
        "ano_mes": [202501, 202502, 202503, 202503, 202504, 202501, 202502],
        "cargo": ["Prefeito"] * 5 + ["Vice-prefeito"] * 2,
        "nome": ["A", "A", "A", "B", "B", "B", "B"],
        "valor": [10, 10, 1, 9, 10, 8, 8],
    })
    p = d.periodos(m)
    assert p[["cargo", "nome", "de", "ate", "meses"]].values.tolist() == [
        ["Prefeito", "A", 202501, 202503, 3], ["Prefeito", "B", 202503, 202504, 2],
        ["Vice-prefeito", "B", 202501, 202502, 2]]
    agora = d.no_cargo(m)
    assert agora["mes"] == 202504 and agora["Prefeito"] == "B" and agora["Vice-prefeito"] is None
    # no mês da troca, aparece no cargo quem recebeu a maior parte do mês
    assert d.no_cargo(m[m["ano_mes"] <= 202503])["Prefeito"] == "B"


def test_mes_sem_folha_nao_interrompe_periodo():
    m = pd.DataFrame({"ano_mes": [202511, 202601], "cargo": ["Prefeito"] * 2, "nome": ["A"] * 2, "valor": [1, 1]})
    assert d.periodos(m)["meses"].tolist() == [2]


def test_resultado_soma_100_e_eleito_primeiro(dados):
    for turno in (1, 2):
        r = d.resultado(dados["candidatos"], dados["votos_zona"], turno)
        assert abs(r["pct"].sum() - 100) < 1e-9
    r2 = d.resultado(dados["candidatos"], dados["votos_zona"], 2)
    assert r2["situacao"].iloc[0] == "ELEITO"
    z = d.por_zona(dados["candidatos"], dados["votos_zona"], 2)
    assert z.drop(columns="zona").sum().sum() == r2["votos"].sum()


def test_campanha_soma_igual_aos_arquivos(dados):
    c = d.campanha(dados["candidatos"], dados["campanha_receitas"], dados["campanha_despesas"])
    assert len(c) == len(dados["candidatos"])
    assert c["receita_total"].sum() == pytest.approx(dados["campanha_receitas"]["valor"].sum())
    assert c["despesa_total"].sum() == pytest.approx(dados["campanha_despesas"]["valor"].sum())
    origens = [o for o in d.ORIGENS if o in c.columns]
    assert (c[origens].sum(axis=1) - c["receita_total"]).abs().max() < 1e-6
    assert "doadores" not in c.columns and "nome" not in c.columns


def test_bens_resumo(dados):
    b = dados["bens"]
    r = d.bens_resumo(b)
    assert r["itens"].sum() == len(b) and r["valor"].sum() == pytest.approx(b["valor"].sum())


def test_servidores_painel():
    from src.app import dados_servidores as ds
    sv = ds.carregar()
    men, meta = sv["mensal"], sv["meta"]
    mes = meta["ultimo_mes_completo"]
    r = ds.resumo_mes(men, mes)
    assert r["vinculos"] == r["vinculos_ativos"] + r["vinculos_inativos"] == men.loc[men["ano_mes"] == mes,
                                                                                     "vinculos"].sum()
    assert 0 < r["pct_comissionados"] < 100
    v = ds.por_vinculo(men, mes)
    assert abs(v["pct"].sum() - 100) < 1e-9 and v["vinculos"].sum() == r["vinculos"]
    o = ds.por_orgao(men, mes)
    assert o["ativos"].sum() + o["inativos"].sum() == r["vinculos"]
    a = ds.tabela_anual(men)
    assert list(a["ano"]) == sorted(a["ano"], reverse=True)
    assert a.loc[a["ano"] == 2024, "meses"].iloc[0] == 12
    c = ds.cargos(sv["cargos"], 2024, busca="professor")
    assert len(c) and c["cargo"].str.contains("PROFESSOR", case=False).all()


def test_licitacoes_painel():
    from src.app import dados_licitacoes as dl
    lc = dl.carregar()
    lic, venc = lc["licitacoes"], lc["vencedores"]
    ano = int(lic["ano"].max())
    r = dl.resumo(dl.filtrar(lic, ano))
    assert r["licitacoes"] == (lic["ano"] == ano).sum() and 0 <= r["pct_direta"] <= 100
    m = dl.por_modalidade(dl.filtrar(lic, ano))
    assert m["licitacoes"].sum() == r["licitacoes"] and abs(m["pct_valor"].sum() - 100) < 1e-6
    top, pf = dl.maiores_fornecedores(dl.filtrar(venc, ano), lc["fornecedores"])
    # pessoas físicas e empresários individuais (MEI) nunca aparecem pelo nome
    assert not top["cnpj"].isin(lc["individuais"]).any() and top["cnpj"].str.fullmatch(r"\d{14}").all()
    assert dl.procurar_fornecedor(lc["empresas"], "").empty
    assert not dl.procurar_fornecedor(lc["empresas"], "a")["cnpj"].isin(lc["individuais"]).any()
    p = dl.pares(lc)
    assert not (p["cnpj_a"].isin(lc["individuais"]) | p["cnpj_b"].isin(lc["individuais"])).any()
    d, _ = dl.dispensas(lc)
    assert not d["cnpj"].isin(lc["individuais"]).any()
    assert not dl.recentes(lc["empresas"])["cnpj"].isin(lc["individuais"]).any()
    c = dl.concentracao(lc)
    assert not c.loc[c["maior_cnpj"].isin(lc["individuais"]), "maior_nome"].ne("Empresário individual").any()
    a = dl.por_ano(lic)
    assert a["licitacoes"].sum() == len(lic) and list(a["ano"]) == sorted(a["ano"], reverse=True)


def test_leis_painel():
    from src.app import dados_leis as dle
    x = dle.carregar()
    leis = x["leis"]
    r = dle.resumo(leis)
    assert r["leis"] == len(leis) and r["executivo"] + r["vereadores"] <= r["leis"]
    a = dle.por_ano(leis)
    assert a["total"].sum() == len(leis) and list(a["ano"]) == sorted(a["ano"], reverse=True)
    assert a["medidas_provisorias"].sum() == leis["medida_provisoria"].sum()
    assert dle.filtrar(leis, tipo="Emenda à Lei Orgânica").equals(dle.emendas_lom(leis))
    praca = dle.filtrar(leis, busca="praça")  # sem acento também acha
    assert len(praca) and len(praca) == len(dle.filtrar(leis, busca="PRACA"))
    pb = dle.por_bairro(x)
    assert pb["leis"].sum() == len(x["bairros"]) and len(dle.leis_do_bairro(x, pb["nm_bairro"].iloc[0])) == pb["leis"].iloc[0]
    assert leis["lei"].str.match(r"^(Lei|Lei Complementar|Emenda à Lei Orgânica) nº ").all()
