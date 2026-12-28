"""Página "Prefeitura": prefeito e vice (eleição de 2024 no TSE e mandato pela folha do TCE-PB). Issue #53.

Listas e tabelas no lugar de gráficos: quem visita quer saber quem governa, como foi a eleição, de onde veio o
dinheiro da campanha e o que a chapa eleita declarou de bens.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.app import dados as dados_bairros
from src.app import dados_camara as dc
from src.app import dados_despesas as dd
from src.app import dados_prefeito as d
from src.app import dados_servidores as ds
from src.app import tema


def _md(texto: str) -> str:
    return texto.replace("$", "\\$")


def _reais(v) -> str:
    return dd.fmt_reais_inteiro(v)


def _mes(a) -> str:
    return dc.fmt_mes(str(int(a)))


def _nome(nome: str) -> str:
    """Nome em caixa alta do TSE e do TCE-PB, em formato de título (com 'de', 'da'... em minúsculas)."""
    minusculas = {"de", "da", "do", "das", "dos", "e"}
    return " ".join(p.lower() if p.lower() in minusculas else p.capitalize() for p in str(nome).split())


@st.cache_data(show_spinner="Carregando os dados da Prefeitura...")
def _carregar():
    return d.carregar(), ds.carregar()


def _cartao(rotulo: str, valor: str, nota: str = "") -> None:
    with st.container(border=True):
        st.markdown(f'<p class="rx-kicker">{rotulo}</p>', unsafe_allow_html=True)
        st.markdown(f"### {_md(valor)}")
        if nota:
            st.caption(_md(nota))


def _tabela(df: pd.DataFrame, nomes: dict, reais=(), inteiros=(), pct: dict | None = None) -> None:
    t = df[list(nomes)].rename(columns=nomes)
    numericas = [nomes[c] for c in [*reais, *inteiros, *(pct or {})]]
    t[numericas] = t[numericas].apply(pd.to_numeric, errors="coerce")
    # O Streamlit mostra "None" numa célula numérica vazia, mesmo com o formato da tabela: colunas em reais com
    # valor omitido (grupos de menos de 5 pessoas) viram texto, com "—" no lugar do vazio.
    texto = [nomes[c] for c in reais if t[nomes[c]].isna().any()]
    for c in texto:
        t[c] = t[c].map(dados_bairros.fmt_reais)
    st.dataframe(dados_bairros.tabela_br(t, inteiros=[nomes[c] for c in inteiros],
                                         reais=[nomes[c] for c in reais if nomes[c] not in texto],
                                         pct={nomes[c]: k for c, k in (pct or {}).items()}),
                 hide_index=True, width="stretch")


def aba_no_cargo(dados: dict) -> None:
    e = d.chapa_eleita(dados["candidatos"])
    agora = d.no_cargo(dados["mandato"])
    per = d.periodos(dados["mandato"])
    c1, c2 = st.columns(2)
    with c1:
        p = per[(per["cargo"] == "Prefeito") & (per["nome"] == agora["Prefeito"])]
        desde = f"na folha desde {_mes(p['de'].iloc[-1])}" if len(p) else ""
        _cartao("Prefeito", _nome(agora["Prefeito"]) if agora["Prefeito"] else "Ninguém na folha", desde)
    with c2:
        if agora["Vice-prefeito"]:
            v = per[(per["cargo"] == "Vice-prefeito") & (per["nome"] == agora["Vice-prefeito"])]
            _cartao("Vice-prefeito", _nome(agora["Vice-prefeito"]), f"na folha desde {_mes(v['de'].iloc[-1])}")
        else:
            ult = per[per["cargo"] == "Vice-prefeito"]["ate"].max()
            nota = f"ninguém recebe como vice desde {_mes(_seguinte(dados, ult))}" if pd.notna(ult) else ""
            _cartao("Vice-prefeito", "Cargo sem ocupante na folha", nota)
    st.caption(f"Situação na folha de pagamento de {_mes(agora['mes'])}, a mais recente que a Prefeitura declarou "
               "ao TCE-PB.")

    st.markdown("#### Quem ocupou cada cargo neste mandato")
    st.markdown(_md(
        f"Chapa eleita em 2024: **{_nome(e['nome'])}** ({e['partido']}) para prefeito e **{_nome(e['vice_nome'])}** "
        f"({e['vice_partido']}) para vice, pela coligação \"{e['coligacao']}\". Mandato de 2025 a 2028."))
    t = per.assign(nome=per["nome"].map(_nome), de=per["de"].map(_mes), ate=per["ate"].map(_mes))
    _tabela(t, {"cargo": "Cargo", "nome": "Nome", "de": "Primeiro mês na folha", "ate": "Último mês na folha",
                "meses": "Meses"}, inteiros=["meses"])
    trocas = per[per["cargo"] == "Prefeito"]
    if len(trocas) > 1:
        st.info(_md(
            "Houve troca no cargo de prefeito durante o mandato. A folha mostra o mês em que cada pessoa recebeu "
            "como prefeito, não o dia da posse; no mês da troca, as duas aparecem, cada uma com a parte do mês."))

    with st.expander("Valor pago a cada mês (subsídio, 13º e férias, como declarado na folha)"):
        m = dados["mandato"][dados["mandato"]["ano_mes"] >= d.INICIO_MANDATO].sort_values(["ano_mes", "cargo"],
                                                                                           ascending=[False, True])
        m = m.assign(mes=m["ano_mes"].map(_mes), nome=m["nome"].map(_nome))
        _tabela(m, {"mes": "Mês", "cargo": "Cargo", "nome": "Nome", "valor": "Valor bruto",
                    "arquivo": "Arquivo de origem"}, reais=["valor"])
        st.caption("Valor bruto do mês na folha de pagamento declarada ao TCE-PB. Meses acima do normal costumam "
                   "incluir 13º salário ou adicional de férias; a folha não separa as parcelas.")


def _seguinte(dados: dict, ano_mes) -> int:
    meses = sorted(dados["mandato"]["ano_mes"].unique())
    depois = [a for a in meses if a > ano_mes]
    return depois[0] if depois else ano_mes


def aba_eleicao(dados: dict) -> None:
    cand, votos = dados["candidatos"], dados["votos_zona"]
    st.caption("Eleição de 2024 para prefeito de João Pessoa. Percentuais sobre os votos dados a candidatos (sem "
               "brancos e nulos), somados das zonas eleitorais.")
    for turno in (2, 1):
        r = d.resultado(cand, votos, turno)
        st.markdown(f"#### {turno}º turno")
        r = r.assign(nome_urna=r["nome_urna"].map(_nome), vice_nome_urna=r["vice_nome_urna"].map(_nome),
                     situacao=r["situacao"].replace({"2º TURNO": "Foi ao 2º turno", "ELEITO": "Eleito",
                                                     "NÃO ELEITO": "Não eleito"}))
        _tabela(r, {"nome_urna": "Candidato", "partido": "Partido", "vice_nome_urna": "Vice", "coligacao": "Coligação",
                    "votos": "Votos", "pct": "%", "situacao": "Resultado"}, inteiros=["votos"], pct={"pct": 1})
        with st.expander(f"Votos por zona eleitoral no {turno}º turno"):
            z = d.por_zona(cand, votos, turno)
            z.columns = ["Zona"] + [_nome(c) for c in z.columns[1:]]
            st.dataframe(dados_bairros.tabela_br(z, inteiros=list(z.columns)), hide_index=True, width="stretch")
            st.caption("As zonas eleitorais não coincidem com os bairros: cada zona reúne locais de votação de "
                       "vários bairros.")
    with st.expander("Composição das coligações"):
        _tabela(cand.assign(nome_urna=cand["nome_urna"].map(_nome)).sort_values("nome_urna"),
                {"nome_urna": "Candidato", "coligacao": "Coligação", "composicao": "Partidos e federações"})


def aba_campanha(dados: dict) -> None:
    cand = dados["candidatos"]
    c = d.campanha(cand, dados["campanha_receitas"], dados["campanha_despesas"])
    e = d.chapa_eleita(cand)
    st.caption("Receitas e despesas contratadas de campanha, como declaradas ao TSE na prestação de contas final. "
               "A chapa (prefeito e vice) presta contas pelo candidato a prefeito.")
    el = c[c["sq_candidato"] == e["sq_candidato"]].iloc[0]
    c1, c2, c3 = st.columns(3)
    with c1:
        _cartao("Receita da chapa eleita", _reais(el["receita_total"]), f"{_nome(e['nome_urna'])} ({e['partido']})")
    with c2:
        fundos = el.get("Fundo Partidário", 0) + el.get("Fundo Eleitoral", 0)
        _cartao("Vinda de fundos públicos", dd.fmt_pct(100 * fundos / el["receita_total"]),
                f"{_reais(fundos)} do Fundo Partidário e do Fundo Eleitoral")
    with c3:
        _cartao("Despesas contratadas", _reais(el["despesa_total"]))

    st.markdown("#### Receitas de cada candidato, por origem")
    origens = [o for o in d.ORIGENS if o in c.columns and c[o].sum() > 0]
    t = c.assign(nome_urna=c["nome_urna"].map(_nome))
    _tabela(t, {"nome_urna": "Candidato", "partido": "Partido", **{o: f"{o}" for o in origens},
                "receita_total": "Total", "despesa_total": "Despesas contratadas",
                "doacoes_pf": "Doações de pessoas físicas"},
            reais=[*origens, "receita_total", "despesa_total"], inteiros=["doacoes_pf"])
    st.caption("Fundo Eleitoral é o Fundo Especial de Financiamento de Campanha (FEFC). Os dois fundos são "
               "dinheiro público, repassado aos candidatos pelos partidos. Doações de pessoas físicas aparecem só "
               "somadas, sem o nome de quem doou. As receitas incluem valores estimáveis (bens e serviços doados, "
               "sem dinheiro).")

    st.markdown("#### Despesas por tipo de gasto")
    nomes = dict(zip(c["sq_candidato"], c["nome_urna"].map(_nome)))
    com_despesa = [s for s in c.sort_values("despesa_total", ascending=False)["sq_candidato"] if c.set_index(
        "sq_candidato").at[s, "despesa_total"] > 0]
    sq = st.selectbox("Candidato", com_despesa, format_func=nomes.get, key="p_desp")
    g = dados["campanha_despesas"][dados["campanha_despesas"]["sq_candidato"] == sq].copy()
    g["pct"] = 100 * g["valor"] / g["valor"].sum()
    _tabela(g, {"tipo": "Tipo de gasto", "valor": "Valor", "pct": "% do total", "lancamentos": "Lançamentos"},
            reais=["valor"], inteiros=["lancamentos"], pct={"pct": 1})
    st.caption("Despesa contratada não é necessariamente despesa paga. Os tipos de gasto são os da prestação de "
               "contas do TSE.")


def aba_bens(dados: dict) -> None:
    e = d.chapa_eleita(dados["candidatos"])
    st.caption("Bens declarados à Justiça Eleitoral no registro da candidatura de 2024. São valores informados "
               "pelos candidatos, não um patrimônio auditado; um imóvel costuma aparecer pelo valor de compra, não "
               "pelo de mercado. A descrição de cada bem fica de fora, porque pode trazer endereço.")
    for sq, nome, cargo in [(e["sq_candidato"], e["nome"], "Prefeito eleito"),
                            (e["vice_sq_candidato"], e["vice_nome"], "Vice eleito")]:
        b = dados["bens"][dados["bens"]["sq_candidato"] == sq]
        st.markdown(f"#### {_nome(nome)} · {cargo.lower()}")
        if b.empty:
            st.caption("Nenhum bem declarado.")
            continue
        st.markdown(_md(f"{len(b)} bens, somando **{_reais(b['valor'].sum())}**."))
        _tabela(d.bens_resumo(b), {"tipo": "Tipo", "itens": "Itens", "valor": "Valor declarado"},
                reais=["valor"], inteiros=["itens"])


AVISO_OMITIDO = ("Grupos com menos de 5 pessoas aparecem sem valor, para não revelar o que cada pessoa recebe; "
                 "os totais em reais não incluem esses grupos.")


def aba_servidores(sv: dict) -> None:
    meta, men = sv["meta"], sv["mensal"]
    st.caption("Quem trabalha no Executivo municipal, pela folha de pagamento que a Prefeitura e os demais órgãos "
               "declaram ao TCE-PB. Só números agregados: nenhum nome aparece. A Câmara Municipal tem página própria.")
    meses = sorted(men["ano_mes"].unique(), reverse=True)
    padrao = meses.index(meta["ultimo_mes_completo"])
    mes = st.selectbox("Mês da folha", meses, index=padrao, format_func=_mes, key="sv_mes")
    faltando = meta["ugs_faltando_no_mes"].get(mes)
    if faltando:
        nomes = ", ".join(meta["unidades_gestoras"][u]["curto"] for u in faltando if u in meta["unidades_gestoras"])
        st.warning(_md(f"A folha de {_mes(mes)} não traz todos os órgãos do mês anterior (faltam: {nomes}). O órgão "
                       "pode ainda não ter enviado a folha ao TCE-PB, ou ter deixado de existir."))
    r = ds.resumo_mes(men, mes)
    c1, c2, c3 = st.columns(3)
    with c1:
        _cartao("Vínculos ativos", dados_bairros.fmt_int(r["vinculos_ativos"]),
                f"e {dados_bairros.fmt_int(r['vinculos_inativos'])} aposentados e pensionistas")
    with c2:
        _cartao("Comissionados entre os ativos", dd.fmt_pct(r["pct_comissionados"], 1))
    with c3:
        _cartao("Folha bruta do mês", _reais(r["total"]), "inclui o 13º em dezembro")
    st.caption("Um vínculo é uma matrícula: quem tem duas matrículas conta duas vezes.")

    st.markdown("#### Por tipo de vínculo")
    v = ds.por_vinculo(men, mes)
    _tabela(v, {"vinculo": "Tipo de vínculo", "vinculos": "Vínculos", "pct": "% dos vínculos", "total": "Total bruto"},
            reais=["total"], inteiros=["vinculos"], pct={"pct": 1})
    st.caption("Contratados por tempo determinado são as contratações por excepcional interesse público, sem "
               "concurso. Eletivos são o prefeito, o vice e os conselheiros tutelares.")

    st.markdown("#### Por órgão")
    o = ds.por_orgao(men, mes)
    _tabela(o, {"orgao": "Órgão", "ativos": "Vínculos ativos", "comissionados": "Comissionados",
                "pct_comissionados": "% comissionados", "inativos": "Aposentados e pensionistas",
                "total": "Total bruto"},
            reais=["total"], inteiros=["ativos", "comissionados", "inativos"], pct={"pct_comissionados": 1})
    st.caption("A folha não diz em que secretaria cada pessoa trabalha: \"Prefeitura (administração direta)\" "
               "reúne todas as secretarias sem órgão próprio. Saúde, previdência (IPM), Emlur, STTrans e Funjope "
               "têm folha própria. " + (AVISO_OMITIDO if o["omitido"].any() else ""))
    orgao = st.selectbox("Detalhar um órgão", list(o["orgao"]), key="sv_orgao")
    det = ds.detalhe_orgao(men, mes, orgao)
    _tabela(det, {"vinculo": "Tipo de vínculo", "vinculos": "Vínculos", "pessoas": "Pessoas", "total": "Total bruto",
                  "mediana": "Valor mediano"}, reais=["total", "mediana"], inteiros=["vinculos", "pessoas"])
    st.caption("Valor mediano: metade dos vínculos recebeu menos que isso no mês, metade recebeu mais.")

    st.markdown("#### Ano a ano")
    a = ds.tabela_anual(men)
    a["ano"] = a["ano"].astype(str)
    _tabela(a, {"ano": "Ano", "meses": "Meses na folha", "ativos": "Vínculos ativos (média mensal)",
                "comissionados": "Comissionados (média mensal)", "pct_comissionados": "% comissionados",
                "inativos": "Aposentados e pensionistas (média mensal)", "total_ativos": "Total bruto dos ativos",
                "total_inativos": "Total bruto dos aposentados e pensionistas"},
            reais=["total_ativos", "total_inativos"], inteiros=["meses", "ativos", "comissionados", "inativos"],
            pct={"pct_comissionados": 1})
    st.caption(_md("Valores sem correção pela inflação. Em 2016 a folha do TCE-PB traz só a Prefeitura "
                   "(administração direta); em 2025 falta dezembro, e o ano em andamento vai até o último mês "
                   "enviado. Mudanças de um ano para outro podem refletir também a forma como cada órgão classifica "
                   "os vínculos na folha."))

    st.markdown("#### Cargos")
    anos = sorted(sv["cargos"]["ano"].unique(), reverse=True)
    c1, c2, c3 = st.columns([1, 2, 2])
    with c1:
        ano = st.selectbox("Ano", anos, key="sv_ano")
    with c2:
        org = st.selectbox("Órgão", ["Todos"] + sorted(sv["cargos"]["orgao"].dropna().unique()), key="sv_org")
    with c3:
        busca = st.text_input("Procurar cargo", key="sv_busca", placeholder="ex.: professor, médico, DAS")
    c = ds.cargos(sv["cargos"], ano, None if org == "Todos" else org, busca.strip())
    c = c.assign(media=c["vinculos_mes"] / meta["meses_por_ano"].get(str(ano), 12))
    _tabela(c, {"orgao": "Órgão", "vinculo": "Tipo de vínculo", "cargo": "Cargo", "pessoas": "Pessoas no ano",
                "media": "Vínculos (média mensal)", "total": "Total bruto no ano", "mediana": "Valor mediano no mês"},
            reais=["total", "mediana"], inteiros=["pessoas", "media"])
    st.caption("Cargos com menos de 5 pessoas no ano entram somados em \"Outros cargos\". " + AVISO_OMITIDO +
               " Os nomes dos cargos são os da folha; o mesmo cargo pode aparecer com grafias diferentes entre os "
               "anos.")

    st.markdown("#### Conferência com o que a Prefeitura declara ao Tesouro")
    g = sv["rgf"][sv["rgf"]["completo"]].sort_values("ano", ascending=False)
    # diferenças como texto: o Streamlit mostra "None" numa célula numérica vazia, mesmo com o formato da tabela
    g = g.assign(ano=g["ano"].astype(str),
                 dif_ativos_pct=g["dif_ativos_pct"].map(lambda v: dados_bairros.fmt_pct(v, 1, sinal=True)),
                 dif_inativos_pct=g["dif_inativos_pct"].map(lambda v: dados_bairros.fmt_pct(v, 1, sinal=True)))
    _tabela(g, {"ano": "Ano", "folha_ativos": "Ativos: folha", "rgf_ativos": "Ativos: RGF", "dif_ativos_pct":
                "Diferença (ativos)", "folha_inativos": "Aposentados e pensionistas: folha",
                "rgf_inativos": "Aposentados e pensionistas: RGF", "dif_inativos_pct": "Diferença (aposentados)"},
            reais=["folha_ativos", "rgf_ativos", "folha_inativos", "rgf_inativos"])
    st.caption(_md(
        "RGF é o Relatório de Gestão Fiscal do Executivo (SICONFI), 12 meses até dezembro: \"vencimentos, vantagens "
        "e outras despesas variáveis\" e \"pessoal inativo e pensionistas\". A folha fica um pouco acima do RGF de "
        "forma estável; a fonte não permite separar a causa, e nenhum número foi ajustado. Antes de 2020 o RGF do "
        "Executivo quase não trazia aposentados (a comparação fica em branco). 2025 fica de fora porque falta dezembro "
        "na folha."))


def aba_sobre(dados: dict) -> None:
    meta = dados["meta"]
    st.markdown("#### Fontes")
    st.markdown(
        "- **Tribunal Superior Eleitoral**, [Portal de Dados Abertos](https://dadosabertos.tse.jus.br/), eleição de "
        "2024: candidaturas, votação por zona, bens declarados e prestação de contas de campanha.\n"
        "- **TCE-PB, dados abertos do SAGRES:** folha de pessoal mensal do Executivo, de 2013 em diante: quem "
        "recebeu como prefeito e como vice em cada mês e os números agregados dos servidores.\n"
        "- **Tesouro Nacional, SICONFI:** Relatório de Gestão Fiscal do Executivo, para conferir a folha.")
    st.markdown("#### Regras")
    st.markdown(
        "- Prefeito e vice aparecem pelo nome, por serem agentes eleitos. CPF, título de eleitor e e-mail dos "
        "candidatos não são usados.\n"
        "- Doações de pessoas físicas aparecem só somadas, sem nome nem CPF de quem doou.\n"
        "- Os bens trazem só o tipo e o valor, como declarados.")
    st.markdown("#### Limitações")
    st.markdown(
        "- **Data da posse:** a folha diz o mês em que cada pessoa recebeu no cargo, não o dia da posse.\n"
        "- **Meses sem folha:** o arquivo do TCE-PB não traz dezembro de 2025.\n"
        "- **Campanha:** valores declarados pelos candidatos ao TSE; despesa contratada não é necessariamente "
        "paga. O julgamento das contas é da Justiça Eleitoral.\n"
        "- **Só a eleição de 2024.**")
    arquivos = sorted(meta["arquivos_brutos"])
    st.caption(f"Folha até {_mes(meta['folha_ultimo_mes'])}. Gerado em {meta['gerado_em'][:10]}. Arquivos de "
               f"origem: {', '.join(arquivos)}. Detalhes em docs/prefeito.md no repositório.")


def main() -> None:
    dados, sv = _carregar()
    tema.preparar_pagina(tema.atual())
    tema.cabecalho("Prefeitura de João Pessoa",
                   "Quem governa a cidade, quem trabalha no Executivo, como foi a eleição de 2024, de onde veio o "
                   "dinheiro da campanha e o que a chapa eleita declarou de bens, com dados do TSE e da folha de "
                   "pagamento declarada ao TCE-PB.",
                   pagina="prefeitura")
    abas = st.tabs(["Prefeito e vice", "Servidores", "Eleição de 2024", "Campanha", "Bens declarados",
                    "Sobre os dados"])
    with abas[0]:
        aba_no_cargo(dados)
    with abas[1]:
        aba_servidores(sv)
    with abas[2]:
        aba_eleicao(dados)
    with abas[3]:
        aba_campanha(dados)
    with abas[4]:
        aba_bens(dados)
    with abas[5]:
        aba_sobre(dados)
