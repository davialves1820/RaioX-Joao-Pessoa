"""Página "Prefeitura": prefeito e vice, servidores, licitações, obras, leis e previdência. Issues #53, #54, #57, #58
e #59.

Listas e tabelas no lugar de gráficos: quem visita quer saber quem governa, como foi a eleição, de onde veio o
dinheiro da campanha e o que a chapa eleita declarou de bens.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from src.app import dados as dados_bairros
from src.app import dados_camara as dc
from src.app import dados_despesas as dd
from src.app import dados_leis as dl_leis
from src.app import dados_licitacoes as dl
from src.app import dados_obras as dob
from src.app import dados_previdencia as dpv
from src.app import dados_prefeito as d
from src.app import dados_servidores as ds
from src.app import tema
from src.process import licitacoes as dl_proc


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
    return d.carregar(), ds.carregar(), dl.carregar(), dl_leis.carregar(), dob.carregar(), dpv.carregar()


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
    pct_texto = [c for c in (pct or {}) if t[nomes[c]].isna().any()]
    for c in pct_texto:
        t[nomes[c]] = t[nomes[c]].map(lambda v, k=pct[c]: dados_bairros.fmt_pct(v, k))
    pct = {c: k for c, k in (pct or {}).items() if c not in pct_texto}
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


AVISO_PADRAO = ("Padrão não é irregularidade: os sinais abaixo apontam onde olhar, não concluem nada. Quem julga a "
                "regularidade de uma licitação é o TCE-PB.")


def _rotulo_ano(ano, atual: int) -> str:
    return f"{ano} (em andamento)" if int(ano) == atual else str(ano)


def aba_licitacoes(lc: dict) -> None:
    meta, lic_todas = lc["meta"], lc["licitacoes"]
    st.caption("Licitações homologadas pelos órgãos do Executivo (Prefeitura, fundos, autarquias e fundações), como "
               "declaradas ao TCE-PB, e as empresas que venceram. O TCE-PB publica só quem venceu: não há número de "
               "participantes nem quem perdeu. A Câmara Municipal tem página própria.")
    atual = int(str(meta["ultima_homologacao"])[:4])
    anos = sorted(lic_todas["ano"].unique(), reverse=True)
    orgaos = [dl.TODOS] + sorted(lic_todas["orgao"].unique())
    c1, c2 = st.columns([1, 2])
    with c1:
        ano = st.selectbox("Ano da licitação", anos, format_func=lambda a: _rotulo_ano(a, atual), key="lc_ano")
    with c2:
        orgao = st.selectbox("Órgão", orgaos, key="lc_orgao")
    lic = dl.filtrar(lic_todas, ano, orgao)
    venc = dl.filtrar(lc["vencedores"], ano, orgao)
    if lic.empty:
        st.info("Nenhuma licitação desse órgão no ano escolhido.")
        return
    r = dl.resumo(lic)
    c1, c2, c3 = st.columns(3)
    with c1:
        _cartao("Licitações homologadas", dados_bairros.fmt_int(r["licitacoes"]),
                f"{dados_bairros.fmt_int(r['vencedores'])} propostas vencedoras")
    with c2:
        _cartao("Valor das propostas vencedoras", _reais(r["valor"]), "soma do que cada vencedor ofertou")
    with c3:
        _cartao("Contratação direta", dd.fmt_pct(r["pct_direta"], 0) + " das licitações",
                f"{dd.fmt_pct(r['pct_direta_valor'], 1)} do valor (dispensas e inexigibilidades)")
    if int(ano) == 2016:
        st.warning("Em 2016 o arquivo do TCE-PB traz só a Prefeitura e o Fundo Municipal de Saúde.")
    st.caption("O valor é o que os vencedores ofertaram, não o contratado nem o pago (que estão na página \"Para onde "
               "vai o dinheiro\"). Contratação direta é a feita sem disputa entre fornecedores, como a lei permite em "
               "casos definidos (valor baixo, fornecedor exclusivo, emergência...).")

    st.markdown("#### Por modalidade")
    m = dl.por_modalidade(lic)
    _tabela(m, {"grupo_modalidade": "Modalidade", "licitacoes": "Licitações", "vencedores": "Vencedores",
                "valor": "Valor das propostas vencedoras", "pct_valor": "% do valor"},
            reais=["valor"], inteiros=["licitacoes", "vencedores"], pct={"pct_valor": 1})
    st.caption("Uma licitação por lotes ou itens (registro de preços, sobretudo) tem um vencedor por lote. Muitas "
               "inexigibilidades são credenciamentos de artistas e eventos culturais, de valor baixo cada uma.")

    st.markdown("#### Empresas que mais venceram")
    top, pf = dl.maiores_fornecedores(venc, lc["fornecedores"])
    top = top.assign(nome=top["razao_social"].map(_nome))
    _tabela(top, {"nome": "Empresa", "documento": "CNPJ", "licitacoes": "Licitações", "valor": "Valor vencido",
                  "pct_valor": "% do valor", "cnae_descricao": "Atividade principal (Receita)"},
            reais=["valor"], inteiros=["licitacoes"], pct={"pct_valor": 1})
    st.caption(_md(f"Pessoas físicas e empresários individuais (MEI, cuja razão social é o nome da pessoa) não "
                   f"entram na lista: venceram {dados_bairros.fmt_int(pf['vitorias'])} vezes "
                   f"({dados_bairros.fmt_int(pf['vitorias_pf'])} delas como pessoa física, com CPF), somando "
                   f"{_reais(pf['valor'])} ({dd.fmt_pct(pf['pct_valor'], 1)} do valor). Consórcios são empresas "
                   "formadas por outras para executar um contrato."))

    st.markdown("#### Procurar uma empresa")
    busca = st.text_input("Nome ou CNPJ", key="lc_busca", placeholder="ex.: construtora, 12.345.678")
    achadas = dl.procurar_fornecedor(lc["empresas"], busca)
    if busca.strip() and achadas.empty:
        st.info("Nenhuma empresa vencedora com esse nome ou CNPJ. Pessoas físicas e empresários individuais (MEI) "
                "não podem ser procurados.")
    elif not achadas.empty:
        achadas = achadas.sort_values("valor", ascending=False)
        rot = {c: f"{_nome(n)} ({d_})" for c, n, d_ in zip(achadas["cnpj"], achadas["razao_social"],
                                                           achadas["documento"])}
        cnpj = st.selectbox(f"{len(achadas)} empresa(s) encontrada(s)", list(rot), format_func=rot.get,
                            key="lc_empresa")
        f = achadas.set_index("cnpj").loc[cnpj]
        partes = [f"**{_nome(f['razao_social'])}**, CNPJ {f['documento']}."]
        if isinstance(f.get("situacao_cadastral"), str):
            partes.append(f"Situação na Receita: {f['situacao_cadastral']}; início da atividade em "
                          f"{dc.fmt_data(f['data_inicio_atividade'])}; porte: {f.get('porte') or 'não informado'}.")
        partes.append(f"Venceu {dados_bairros.fmt_int(f['licitacoes'])} licitação(ões) de 2015 a {atual}, somando "
                      f"{_reais(f['valor'])}.")
        st.markdown(_md(" ".join(partes)))
        g = dl.grupo_da_empresa(lc["grupos"], cnpj)
        if g is not None:
            outras = g[(g["cnpj"] != cnpj) & ~g["cnpj"].isin(lc["individuais"])]
        if g is not None and not outras.empty:
            st.markdown(_md("Tem sócio em comum (ou uma é sócia da outra) com: " +
                            "; ".join(f"{_nome(n)} ({d_})" for n, d_ in zip(outras["razao_social"],
                                                                             outras["documento"])) + "."))
        v = dl.vitorias(lc["vencedores"], lic_todas, cnpj)
        _tabela(v, {"data_homologacao": "Homologação", "orgao": "Órgão", "numero": "Número",
                    "grupo_modalidade": "Modalidade", "objeto": "Objeto", "valor": "Valor vencido",
                    "vencedores": "Vencedores na licitação", "protocolo_tce": "Protocolo no TCE-PB"},
                reais=["valor"], inteiros=["vencedores"])

    st.markdown("#### Sinais de atenção")
    st.info(AVISO_PADRAO)

    st.markdown("##### Empresas ligadas por sócios que venceram a mesma licitação")
    p = dl.pares(lc, ano, orgao)
    if p.empty:
        st.caption("Nenhum caso no ano e órgão escolhidos.")
    else:
        p = p.assign(empresa_a=p["empresa_a"].map(_nome), empresa_b=p["empresa_b"].map(_nome),
                     ligacao=p["socios_em_comum"].map(lambda n: f"{n} sócio(s) em comum" if n else
                                                      "uma é sócia da outra (ou ligação por outra empresa)"))
        _tabela(p, {"data_homologacao": "Homologação", "orgao": "Órgão", "numero": "Número",
                    "objeto": "Objeto", "empresa_a": "Empresa", "valor_a": "Valor", "empresa_b": "Outra empresa",
                    "valor_b": "Valor (outra)", "ligacao": "Ligação", "vencedores": "Vencedores na licitação"},
                reais=["valor_a", "valor_b"], inteiros=["vencedores"])
    st.caption("Sócio em comum é reconhecido pelo nome e pelo CPF que a Receita publica mascarado (dois homônimos "
               "com os mesmos dígitos visíveis seriam tratados como a mesma pessoa). O quadro de sócios é o atual. "
               "Como o TCE-PB só publica vencedores, não se sabe se as empresas disputaram o mesmo lote. Consórcio "
               "e as empresas que o formam também aparecem ligados.")

    st.markdown("##### Concentração por órgão")
    conc = dl.concentracao(lc, ano, orgao)
    conc = conc.assign(maior_nome=conc["maior_nome"].map(lambda n: n if n == "Empresário individual" else _nome(n)))
    _tabela(conc, {"orgao": "Órgão", "fornecedores": "Empresas vencedoras", "valor_empresas": "Valor vencido por empresas",
                   "maior_nome": "Maior fornecedor", "pct_maior": "% do maior", "pct_5_maiores": "% dos 5 maiores"},
            reais=["valor_empresas"], inteiros=["fornecedores"], pct={"pct_maior": 1, "pct_5_maiores": 1})
    st.caption("Parcela do valor vencido por empresas que ficou com a maior e com as 5 maiores. Órgão com poucas "
               "licitações tende a ter concentração alta.")

    st.markdown(f"##### Empresas com {dl_proc.DISPENSAS_REPETIDAS} ou mais dispensas no mesmo órgão e ano")
    dr, dr_ind = dl.dispensas(lc, ano, orgao)
    if dr_ind:
        st.caption(f"Mais {dr_ind} caso(s) de empresário individual (MEI), que não aparecem pelo nome.")
    if dr.empty:
        st.caption("Nenhum caso de empresa no ano e órgão escolhidos.")
    else:
        dr = dr.assign(empresa=dr["empresa"].map(_nome))
        _tabela(dr, {"orgao": "Órgão", "empresa": "Empresa", "documento": "CNPJ", "dispensas": "Dispensas",
                     "valor": "Valor somado"}, reais=["valor"], inteiros=["dispensas"])
    st.caption("A lei permite dispensar a licitação em casos definidos, entre eles compras de valor baixo. Os "
               "limites legais de valor não são aplicados aqui: mudam por decreto e por tipo de objeto.")

    st.markdown("##### Empresas abertas pouco antes da primeira vitória")
    rec = dl.recentes(lc["empresas"], ano)
    n_ind = len(dl.recentes(lc["fornecedores"], ano)) - len(rec)
    if orgao != dl.TODOS:
        rec = rec[rec["cnpj"].isin(venc["cnpj"])]
    if rec.empty:
        st.caption("Nenhum caso no ano e órgão escolhidos.")
    else:
        rec = rec.assign(nome=rec["razao_social"].map(_nome))
        _tabela(rec, {"nome": "Empresa", "documento": "CNPJ", "data_inicio_atividade": "Início da atividade",
                      "primeira_homologacao": "Primeira vitória", "dias_ate_primeira_vitoria": "Dias entre as duas",
                      "licitacoes": "Licitações (2015 em diante)", "valor": "Valor vencido (2015 em diante)"},
                reais=["valor"], inteiros=["dias_ate_primeira_vitoria", "licitacoes"])
    st.caption(f"Início da atividade na Receita até {dl_proc.DIAS_EMPRESA_RECENTE} dias antes da primeira licitação "
               "vencida nos dados (de 2015 em diante; a empresa pode ter vencido antes). Consórcios ficam de fora: "
               "são abertos para executar o contrato que venceram. Empresários individuais (MEI) também não "
               f"aparecem pelo nome" + (f" ({n_ind} no ano, todos os órgãos)." if n_ind else "."))

    st.markdown("#### Licitações")
    texto = st.text_input("Procurar no objeto", key="lc_objeto", placeholder="ex.: merenda, asfalto, show")
    lista = lic[lic["objeto"].str.contains(texto.strip(), case=False, regex=False)] if texto.strip() else lic
    _tabela(lista.head(500), {"data_homologacao": "Homologação", "orgao": "Órgão", "numero": "Número",
                              "grupo_modalidade": "Modalidade", "objeto": "Objeto", "vencedores": "Vencedores",
                              "valor": "Valor", "protocolo_tce": "Protocolo no TCE-PB"},
            reais=["valor"], inteiros=["vencedores"])
    st.caption(f"{dados_bairros.fmt_int(len(lista))} licitação(ões)" + (", mostrando as 500 mais recentes."
                                                                       if len(lista) > 500 else "."))

    st.markdown("#### Ano a ano")
    a = dl.por_ano(dl.filtrar(lic_todas, None, orgao))
    a["ano"] = a["ano"].map(lambda x: _rotulo_ano(x, atual))
    _tabela(a, {"ano": "Ano", "licitacoes": "Licitações", "valor": "Valor das propostas vencedoras",
                "pct_direta": "% contratação direta (licitações)", "pct_direta_valor": "% contratação direta (valor)",
                "orgaos": "Órgãos no arquivo"},
            reais=["valor"], inteiros=["licitacoes", "orgaos"], pct={"pct_direta": 1, "pct_direta_valor": 1})
    st.caption(_md(f"Valores sem correção pela inflação. De 2009 a 2014 o TCE-PB não publica o arquivo; em 2016 ele "
                   f"traz só 2 órgãos. Recorte do CNPJ da Receita: {meta['receita_cnpj']}. Detalhes em "
                   "docs/licitacoes.md no repositório."))


AVISO_OBRAS = ("Padrão não é irregularidade: obra parada, medição acima do contrato ou obra sem empenho ligado são "
               "pontos para conferir na fonte, não conclusões. Quem fiscaliza as obras é o TCE-PB.")
SITUACOES_GRUPO = [dob.TODOS, "Em andamento", "Finalizadas"]


def _obra_rotulo(r) -> str:
    desc = r["descricao"] if len(r["descricao"]) <= 90 else r["descricao"][:87] + "..."
    return f"{r['numero_obra']} · {desc}"


def aba_obras(ob: dict) -> None:
    if not ob:
        st.info("As obras ainda não foram processadas (python -m src.process.obras).")
        return
    meta, todas = ob["meta"], ob["obras"]
    a0, a1 = meta["anos_empenhos"]
    st.caption("Obras que os órgãos municipais cadastram no GeoPB, o sistema de acompanhamento de obras do TCE-PB: "
               "valor do contrato, situação, localização e medições, como declarados pelo órgão. Os empenhos vêm do "
               f"SAGRES ({a0} a {a1}), ligados à obra pelo número dela.")
    c1, c2, c3 = st.columns([1, 1.3, 1.3])
    situacoes = SITUACOES_GRUPO + sorted(todas["situacao"].unique())
    situacao = c1.selectbox("Situação", situacoes, key="ob_sit")
    orgao = c2.selectbox("Órgão", [dob.TODOS] + sorted(todas["orgao_curto"].unique()), key="ob_orgao")
    bairros = sorted({b for v in todas["bairro"] if v for b in v.split("; ")})
    bairro = c3.selectbox("Bairro", [dob.TODOS] + bairros, key="ob_bairro",
                          help="Só obras com localização precisa têm bairro (veja \"Onde ficam\").")
    busca = st.text_input("Procurar na descrição ou no endereço", key="ob_busca",
                          placeholder="ex.: escola, pavimentação, canal, número da obra")
    o = dob.filtrar(todas, situacao, orgao, bairro, busca)
    if o.empty:
        st.info("Nenhuma obra com esses filtros.")
        return
    r = dob.resumo(o)
    k = st.columns(4)
    with k[0]:
        _cartao("Obras cadastradas", dados_bairros.fmt_int(r["obras"]),
                f"{dados_bairros.fmt_int(r['em_andamento'])} em andamento")
    with k[1]:
        _cartao("Valor atualizado dos contratos", _reais(r["valor"]), "como cadastrado no GeoPB")
    with k[2]:
        _cartao("Medido", _reais(r["medido"]),
                (dd.fmt_pct(100 * r["medido"] / r["valor"], 0) + " do valor atualizado") if r["valor"] else "")
    with k[3]:
        _cartao(f"Pago ({a0} a {a1})", _reais(r["pago"]), f"de {_reais(r['empenhado'])} empenhados")
    st.caption("Medição é o registro do que foi executado num período, base para o pagamento. Medido e pago não "
               f"precisam bater: pagamentos antes de {a0} não entram, e medições de antes do cadastro da obra no "
               "GeoPB podem não estar lançadas. Valores nominais, sem correção pela inflação.")

    st.markdown("#### Situação declarada")
    _tabela(dob.por_situacao(o), {"situacao": "Situação", "obras": "Obras", "valor": "Valor atualizado",
                                   "medido": "Medido", "pago": "Pago"},
            reais=["valor", "medido", "pago"], inteiros=["obras"])

    st.markdown("#### Onde ficam")
    loc = dob.por_localizacao(o)
    _tabela(loc, {"localizacao": "Localização no GeoPB", "obras": "Obras", "valor": "Valor atualizado"},
            reais=["valor"], inteiros=["obras"])
    st.caption("O bairro só é atribuído quando a localização é precisa: ponto com 4 ou mais casas decimais (cerca de "
               "10 m) ou traçado da obra. Muitas obras trazem a coordenada com 2 casas decimais (cerca de 1 km) ou o "
               "endereço \"diversas ruas do município\": nesses casos o bairro não é estimado. Por isso a tabela por "
               "bairro abaixo não mostra todas as obras de cada bairro. Um contrato com vários locais (a manutenção de "
               "várias creches, por exemplo) pode ter um ponto só: o bairro é o desse ponto.")
    pb = dob.por_bairro(o)
    if not pb.empty:
        _tabela(pb, {"nm_bairro": "Bairro", "obras": "Obras com localização precisa", "em_andamento": "Em andamento",
                     "valor": "Valor atualizado"}, reais=["valor"], inteiros=["obras", "em_andamento"])

    st.markdown("#### Pontos de atenção")
    st.info(AVISO_OBRAS)
    at = dob.atencao(o)
    if at.empty:
        st.caption("Nenhuma obra parada, atrasada ou com medição acima do valor atualizado nos filtros escolhidos.")
    else:
        _tabela(at, {"numero_obra": "Obra", "orgao_curto": "Órgão", "descricao": "Descrição", "motivo": "Motivo",
                     "valor_atualizado": "Valor atualizado", "medido": "Medido", "ultima_medicao": "Última medição"},
                reais=["valor_atualizado", "medido"])
        st.caption("Medição acima do valor atualizado pode ser aditivo de contrato ainda não lançado no cadastro.")
    sem = o[o["empenhos"] == 0]
    st.caption(f"{dados_bairros.fmt_int(len(sem))} obra(s) sem empenho ligado de {a0} a {a1}: obras recentes ainda sem "
               "empenho, obras pagas antes de 2021 ou empenhos lançados sem o número da obra.")

    st.markdown("#### Lista de obras")
    _tabela(o, {"numero_obra": "Obra", "orgao_curto": "Órgão", "descricao": "Descrição", "tipo_rotulo": "Tipo",
                "situacao": "Situação", "bairro": "Bairro", "valor_atualizado": "Valor atualizado", "medido": "Medido",
                "pct_medido": "% medido", "empenhado": "Empenhado", "pago": "Pago", "ultima_medicao": "Última medição"},
            reais=["valor_atualizado", "medido", "empenhado", "pago"], pct={"pct_medido": 0})
    st.caption(f"{dados_bairros.fmt_int(len(o))} obra(s), da maior para a menor pelo valor atualizado. O número da obra "
               "(4 dígitos e o ano) é o mesmo no GeoPB e nos empenhos.")

    st.markdown("#### Detalhe de uma obra")
    opcoes = {int(i): _obra_rotulo(x) for i, x in o.set_index("id").iterrows()}
    oid = st.selectbox("Obra", list(opcoes), format_func=opcoes.get, key="ob_detalhe")
    x = o.set_index("id").loc[oid]
    st.markdown(_md(f"**{x['descricao']}**"))
    linhas = [f"Órgão: {x['orgao']}.", f"Situação: {x['situacao']}.",
              f"Endereço informado: {x['endereco'] or 'não informado'}."]
    if x["bairro"]:
        linhas.append(f"Bairro (pela localização): {x['bairro']}.")
    else:
        linhas.append(f"Localização: {x['localizacao']}.")
    linhas.append(f"Valor contratado {_reais(x['valor_contratado'])}; atualizado {_reais(x['valor_atualizado'])}.")
    st.markdown(_md(" ".join(linhas)))
    md = dob.medicoes_da_obra(ob, oid)
    if md.empty:
        st.caption("Nenhuma medição lançada no GeoPB.")
    else:
        _tabela(md, {"inicio": "Início", "fim": "Fim", "valor": "Valor medido", "notas_fiscais": "Notas fiscais"},
                reais=["valor"], inteiros=["notas_fiscais"])
    em = dob.empenhos_da_obra(ob, oid)
    if em.empty:
        st.caption(f"Nenhum empenho ligado a esta obra de {a0} a {a1}.")
    else:
        _tabela(em, {"ano": "Ano", "credor": "Credor", "documento": "CNPJ ou CPF mascarado", "empenhos": "Empenhos",
                     "empenhado": "Empenhado", "pago": "Pago"}, reais=["empenhado", "pago"], inteiros=["empenhos"])
    st.markdown(f"[Ver a obra no GeoPB](https://geopb.tce.pb.gov.br/consulta/detalhes/{oid}) (fotos, projeto e planilhas).")

    with st.expander("Como os dados foram ligados"):
        c = meta["checagens"]
        st.markdown(_md(
            f"- **{dados_bairros.fmt_int(c['empenhos_ligados'])} empenhos** ligados a {c['obras_com_empenho']} obras pelo "
            "número da obra e pelo órgão que pagou.\n"
            f"- **{dados_bairros.fmt_int(c['empenhos_ambiguos_nao_atribuidos'])} empenhos sem atribuição:** duas obras "
            "do mesmo órgão com o mesmo número no GeoPB.\n"
            f"- **{dados_bairros.fmt_int(c['empenhos_sem_obra_no_geopb'])} empenhos** citam um número de obra que não "
            f"está no GeoPB ({_reais(c['empenhos_sem_obra_valor'])} empenhados).\n"
            "- Credor pessoa física ou empresário individual (MEI) aparece sem nome, com o CPF mascarado."))
    st.caption(f"Fonte: TCE-PB, GeoPB (API pública) e SAGRES. Gerado em {meta['gerado_em'][:10]}. Detalhes em "
               "docs/obras.md no repositório.")


def aba_previdencia(pv: dict) -> None:
    if not pv:
        st.info("A previdência ainda não foi processada (python -m src.process.previdencia).")
        return
    sup, crp, meta = pv["suplemento"], pv["crp"], pv["meta"]
    i = dpv.indicadores(sup)
    st.caption("O regime próprio de previdência dos servidores municipais (Instituto de Previdência do Município, "
               "IPM), pelos números que o Ministério da Previdência Social publica para cada ente.")
    atual = dpv.crp_atual(crp)
    k = st.columns(4)
    with k[0]:
        _cartao(f"CRP em {dpv.fmt_base(atual['base'])}", atual["situacao"],
                "certificado de regularidade previdenciária")
    with k[1]:
        _cartao("Segurados e beneficiários", dados_bairros.fmt_int(i["segurados"]),
                f"{dados_bairros.fmt_int(i['ativos'])} ativos, {dados_bairros.fmt_int(i['aposentados'])} aposentados, "
                f"{dados_bairros.fmt_int(i['pensionistas'])} pensionistas")
    with k[2]:
        _cartao(f"Resultado atuarial (DRAA {int(i['ano_atuarial'])})", _reais(i["resultado_atuarial"]),
                f"recursos cobrem {dd.fmt_pct(i['cobertura_total'], 1)} dos compromissos projetados")
    ano_fin = i["aba_financeiro"].split()[-1]
    with k[3]:
        _cartao(f"Resultado financeiro ({ano_fin})", _reais(i["resultado_financeiro"]),
                f"receitas de {_reais(i['receitas'])} e despesas de {_reais(i['despesas'])}")
    with st.expander("O que significa cada número?"):
        st.markdown(_md(
            "- **CRP (Certificado de Regularidade Previdenciária):** o Ministério emite quando o regime cumpre as "
            "regras da lei (Lei 9.717/1998). Sem ele, o município não recebe transferências voluntárias da União. "
            "*Administrativo* é o emitido pelo Ministério; *judicial*, o obtido por decisão da Justiça.\n"
            "- **Resultado atuarial:** recursos do regime menos o valor presente de todos os benefícios que ele "
            "terá de pagar (aos que já recebem e aos que vão se aposentar), pela avaliação atuarial anual (DRAA) "
            "do próprio município. Negativo quer dizer que os recursos não cobrem os compromissos projetados: é "
            "uma projeção, não uma dívida vencida.\n"
            "- **Resultado financeiro:** receitas menos despesas do regime no ano, pelo RREO. A diferença negativa "
            "é coberta pelo Tesouro municipal."))

    st.markdown("#### Quem está no regime")
    seg = dpv.remuneracao_e_idade(sup).assign(
        quantidade=[i["ativos"], i["aposentados"], i["pensionistas"]])
    _tabela(seg, {"grupo": "Grupo", "quantidade": "Pessoas", "remuneracao": "Remuneração ou benefício médio",
                  "idade_mulheres": "Idade média (mulheres)", "idade_homens": "Idade média (homens)"},
            reais=["remuneracao"], inteiros=["quantidade", "idade_mulheres", "idade_homens"])
    st.caption(_md(f"Há {dados_bairros.fmt_dec(i['ativos'] / (i['aposentados'] + i['pensionistas']), 2)} servidor(es) "
                   f"ativo(s) para cada aposentado ou pensionista. Fonte: {i['fonte_segurados']}."))

    st.markdown("#### Contribuições recebidas")
    c = dpv.contribuicoes_por_ano(sup)
    _tabela(c, {"ano": "Ano", "valor": "Contribuições (servidores e Prefeitura)", "variacao": "Variação"},
            reais=["valor"], pct={"variacao": 1})
    st.caption(_md(f"Em {ano_fin}: {_reais(i['contrib_segurados'])} descontados dos servidores e "
                   f"{_reais(i['contrib_patronais'])} pagos pelos órgãos municipais (contribuição patronal). "
                   "Valores nominais."))

    st.markdown("#### Avaliação atuarial")
    at = pd.DataFrame({"item": ["Recursos do regime (aplicações em dezembro de 2024)",
                                "Valor presente dos benefícios futuros (provisões matemáticas)",
                                "Resultado atuarial"],
                       "valor": [i["ativos_rpps"], i["provisoes"], i["resultado_atuarial"]]})
    _tabela(at, {"item": "Item", "valor": "Valor"}, reais=["valor"])
    st.caption(_md(f"Os recursos cobrem {dd.fmt_pct(i['cobertura_concedidos'], 1)} dos benefícios já concedidos e "
                   f"{dd.fmt_pct(i['cobertura_total'], 1)} de todos os compromissos projetados."))
    ap = dpv.aplicacoes(sup)
    _tabela(ap, {"item": "Onde estão os recursos", "valor": "Valor", "pct": "% do total"}, reais=["valor"],
            pct={"pct": 1})

    st.markdown("#### Situação do CRP mês a mês")
    mud = dpv.crp_mudancas(crp)
    mud = mud.assign(de=mud["de"].map(dpv.fmt_base), ate=mud["ate"].map(dpv.fmt_base))
    _tabela(mud, {"de": "De", "ate": "Até", "meses": "Meses", "situacao": "Situação"}, inteiros=["meses"])
    with st.expander("Todos os meses, com o PDF de origem"):
        t = crp.sort_values("base", ascending=False).assign(mes=lambda x: x["base"].map(dpv.fmt_base))
        _tabela(t, {"mes": "Mês", "situacao": "Situação", "arquivo": "PDF do Ministério"})
    st.caption("A lista de PDFs começa em maio de 2023; o de junho de 2023 está com o link quebrado no site do "
               "Ministério. CRP judicial ou déficit atuarial são situações para acompanhar, não conclusões.")
    st.caption(_md(f"Fontes: Ministério da Previdência Social, Suplemento do Servidor Público ({meta['suplemento']}) e "
                   "situação do CRP dos estados e capitais. A série de despesa com benefícios do Suplemento fica de "
                   "fora: muda de escala de 2023 para 2024 (R$ 11,7 milhões para R$ 429,0 milhões). Detalhes em "
                   "docs/previdencia.md no repositório."))


def _lista_leis(df: pd.DataFrame) -> None:
    t = df.assign(data=df["data"].map(dc.fmt_data))[["data", "lei", "ementa", "origem_rotulo", "materia", "autores",
                                                     "link_texto", "link_sapl"]]
    t = t.rename(columns={"data": "Data", "lei": "Lei", "ementa": "Ementa", "origem_rotulo": "Origem",
                          "materia": "Projeto de origem", "autores": "Autoria", "link_texto": "Texto oficial",
                          "link_sapl": "No SAPL"})
    st.dataframe(t, hide_index=True, width="stretch",
                 column_config={"Texto oficial": st.column_config.LinkColumn("Texto oficial", display_text="abrir"),
                                "No SAPL": st.column_config.LinkColumn("No SAPL", display_text="abrir"),
                                "Ementa": st.column_config.TextColumn("Ementa", width="large")})


def aba_leis(lei: dict) -> None:
    leis, meta = lei["leis"], lei["meta"]
    st.caption(_md(f"Leis aprovadas pela Câmara e sancionadas pelo prefeito, de {meta['ano_inicial']} em diante, como "
                   "registradas no SAPL da Câmara. A página da Câmara traz também resoluções, decretos legislativos e "
                   "a tramitação de cada projeto. Decretos e portarias do prefeito não estão aqui: o motivo está em "
                   "*Sobre os dados*, em \"O que ainda não está aqui\"."))
    anos = [dl_leis.TODOS] + sorted(leis["ano"].unique(), reverse=True)
    tipos = [dl_leis.TODOS] + [t for t in ["Lei", "Lei Complementar", "Emenda à Lei Orgânica"] if t in set(leis["tipo"])]
    origens = [dl_leis.TODOS] + [dl_leis.ROTULO_ORIGEM[o] for o in dl_leis.ORDEM_ORIGEM if o in set(leis["origem"])]
    c1, c2, c3 = st.columns(3)
    with c1:
        ano = st.selectbox("Ano", anos, key="lei_ano")
    with c2:
        tipo = st.selectbox("Tipo", tipos, key="lei_tipo",
                            format_func=lambda t: "Lei ordinária" if t == "Lei" else t)
    with c3:
        origem = st.selectbox("Origem", origens, key="lei_origem")
    busca = st.text_input("Procurar na ementa ou pelo número", key="lei_busca",
                          placeholder="ex.: IPTU, praça, saúde, 15.000")
    f = dl_leis.filtrar(leis, ano, tipo, origem, busca)
    r = dl_leis.resumo(f)
    c1, c2, c3 = st.columns(3)
    with c1:
        _cartao("Leis", dados_bairros.fmt_int(r["leis"]))
    with c2:
        _cartao("Do Executivo", dados_bairros.fmt_int(r["executivo"]),
                (dd.fmt_pct(r["pct_executivo"], 0) + " das leis; " if r["leis"] else "") +
                f"{dados_bairros.fmt_int(r['medidas_provisorias'])} vieram de medida provisória")
    with c3:
        _cartao("De vereadores", dados_bairros.fmt_int(r["vereadores"]))
    if f.empty:
        st.info("Nenhuma lei com esses filtros.")
    else:
        _lista_leis(f)
    st.caption("A origem é o autor do projeto que virou a lei, como registrado no SAPL. Medida provisória é editada "
               "pelo prefeito e vira lei se a Câmara aprovar. \"Sem matéria coletada\": a lei veio de um projeto "
               f"apresentado antes de {meta['ano_inicial']}, que não está nos dados.")

    st.markdown("#### Ano a ano")
    a = dl_leis.por_ano(leis)
    a["ano"] = a["ano"].astype(str)
    nomes = {"ano": "Ano", "total": "Leis", **{o: dl_leis.ROTULO_ORIGEM[o] for o in dl_leis.ORDEM_ORIGEM
                                                if o in a.columns},
             "medidas_provisorias": "Medidas provisórias (incluídas no Executivo)", "pct_executivo": "% do Executivo"}
    _tabela(a, nomes, inteiros=[c for c in nomes if c not in ("ano", "pct_executivo")], pct={"pct_executivo": 1})
    if int(leis["ano"].max()) == datetime.now().year:
        st.caption("O ano em andamento vai até a última lei publicada no SAPL.")

    st.markdown("#### Leis que citam bairros")
    pb = dl_leis.por_bairro(lei)
    c1, c2 = st.columns([1, 2])
    with c1:
        _tabela(pb, {"nm_bairro": "Bairro", "leis": "Leis", "ultima": "Mais recente"}, inteiros=["leis"])
    with c2:
        bairro = st.selectbox("Ver as leis de um bairro", list(pb["nm_bairro"]), key="lei_bairro")
        _lista_leis(dl_leis.leis_do_bairro(lei, bairro))
    st.caption(_md(f"{dados_bairros.fmt_int(meta['leis_com_bairro'])} leis citam bairro, quase todas dando nome a "
                   "ruas, praças, escolas e equipamentos. O bairro só conta quando vem logo depois da palavra "
                   "\"bairro\" na ementa, para não confundir palavras comuns com nomes de bairros (\"estabelecimentos "
                   "bancários\" não é o bairro Bancários). Leis que citam o lugar sem essa palavra, ou com nome que "
                   "não é de bairro oficial, ficam de fora."))

    st.markdown("#### Lei Orgânica do Município")
    st.markdown("A Lei Orgânica é a \"constituição\" do município. A versão consolidada (com todas as emendas) não "
                "está nos dados: o SAPL não pôde ser consultado para isso, e o site da Câmara não tem página dela. "
                f"As emendas aprovadas de {meta['ano_inicial']} em diante:")
    _lista_leis(dl_leis.emendas_lom(leis))


# Temas da seção Prefeitura sem fonte oficial acessível (issue #60; investigação em docs/fontes.md).
LACUNAS = [
    ("Decretos e portarias",
     "Diário Oficial do Município (Semanário Oficial), no portal da Prefeitura; as edições recentes são assinadas "
     "na plataforma 1Doc",
     "o portal bloqueia acesso automatizado (HTTP 403), e o 1Doc só abre com login. As cópias do Querido Diário "
     "vão até 18/06/2026, e as edições recentes são imagens escaneadas, sem texto: ler as imagens daria uma lista "
     "com erros e sem garantia de estar completa"),
    ("Frota de veículos",
     "Portal da Transparência da Prefeitura",
     "o portal bloqueia acesso automatizado (HTTP 403), e os dados abertos do TCE-PB não têm a frota (só despesas, "
     "receitas, folha e licitações)"),
]
QUERIDO_DIARIO = "https://queridodiario.org.br/"


def lacunas() -> None:
    """Temas sem fonte acessível: o que falta, por quê e onde procurar (nada é estimado no lugar)."""
    st.markdown("#### O que ainda não está aqui")
    linhas = "\n".join(f"| **{tema_}** | {onde} | {motivo} |" for tema_, onde, motivo in LACUNAS)
    st.markdown("| Tema | Onde é publicado | Por que não está no painel |\n|---|---|---|\n" + linhas)
    st.markdown(
        f"- **Para consultar um decreto ou portaria:** o [Querido Diário]({QUERIDO_DIARIO}), projeto da Open "
        "Knowledge Brasil, guarda cópias do Diário Oficial de João Pessoa de 2013 a 18/06/2026 (escolha o "
        "município na pesquisa). A busca por palavra não encontra o que está nas edições escaneadas.\n"
        "- **Para pedir os dados:** a Lei de Acesso à Informação (Lei 12.527/2011) permite pedir à Prefeitura, "
        "pelo Serviço de Informação ao Cidadão (e-SIC), a lista de decretos, de portarias ou da frota em planilha.\n"
        "- Se você conhece uma fonte oficial acessível para esses temas, a contribuição é bem-vinda no "
        "[repositório do projeto](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/60).")


def aba_sobre(dados: dict) -> None:
    meta = dados["meta"]
    lacunas()
    st.markdown("#### Fontes")
    st.markdown(
        "- **Tribunal Superior Eleitoral**, [Portal de Dados Abertos](https://dadosabertos.tse.jus.br/), eleição de "
        "2024: candidaturas, votação por zona, bens declarados e prestação de contas de campanha.\n"
        "- **TCE-PB, dados abertos do SAGRES:** folha de pessoal mensal do Executivo, de 2013 em diante: quem "
        "recebeu como prefeito e como vice em cada mês e os números agregados dos servidores.\n"
        "- **TCE-PB, licitações:** licitações homologadas pelos órgãos do Executivo de 2015 em diante, com os "
        "vencedores (o arquivo não traz quem perdeu).\n"
        "- **Receita Federal, dados abertos do CNPJ:** situação, atividade, data de abertura e quadro de sócios das "
        "empresas vencedoras (recorte manual, atualizado a cada trimestre).\n"
        "- **Câmara Municipal, SAPL:** leis municipais de 2021 em diante, com o autor do projeto de origem.\n"
        "- **TCE-PB, GeoPB:** obras cadastradas pelos órgãos municipais, com situação, localização e medições; "
        "os empenhos das obras vêm do SAGRES.\n"
        "- **Ministério da Previdência Social:** Suplemento do Servidor Público e situação mensal do CRP do "
        "regime próprio dos servidores (IPM).\n"
        "- **Tesouro Nacional, SICONFI:** Relatório de Gestão Fiscal do Executivo, para conferir a folha.")
    st.markdown("#### Regras")
    st.markdown(
        "- Prefeito e vice aparecem pelo nome, por serem agentes eleitos. CPF, título de eleitor e e-mail dos "
        "candidatos não são usados.\n"
        "- Doações de pessoas físicas aparecem só somadas, sem nome nem CPF de quem doou.\n"
        "- Os bens trazem só o tipo e o valor, como declarados.\n"
        "- Licitações: pessoas físicas vencedoras e empresários individuais (MEI) só aparecem somados; o CPF que o "
        "TCE-PB publica é mascarado. Sócios de empresas servem só para ligar empresas e nunca aparecem.")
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
    dados, sv, lc, lei, ob, pv = _carregar()
    tema.preparar_pagina(tema.atual())
    tema.cabecalho("Prefeitura de João Pessoa",
                   "Quem governa a cidade, quem trabalha no Executivo, quem vence as licitações, que obras estão em "
                   "andamento, como está a previdência dos servidores, como foi a eleição "
                   "de 2024, de onde veio o dinheiro da campanha e o que a chapa eleita declarou de bens, com dados "
                   "do TSE, do TCE-PB e da Receita Federal.",
                   pagina="prefeitura")
    abas = st.tabs(["Prefeito e vice", "Servidores", "Licitações", "Obras", "Leis", "Previdência", "Eleição de 2024",
                    "Campanha", "Bens declarados", "Sobre os dados"])
    with abas[0]:
        aba_no_cargo(dados)
    with abas[1]:
        aba_servidores(sv)
    with abas[2]:
        aba_licitacoes(lc)
    with abas[3]:
        aba_obras(ob)
    with abas[4]:
        aba_leis(lei)
    with abas[5]:
        aba_previdencia(pv)
    with abas[6]:
        aba_eleicao(dados)
    with abas[7]:
        aba_campanha(dados)
    with abas[8]:
        aba_bens(dados)
    with abas[9]:
        aba_sobre(dados)
