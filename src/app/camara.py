"""Página "Câmara Municipal de João Pessoa": vereadores, matérias, normas, sessões, pessoal e contas.

A página é organizada em seções (botões no topo) com listas pesquisáveis, no lugar de gráficos
agregados: quem visita quer achar o que o seu vereador apresentou, o que virou lei, a ata de uma
sessão, quem trabalha na Câmara e quanto ela gasta.
"""

from __future__ import annotations

import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.app import dados as dados_bairros
from src.app import dados_camara as d
from src.app import dados_despesas as dd
from src.app import tema
from src.process.camara import TEMAS as TEMAS_PROJETOS
from src.process.camara_pedidos import TEMAS as TEMAS_PEDIDOS

# Seções em grupos: no topo, os grupos; dentro de cada grupo com mais de uma seção, as seções.
# 18 botões de uma vez ocupavam meia tela no celular antes de qualquer conteúdo.
GRUPOS = {
    "Vereadores": ["Vereadores"],
    "Produção legislativa": ["Visão geral", "Projetos de lei", "Indicações", "Requerimentos", "Votos e moções", "Leis",
                             "Resoluções", "Decretos legislativos"],
    "Plenário e comissões": ["Pautas e atas", "Presença", "Votações nas comissões"],
    "Bairros e emendas": ["Pedidos por bairro", "Emendas impositivas"],
    "Gestão e contas": ["Servidores", "Despesas", "Diárias", "Licitações", "Prestação de contas"],
    "Sobre os dados": ["Sobre os dados"],
}
SECOES = [s for secoes in GRUPOS.values() for s in secoes]
GRUPO_DA_SECAO = {s: g for g, secoes in GRUPOS.items() for s in secoes}

AVISO_QUANTIDADE = (
    "Quantidade não mede trabalho: um requerimento de obra costuma ser um pedido curto e padronizado; um "
    "projeto de lei passa por comissões e plenário. Por isso a lista está em ordem alfabética, sem ranking."
)

COR_SITUACAO = {
    "Virou lei": "green", "Em tramitação": "orange", "Arquivado": "gray", "Vetado": "red",
    "Rejeitado em plenário": "red", "Retirado pelo autor": "gray", "Sem conclusão registrada": "violet",
}


def _md(texto: str) -> str:
    """Escapa '$' para o Markdown do Streamlit não interpretar 'R$ ... R$' como fórmula."""
    return texto.replace("$", "\\$")


def _int(v) -> str:
    return dados_bairros.fmt_int(v)


def _reais(v) -> str:
    return dd.fmt_reais_inteiro(v)


def _foto(url) -> str | None:
    return url.replace("http://", "https://", 1) if isinstance(url, str) and url else None


@st.cache_data(show_spinner="Carregando os dados da Câmara...")
def _carregar():
    desp = dd.carregar()
    censo, _ = dados_bairros.carregar_censo_bairros()
    bairros = dados_bairros.carregar_indicadores().merge(censo.drop(columns="nm_bairro"), on="cd_bairro", how="left")
    return d.carregar(), desp["credores"], bairros, dados_bairros.carregar_geojson()


def _legislatura(chave: str) -> int:
    return st.selectbox(
        "Legislatura", [19, 18], key=chave,
        format_func=lambda x: f"{x}ª ({d.LEGISLATURAS[x][0]}–{d.LEGISLATURAS[x][1]})" + (" · atual" if x == 19 else ""),
    )


def _cartao(rotulo: str, valor: str, nota: str = "") -> None:
    with st.container(border=True):
        st.markdown(f'<p class="rx-kicker">{rotulo}</p>', unsafe_allow_html=True)
        st.markdown(f"### {_md(valor)}")
        if nota:
            st.caption(_md(nota))


def _tabela(df: pd.DataFrame, nomes: dict, reais=(), inteiros=(), pct: dict | None = None,
            decimais: dict | None = None) -> None:
    """Tabela com cabeçalhos em português e números no padrão brasileiro."""
    t = df[list(nomes)].rename(columns=nomes)
    numericas = [nomes[c] for c in [*reais, *inteiros, *(pct or {}), *(decimais or {})]]
    t[numericas] = t[numericas].apply(pd.to_numeric, errors="coerce")
    st.dataframe(dados_bairros.tabela_br(t, inteiros=[nomes[c] for c in inteiros], reais=[nomes[c] for c in reais],
                                         pct={nomes[c]: k for c, k in (pct or {}).items()},
                                         decimais={nomes[c]: k for c, k in (decimais or {}).items()}),
                 hide_index=True, width="stretch")


# --- itens das listas


def _item_projeto(p: pd.Series) -> None:
    with st.container(border=True):
        topo = st.columns([5, 1])
        tipo = "Projeto de Lei Complementar" if p["sigla"] == "PLC" else "Projeto de Lei"
        cor = COR_SITUACAO[p["situacao"]]
        topo[0].markdown(f"**{tipo} nº {p['numero']}/{p['ano']}** :{cor}-badge[{p['situacao']}]")
        topo[1].markdown(f"<div style='text-align:right;opacity:.7'>{d.fmt_data(p['data_apresentacao'])}</div>",
                         unsafe_allow_html=True)
        st.markdown(_md(p["ementa"]))
        links = [f"[Ver no SAPL]({p['link_sapl']})"]
        if isinstance(p["link_norma"], str):
            links.append(f"[{p['norma']}]({p['link_norma']})")
        st.caption(f"Origem: {p['origem']} · Autoria: {p['autores'] or 'não registrada'} · " + " · ".join(links))


NOMES_TIPO = {
    "R-OSM": "Requerimento de obras e serviços", "IND": "Indicação", "PI": "Projeto de indicação",
    "R-VOT": "Requerimento de voto (aplauso, pesar e similares)",
}


def _nome_tipo(sigla: str, tipo: str) -> str:
    if sigla in NOMES_TIPO:
        return NOMES_TIPO[sigla]
    t = tipo.strip().rstrip(".")
    return "Requerimento: " + t[4:].strip().lower() if t.upper().startswith("REQ-") else t


def _item_materia(m: pd.Series) -> None:
    with st.container(border=True):
        topo = st.columns([5, 1])
        tram = " :orange-badge[Em tramitação]" if m["em_tramitacao"] else ""
        topo[0].markdown(f"**{_nome_tipo(m['sigla'], m['tipo'])} nº {m['numero']}/{m['ano']}**{tram}")
        topo[1].markdown(f"<div style='text-align:right;opacity:.7'>{d.fmt_data(m['data_apresentacao'])}</div>",
                         unsafe_allow_html=True)
        st.markdown(_md(m["ementa"]))
        st.caption(f"Autoria: {m['autores'] or 'não registrada'} · [Ver no SAPL]({m['link_sapl']})")


def _item_norma(n: pd.Series) -> None:
    with st.container(border=True):
        topo = st.columns([5, 1])
        topo[0].markdown(f"**{n['tipo']} nº {n['numero']}/{n['ano']}**")
        topo[1].markdown(f"<div style='text-align:right;opacity:.7'>{d.fmt_data(n['data'])}</div>",
                         unsafe_allow_html=True)
        st.markdown(_md(n["ementa"]))
        links = [f"[Ver no SAPL]({n['link_sapl']})"]
        if isinstance(n["link_texto"], str):
            links.insert(0, f"[Texto da norma]({n['link_texto']})")
        st.caption(" · ".join(links))


def _lista(df: pd.DataFrame, item, chave: str, dados: dict, coluna_ano: str = "ano", com_autor: bool = True,
           placeholder: str = "Buscar por ementa, número ou autor") -> None:
    """Busca, filtros de ano e de vereador, contagem e paginação."""
    filtros = st.columns([3, 1, 2] if com_autor else [3, 1])
    texto = filtros[0].text_input("Buscar", key=f"{chave}_texto", placeholder=placeholder, label_visibility="collapsed")
    anos = sorted(df[coluna_ano].dropna().astype(int).unique(), reverse=True)
    ano = filtros[1].selectbox("Ano", [None] + anos, key=f"{chave}_ano", label_visibility="collapsed",
                               format_func=lambda a: "Todos os anos" if a is None else str(a))
    pid = None
    if com_autor:
        ver = dados["vereadores"].drop_duplicates("id_parlamentar")
        ver = ver.assign(o=ver["nome_parlamentar"].map(d.normalizar)).sort_values("o")
        nomes = dict(zip(ver["id_parlamentar"], ver["nome_parlamentar"]))
        pid = filtros[2].selectbox("Vereador", [None] + list(nomes), key=f"{chave}_autor",
                                   label_visibility="collapsed",
                                   format_func=lambda i: "Todos os autores" if i is None else nomes[i])
    achados = d.filtrar(df, texto, ano, pid, coluna_ano)
    pagina_atual = st.session_state.get(f"{chave}_pagina", 1)
    pagina, paginas = d.paginar(achados, pagina_atual)
    st.caption(f"{_int(len(achados))} resultado(s)" + (f" · página {min(pagina_atual, paginas)} de {paginas}"
                                                       if paginas > 1 else ""))
    for _, r in pagina.iterrows():
        item(r)
    if paginas > 1:
        st.number_input("Página", 1, paginas, key=f"{chave}_pagina", step=1)


# --- seções


def secao_vereadores(dados: dict) -> None:
    pid = st.query_params.get("vereador")
    if pid and pid.isdigit() and int(pid) in set(dados["vereadores"]["id_parlamentar"]):
        perfil_vereador(dados, int(pid))
        return
    topo = st.columns([1.5, 2, 3])
    with topo[0]:
        leg = _legislatura("cv_leg")
    mostrar = topo[1].radio("Mostrar", ["Todos", "Titulares", "Suplentes"], horizontal=True, key="cv_mostrar")
    nome = topo[2].text_input("Buscar vereador", key="cv_busca", placeholder="Nome ou partido")
    st.caption(AVISO_QUANTIDADE)
    ver = d.vereadores_da_legislatura(dados["vereadores"], leg)
    if mostrar != "Todos":
        ver = ver[ver["titular"] == (mostrar == "Titulares")]
    if nome:
        alvo = d.normalizar(nome)
        ver = ver[(ver["nome"] + " " + ver["nome_completo"] + " " + ver["partido"].fillna("")).map(d.normalizar)
                  .str.contains(alvo, regex=False)]
        if ver.empty:
            st.caption("Nenhum vereador encontrado nesta legislatura.")
    # Uma fileira de 3 por vez: no celular as colunas se empilham, e a ordem alfabética se mantém
    # (com uma coluna por posição, o celular mostrava a 1ª coluna inteira, depois a 2ª...)
    for inicio in range(0, len(ver), 3):
        colunas = st.columns(3)
        for col, (_, v) in zip(colunas, ver.iloc[inicio:inicio + 3].iterrows()):
            with col.container(border=True, height="stretch"):
                _card_vereador(dados, v, leg)


def _metricas(itens: list[tuple[str, int, str]]) -> str:
    """Grade de números (rótulo, valor, explicação) em 3 colunas, também no celular."""
    celulas = "".join(
        f'<div><div class="rx-rot"{f' title="{html.escape(dica)}"' if dica else ""}>{html.escape(rot)}</div>'
        f'<div class="rx-val">{_int(val)}</div></div>' for rot, val, dica in itens)
    return f'<div class="rx-metricas">{celulas}</div>'


def _card_vereador(dados: dict, v: pd.Series, leg: int) -> None:
    c = d.contagem(dados["producao"], v["id_parlamentar"], leg)
    pj = d.resumo_projetos(d.projetos_do_vereador(dados["projetos"], v["id_parlamentar"], leg))
    foto = _foto(v["foto"])
    img = f'<img src="{html.escape(foto)}" alt="">' if foto else ""
    sub = (f"{v['partido'] or 'sem partido registrado'} · {'titular' if v['titular'] else 'suplente'}<br>"
           + "; ".join(d.fmt_periodo(a, b) for a, b in v["periodos"]))
    st.markdown(f'<div class="rx-vereador">{img}<div><div class="rx-nome">{html.escape(v["nome"])}</div>'
                f'<div class="rx-sub">{html.escape(sub).replace("&lt;br&gt;", "<br>")}</div></div></div>',
                unsafe_allow_html=True)
    if parou := d.sem_subsidio_desde(dados["subsidio"], v["id_parlamentar"], leg, dados["meta"]["ultimo_mes_folha"]):
        st.caption(f"⚠️ Sem subsídio da Câmara desde {d.fmt_mes(parou)}.")
    st.markdown(_metricas([
        ("Projetos de lei", c.get("Projetos de lei", 0), ""),
        ("Viraram lei", pj["Virou lei"], ""),
        ("Encerrados", sum(pj[s] for s in d.ENCERRADOS),
         "Projetos que não viraram lei e não estão mais em tramitação: arquivados, vetados, rejeitados em "
         "plenário ou retirados pelo autor."),
        ("Indicações", c.get("Indicações", 0), ""),
        ("Requerimentos", c.get("Requerimentos de obras e serviços", 0) + c.get("Outros requerimentos", 0),
         "Requerimentos de obras e serviços e demais requerimentos."),
        ("Votos e moções", c.get("Votos de aplauso, pesar e similares", 0),
         "Votos de aplauso, pesar e similares (o SAPL de João Pessoa não tem o tipo 'moção')."),
    ]), unsafe_allow_html=True)
    if ult := d.ultimo_subsidio(dados["subsidio"], v["id_parlamentar"]):
        st.caption(_md(f"Subsídio em {d.fmt_mes(ult[0])}: **{_reais(ult[1])}**"))
    if st.button("Ver perfil", key=f"perfil_{v['id_parlamentar']}_{leg}", width="stretch"):
        st.query_params["vereador"] = str(v["id_parlamentar"])
        st.rerun()


def perfil_vereador(dados: dict, pid: int) -> None:
    if st.button("← Vereadores", key="voltar"):
        del st.query_params["vereador"]
        st.rerun()
    legs = sorted(dados["vereadores"].loc[dados["vereadores"]["id_parlamentar"] == pid, "legislatura"].unique(),
                  reverse=True)
    v_leg = dados["vereadores"][dados["vereadores"]["id_parlamentar"] == pid]
    cab = st.columns([1, 5])
    if foto := _foto(v_leg["foto"].iloc[0]):
        cab[0].image(foto, width=140)
    leg = legs[0]
    with cab[1]:
        st.markdown(f"## {v_leg['nome_parlamentar'].iloc[0]}")
        st.markdown(f"{v_leg['partido_atual'].iloc[0] or 'sem partido registrado'} · {v_leg['nome_completo'].iloc[0]}")
        if len(legs) > 1:
            leg = st.radio("Legislatura", legs, horizontal=True, key="pf_leg",
                           format_func=lambda x: f"{x}ª ({d.LEGISLATURAS[x][0]}–{d.LEGISLATURAS[x][1]})")
    v = d.vereadores_da_legislatura(dados["vereadores"], leg).set_index("id_parlamentar").loc[pid]

    ult = d.ultimo_subsidio(dados["subsidio"], pid)
    total, meses = d.subsidio_na_legislatura(dados["subsidio"], pid, leg)
    c = d.contagem(dados["producao"], pid, leg)
    pj = d.projetos_do_vereador(dados["projetos"], pid, leg)
    r = d.resumo_projetos(pj)
    atuacao = sum(c.get(g, 0) for g in d.ATUACAO)
    k = st.columns(4)
    with k[0]:
        _cartao("Subsídio no último mês", _reais(ult[1]) if ult else "—",
                f"{d.fmt_mes(ult[0])} · {ult[2]} · valor bruto" if ult else "sem pagamento na folha do TCE-PB")
    with k[1]:
        _cartao("Subsídio recebido na legislatura", _reais(total),
                f"soma de {meses} mês(es) na folha do TCE-PB")
    with k[2]:
        _cartao("Atuação", _int(atuacao), "indicações, requerimentos e votos")
    with k[3]:
        _cartao("Projetos de lei", _int(len(pj)), f"{r['Virou lei']} viraram lei · {r['Em tramitação']} em tramitação")
    with st.container(border=True):
        st.markdown(f'<p class="rx-kicker">Mandato · {"titular" if v["titular"] else "suplente"}</p>',
                    unsafe_allow_html=True)
        st.markdown("  \n".join(d.fmt_periodo(a, b) for a, b in v["periodos"]))
        if parou := d.sem_subsidio_desde(dados["subsidio"], pid, leg, dados["meta"]["ultimo_mes_folha"]):
            st.caption(f"Sem subsídio da Câmara desde {d.fmt_mes(parou)}. O SAPL não registra licenças e afastamentos.")
        st.caption(f"[Página do vereador no SAPL]({v['link']})")
    st.caption("O custo do gabinete não aparece aqui: a folha do TCE-PB não informa de qual vereador é cada "
               "assessor, então qualquer valor por vereador seria uma estimativa.")

    pr = d.presenca_do_vereador(dados["presencas"], pid, leg)
    if sum(pr.values()):
        st.markdown("#### Presença nas sessões")
        k = st.columns(4)
        for col, (sit, n) in zip(k, pr.items()):
            with col:
                _cartao(sit, _int(n), "sessão(ões)")
        st.caption("Sessões ordinárias e extraordinárias desta legislatura com ata conferida, pela lista da ata "
                   "na abertura dos trabalhos (quem chega depois aparece como ausente). Detalhes na seção *Presença*.")

    vv = d.votos_do_vereador(dados["votos"], pid, leg)
    if len(vv):
        cont = vv["voto"].value_counts()
        st.markdown(f"#### Votos nas comissões ({_int(len(vv))})")
        st.caption(f"Sim: {_int(cont.get('Sim', 0))} · Não: {_int(cont.get('Não', 0))} · Abstenção: "
                   f"{_int(cont.get('Abstenção', 0))}. Votos sobre pareceres nas reuniões de comissão; o plenário vota "
                   "de forma simbólica, sem registro nominal. Abaixo, os votos contrários e as abstenções.")
        diverg = vv[vv["voto"].isin(["Não", "Abstenção"])]
        for _, r in diverg.head(20).iterrows():
            _item_voto(r)
        if diverg.empty:
            st.caption("Nenhum voto contrário ou abstenção nesta legislatura.")
        elif len(diverg) > 20:
            st.caption("Mostrando os 20 mais recentes. Todos estão na seção *Votações nas comissões*.")

    st.markdown(f"#### Projetos de lei ({len(pj)})")
    if pj.empty:
        st.caption("Nenhum projeto de lei como autor ou coautor nesta legislatura.")
    for _, p in pj.head(20).iterrows():
        _item_projeto(p)
    if len(pj) > 20:
        st.caption("Mostrando os 20 mais recentes. Todos estão na seção *Projetos de lei*, filtrando pelo vereador.")

    at = d.atuacao_do_vereador(dados["materias"], pid, leg)
    st.markdown(f"#### Atuação parlamentar (últimas 20 de {_int(len(at))})")
    for _, m in at.head(20).iterrows():
        _item_materia(m)
    if len(at) > 20:
        st.caption("Todas estão nas seções *Indicações*, *Requerimentos* e *Votos e moções*, filtrando pelo vereador.")


def secao_materias(dados: dict, grupos: list[str], chave: str, explicacao: str) -> None:
    st.caption(explicacao)
    m = dados["materias"]
    _lista(m[m["grupo"].isin(grupos)], _item_materia, chave, dados)


def secao_pedidos(dados: dict, bairros: pd.DataFrame, geo: dict) -> None:
    T = tema.atual()
    st.caption("Requerimentos de obras e serviços dos vereadores (iluminação, calçamento, limpeza, drenagem...) "
               "pelo bairro citado no texto. **Pedido não é problema confirmado:** mostra o que foi pedido à "
               "Prefeitura, e o volume depende também do estilo de cada vereador.")
    rb = dados["pedidos"]
    f = st.columns([1, 2, 2, 2])
    anos = sorted(rb["ano"].unique(), reverse=True)
    ano = f[0].selectbox("Ano", [None] + anos, key="pb_ano", format_func=lambda a: "Todos" if a is None else str(a))
    temas = list(TEMAS_PEDIDOS)
    tema_sel = f[1].selectbox("Tema", [None] + temas, key="pb_tema", format_func=lambda t: "Todos os temas" if t is None else t)
    ver = dados["vereadores"].drop_duplicates("id_parlamentar")
    ver = ver.assign(o=ver["nome_parlamentar"].map(d.normalizar)).sort_values("o")
    nomes = dict(zip(ver["id_parlamentar"], ver["nome_parlamentar"]))
    pid = f[2].selectbox("Vereador", [None] + list(nomes), key="pb_autor",
                         format_func=lambda i: "Todos os vereadores" if i is None else nomes[i])
    medida = f[3].radio("Mostrar", ["por_mil", "pedidos"], horizontal=True, key="pb_medida",
                        format_func={"por_mil": "Por mil moradores", "pedidos": "Total"}.get)
    sel = d.filtrar_pedidos(rb, ano, tema_sel, pid)
    res = d.resumo_pedidos(sel)
    pb = d.pedidos_por_bairro(sel, bairros)
    k = st.columns(3)
    with k[0]:
        _cartao("Pedidos no filtro", _int(res["pedidos"]))
    with k[1]:
        pct = 100 * res["com_bairro"] / res["pedidos"] if res["pedidos"] else 0
        _cartao("Com bairro identificado", dados_bairros.fmt_pct(pct, 1),
                f"{_int(res['sem_bairro'])} sem bairro: pedidos para a cidade toda ou que citam só a comunidade")
    with k[2]:
        _cartao("Bairros com pedidos", f"{_int((pb['pedidos'] > 0).sum())} de {len(pb)}")

    rotulo = "pedidos por mil moradores" if medida == "por_mil" else "pedidos"
    fmt = (lambda v: dados_bairros.fmt_dec(v, 1)) if medida == "por_mil" else dados_bairros.fmt_int
    aj = dados_bairros.ajuste_mapa(dados_bairros.eh_celular(st.context.headers.get("User-Agent")), 560, 11.4)
    zmax = float(pb[medida].quantile(0.95)) or 1.0  # NaN (bairro com poucos moradores) fica sem cor
    def taxa(v):
        return f"{dados_bairros.fmt_dec(v, 1)} por mil moradores" if pd.notna(v) else "poucos moradores, sem taxa"

    hover = [f"<b>{r.nm_bairro}</b><br>{_int(r.pedidos)} pedidos · {taxa(r.por_mil)}<br>Tema mais pedido: "
             f"{r.tema_principal if isinstance(r.tema_principal, str) else '—'}" for r in pb.itertuples()]
    fig = go.Figure(go.Choroplethmap(
        geojson=geo, featureidkey="properties.cd_bairro", locations=pb["cd_bairro"], z=pb[medida],
        zmin=0, zmax=zmax, colorscale=tema.escala(T), marker_line_color=T["superficie"], marker_line_width=1,
        hovertext=hover, hovertemplate="%{hovertext}<extra></extra>",
        colorbar=tema.barra_de_cor(aj, T, 0, zmax, fmt, rotulo),
    ))
    st.plotly_chart(tema.layout_mapa(fig, T, aj, dict(lat=-7.147, lon=-34.875)), config={"displayModeBar": False})
    st.caption(tema.texto("Quanto mais escuro, mais pedidos. A escala satura no percentil 95 para que poucos bairros "
                          "não apaguem os demais; o valor exato aparece ao passar o mouse.", T))

    st.markdown("#### Bairros")
    tab = pb.merge(bairros[["cd_bairro", "pct_esgoto_rede", "renda_mediana"]], on="cd_bairro", how="left")
    tab = tab.sort_values([medida, "pedidos"], ascending=False, na_position="last")
    _tabela(tab, {"nm_bairro": "Bairro", "pedidos": "Pedidos", "por_mil": "Por mil moradores",
                  "tema_principal": "Tema mais pedido", "pct_esgoto_rede": "Esgoto na rede (%)",
                  "renda_mediana": "Renda mediana"},
            inteiros=["pedidos"], reais=["renda_mediana"], pct={"pct_esgoto_rede": 1}, decimais={"por_mil": 1})
    pequenos = bairros.loc[bairros["pop_2022"] < d.POP_MINIMA_TAXA, "nm_bairro"].sort_values()
    st.caption(f"Sem taxa por mil moradores nos bairros com menos de {_int(d.POP_MINIMA_TAXA)} moradores no Censo 2022 "
               f"({', '.join(pequenos)}): com tão pouca gente, a taxa não diz nada. O total aparece normalmente.")

    st.markdown("#### Pedidos de um bairro")
    ordem = tab[tab["pedidos"] > 0].sort_values("nm_bairro", key=lambda c: c.map(d.normalizar))
    if ordem.empty:
        st.caption("Nenhum pedido com bairro identificado neste filtro.")
        return
    cd = st.selectbox("Bairro", list(ordem["cd_bairro"]), key="pb_bairro",
                      format_func=dict(zip(ordem["cd_bairro"], ordem["nm_bairro"])).get)
    ids = set(sel.loc[sel["cd_bairro"] == cd, "id_materia"])
    m = dados["materias"]
    _lista(m[m["id_materia"].isin(ids)], _item_materia, "pb_lista", dados)


COR_CONFERENCIA = {
    "CNPJ confere": "green", "Mesma entidade (matriz/filial)": "green", "Nome confere": "blue",
    "A conferir": "orange", "CNPJ diferente": "red",
}


def _valor_emenda(e) -> str:
    if pd.notna(e["valor"]):
        return _reais(e["valor"])
    if isinstance(e.get("valor_no_texto"), str):
        return f"valor ilegível no original ({e['valor_no_texto']})"
    return "valor não lido"


def _item_emenda(e: pd.Series, empenhos: pd.DataFrame) -> None:
    with st.container(border=True):
        topo = st.columns([5, 2])
        cor = "green" if e["situacao"] == "Empenho encontrado" else "gray"
        tipo = "Emenda impositiva corrigida" if e["sigla"] == "EI-CO" else "Emenda impositiva"
        topo[0].markdown(f"**{tipo} nº {e['numero']}/{e['ano']}** :{cor}-badge[{e['situacao']}]")
        topo[1].markdown(f"<div style='text-align:right'><b>{_valor_emenda(e)}</b></div>",
                         unsafe_allow_html=True)
        st.markdown(_md(e["meta"] if isinstance(e["meta"], str) else e["ementa"]))
        dot = " · ".join(([e["unidade_orcamentaria"]] if isinstance(e["unidade_orcamentaria"], str) else [])
                         + ([f"natureza {e['natureza_despesa']}"] if isinstance(e["natureza_despesa"], str) else []))
        cnpj = e["cnpj_beneficiario"]
        cnpj = f" · CNPJ {cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}" if isinstance(cnpj, str) else ""
        links = [f"[Ver no SAPL]({e['link_sapl']})"] + ([f"[Texto da emenda]({e['link_texto']})"] if isinstance(e["link_texto"], str) else [])
        st.caption(_md(f"Autoria: {e['autores']} · {dot}{cnpj} · " + " · ".join(links)))
        if e["empenhos"]:
            conf = e["conferencia"]
            st.markdown(_md(f"Empenhado: **{_reais(e['empenhado'])}** · pago: **{_reais(e['pago'])}** · "
                            f"{e['empenhos']} empenho(s) · :{COR_CONFERENCIA.get(conf, 'gray')}-badge[{conf}]"))
            with st.expander("Empenhos que citam esta emenda"):
                emp = empenhos[empenhos["id_materia"] == e["id_materia"]]
                for r in emp.itertuples():
                    credor = r.nome_credor or "Pessoa física (nome não exibido)"
                    st.markdown(_md(f"**{d.fmt_data(_iso(r.data_empenho))}** · {r.unidade_gestora} · empenho "
                                    f"{r.numero_empenho} · {credor} · empenhado {_reais(r.empenhado)}, pago "
                                    f"{_reais(r.pago)} · :{COR_CONFERENCIA.get(r.conferencia, 'gray')}-badge[{r.conferencia}]"))
                    if isinstance(r.historico, str):
                        st.caption(_md(r.historico[:400]))


def _iso(data_br: str) -> str:
    """'31/08/2026' -> '2026-08-31' (formato do TCE-PB para o formato das outras datas)."""
    return f"{data_br[6:10]}-{data_br[3:5]}-{data_br[:2]}" if isinstance(data_br, str) and len(data_br) == 10 else ""


def secao_emendas(dados: dict) -> None:
    em, emp, meta = dados["emendas"], dados["emendas_empenhos"], dados["meta_emendas"]
    ult = d.fmt_data(meta["ultima_data_de_empenho"]) if meta.get("ultima_data_de_empenho") else "—"
    st.caption("Emendas impositivas são emendas dos vereadores ao orçamento que destinam recursos a entidades e "
               "projetos; o Executivo é obrigado a executá-las, salvo impedimento técnico. O valor e o beneficiário "
               "vêm do texto original de cada emenda; a execução, dos empenhos do TCE-PB que citam o número da emenda "
               f"(empenhos até {ult}).")
    with st.expander("Como ler a execução e a conferência"):
        st.markdown(
            "- **Empenho encontrado:** há empenho do TCE-PB citando o número da emenda.\n"
            "- **Sem empenho encontrado** não quer dizer *não executada*: o empenho pode não citar o número, ou "
            "ainda não ter saído. Emenda não executada também não é irregularidade.\n"
            "- **Conferência** do beneficiário: *CNPJ confere* e *mesma entidade* comparam o CNPJ da emenda com o de "
            "quem recebeu; *nome confere* compara os nomes quando a emenda não traz CNPJ; *a conferir* é quando não "
            "há como comparar (por exemplo, um fornecedor comprando equipamento para a entidade); *CNPJ diferente* "
            "pede atenção, e às vezes é erro de digitação na própria emenda.\n"
            f"- {meta['emendas'] - meta['com_valor'] - meta['valor_mal_digitado']} emendas são documentos "
            "digitalizados (imagem), sem texto, e "
            f"{meta['valor_mal_digitado']} trazem o valor mal digitado no original (por exemplo, \"30.0000,00\", "
            "que pode ser 30 mil ou 300 mil): nesses casos o valor fica em branco, sem estimativa."
        )
    r = d.resumo_emendas(em)
    k = st.columns(4)
    with k[0]:
        _cartao("Emendas", _int(r["emendas"]), f"de {', '.join(map(str, sorted(em['ano'].unique())))} ao orçamento do ano seguinte")
    with k[1]:
        _cartao("Valor das emendas", _reais(r["valor"]), f"{r['sem_valor']} sem valor lido")
    with k[2]:
        _cartao("Com empenho encontrado", _int(r["com_empenho"]), f"de {_int(r['emendas'])}")
    with k[3]:
        _cartao("Empenhado / pago", _reais(r["empenhado"]), f"pago: {_reais(r['pago'])}")

    st.markdown("#### Por vereador")
    st.caption("Em ordem alfabética. Valor é a soma das emendas com valor lido. A emenda corrigida (EI-CO) entra "
               "na soma; o SAPL não indica qual emenda ela corrige, então a soma pode passar da cota de R$ 1.635.759,34.")
    _tabela(d.emendas_por_vereador(em, dados["vereadores"]),
            {"nome_parlamentar": "Vereador", "emendas": "Emendas", "valor": "Valor das emendas",
             "com_empenho": "Com empenho encontrado", "empenhado": "Empenhado", "pago": "Pago"},
            inteiros=["emendas", "com_empenho"], reais=["valor", "empenhado", "pago"])

    st.markdown("#### Emendas")
    f = st.columns([3, 2, 2, 2])
    texto = f[0].text_input("Buscar", key="em_texto", placeholder="Buscar por beneficiário, número ou texto",
                            label_visibility="collapsed")
    ver = dados["vereadores"].drop_duplicates("id_parlamentar")
    ids = {int(i) for v in em["autores_ids"].dropna() for i in v.split(";") if i}
    ver = ver[ver["id_parlamentar"].isin(ids)]
    ver = ver.assign(o=ver["nome_parlamentar"].map(d.normalizar)).sort_values("o")
    nomes = dict(zip(ver["id_parlamentar"], ver["nome_parlamentar"]))
    pid = f[1].selectbox("Vereador", [None] + list(nomes), key="em_autor", label_visibility="collapsed",
                         format_func=lambda i: "Todos os vereadores" if i is None else nomes[i])
    sit = f[2].selectbox("Situação", [None] + d.SITUACOES_EMENDA, key="em_sit", label_visibility="collapsed",
                         format_func=lambda x: "Toda situação" if x is None else x)
    conf = f[3].selectbox("Conferência", [None] + list(COR_CONFERENCIA), key="em_conf", label_visibility="collapsed",
                          format_func=lambda x: "Toda conferência" if x is None else x)
    achados = d.filtrar_emendas(em, texto, pid, sit, conf)
    pagina, paginas = d.paginar(achados, st.session_state.get("em_pagina", 1))
    st.caption(f"{_int(len(achados))} emenda(s)" + (f" · página {min(st.session_state.get('em_pagina', 1), paginas)} de {paginas}"
                                                    if paginas > 1 else ""))
    for _, e in pagina.iterrows():
        _item_emenda(e, emp)
    if paginas > 1:
        st.number_input("Página", 1, paginas, key="em_pagina", step=1)


def secao_normas(dados: dict, tipo: str, chave: str, explicacao: str) -> None:
    st.caption(explicacao)
    n = dados["normas"]
    _lista(n[n["tipo"] == tipo], _item_norma, chave, dados, com_autor=False, placeholder="Buscar por ementa ou número")


COR_VOTO = {"Sim": "green", "Não": "red", "Abstenção": "orange", "Não Votou": "gray"}
COR_RESULTADO = {"Aprovado": "green", "Rejeitado": "red", "Retirado": "gray"}


def _titulo_materia(r) -> str:
    if pd.notna(r["sigla"]):
        return f"{_nome_tipo(r['sigla'], r['tipo'])} nº {r['numero']}/{r['ano']}"
    return r["materia"].replace(" de 20", "/20") if isinstance(r["materia"], str) else "Matéria"


def _obs(texto) -> str | None:
    """Observação da ordem do dia sem os asteriscos que o Markdown leria como lista ou negrito."""
    return " ".join(texto.replace("*", " ").split()) if isinstance(texto, str) else None


def _item_voto(r: pd.Series) -> None:
    with st.container(border=True):
        topo = st.columns([5, 2])
        topo[0].markdown(f"**{_titulo_materia(r)}** :{COR_VOTO.get(r['voto'], 'gray')}-badge[{r['voto']}]")
        topo[1].markdown(f"<div style='text-align:right;opacity:.7'>{d.fmt_data(r['data'])} · {r['sigla_comissao']}</div>",
                         unsafe_allow_html=True)
        if isinstance(r["ementa"], str):
            st.markdown(_md(r["ementa"]))
        extra = [x for x in [_obs(r["observacao"]), f"resultado: {r['resultado']}" if isinstance(r["resultado"], str)
                             else None] if isinstance(x, str)]
        link = f" · [Ver no SAPL]({r['link_sapl']})" if isinstance(r["link_sapl"], str) else ""
        st.caption(_md(" · ".join(extra)) + link)


def _item_votacao(r: pd.Series) -> None:
    with st.container(border=True):
        topo = st.columns([5, 2])
        res = f" :{COR_RESULTADO.get(r['resultado'], 'gray')}-badge[{r['resultado']}]" if isinstance(r["resultado"], str) else ""
        topo[0].markdown(f"**{_titulo_materia(r)}**{res}")
        topo[1].markdown(f"<div style='text-align:right;opacity:.7'>{d.fmt_data(r['data'])} · {r['sigla_comissao']}</div>",
                         unsafe_allow_html=True)
        if isinstance(r["ementa"], str):
            st.markdown(_md(r["ementa"]))
        linhas = [f"**{rot}** ({len(r[c])}): {', '.join(r[c])}" for rot, c in
                  (("Sim", "sim"), ("Não", "nao"), ("Abstenção", "abstencao"), ("Não votou", "nao_votou")) if r[c]]
        st.markdown("  \n".join(linhas))
        link = f"[Ver no SAPL]({r['link_sapl']})" if isinstance(r["link_sapl"], str) else ""
        st.caption(_md(" · ".join(x for x in [r["comissao"], _obs(r["observacao"]), link] if isinstance(x, str) and x)))


def secao_presenca(dados: dict) -> None:
    meta = dados["meta_sessoes"]
    st.caption("Presença nas sessões ordinárias e extraordinárias, pela lista de presentes e ausentes da ata "
               "oficial, na abertura dos trabalhos: quem chega depois aparece como ausente. Só entram as atas "
               "conferidas (todos os nomes reconhecidos, cada vereador uma vez e o total igual ao número de cadeiras).")
    with st.expander("Como ler"):
        st.markdown(
            "- **Presente (virtual):** a ata lista o vereador entre os presentes de forma virtual (remota). "
            "Essa lista aparece nas atas de 2021 a 2024.\n"
            "- **Ausente com justificativa:** a ata registra a ausência como justificada.\n"
            "- Vereador licenciado não aparece na ata; aparece o suplente em exercício.\n"
            "- A lista é a do início da sessão. O registro de presença do SAPL confirma 97% dos presentes nas atas "
            "e inclui 6% dos ausentes, que chegaram depois.\n"
            "- Presença não mede trabalho: o vereador pode estar em comissão, audiência ou missão oficial.")
    k = st.columns(3)
    with k[0]:
        _cartao("Atas conferidas", _int(meta["atas_conferidas"]), f"de {_int(meta['atas_lidas'])} atas lidas desde 2021")
    with k[1]:
        _cartao("Presenças registradas", _int(meta["presencas"]["Presente"] + meta["presencas"]["Presente (virtual)"]),
                f"{_int(meta['presencas']['Presente (virtual)'])} de forma virtual")
    with k[2]:
        _cartao("Ausências", _int(meta["presencas"]["Ausente com justificativa"] + meta["presencas"]["Ausente"]),
                f"{_int(meta['presencas']['Ausente com justificativa'])} com justificativa")
    f = st.columns([1.5, 1, 3])
    with f[0]:
        leg = _legislatura("pr_leg")
    ini, fim = d.LEGISLATURAS[leg]
    anos = [a for a in range(fim, ini - 1, -1) if a <= int(meta["gerado_em"][:4])]
    ano = f[1].selectbox("Ano", [None] + anos, key="pr_ano", format_func=lambda a: "Todos" if a is None else str(a))
    t = d.presenca_por_vereador(dados["presencas"], dados["vereadores"], leg, ano)
    st.caption("Em ordem alfabética. Sessões: atas conferidas em que o vereador aparece (titular ou suplente em "
               "exercício). % presente inclui a presença virtual.")
    _tabela(t, {"nome_parlamentar": "Vereador", "sessoes": "Sessões", "Presente": "Presente",
                "Presente (virtual)": "Presente (virtual)", "Ausente com justificativa": "Ausente com justificativa",
                "Ausente": "Ausente", "pct_presente": "% presente"},
            inteiros=["sessoes", "Presente", "Presente (virtual)", "Ausente com justificativa", "Ausente"],
            pct={"pct_presente": 0})
    atas = dados["atas"]
    nao = atas[~atas["conferida"] & atas["legislatura"].eq(leg)]
    with st.expander(f"Atas não conferidas nesta legislatura ({len(nao)})"):
        st.caption("Ficam fora da contagem. Em geral, a própria ata lista um vereador a mais ou a menos que o número "
                   "de cadeiras, ou não tem a lista no formato padrão (posse, eleição da Mesa).")
        for _, r in nao.iterrows():
            st.markdown(f"- {r['numero']}ª {r['tipo'].lower()}, {d.fmt_data(r['data'])}: {r['motivo']} · "
                        f"[ata]({r['link_ata']})")


def secao_votacoes(dados: dict) -> None:
    st.caption("Votos nominais registrados no SAPL nas reuniões das comissões permanentes. O voto é sobre o parecer "
               "do relator, que pode ser favorável ou contrário ao projeto; o resultado é o registrado no SAPL para o "
               "item na reunião. O plenário vota de forma simbólica: o SAPL não guarda o voto de "
               "cada vereador ali.")
    vt = dados["votacoes"]
    siglas = dict(zip(vt["sigla_comissao"], vt["comissao"]))
    f = st.columns([3, 2, 1, 2])
    texto = f[0].text_input("Buscar", key="vc_texto", placeholder="Buscar por matéria, ementa ou relator",
                            label_visibility="collapsed")
    com = f[1].selectbox("Comissão", [None] + sorted(siglas), key="vc_com", label_visibility="collapsed",
                         format_func=lambda c: "Todas as comissões" if c is None else f"{c} – {siglas[c]}")
    anos = sorted(vt["data"].str[:4].astype(int).unique(), reverse=True)
    ano = f[2].selectbox("Ano", [None] + anos, key="vc_ano", label_visibility="collapsed",
                         format_func=lambda a: "Todos os anos" if a is None else str(a))
    ver = dados["vereadores"].drop_duplicates("id_parlamentar")
    ids = set().union(*vt["ids"])
    ver = ver[ver["id_parlamentar"].isin(ids)]
    nomes = dict(zip(ver["id_parlamentar"], ver["nome_parlamentar"]))
    pid = f[3].selectbox("Vereador", [None] + sorted(nomes, key=lambda i: d.normalizar(nomes[i])), key="vc_ver",
                         label_visibility="collapsed", format_func=lambda i: "Todos os vereadores" if i is None else nomes[i])
    so = st.checkbox("Só votações com voto contrário ou abstenção", key="vc_div")
    achados = d.filtrar_votacoes(vt, texto, com, ano, pid, so)
    pagina_atual = st.session_state.get("vc_pagina", 1)
    pagina, paginas = d.paginar(achados, pagina_atual)
    st.caption(f"{_int(len(achados))} votação(ões)" + (f" · página {min(pagina_atual, paginas)} de {paginas}"
                                                       if paginas > 1 else ""))
    for _, r in pagina.iterrows():
        _item_votacao(r)
    if paginas > 1:
        st.number_input("Página", 1, paginas, key="vc_pagina", step=1)


def secao_sessoes(dados: dict) -> None:
    st.caption("Sessões plenárias, audiências e reuniões de comissão cadastradas no SAPL, com a pauta e a ata "
               "oficial quando publicadas. As atas existem para praticamente todas as sessões; as pautas de "
               "2025 e 2026 quase nunca foram publicadas no SAPL.")
    st.caption(f"As sessões são transmitidas no [canal oficial da Câmara no YouTube]({d.CANAL_CAMARA}). O link do "
               "vídeo de cada sessão aparece quando está cadastrado no SAPL.")
    videos = dict(zip(dados["video"]["id_sessao"], dados["video"]["url_video"]))
    # a coleta das atas pode ser mais nova que sessoes.csv: usa o link da ata lida quando a lista não tem
    atas = dict(zip(dados["atas"]["id_sessao"], dados["atas"]["link_ata"]))
    s = dados["sessoes"]
    f = st.columns([2, 1])
    tipos = sorted(s["tipo"].dropna().unique())
    tipo = f[0].selectbox("Tipo", [None] + tipos, key="ss_tipo", label_visibility="collapsed",
                          format_func=lambda t: "Todos os tipos" if t is None else t)
    anos = sorted(s["data"].str[:4].astype(int).unique(), reverse=True)
    ano = f[1].selectbox("Ano", anos, key="ss_ano", label_visibility="collapsed")
    s = s[s["data"].str.startswith(str(ano))]
    if tipo:
        s = s[s["tipo"] == tipo]
    pagina, paginas = d.paginar(s, st.session_state.get("ss_pagina", 1))
    st.caption(f"{_int(len(s))} sessão(ões)")
    for _, r in pagina.iterrows():
        with st.container(border=True):
            cols = st.columns([4, 2])
            cols[0].markdown(f"**{r['numero']}ª {r['tipo']}** · {d.fmt_data(r['data'])}")
            links = [f"[Pauta]({r['link_pauta']})" if isinstance(r["link_pauta"], str) else "pauta não publicada",
                     f"[Ata]({r['link_ata']})" if isinstance(r["link_ata"], str) else
                     f"[Ata]({atas[r['id_sessao']]})" if r["id_sessao"] in atas else "ata não publicada",
                     f"[SAPL]({r['link_sapl']})"] + ([f"[Vídeo]({videos[r['id_sessao']]})"]
                                                     if r["id_sessao"] in videos else [])
            cols[1].markdown(" · ".join(links))
            if pres := d.presenca_da_sessao(dados["presencas"], dados["vereadores"], r["id_sessao"]):
                with st.expander("Presença na ata (abertura dos trabalhos)"):
                    st.markdown("  \n".join(f"**{sit}** ({len(n)}): {', '.join(n)}" for sit, n in pres.items()))
    if paginas > 1:
        st.number_input("Página", 1, paginas, key="ss_pagina", step=1)


def secao_servidores(dados: dict) -> None:
    folha = dados["folha"]
    meses = sorted(folha["ano_mes"].unique(), reverse=True)
    mes = st.columns([1, 4])[0].selectbox("Mês", meses, format_func=d.fmt_mes, key="sv_mes")
    tab = d.folha_do_mes(folha, mes)
    k = st.columns(3)
    with k[0]:
        _cartao("Pessoas na folha", _int(tab["pessoas"].sum()), f"em {d.fmt_mes(mes)}")
    with k[1]:
        _cartao("Total bruto do mês", _reais(tab["total"].sum()), "inclui 13º e férias quando pagos no mês")
    with k[2]:
        gab = tab[tab["grupo_cargo"] == "Gabinetes dos vereadores"]
        _cartao("Cargos de gabinete", _int(gab["pessoas"].sum()), f"{_reais(gab['total'].sum())} no mês")
    st.caption("Uma linha por cargo, com o número de pessoas e o total bruto pago no mês, conforme a folha "
               "publicada pelo TCE-PB. Os nomes dos servidores não são mostrados. A folha não informa de qual "
               "gabinete é cada assessor.")
    _tabela(tab, {"cargo": "Cargo", "vinculo": "Vínculo", "grupo_cargo": "Grupo", "pessoas": "Pessoas",
                  "total": "Total bruto"}, reais=["total"], inteiros=["pessoas"])


def secao_despesas(dados: dict, credores: pd.DataFrame) -> None:
    desp = dados["despesas"]
    anos = sorted(desp["ano"].unique(), reverse=True)
    ano = st.columns([1, 4])[0].selectbox("Ano", anos, key="dp_ano")
    tab = d.despesas_do_ano(desp, ano)
    k = st.columns(2)
    with k[0]:
        _cartao("Empenhado", _reais(tab["empenhado"].sum()), f"{ano}, valores da época")
    with k[1]:
        _cartao("Pago", _reais(tab["pago"].sum()), f"{_int(tab['empenhos'].sum())} empenhos")
    st.markdown("#### Para onde vai o dinheiro da Câmara")
    _tabela(tab, {"elemento_despesa": "Tipo de despesa (elemento)", "empenhado": "Empenhado", "pago": "Pago",
                  "pct": "% do empenhado"}, reais=["empenhado", "pago"], pct={"pct": 1})
    st.markdown("#### Maiores fornecedores")
    forn = d.fornecedores_da_camara(credores, ano)
    if forn.empty:
        st.caption("Nenhum fornecedor (pessoa jurídica) no ano.")
    else:
        _tabela(forn, {"nome_credor": "Fornecedor", "cnpj_formatado": "CNPJ", "empenhado": "Empenhado", "pago": "Pago"},
                reais=["empenhado", "pago"])
    st.caption("Empenhos da Câmara e do fundo da Câmara (FEJP) declarados ao TCE-PB. Só empresas aparecem com "
               "nome; pessoas físicas não. Mais detalhes na página *Para onde vai o dinheiro*.")


def secao_visao_geral(dados: dict) -> None:
    proj, mat, meta = dados["projetos"], dados["materias"], dados["meta"]
    st.caption(f"A produção da Câmara como um todo, de {meta['anos'][0]} a {meta['anos'][-1]} (o ano corrente está em "
               "andamento). Quantidade não mede trabalho: um requerimento de obra costuma ser um pedido curto e "
               "padronizado; um projeto de lei passa por comissões e plenário.")
    orig = d.projetos_por_origem(proj)
    por = orig.set_index("origem")
    k = st.columns(3)
    for col, o in zip(k, d.ORIGENS):
        if o in por.index:
            r = por.loc[o]
            with col:
                _cartao(f"Projetos de lei · {o.lower()}", _int(r["projetos"]),
                        f"{_int(r['viraram_lei'])} viraram lei ({dd.fmt_pct(r['pct_lei'])}); mediana de "
                        f"{_int(r['mediana_dias'])} dias até a lei")

    st.markdown("#### Projetos de lei por origem")
    _tabela(orig, {"origem": "Origem", "projetos": "Projetos", "viraram_lei": "Viraram lei", "pct_lei": "% que virou lei",
                   "em_tramitacao": "Em tramitação", "mediana_dias": "Mediana de dias até a lei"},
            inteiros=["projetos", "viraram_lei", "em_tramitacao", "mediana_dias"], pct={"pct_lei": 0})
    st.caption("Dias até a lei: da apresentação do projeto à data da norma, só dos que viraram lei. A origem é o "
               "autor registrado no SAPL; o ano corrente ainda tem projetos em tramitação.")

    st.markdown("#### Temas dos projetos de lei")
    tem = d.projetos_por_tema(proj, TEMAS_PROJETOS)
    _tabela(tem, {"tema": "Tema", "projetos": "Projetos", "pct": "% dos projetos", "viraram_lei": "Viraram lei",
                  "de_vereadores": "De vereadores"},
            inteiros=["projetos", "viraram_lei", "de_vereadores"], pct={"pct": 1})
    leis_ver = proj[(proj["origem"] == "Parlamentar") & (proj["situacao"] == "Virou lei")]
    simbolicas = leis_ver["tema"].isin(["Datas comemorativas", "Denominações", "Utilidade pública",
                                        "Patrimônio cultural"])
    if len(leis_ver):
        st.caption(
            f"Das {_int(len(leis_ver))} leis de autoria de vereadores, {_int(simbolicas.sum())} "
            f"({dd.fmt_pct(100 * simbolicas.mean())}) são datas comemorativas, denominações, utilidade pública ou "
            "patrimônio cultural. O tema sai da ementa, só para essas categorias claras e para orçamento; o resto fica "
            "em *Demais*. O SAPL não classifica as matérias por tema. Numa amostra de 60 projetos conferida à mão, 59 "
            "estavam com o tema certo.")

    st.markdown("#### Matérias por tipo e ano")
    vol = d.volume_por_ano(mat, proj)
    cols = {"grupo": "Tipo"} | {c: str(c) for c in vol.columns}
    _tabela(vol.reset_index().rename(columns=lambda c: c), cols, inteiros=list(vol.columns))
    st.caption("Cada matéria conta uma vez, pelo ano de apresentação. Os requerimentos de obras e serviços são a "
               "maior parte: em geral, pedidos curtos e padronizados à Prefeitura.")


def secao_licitacoes(dados: dict) -> None:
    li = dados["licitacoes"]
    st.caption("Licitações da Câmara (inclusive dispensas e inexigibilidades) declaradas ao TCE-PB, com os "
               "vencedores e o valor que ofereceram. O arquivo do TCE-PB traz só as propostas vencedoras, não todos "
               "os participantes, então não dá para ver quantas empresas concorreram. O valor ofertado não é o "
               "valor contratado nem o pago.")
    f = st.columns([3, 1, 2])
    texto = f[0].text_input("Buscar", key="lc_texto", placeholder="Buscar por objeto, empresa ou número",
                            label_visibility="collapsed")
    anos = sorted(li["ano"].unique(), reverse=True)
    ano = f[1].selectbox("Ano", [None] + anos, key="lc_ano", label_visibility="collapsed",
                         format_func=lambda a: "Todos os anos" if a is None else str(a))
    mods = list(li["modalidade"].value_counts().index)
    mod = f[2].selectbox("Modalidade", [None] + mods, key="lc_mod", label_visibility="collapsed",
                         format_func=lambda m: "Todas as modalidades" if m is None else m)
    sel = d.licitacoes_agrupadas(d.filtrar_licitacoes(li, texto, ano, mod))
    k = st.columns(3)
    with k[0]:
        _cartao("Licitações", _int(len(sel)), "no filtro")
    with k[1]:
        _cartao("Valor ofertado pelos vencedores", _reais(sel["valor"].sum()), "soma das propostas vencedoras")
    with k[2]:
        dispensas = sel["modalidade"].isin(["Dispensa", "Inexigibilidade"])
        _cartao("Dispensas e inexigibilidades", _int(dispensas.sum()),
                f"{dd.fmt_pct(100 * dispensas.mean()) if len(sel) else '0%'} das licitações no filtro")
    pagina_atual = st.session_state.get("lc_pagina", 1)
    pagina, paginas = d.paginar(sel, pagina_atual)
    st.caption(f"{_int(len(sel))} licitação(ões)" + (f" · página {min(pagina_atual, paginas)} de {paginas}"
                                                     if paginas > 1 else ""))
    for _, r in pagina.iterrows():
        with st.container(border=True):
            topo = st.columns([5, 2])
            lei = f" ({r['lei']})" if isinstance(r["lei"], str) else ""
            topo[0].markdown(f"**{r['modalidade']} nº {r['numero']}**  \n"
                             f"<span style='opacity:.7;font-size:.85rem'>{html.escape(lei.strip(' ()'))}</span>",
                             unsafe_allow_html=True)
            topo[1].markdown(f"<div style='text-align:right'><b>{_reais(r['valor'])}</b><br><span style='opacity:.7'>"
                             f"{d.fmt_data(r['data_homologacao']) if isinstance(r['data_homologacao'], str) else ''}"
                             "</span></div>", unsafe_allow_html=True)
            st.markdown(_md(r["objeto"]))
            venc = "  \n".join(f"{_md(v['vencedor'])} · {v['documento']} · {_reais(v['valor_ofertado'])}"
                               for v in r["vencedores"])
            st.caption(("Vencedor: " if len(r["vencedores"]) == 1 else "Vencedores:  \n") + venc
                       + f"  \nProtocolo no TCE-PB: {r['protocolo_tce']}")
    if paginas > 1:
        st.number_input("Página", 1, paginas, key="lc_pagina", step=1)
    st.caption("Vencedor pessoa física aparece sem nome e com o CPF mascarado; o CPF que vem no nome de MEI também é "
               "mascarado. A análise de empresas e grupos econômicos que vencem licitações da Câmara e da Prefeitura "
               "está prevista no repositório (issue #57).")


def secao_diarias(dados: dict) -> None:
    di = dados["diarias"]
    st.caption("Diárias pagas pela Câmara para viagens a serviço. Como quem recebe são pessoas físicas "
               "(vereadores e servidores), só os totais são mostrados.")
    anual = di.groupby("ano")[["empenhado", "pago", "empenhos"]].sum().sort_index(ascending=False).reset_index()
    _tabela(anual.assign(ano=anual["ano"].astype(str)),
            {"ano": "Ano", "empenhado": "Empenhado", "pago": "Pago", "empenhos": "Empenhos"},
            reais=["empenhado", "pago"], inteiros=["empenhos"])
    ano = st.columns([1, 4])[0].selectbox("Ver os meses de", list(anual["ano"]), key="di_ano")
    mensal = di[di["ano"] == ano].assign(mes=lambda x: x["mes"].map(lambda m: f"{m:02d}/{ano}"))
    _tabela(mensal, {"mes": "Mês", "empenhado": "Empenhado", "pago": "Pago", "empenhos": "Empenhos"},
            reais=["empenhado", "pago"], inteiros=["empenhos"])


def secao_contas(dados: dict) -> None:
    T = tema.atual()
    rgf = dados["rgf"]
    st.caption("Indicadores fiscais da Câmara declarados ao Tesouro Nacional (SICONFI), no Relatório de Gestão "
               "Fiscal (RGF), publicado a cada quadrimestre.")
    with st.expander("O que é prestação de contas?"):
        st.markdown(
            "A Lei de Responsabilidade Fiscal limita o quanto cada Poder pode gastar com pessoal, em relação à "
            "**Receita Corrente Líquida (RCL)** do município (a receita do ano, descontadas as transferências "
            "obrigatórias). Para a Câmara, o limite máximo é **6% da RCL** (art. 20, III, a). Ao passar de 90% "
            "do limite (5,4%), o Tribunal de Contas emite um alerta; acima de 95% (5,7%, limite prudencial), a "
            "Câmara fica proibida de criar cargos e dar aumentos. A despesa é a dos últimos 12 meses."
        )
    u = rgf.iloc[-1]
    sit = d.situacao_rgf(u["pct_rcl"], u["limite_alerta_pct"], u["limite_prudencial_pct"], u["limite_maximo_pct"])
    cor = T["verde"] if sit == "Dentro do limite" else T["vermelho"]
    with st.container(border=True):
        st.markdown(f"**Despesa com pessoal (Lei de Responsabilidade Fiscal)** · RGF {int(u['quadrimestre'])}º "
                    f"quadrimestre de {int(u['ano'])}")
        k = st.columns(3)
        k[0].metric("Gasto com pessoal (12 meses)", _reais(u["despesa_pessoal"]))
        k[1].metric("% da Receita Corrente Líquida", dados_bairros.fmt_pct(u["pct_rcl"], 2))
        k[2].markdown(f"<p style='opacity:.7;margin-bottom:.2rem'>Situação</p>"
                      f"<p style='color:{cor};font-weight:600;font-size:1.2rem'>{sit}</p>", unsafe_allow_html=True)
        st.markdown(_barra_rgf(u, T), unsafe_allow_html=True)
        st.caption(_md(f"Marcas: limite de alerta ({dados_bairros.fmt_pct(u['limite_alerta_pct'], 1)}) e prudencial "
                       f"({dados_bairros.fmt_pct(u['limite_prudencial_pct'], 1)}). RCL ajustada: {_reais(u['rcl_ajustada'])}."))
    st.markdown("**Histórico (% da RCL, último quadrimestre publicado de cada ano)**")
    hist = d.rgf_ultimo_por_ano(rgf)
    linhas = "".join(
        f"<div style='display:flex;align-items:center;gap:.8rem;margin:.25rem 0'>"
        f"<span style='width:7rem'>{int(r['ano'])} ({int(r['quadrimestre'])}º q.)</span>"
        f"<div style='flex:1;background:{T['grade']};border-radius:4px;height:.6rem'>"
        f"<div style='width:{100 * r['pct_rcl'] / r['limite_maximo_pct']:.1f}%;background:{T['verde']};"
        f"height:.6rem;border-radius:4px'></div></div>"
        f"<span style='width:4rem;text-align:right'>{dados_bairros.fmt_pct(r['pct_rcl'], 2)}</span></div>"
        for _, r in hist.iterrows()
    )
    st.markdown(linhas, unsafe_allow_html=True)
    st.caption("Barra cheia = limite máximo de 6%. Fonte: SICONFI, RGF Anexo 01 do Poder Legislativo de João Pessoa.")


def _barra_rgf(u: pd.Series, T: dict) -> str:
    maximo = u["limite_maximo_pct"]

    def pos(x):
        return 100 * x / maximo

    marcas = "".join(
        f"<div style='position:absolute;left:{pos(u[c]):.1f}%;top:-3px;width:2px;height:16px;background:{T['cat'][1]}'></div>"
        for c in ("limite_alerta_pct", "limite_prudencial_pct")
    )
    rotulos = (
        f"<div style='position:relative;height:1.2rem;font-size:.8rem;opacity:.8'>"
        f"<span style='position:absolute;left:0'>0%</span>"
        f"<span style='position:absolute;left:{pos(u['limite_alerta_pct']):.1f}%;transform:translateX(-100%);"
        f"color:{T['cat'][1]}'>Alerta {dados_bairros.fmt_pct(u['limite_alerta_pct'], 1)}</span>"
        f"<span style='position:absolute;right:0'>Máx. {dados_bairros.fmt_pct(maximo, 0)}</span></div>"
    )
    return (f"<div style='position:relative;background:{T['grade']};border-radius:6px;height:10px;margin:.6rem 0 .3rem'>"
            f"<div style='width:{pos(u['pct_rcl']):.1f}%;background:{T['verde']};height:10px;border-radius:6px'></div>"
            f"{marcas}</div>{rotulos}")


def secao_sobre(dados: dict) -> None:
    meta = dados["meta"]
    st.markdown("#### Fontes")
    st.markdown(
        "- **SAPL da Câmara Municipal** ([API aberta](https://sapl.joaopessoa.pb.leg.br/api/)): vereadores, "
        "mandatos, partidos, matérias, autoria, normas, tramitações e sessões.\n"
        "- **TCE-PB, dados abertos do SAGRES:** folha de pessoal mensal e despesas (empenhos) da Câmara.\n"
        "- **Tesouro Nacional, SICONFI:** Relatório de Gestão Fiscal (RGF) do Poder Legislativo.\n"
        f"- **{meta['regras']['subsidio_legal']['norma']}** ([texto]({meta['regras']['subsidio_legal']['link']})): "
        "subsídio de R$ 26.000 por vereador e R$ 32.000 para o presidente, de 2025 a 2028."
    )
    st.markdown("#### Como os números são calculados")
    st.markdown(
        "- **Contagens dos vereadores:** cada matéria conta uma vez para cada vereador autor ou coautor.\n"
        "- **Virou lei:** uma norma jurídica do SAPL aponta para o projeto. Nos demais, a situação vem da "
        "última tramitação. *Encerrados* são os arquivados, vetados, rejeitados em plenário ou retirados.\n"
        "- **Subsídio:** valor bruto do mês na folha do TCE-PB (inclui 13º e meses proporcionais), ligado ao "
        "vereador do SAPL pelo nome completo, ou por uma tabela conferida pelo período de mandato.\n"
        "- **Servidores:** pessoas e total bruto por cargo e mês, sem nomes.\n"
        "- **Presença:** lista de presentes e ausentes da ata de cada sessão ordinária e extraordinária, na "
        "abertura dos trabalhos; só atas conferidas contra o número de cadeiras."
    )
    st.markdown("#### O que não está aqui, e por quê")
    st.markdown(
        "- **Voto de cada vereador no plenário.** O plenário vota de forma simbólica: o SAPL guarda só o "
        "resultado. Os votos nominais que existem são os das comissões.\n"
        "- **Presença nas atas não conferidas.** Atas que listam um vereador a mais ou a menos que o número de "
        "cadeiras ficam fora da contagem.\n"
        "- **Custo do gabinete por vereador.** A folha não diz de qual gabinete é cada assessor.\n"
        "- **Todos os participantes das licitações.** O TCE-PB publica só as propostas vencedoras.\n"
        "- **Contratos e orçamento da Câmara.** Dependem de fontes que ainda não foram integradas "
        "(issues #57 e #59 no repositório).\n"
        "- **Tema das matérias além das categorias claras.** O SAPL não classifica as matérias por tema; só as "
        "categorias que a ementa deixa claras (datas comemorativas, denominações, utilidade pública, patrimônio "
        "cultural e orçamento) são separadas."
    )
    st.caption(f"Dados de {meta['anos'][0]} a {meta['anos'][-1]}; folha até {d.fmt_mes(meta['ultimo_mes_folha'])}. "
               f"Gerado em {meta['gerado_em'][:10]}. Detalhes em docs/camara.md no repositório.")


def _navegacao() -> str:
    """Grupos e seções no topo. A seção vai para a URL (?secao=...), para o link poder ser compartilhado;
    um link para um perfil (?vereador=ID) abre a seção de vereadores; ao trocar de seção, o perfil fecha."""
    if "c_grupo" not in st.session_state:
        pedida = st.query_params.get("secao")
        inicial = "Vereadores" if st.query_params.get("vereador") else pedida if pedida in GRUPO_DA_SECAO else "Vereadores"
        st.session_state["c_grupo"] = GRUPO_DA_SECAO[inicial]
        st.session_state[f"c_sub_{GRUPO_DA_SECAO[inicial]}"] = inicial
    grupo = st.pills("Grupo", list(GRUPOS), key="c_grupo", label_visibility="collapsed") or "Vereadores"
    secoes = GRUPOS[grupo]
    secao = secoes[0]
    if len(secoes) > 1:
        secao = st.pills("Seção", secoes, default=secoes[0], key=f"c_sub_{grupo}",
                         label_visibility="collapsed") or secoes[0]
    if secao != "Vereadores" and "vereador" in st.query_params:
        del st.query_params["vereador"]
    if st.query_params.get("secao") != secao:
        st.query_params["secao"] = secao
    return secao


def main() -> None:
    dados, credores, bairros, geo = _carregar()
    tema.preparar_pagina(tema.atual())
    tema.cabecalho("Câmara Municipal de João Pessoa",
                   "Vereadores, projetos, pedidos, leis, sessões, servidores e contas da Câmara, com dados do SAPL "
                   "da Câmara, do TCE-PB e do Tesouro Nacional, de 2021 em diante.", pagina="camara")
    secao = _navegacao()
    st.divider()
    if secao == "Vereadores":
        secao_vereadores(dados)
    elif secao == "Visão geral":
        secao_visao_geral(dados)
    elif secao == "Projetos de lei":
        st.caption("Projetos de lei ordinária e complementar apresentados de 2021 em diante, de vereadores, do "
                   "Executivo e da Mesa, com a situação de cada um.")
        _lista(dados["projetos"], _item_projeto, "pl", dados)
    elif secao == "Indicações":
        secao_materias(dados, ["Indicações"], "ind",
                       "Sugestões formais dos vereadores ao Executivo para que faça algo: uma obra, um serviço, "
                       "uma política.")
    elif secao == "Requerimentos":
        secao_materias(dados, ["Requerimentos de obras e serviços", "Outros requerimentos"], "req",
                       "Pedidos de obras e serviços a órgãos como Seinfra, Emlur e Cagepa (a maior parte), e "
                       "requerimentos de informação, de sessão especial, de urgência e outros.")
    elif secao == "Pedidos por bairro":
        secao_pedidos(dados, bairros, geo)
    elif secao == "Emendas impositivas":
        secao_emendas(dados)
    elif secao == "Votos e moções":
        secao_materias(dados, ["Votos de aplauso, pesar e similares"], "vot",
                       "Votos de aplauso, pesar, congratulação e similares. O SAPL de João Pessoa não tem o tipo "
                       "\"moção\": essas manifestações são requerimentos (art. 171, X, do Regimento Interno).")
    elif secao == "Leis":
        secao_normas(dados, "Lei", "lei", "Leis municipais publicadas de 2021 em diante, com o texto oficial.")
    elif secao == "Resoluções":
        secao_normas(dados, "Resolução", "res",
                     "Resoluções da Câmara: normas sobre o funcionamento interno, como o regimento e a estrutura.")
    elif secao == "Decretos legislativos":
        secao_normas(dados, "Decreto Legislativo", "dl",
                     "Decretos legislativos: atos da Câmara como títulos de cidadania, honrarias e o julgamento "
                     "das contas do prefeito.")
    elif secao == "Pautas e atas":
        secao_sessoes(dados)
    elif secao == "Presença":
        secao_presenca(dados)
    elif secao == "Votações nas comissões":
        secao_votacoes(dados)
    elif secao == "Servidores":
        secao_servidores(dados)
    elif secao == "Despesas":
        secao_despesas(dados, credores)
    elif secao == "Diárias":
        secao_diarias(dados)
    elif secao == "Licitações":
        secao_licitacoes(dados)
    elif secao == "Prestação de contas":
        secao_contas(dados)
    else:
        secao_sobre(dados)
