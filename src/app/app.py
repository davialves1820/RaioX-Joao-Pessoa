"""Dashboard Streamlit: Raio-X dos Bairros de João Pessoa.

Rode com: streamlit run streamlit_app.py
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.app import dados as d
from src.app import tema
from src.process.indicadores import COM_RESSALVA, NAO_COMPARAVEL

# Cores: src/app/tema.py (paleta validada, modo claro e escuro; ver README).
ALTURA_MAPA = 660  # px; o mapa é o elemento principal da página e cabe na primeira tela
# Enquadramento inicial: centro e zoom que mostram todos os bairros (bbox da malha IBGE 2022)
CENTRO_MAPA = dict(lat=-7.147, lon=-34.875)
ZOOM_MAPA = 11.55
LIMITE_VAR_PCT = 60  # a escala de cor da variação satura em ±60% (o valor exato vai no tooltip)

INDICADORES = {
    "pop_2022": "População (2022)",
    "densidade_2022": "Densidade (hab/km², 2022)",
    "var_pct": "Variação da população 2010→2022 (%)",
    "renda_mediana": "Renda mediana do responsável (2022)",
    "pct_esgoto_rede": "Esgoto ligado à rede (%)",
}
# título e formato das marcas da escala de cor de cada indicador
ESCALA = {
    "pop_2022": ("hab.", d.fmt_int),
    "densidade_2022": ("hab/km²", d.fmt_int),
    "renda_mediana": ("R$", d.fmt_int),
    "pct_esgoto_rede": ("%", d.fmt_int),
}


@st.cache_data
def _carregar():
    censo, meta_censo = d.carregar_censo_bairros()
    ind = d.carregar_indicadores().merge(censo.drop(columns="nm_bairro"), on="cd_bairro", how="left")
    meta = d.carregar_metadados() | {"censo_bairros": meta_censo}
    return ind, d.carregar_geojson(), d.carregar_totais(), meta


def _hover(ind: pd.DataFrame) -> pd.Series:
    def linha(r):
        partes = [
            f"<b>{r.nm_bairro}</b>",
            f"População 2022: {d.fmt_int(r.pop_2022)}",
            f"Densidade: {d.fmt_dec(r.densidade_2022, 0)} hab/km²",
            f"Renda mediana do responsável: {d.fmt_reais(r.renda_mediana)}",
            f"Esgoto ligado à rede: {d.fmt_pct(r.pct_esgoto_rede)} dos domicílios",
        ]
        if r.comparabilidade == NAO_COMPARAVEL:
            partes.append("Variação 2010→2022: não comparável")
        else:
            nota = " (com ressalva)" if r.comparabilidade == COM_RESSALVA else ""
            partes.append(
                f"Variação 2010→2022: {d.fmt_var_pct(r.var_pct)} ({d.fmt_var_int(r.var_abs)}){nota}"
            )
        return "<br>".join(partes)

    return ind.apply(linha, axis=1)


def figura_mapa(ind: pd.DataFrame, geo: dict, indicador: str, selecionado: str | None,
                celular: bool = False, t: dict | None = None) -> go.Figure:
    t = t or tema.CLARO
    aj = d.ajuste_mapa(celular, ALTURA_MAPA, ZOOM_MAPA)
    ind = ind.assign(hover=_hover(ind))
    comum = dict(
        geojson=geo,
        featureidkey="properties.cd_bairro",
        hovertemplate="%{hovertext}<extra></extra>",
        marker_line_color=t["superficie"],
        marker_line_width=1,
    )
    vazio = [[0, t["vazio"]], [1, t["vazio"]]]
    fig = go.Figure()

    if indicador == "var_pct":
        comp = ind[ind.comparabilidade != NAO_COMPARAVEL]
        nao = ind[ind.comparabilidade == NAO_COMPARAVEL]
        barra = tema.barra_de_cor(aj, t, -LIMITE_VAR_PCT, LIMITE_VAR_PCT, titulo="%",
                                  fmt=lambda v: ("+" if v > 0 else "−" if v < 0 else "") + d.fmt_int(abs(v)),
                                  valores=[-LIMITE_VAR_PCT, -30, 0, 30, LIMITE_VAR_PCT],
                                  rotulos={-LIMITE_VAR_PCT: f"≤ −{LIMITE_VAR_PCT}", LIMITE_VAR_PCT: f"≥ +{LIMITE_VAR_PCT}"})
        fig.add_trace(
            go.Choroplethmap(
                locations=comp.cd_bairro,
                z=comp.var_pct.clip(-LIMITE_VAR_PCT, LIMITE_VAR_PCT),
                hovertext=comp.hover,
                colorscale=[[0, t["vermelho"]], [0.5, t["neutro"]], [1, t["azul"]]],
                zmin=-LIMITE_VAR_PCT,
                zmax=LIMITE_VAR_PCT,
                colorbar=barra,
                marker_opacity=0.85,
                **comum,
            )
        )
        # Não comparáveis: sem preenchimento de cor, só contorno
        fig.add_trace(
            go.Choroplethmap(
                locations=nao.cd_bairro,
                z=[0] * len(nao),
                hovertext=nao.hover,
                colorscale=vazio,
                showscale=False,
                **{**comum, "marker_line_color": t["tinta_2"], "marker_line_width": 1.5},
            )
        )
    else:
        sem = ind[ind[indicador].isna()]  # ex.: Mussuré não tem rendimento publicado (3 moradores)
        if len(sem):
            fig.add_trace(go.Choroplethmap(
                locations=sem.cd_bairro, z=[0] * len(sem), hovertext=sem.hover,
                colorscale=vazio, showscale=False,
                **{**comum, "marker_line_color": t["tinta_2"], "marker_line_width": 1.5},
            ))
        ind = ind[ind[indicador].notna()]
        titulo, fmt = ESCALA[indicador]
        zmin, zmax = float(ind[indicador].min()), float(ind[indicador].max())
        fig.add_trace(
            go.Choroplethmap(
                locations=ind.cd_bairro,
                z=ind[indicador],
                zmin=zmin, zmax=zmax,
                hovertext=ind.hover,
                colorscale=tema.escala(t),
                colorbar=tema.barra_de_cor(aj, t, zmin, zmax, fmt, titulo),
                marker_opacity=0.85,
                **comum,
            )
        )

    if selecionado:
        fig.add_trace(
            go.Choroplethmap(
                locations=[selecionado],
                z=[0],
                colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
                showscale=False,
                hoverinfo="skip",
                geojson=geo,
                featureidkey="properties.cd_bairro",
                marker_line_color=t["tinta"],
                marker_line_width=3,
            )
        )

    return tema.layout_mapa(fig, t, aj, CENTRO_MAPA)


def figura_ranking(df: pd.DataFrame, metrica: str, crescimento: bool, t: dict | None = None) -> go.Figure:
    t = t or tema.CLARO
    cor = t["azul"] if crescimento else t["vermelho"]
    fmt = d.fmt_var_pct if metrica == "var_pct" else d.fmt_var_int
    rotulos = df.apply(d.rotulo, axis=1)
    hover = df.apply(
        lambda r: f"<b>{r.nm_bairro}</b><br>2010: {d.fmt_int(r.pop_2010)}<br>2022: {d.fmt_int(r.pop_2022)}"
        f"<br>Variação: {d.fmt_var_int(r.var_abs)} ({d.fmt_var_pct(r.var_pct)})",
        axis=1,
    )
    fig = go.Figure(
        go.Bar(
            x=df[metrica].astype(float).abs(),  # comprimento = magnitude; o sinal vai no rótulo
            y=rotulos,
            orientation="h",
            marker=dict(color=cor, cornerradius=4),
            text=df[metrica].map(fmt),
            textposition="outside",
            textfont=dict(color=t["tinta"]),
            cliponaxis=False,
            hovertext=hover,
            hovertemplate="%{hovertext}<extra></extra>",
        )
    )
    fig.update_layout(
        height=36 * max(len(df), 1) + 40,
        margin=dict(l=0, r=60, t=10, b=10),
        bargap=0.35,
        yaxis=dict(autorange="reversed", showgrid=False),
        xaxis=dict(visible=False, zeroline=True),
        separators=",.",
        showlegend=False,
    )
    tema.layout_grafico(fig, t)
    fig.update_yaxes(tickfont=dict(color=t["tinta"]))
    return fig


def painel_bairro(ind: pd.DataFrame, cd: str, meta: dict) -> None:
    r = ind.set_index("cd_bairro").loc[cd]
    st.subheader(r.nm_bairro)

    with st.container(border=True):
        st.markdown('<p class="rx-kicker">População</p>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        c1.metric("Em 2022", d.fmt_int(r.pop_2022))
        if r.comparabilidade == NAO_COMPARAVEL:
            c2.metric("Desde 2010", "—", help="Não comparável: o limite do bairro mudou entre os censos.")
        else:
            c2.metric(
                "Desde 2010",
                d.fmt_var_int(r.var_abs),
                delta=d.fmt_var_pct(r.var_pct).replace("−", "-"),  # Streamlit só reconhece o '-' ASCII
                help=f"Em 2010: {d.fmt_int(r.pop_2010)} moradores.",
            )
    with st.container(border=True):
        st.markdown('<p class="rx-kicker">Território</p>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        c1.metric("Área", f"{d.fmt_dec(r.area_km2, 1)} km²", help=f"{d.fmt_dec(r.area_km2, 2)} km² (IBGE).")
        c2.metric("Densidade", d.fmt_int(r.densidade_2022), help="Moradores por km² (2022).")
        c3.metric("Domicílios", d.fmt_int(r.domicilios_2022))
    with st.container(border=True):
        st.markdown('<p class="rx-kicker">Renda e saneamento (2022)</p>', unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        c1.metric("Renda mediana", d.fmt_renda(r.renda_mediana),
                  help="Rendimento mensal mediano das pessoas responsáveis pelo domicílio que têm rendimento "
                       "(Censo 2022, R$ de 2022). Responsáveis sem rendimento não entram no cálculo do IBGE.")
        c2.metric("Esgoto ligado à rede", d.fmt_pct(r.pct_esgoto_rede),
                  help=f"Domicílios com esgoto na rede geral ou pluvial ou em fossa ligada à rede (Censo 2022). "
                       f"Água pela rede geral: {d.fmt_pct(r.pct_agua_rede)}; lixo coletado: {d.fmt_pct(r.pct_lixo_coletado)}.")

    if pd.isna(r.pop_2010):
        st.warning("Este bairro não existia no Censo 2010, por isso não há variação.", icon="⚠️")
    elif r.comparabilidade == NAO_COMPARAVEL:
        st.warning(
            f"O limite do bairro mudou muito entre os censos (sobreposição de "
            f"{d.fmt_dec(r.iou_limites_2010_2022 * 100, 0)}%; área de "
            f"{d.fmt_dec(r.area_km2_2010_calc, 1)} km² em 2010 e {d.fmt_dec(r.area_km2, 1)} km² em 2022). "
            "A variação misturaria crescimento com mudança de território, então não é exibida.",
            icon="⚠️",
        )
    elif r.comparabilidade == COM_RESSALVA:
        st.info(
            f"Comparável com ressalva: o limite mudou parcialmente entre os censos "
            f"(sobreposição de {d.fmt_dec(r.iou_limites_2010_2022 * 100, 0)}%).",
            icon="ℹ️",
        )

    linhas = []
    for col, texto in [
        ("pop_2022", "mais populoso"),
        ("densidade_2022", "mais denso"),
        ("var_pct", "em crescimento percentual"),
    ]:
        p = d.posicao(ind[ind.comparabilidade != NAO_COMPARAVEL] if col == "var_pct" else ind, cd, col)
        if p:
            linhas.append(f"{p[0]}º {texto} entre {p[1]}")
    if linhas:
        st.caption("Posição: " + " · ".join(linhas) + ".")

    with st.expander("De onde vêm estes números"):
        cols = meta["colunas"]
        st.markdown(
            "\n".join(
                f"- **{nome}**: {cols[c]}"
                for nome, c in [
                    ("População 2022", "pop_2022"),
                    ("Área", "area_km2"),
                    ("Densidade", "densidade_2022"),
                    ("População 2010", "pop_2010"),
                    ("Variação", "var_pct"),
                    ("Comparabilidade", "comparabilidade"),
                ]
            )
        )
        st.caption(f"Código IBGE do bairro: {cd}. Arquivos originais e URLs na aba *Sobre os dados*.")


def secao_sobre(meta: dict, totais: pd.DataFrame) -> None:
    st.markdown(
        f"""
**Fontes.** População 2022: tabela do IBGE por bairro (Censo 2022, *Agregados por Setores
Censitários*, variável `v0001`). População 2010: soma dos setores censitários do Censo 2010
(`Domicilio02`, V001) pelo código de bairro. Limites: malha de bairros do IBGE do Censo 2022,
o mesmo território em que a população foi contada.

**Renda e saneamento (2022).** Tabelas do IBGE por bairro: rendimento da pessoa responsável pelo
domicílio (divulgação de maio de 2026; médio e mediano, só de responsáveis **com** rendimento, em R$ de
2022) e características dos domicílios (água pela rede geral, esgoto ligado à rede, direto ou por fossa, lixo
coletado no domicílio ou em caçamba). Nessas tabelas não há valores sigilosos em João Pessoa; Mussuré
(3 moradores) não tem o rendimento publicado.

**Fora de bairros.** Parte da população mora em áreas que o IBGE não atribui a bairro:
{d.fmt_int(totais.loc[2022, 'fora_de_bairros'])} pessoas em 2022
({d.fmt_dec(totais.loc[2022, 'pct_fora_de_bairros'], 2)}%) e
{d.fmt_int(totais.loc[2010, 'fora_de_bairros'])} em 2010
({d.fmt_dec(totais.loc[2010, 'pct_fora_de_bairros'], 2)}%). Por isso a soma dos bairros
é menor que o total do município.

**Comparabilidade 2010→2022.** Os códigos de bairro são os mesmos nos dois censos, mas alguns
limites mudaram. Comparamos o polígono de cada bairro em 2010 e 2022 (interseção ÷ união):
≥ {d.fmt_dec(meta['parametros']['iou_comparavel'], 2)} é comparável;
entre {d.fmt_dec(meta['parametros']['iou_com_ressalva'], 2)} e
{d.fmt_dec(meta['parametros']['iou_comparavel'], 2)}, comparável com ressalva (marcado com †);
abaixo disso, ou se o bairro não existia em 2010, a variação não é exibida.

**Densidade** usa a área de cada bairro publicada pelo IBGE (`AREA_KM2`).
"""
    )
    arquivos = pd.DataFrame(
        [
            {"arquivo": k, "fonte": v["fonte"], "baixado em (UTC)": v["baixado_em"], "url": v["url"]}
            for k, v in meta["arquivos_brutos"].items()
        ]
    )
    st.dataframe(arquivos, hide_index=True, width="stretch")
    st.caption(f"Dados processados em {meta['gerado_em']} (UTC).")


def secao_ranking(ind: pd.DataFrame, t: dict) -> None:
    st.caption(
        "Compara o Censo 2010 com o de 2022. Só entram bairros cujos limites não mudaram muito entre os "
        "dois censos; caso contrário, a variação misturaria crescimento com mudança de território."
    )
    r1, r2, r3 = st.columns([2, 2, 3])
    metrica = r1.radio(
        "Medida", ["var_pct", "var_abs"],
        format_func={"var_pct": "Variação %", "var_abs": "Variação em habitantes"}.get, horizontal=True,
    )
    n = r2.select_slider("Quantos bairros", options=[5, 10, 15], value=10)
    pop_min = r3.slider(
        "População mínima em 2010", 0, 5000, 1000, step=250,
        help="Evita que bairros muito pequenos dominem o ranking percentual "
             "(ex.: Barra de Gramame passou de 347 para 802 pessoas, +131%).",
    )
    g1, g2 = st.columns(2, gap="large")
    for col, cresc, titulo in [(g1, True, "Mais cresceram"), (g2, False, "Mais perderam")]:
        with col:
            st.subheader(titulo)
            df = d.ranking(ind, crescimento=cresc, metrica=metrica, n=n, pop_min_2010=pop_min)
            if df.empty:
                st.write("Nenhum bairro com esses filtros.")
            else:
                st.plotly_chart(figura_ranking(df, metrica, cresc, t), config={"displayModeBar": False})
    excl = ind[ind.comparabilidade == NAO_COMPARAVEL].nm_bairro.tolist()
    st.caption(
        "† comparável com ressalva (limite mudou parcialmente). Fora do ranking por limite não comparável: "
        + ", ".join(excl) + "."
    )


def secao_tabela(ind: pd.DataFrame) -> None:
    st.caption("Todos os bairros, ordenados por população. Clique no título de uma coluna para reordenar.")
    tabela = ind[
        ["nm_bairro", "pop_2010", "pop_2022", "var_abs", "var_pct", "area_km2", "densidade_2022",
         "domicilios_2022", "renda_mediana", "pct_esgoto_rede", "comparabilidade", "cd_bairro"]
    ].sort_values("pop_2022", ascending=False)
    st.dataframe(
        d.tabela_br(tabela, inteiros=["pop_2010", "pop_2022", "densidade_2022", "domicilios_2022"],
                    variacao_int=["var_abs"], pct_sinal={"var_pct": 1}, decimais={"area_km2": 2},
                    pct={"pct_esgoto_rede": 1}, reais=["renda_mediana"]),
        hide_index=True,
        width="stretch",
        column_config={
            "nm_bairro": "Bairro",
            "pop_2010": "Pop. 2010",
            "pop_2022": "Pop. 2022",
            "var_abs": "Variação",
            "var_pct": "Variação %",
            "area_km2": "Área (km²)",
            "densidade_2022": "hab/km²",
            "domicilios_2022": "Domicílios",
            "renda_mediana": "Renda mediana",
            "pct_esgoto_rede": "Esgoto ligado à rede",
            "comparabilidade": "Comparabilidade 2010→2022",
            "cd_bairro": "Código IBGE",
        },
    )
    st.download_button(
        "Baixar CSV",
        (d.DATA_PROCESSED / "indicadores_bairros.csv").read_bytes(),
        file_name="indicadores_bairros_joao_pessoa.csv",
        mime="text/csv",
    )


LEGENDA_MAPA = {
    "var_pct": "Azul: ganhou população; vermelho: perdeu. A cor satura em ±60% (valor exato ao passar o mouse). "
               "Bairros sem cor e só com contorno: variação não comparável.",
    "renda_mediana": "Rendimento mensal mediano das pessoas responsáveis pelo domicílio que têm rendimento, no Censo "
                     "2022 (R$ de 2022, sem correção). Responsáveis sem rendimento não entram no cálculo do IBGE. "
                     "Mussuré (3 moradores) não tem o dado publicado.",
    "pct_esgoto_rede": "Parte dos domicílios com esgoto ligado à rede, no Censo 2022: direto na rede geral ou pluvial "
                       "ou por fossa séptica ligada à rede. O restante usa fossa não ligada à rede, fossa rudimentar, "
                       "vala, rio ou outra forma.",
    "pop_2022": "Quanto mais escuro, mais moradores. Bairros grandes em área tendem a ter mais gente; "
                "para comparar a concentração de moradores, use a densidade.",
    "densidade_2022": "Moradores por km²: quanto mais escuro, mais gente vivendo em cada pedaço do bairro. "
                      "Bairros com muita área verde, industrial ou de praia aparecem mais claros.",
}


def main() -> None:
    ind, geo, totais, meta = _carregar()
    t = tema.atual()
    tema.preparar_pagina(t)
    tema.cabecalho(
        "Raio-X dos Bairros de João Pessoa",
        "População, renda e saneamento dos 64 bairros nos Censos 2010 e 2022 do IBGE. Arraste para mover o "
        "mapa, aproxime com a roda do mouse (no celular, com dois dedos) e toque num bairro para ver o detalhe.",
        pagina="bairros",
    )

    # --- estado do bairro selecionado
    maior = ind.loc[ind.pop_2022.idxmax()]
    nomes = ind.sort_values("nm_bairro").set_index("cd_bairro").nm_bairro
    if "bairro" not in st.session_state:
        # o bairro pode vir do link (?bairro=mangabeira) na primeira carga da página
        st.session_state.bairro = d.codigo_por_slug(ind, st.query_params.get("bairro")) or maior.cd_bairro

    col_mapa, col_det = st.columns([7, 3], gap="medium")
    with col_mapa:
        indicador = st.selectbox("Cor do mapa", list(INDICADORES), format_func=INDICADORES.get)
        evento = st.plotly_chart(
            figura_mapa(ind, geo, indicador, st.session_state.bairro,
                        celular=d.eh_celular(st.context.headers.get("User-Agent")), t=t),
            on_select="rerun",
            selection_mode="points",
            key="mapa",
            config={"scrollZoom": True, "displaylogo": False,
                    "modeBarButtonsToRemove": ["select2d", "lasso2d"]},
        )
        pontos = (evento or {}).get("selection", {}).get("points", []) if evento else []
        clicado = pontos[0].get("location") if pontos else None
        if clicado and clicado != st.session_state.get("ultimo_clique") and clicado in nomes.index:
            st.session_state.ultimo_clique = clicado
            st.session_state.bairro = clicado
            st.rerun()
        st.caption(tema.texto(LEGENDA_MAPA[indicador], t))

    with col_det:
        st.selectbox("Bairro", nomes.index, format_func=nomes.get, key="bairro")
        painel_bairro(ind, st.session_state.bairro, meta)
    st.query_params["bairro"] = d.slug(nomes[st.session_state.bairro])  # link compartilhável do bairro

    # --- números do município
    p10, p22 = totais.loc[2010, "pop_municipio"], totais.loc[2022, "pop_municipio"]
    with st.container(border=True):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("População de João Pessoa (2022)", d.fmt_int(p22))
        k2.metric(
            "Variação desde 2010",
            d.fmt_var_int(p22 - p10),
            delta=d.fmt_var_pct(100 * (p22 - p10) / p10).replace("−", "-"),
        )
        k3.metric(f"Bairro mais populoso ({d.fmt_int(maior.pop_2022)} hab.)", maior.nm_bairro)
        k4.metric("Bairros", "64")

    abas = st.tabs(["Quem cresceu e quem perdeu", "Tabela completa", "Sobre os dados"])
    with abas[0]:
        secao_ranking(ind, t)
    with abas[1]:
        secao_tabela(ind)
    with abas[2]:
        secao_sobre(meta, totais)
    st.caption(f"Código e metodologia: [README do repositório]({tema.REPOSITORIO}#readme). Dados: IBGE, Censos Demográficos 2010 e 2022.")


if __name__ == "__main__":
    main()
