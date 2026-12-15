"""Testes das funções de apoio da página da Câmara."""

import pandas as pd
import pytest

from src.app import dados_camara as d
from src.process.camara import SITUACOES


@pytest.fixture(scope="module")
def dados():
    return d.carregar()


def test_vereadores_em_ordem_alfabetica_sem_repeticao(dados):
    for leg in d.LEGISLATURAS:
        v = d.vereadores_da_legislatura(dados["vereadores"], leg)
        assert v["id_parlamentar"].is_unique
        nomes = [d.normalizar(n) for n in v["nome"]]
        assert nomes == sorted(nomes)
        assert len(v) >= 29


def test_contagem_so_nos_anos_da_legislatura(dados):
    p = dados["producao"]
    pid = p["id_parlamentar"].iloc[0]
    c19 = d.contagem(p, pid, 19)
    esperado = p[(p["id_parlamentar"] == pid) & (p["ano"] >= 2025)].groupby("grupo")["materias"].sum().to_dict()
    assert c19 == esperado


def test_projetos_e_atuacao_do_vereador(dados):
    ver = d.vereadores_da_legislatura(dados["vereadores"], 19)
    pid = ver["id_parlamentar"].iloc[0]
    pj = d.projetos_do_vereador(dados["projetos"], pid, 19)
    assert pj["autores_ids"].str.split(";").map(lambda ids: str(pid) in ids).all()
    assert pj["ano"].between(2025, 2028).all()
    r = d.resumo_projetos(pj)
    assert sum(r.values()) == len(pj) and list(r) == SITUACOES
    at = d.atuacao_do_vereador(dados["materias"], pid, 19)
    assert at["grupo"].isin(d.ATUACAO).all()
    c = d.contagem(dados["producao"], pid, 19)
    assert len(at) == sum(c.get(g, 0) for g in d.ATUACAO)


def test_filtrar_por_texto_ano_autor_e_numero(dados):
    proj = dados["projetos"]
    assert len(d.filtrar(proj)) == len(proj)
    r = d.filtrar(proj, "saude")
    assert len(r) > 0 and r["busca"].str.contains("SAUDE").all()
    assert (d.filtrar(proj, ano=2025)["ano"] == 2025).all()
    p = proj.iloc[0]
    assert p["id_materia"] in set(d.filtrar(proj, str(p["numero"]), ano=p["ano"])["id_materia"])
    pid = int(proj["autores_ids"].dropna().iloc[0].split(";")[0])
    assert d.filtrar(proj, id_parlamentar=pid)["autores_ids"].str.split(";").map(lambda i: str(pid) in i).all()


def test_paginar():
    df = pd.DataFrame({"x": range(45)})
    pagina, paginas = d.paginar(df, 3)
    assert paginas == 3 and list(pagina["x"]) == list(range(40, 45))
    assert d.paginar(df, 99)[0]["x"].iloc[0] == 40
    assert d.paginar(df.iloc[0:0], 1)[1] == 1


def test_subsidio_do_vereador():
    sub = pd.DataFrame({"id_parlamentar": [1, 1, 2, 2], "ano_mes": ["202412", "202501", "202501", "202609"],
                        "valor": [10.0, 20.0, 30.0, 40.0], "cargo": ["Vereador"] * 4})
    assert d.sem_subsidio_desde(sub, 1, 19, "202609") == "202502"
    assert d.sem_subsidio_desde(sub, 2, 19, "202609") is None
    assert d.sem_subsidio_desde(sub, 3, 19, "202609") is None
    assert d.sem_subsidio_desde(sub, 1, 18, "202609") is None  # recebeu até o fim da 18ª
    assert d.subsidio_na_legislatura(sub, 2, 19) == (70.0, 2)
    assert d.ultimo_subsidio(sub, 2) == ("202609", 40.0, "Vereador")


def test_servidores_despesas_e_contas(dados):
    mes = dados["folha"]["ano_mes"].max()
    f = d.folha_do_mes(dados["folha"], mes)
    assert f["total"].is_monotonic_decreasing and "nome_servidor" not in f
    ano = int(dados["despesas"]["ano"].max())
    desp = d.despesas_do_ano(dados["despesas"], ano)
    assert desp["pct"].sum() == pytest.approx(100)
    hist = d.rgf_ultimo_por_ano(dados["rgf"])
    assert hist["ano"].is_unique
    assert d.situacao_rgf(2.4, 5.4, 5.7, 6) == "Dentro do limite"
    assert d.situacao_rgf(5.5, 5.4, 5.7, 6) == "Acima do limite de alerta"
    assert d.situacao_rgf(6.1, 5.4, 5.7, 6) == "Acima do limite máximo"


def test_formatos():
    assert d.fmt_mes("202609") == "09/2026"
    assert d.fmt_data("2026-11-03") == "03/11/2026"
    assert d.fmt_periodo("2025-01-01", "2028-12-31") == "01/01/2025 a 31/12/2028"
    assert d.fmt_periodo("2025-01-01", float("nan")) == "desde 01/01/2025"


def test_pedidos_por_bairro(dados):
    from src.app import dados as dados_bairros
    bairros = dados_bairros.carregar_indicadores()
    rb = dados["pedidos"]
    pb = d.pedidos_por_bairro(rb, bairros)
    assert len(pb) == len(bairros) and pb["cd_bairro"].is_unique
    assert pb["pedidos"].sum() == rb.dropna(subset=["cd_bairro"]).groupby("cd_bairro")["id_materia"].nunique().sum()
    pequenos = pb["pop_2022"] < d.POP_MINIMA_TAXA
    assert pb.loc[pequenos, "por_mil"].isna().all() and pb.loc[~pequenos, "por_mil"].notna().all()
    r = d.resumo_pedidos(rb)
    assert r["com_bairro"] + r["sem_bairro"] == r["pedidos"] == dados["meta_pedidos"]["requerimentos"]


def test_filtrar_pedidos(dados):
    rb = dados["pedidos"]
    t = d.filtrar_pedidos(rb, ano=2025, tema="Iluminação")
    assert (t["ano"] == 2025).all() and t["temas"].str.contains("Iluminação").all()
    assert len(d.filtrar_pedidos(rb)) == len(rb)


def test_emendas(dados):
    em = dados["emendas"]
    r = d.resumo_emendas(em)
    assert r["emendas"] == dados["meta_emendas"]["emendas"] and r["com_empenho"] == dados["meta_emendas"]["com_empenho"]
    pv = d.emendas_por_vereador(em, dados["vereadores"])
    nomes = [d.normalizar(n) for n in pv["nome_parlamentar"]]
    assert nomes == sorted(nomes) and pv["emendas"].sum() >= len(em)
    assert (d.filtrar_emendas(em, situacao="Empenho encontrado")["empenhos"] > 0).all()
    alvo = em.dropna(subset=["meta"]).iloc[0]
    palavra = [p for p in d.normalizar(alvo["meta"]).split() if len(p) > 5][0]
    assert alvo["id_materia"] in set(d.filtrar_emendas(em, palavra)["id_materia"])


def test_presenca_e_votacoes(dados):
    pres, ver = dados["presencas"], dados["vereadores"]
    t = d.presenca_por_vereador(pres, ver, 19)
    nomes = [d.normalizar(n) for n in t["nome_parlamentar"]]
    assert nomes == sorted(nomes) and t["id_parlamentar"].is_unique
    assert t["sessoes"].sum() == (pres["legislatura"] == 19).sum()
    assert t["pct_presente"].between(0, 100).all()
    pid = t["id_parlamentar"].iloc[0]
    assert sum(d.presenca_do_vereador(pres, pid, 19).values()) == t.loc[0, "sessoes"]
    sid = pres["id_sessao"].iloc[0]
    sessao = d.presenca_da_sessao(pres, ver, sid)
    assert sum(map(len, sessao.values())) == (pres["id_sessao"] == sid).sum()
    vt = dados["votacoes"]
    assert vt["id_votacao"].is_unique and len(vt) == dados["meta_sessoes"]["votacoes_comissoes"]
    assert (vt[["sim", "nao", "abstencao", "nao_votou"]].map(len).sum(axis=1) == vt["ids"].map(len)).all()
    assert d.filtrar_votacoes(vt, so_divergencia=True)["nao"].map(len).add(
        d.filtrar_votacoes(vt, so_divergencia=True)["abstencao"].map(len)).gt(0).all()
    pid = int(dados["votos"]["id_parlamentar"].iloc[0])
    assert d.filtrar_votacoes(vt, id_parlamentar=pid)["ids"].map(lambda i: pid in i).all()


def test_listas_do_mais_recente_para_o_mais_antigo(dados):
    for nome, coluna in (("projetos", "data_apresentacao"), ("materias", "data_apresentacao"), ("normas", "data")):
        datas = d.filtrar(dados[nome])[coluna]
        assert datas.is_monotonic_decreasing, nome
    assert d.filtrar(dados["projetos"], ano=2025)["data_apresentacao"].is_monotonic_decreasing
    em = d.filtrar_emendas(dados["emendas"])
    assert em["data_apresentacao"].is_monotonic_decreasing


def test_visao_geral_e_licitacoes(dados):
    from src.process.camara import TEMAS
    proj, mat = dados["projetos"], dados["materias"]
    vol = d.volume_por_ano(mat, proj)
    assert vol["Total"].sum() == len(mat) + len(proj)
    assert vol.loc["Projetos de lei", "Total"] == len(proj)
    orig = d.projetos_por_origem(proj)
    assert orig["projetos"].sum() == len(proj) and orig["pct_lei"].between(0, 100).all()
    tem = d.projetos_por_tema(proj, TEMAS)
    assert tem["projetos"].sum() == len(proj) and abs(tem["pct"].sum() - 100) < 1e-6
    li = dados["licitacoes"]
    ag = d.licitacoes_agrupadas(li)
    assert len(ag) == li["id_licitacao"].nunique() and ag["propostas"].sum() == len(li)
    assert abs(ag["valor"].sum() - li["valor_ofertado"].sum()) < 0.01
    ano = int(li["ano"].max())
    assert (d.filtrar_licitacoes(li, ano=ano)["ano"] == ano).all()
    assert d.filtrar_licitacoes(li, "sede")["busca"].str.contains("SEDE").all()
