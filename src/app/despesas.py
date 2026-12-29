"""Página "Para onde vai o dinheiro de João Pessoa" (despesas declaradas ao TCE-PB)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.app import dados as dados_bairros
from src.app import dados_despesas as d
from src.app import dados_orcamento as dor
from src.app import tema
from src.config import ANOS_INCOMPLETOS_DESPESAS, EXCECOES_SICONFI
from src.process.despesas_regras import UNIDADES_GESTORAS

# Cores: src/app/tema.py (paleta validada, modo claro e escuro; categóricas validadas para daltonismo).

AVISO = (
    "Valores **declarados** pela Prefeitura e demais órgãos municipais ao TCE-PB (SAGRES). "
    "Podem mudar após análise e auditoria do Tribunal."
)


GLOSSARIO = """
**Etapas da despesa pública**
- **Empenho:** o órgão reserva o dinheiro para uma despesa (por exemplo, um contrato). É o compromisso de gasto.
- **Liquidação:** o órgão confirma que o produto foi entregue ou o serviço foi feito.
- **Pagamento:** o dinheiro sai do caixa. Um valor empenhado pode ser pago meses depois, ou cancelado.

**Outros termos**
- **Unidade gestora:** quem executa a despesa no sistema do TCE-PB. Prefeitura, fundos municipais (como o de
  Saúde), autarquias (como Emlur e Semob), fundações e a Câmara Municipal.
- **Órgão:** secretaria, procuradoria, Câmara ou outra estrutura do orçamento, com as unidades ligadas a ela
  (ex.: a Secretaria de Educação e Cultura inclui a Funjope). Na aba "Por órgão", de 2022 em diante.
- **Área (função):** para que serve o gasto, numa classificação usada por todo o país: Saúde, Educação,
  Urbanismo, Previdência etc. A **subfunção** detalha a área (ex.: Educação → Ensino Fundamental).
- **Fornecedor:** empresa ou entidade com CNPJ que recebe pelo que vende ou presta.
- **Correção pela inflação (IPCA):** converte valores de anos diferentes para o poder de compra de hoje,
  para que possam ser comparados.
- **Transferência entre órgãos do município:** dinheiro que sai de um órgão municipal para outro (ex.:
  contribuição da Prefeitura à previdência dos servidores). Somar as duas pontas contaria o mesmo dinheiro duas vezes.
"""

MODALIDADES_EXPLICADAS = """
- **Pregão:** disputa pelo menor preço, geralmente eletrônica, para bens e serviços comuns.
- **Concorrência:** modalidade usada para obras, serviços de engenharia e contratos de maior valor.
- **Dispensa:** contratação direta que a lei permite sem licitação (ex.: valores baixos, emergências).
- **Inexigibilidade:** contratação direta quando não há como haver competição (ex.: fornecedor exclusivo).
- **Adesão a ata de registro de preços:** uso de preços já obtidos em licitação de outro órgão.
- **Outras modalidades:** chamada pública, credenciamento, licitação internacional, tomada de preços,
  convite, concurso e leilão.
- **Sem licitação:** despesas que não passam por licitação, como tributos, repasses, tarifas de serviços
  públicos (água, energia) e parcelas de contratos de anos anteriores.
"""

ORGAOS = {
    "Todos": "Todos os órgãos",
    "Executivo": "Prefeitura, fundos e autarquias (Executivo)",
    "Legislativo": "Câmara Municipal (Legislativo)",
}


def _md(texto: str) -> str:
    """Escapa '$' para o Markdown do Streamlit não interpretar 'R$ ... R$' como fórmula."""
    return texto.replace("$", "\\$")


def _pergunta(titulo: str, explicacao: str) -> None:
    """Abertura de cada aba: a pergunta que ela responde e como ler."""
    st.markdown(f"#### {titulo}")
    st.caption(explicacao)


@st.cache_data
def _carregar():
    return d.carregar() | dor.carregar(), dados_bairros.carregar_geojson()


def _layout(fig: go.Figure, altura: int = 360, eixo_y: str = "") -> go.Figure:
    T = tema.atual()
    fig.update_layout(
        height=altura,
        margin=dict(l=0, r=10, t=10, b=0),
        separators=",.",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        bargap=0.3,
        yaxis=dict(title=eixo_y, gridcolor=T["grade"], zeroline=False, tickfont=dict(color=T["tinta_2"]), tickformat=",~r"),
        xaxis=dict(showgrid=False, tickfont=dict(color=T["tinta_2"])),
        hoverlabel=dict(bgcolor=T["superficie"], bordercolor=T["eixo"], font=dict(color=T["tinta"])),
    )
    return fig


def _quebra(texto: str, largura: int) -> str:
    """Quebra um rótulo longo em linhas de até `largura` caracteres (<br> do Plotly), sem cortar palavras."""
    linhas, atual = [], ""
    for palavra in str(texto).split():
        if atual and len(atual) + 1 + len(palavra) > largura:
            linhas.append(atual)
            atual = palavra
        else:
            atual = f"{atual} {palavra}".strip()
    return "<br>".join(linhas + [atual])


def _pct_curto(p: float) -> str:
    return "menos de 1%" if 0 < p < 0.5 else d.fmt_pct(p)


def _barras(rotulos: list[str], valores, pcts, hover: list[str] | None = None, resto_claro: bool = True) -> go.Figure:
    """Barras horizontais, da maior para a menor, com valor e % escritos ao lado. A barra do resto somado
    ("Outros…", "Outras…") fica num tom mais claro. Rótulos longos quebram em linhas (mais curtas no
    celular, onde o rótulo espremia as barras)."""
    T = tema.atual()
    celular = dados_bairros.eh_celular(st.context.headers.get("User-Agent"))
    hover = hover or list(rotulos)
    rotulos = [_quebra(r, 16 if celular else 34) for r in rotulos]
    linhas = max(r.count("<br>") + 1 for r in rotulos) if rotulos else 1
    fig = go.Figure(go.Bar(
        x=[v / 1e6 for v in valores], y=rotulos, orientation="h",
        marker=dict(color=[T["azul_claro"] if resto_claro and r.startswith(("Outros ", "Outras ")) else T["azul"]
                           for r in rotulos],
                    cornerradius=4),
        text=[f"{d.fmt_reais(v)} · {_pct_curto(p)}" for v, p in zip(valores, pcts)], textposition="outside",
        textfont=dict(color=T["tinta"], size=11 if celular else 12), cliponaxis=False,
        customdata=hover, hovertemplate="<b>%{customdata}</b><br>%{text}<extra></extra>",
    ))
    fig = _layout(fig, (30 + 12 * (linhas - 1)) * len(rotulos) + 40)
    fig.update_layout(yaxis=dict(autorange="reversed", gridcolor="rgba(0,0,0,0)", automargin=True,
                                 tickfont=dict(color=T["tinta"], size=11 if celular else 12)),
                      xaxis=dict(visible=False), margin=dict(r=120 if celular else 150), bargap=0.25)
    return fig


def _primeiros(df: pd.DataFrame, n: int, rotulo_resto: str) -> pd.DataFrame:
    """As n primeiras linhas (já ordenadas) e o resto somado numa linha só, com `rotulo` = rotulo_resto."""
    if len(df) <= n + 1:
        return df
    resto = df.iloc[n:]
    soma = {"rotulo": rotulo_resto.format(n=len(resto)), "valor": resto["valor"].sum(), "pct": resto["pct"].sum(),
            "hover": rotulo_resto.format(n=len(resto))}
    return pd.concat([df.iloc[:n], pd.DataFrame([soma])], ignore_index=True)


def _rotulo_valor(corrigido: bool, meta: dict) -> str:
    if corrigido:
        ano, mes = meta["ipca"]["mes_referencia"].split("-")
        return f"corrigidos pelo IPCA (R$ de {mes}/{ano})"
    return "nominais (sem correção pela inflação)"


def _nota_status(ano: int, meta: dict) -> str:
    s = d.status_ano(ano, meta)
    if s == "incompleto":
        return f"⚠️ {ano}: {ANOS_INCOMPLETOS_DESPESAS[ano]}."
    if s == "parcial":
        ult = pd.Timestamp(meta["ultima_data_de_empenho"]).strftime("%d/%m/%Y")
        return f"⏳ {ano} está em andamento: dados até {ult}."
    return ""


# --- abas


def aba_visao_geral(df, dados, col, corrigido, meta, metrica):
    T = tema.atual()
    _pergunta(
        "Quanto os órgãos municipais gastam por ano?",
        "Escolha um ano para ver o total, o valor por habitante e a distribuição ao longo dos meses.",
    )
    totais = d.total_por_ano(df, col)
    anos = list(totais.index)
    ano = st.columns([1, 4])[0].selectbox("Ano", anos[::-1], index=1 if len(anos) > 1 else 0, key="dv_ano")
    if nota := _nota_status(ano, meta):
        st.warning(nota)

    per_cap = d.por_habitante(totais, dados["populacao"])
    var = d.variacao_pct(totais, ano, meta)
    verbo = "empenharam" if metrica == "empenhado" else "pagaram"
    frase = f"Em {ano}, os órgãos municipais {verbo} **{d.fmt_reais(totais[ano])}**"
    if pd.notna(per_cap[ano]):
        frase += f", o equivalente a **{d.fmt_reais_inteiro(per_cap[ano]).replace(',00', '')} por habitante**"
    if var is not None:
        frase += f" ({d.fmt_pct(abs(var), 1)} {'a mais' if var >= 0 else 'a menos'} que em {ano - 1})"
    st.info(_md(frase + f". Valores {_rotulo_valor(corrigido, meta)}."), icon="💡")
    k1, k2, k3 = st.columns(3)
    k1.metric(f"Total {metrica} em {ano}", d.fmt_reais(totais[ano]))
    k2.metric(
        "Por habitante",
        d.fmt_reais_inteiro(per_cap[ano]).replace(",00", "") if pd.notna(per_cap[ano]) else "sem população oficial",
        help="População: estimativas do IBGE (tabela 6579) e Censos 2010 e 2022. "
             "O IBGE não publicou estimativa para 2023.",
    )
    k3.metric(
        f"Variação frente a {ano - 1}",
        "—" if var is None else f"{var:+.1f}%".replace(".", ",").replace("-", "−"),
        help="Só entre anos completos (2016 e o ano em andamento ficam de fora). "
             "Para comparar anos, prefira valores corrigidos pelo IPCA.",
    )
    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.subheader("Total por ano")
        st.caption(_md(f"R$ bilhões, valores {_rotulo_valor(corrigido, meta)}."))
        cores = [T["azul"] if d.status_ano(a, meta) is None else T["azul_claro"] for a in anos]
        hover = [
            f"<b>{a}</b><br>{d.fmt_reais(v)}" + (f"<br>{d.status_ano(a, meta)}" if d.status_ano(a, meta) else "")
            for a, v in totais.items()
        ]
        fig = go.Figure(go.Bar(
            x=anos, y=totais.values / 1e9, marker=dict(color=cores, cornerradius=4),
            hovertext=hover, hovertemplate="%{hovertext}<extra></extra>",
        ))
        st.plotly_chart(_layout(fig, eixo_y="R$ bilhões"), config={"displayModeBar": False})
        st.caption(tema.texto("Barras claras: 2016 (dados incompletos no TCE-PB) e ano em andamento.", T))
    with c2:
        st.subheader("Por habitante")
        st.caption("Total dividido pela população do ano, para comparar anos com populações diferentes.")
        completos = pd.Series([a for a in anos if d.status_ano(a, meta) is None])
        linha = per_cap.reindex(range(min(anos), max(anos) + 1)).where(
            lambda s: s.index.isin(completos)
        )
        outros = per_cap[[a for a in anos if d.status_ano(a, meta)]].dropna()
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=list(linha.index), y=linha.values, mode="lines+markers", connectgaps=False,
            line=dict(color=T["azul"], width=2), marker=dict(size=8, color=T["azul"]),
            hovertext=[f"<b>{a}</b><br>{d.fmt_reais_inteiro(v)}" for a, v in linha.items()],
            hovertemplate="%{hovertext}<extra></extra>",
        ))
        fig.add_trace(go.Scatter(
            x=list(outros.index), y=outros.values, mode="markers",
            marker=dict(size=9, color=T["superficie"], line=dict(color=T["azul_claro"], width=2)),
            hovertext=[f"<b>{a}</b> ({d.status_ano(a, meta)})<br>{d.fmt_reais_inteiro(v)}" for a, v in outros.items()],
            hovertemplate="%{hovertext}<extra></extra>",
        ))
        fig.update_xaxes(range=[min(anos) - 0.5, max(anos) + 0.5])
        st.plotly_chart(_layout(fig, eixo_y="R$ por habitante"), config={"displayModeBar": False})
        st.caption(
            "Sem ponto em 2023: o IBGE não publicou estimativa de população para esse ano. "
            "Pontos vazios: 2016 (incompleto) e ano em andamento, fora da linha."
        )

    st.subheader(f"Mês a mês em {ano}")
    mensal = df[df["ano"] == ano].groupby("mes")[col].sum().reindex(range(1, 13))
    meses = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    fig = go.Figure(go.Bar(
        x=meses, y=mensal.values / 1e6, marker=dict(color=T["azul"], cornerradius=4),
        hovertext=[f"<b>{m}/{ano}</b><br>{d.fmt_reais(v)}" for m, v in zip(meses, mensal.values)],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    st.plotly_chart(_layout(fig, 300, "R$ milhões"), config={"displayModeBar": False})
    pico, anos_pico = d.meses_de_pico(df, col, meta)
    nomes_mes = dict(enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                                "setembro", "outubro", "novembro", "dezembro"], 1))
    mais = ", ".join(f"{nomes_mes[int(m)]} em {n}" for m, n in pico.head(2).items())
    st.caption(
        f"Pela data do empenho. Nos {len(anos_pico)} anos completos dos dados ({anos_pico[0]}–{anos_pico[-1]}, sem os "
        f"incompletos), o mês de maior valor foi {mais}."
    )


def aba_por_area(df, col, corrigido, meta):
    T = tema.atual()
    _pergunta(
        "Em que áreas o dinheiro é gasto?",
        "Áreas (funções de governo) da maior para a menor, com o valor e a parte do total. Escolha uma área "
        "logo abaixo para ver como ela se divide (subfunções).",
    )
    anos = sorted(df["ano"].unique())
    ano = st.columns([1, 4])[0].selectbox("Ano", anos[::-1], index=1 if len(anos) > 1 else 0, key="pa_ano")
    if nota := _nota_status(ano, meta):
        st.warning(nota)
    sel = df[df["ano"] == ano]
    st.info(_md(f"Em {ano}, {d.resumo_areas(df, ano, col)} Valores {_rotulo_valor(corrigido, meta)}."), icon="💡")
    f = sel.groupby(["funcao", "subfuncao"], as_index=False)[col].sum()
    f = f[f[col] > 0]
    tot_f = f.groupby("funcao")[col].sum().sort_values(ascending=False)
    total = tot_f.sum()
    barras = _primeiros(pd.DataFrame({"rotulo": tot_f.index, "valor": tot_f.values, "pct": 100 * tot_f.values / total,
                                      "hover": tot_f.index}), 14, "Outras {n} áreas")
    st.plotly_chart(_barras(list(barras["rotulo"]), barras["valor"], barras["pct"], list(barras["hover"])),
                    config={"displayModeBar": False})

    area_det = st.columns([2, 3])[0].selectbox("Ver as subfunções de", list(tot_f.index), key="pa_sub")
    sub = f[f["funcao"] == area_det].sort_values(col, ascending=False)
    sub = _primeiros(pd.DataFrame({"rotulo": sub["subfuncao"], "valor": sub[col].values,
                                   "pct": 100 * sub[col].values / tot_f[area_det], "hover": sub["subfuncao"]}),
                     10, "Outras {n} subfunções")
    st.caption(f"{area_det} em {ano}: {d.fmt_reais(tot_f[area_det])}. A porcentagem é da área.")
    st.plotly_chart(_barras(list(sub["rotulo"]), sub["valor"], sub["pct"], list(sub["hover"])),
                    config={"displayModeBar": False})

    totais_ant = df[df["ano"] == ano - 1].groupby("funcao")[col].sum()
    tabela = pd.DataFrame({"Valor": tot_f, "% do total": 100 * tot_f / total})
    variacao = f"Variação frente a {ano - 1}"
    if d.anos_comparaveis(ano, meta) and d.anos_comparaveis(ano - 1, meta) and len(totais_ant):
        tabela[variacao] = 100 * (tot_f / totais_ant.reindex(tot_f.index) - 1)
    tabela = tabela.rename_axis("Área (função)")
    st.dataframe(dados_bairros.tabela_br(tabela, reais=["Valor"], pct={"% do total": 1}, pct_sinal={variacao: 1}),
                 width="stretch")

    st.subheader("Uma área ao longo dos anos")
    st.caption(tema.texto("Escolha uma área para ver como o valor mudou desde 2009. Barras claras: 2016 (incompleto) e "
                          "ano em andamento.", T))
    area = st.columns([2, 3])[0].selectbox("Área", list(tabela.index), key="pa_area")
    serie = df[df["funcao"] == area].groupby("ano")[col].sum()
    cores = [T["azul"] if d.status_ano(a, meta) is None else T["azul_claro"] for a in serie.index]
    fig = go.Figure(go.Bar(
        x=list(serie.index), y=serie.values / 1e6, marker=dict(color=cores, cornerradius=4),
        hovertext=[f"<b>{a}</b><br>{d.fmt_reais(v)}" for a, v in serie.items()],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    st.plotly_chart(_layout(fig, 300, "R$ milhões"), config={"displayModeBar": False})


def aba_por_orgao(dados, col, corrigido, meta, poder, sem_intra):
    T = tema.atual()
    info = meta["orgaos"]
    _pergunta(
        "Quais órgãos gastam mais?",
        f"De {info['ano_inicial']} em diante, por órgão (secretaria, procuradoria, Câmara…) e pelas unidades de cada um "
        "(fundos, autarquias e a própria secretaria): os órgãos da maior para a menor despesa, e logo abaixo as unidades "
        "do órgão escolhido.",
    )
    df = d.filtrar(dados["orgaos"], poder, sem_intra)
    anos = sorted(df["ano"].unique())
    ano = st.columns([1, 4])[0].selectbox("Ano", anos[::-1], index=1 if len(anos) > 1 else 0, key="po_ano")
    if nota := _nota_status(ano, meta):
        st.warning(nota)
    res = d.resumo_orgaos(df, ano, col)
    if res.empty:
        st.write("Nenhum valor com essas opções.")
        return
    top = res.head(3)
    frase = d.lista_pt([f"{d.rotulo_orgao(r.orgao, r.sigla)} ({d.fmt_pct(r.pct)})" for r in top.itertuples()])
    st.info(_md(f"Em {ano}, {frase} somaram {d.fmt_pct(top.pct.sum())} do valor. Valores {_rotulo_valor(corrigido, meta)}."),
            icon="💡")

    # órgãos em barras; abaixo, as unidades orçamentárias do órgão escolhido
    a = df[df["ano"] == ano]
    u = a.groupby(["cod_orgao", "cod_uo", "unidade_orcamentaria"], as_index=False)[col].sum()
    u = u[u[col] > 0]
    curto = [r.sigla if isinstance(r.sigla, str) else r.orgao for r in res.itertuples()]
    barras = _primeiros(pd.DataFrame({"rotulo": curto, "valor": res["valor"].values, "pct": res["pct"].values,
                                      "hover": [d.rotulo_orgao(r.orgao, r.sigla) for r in res.itertuples()]}),
                        14, "Outros {n} órgãos")
    st.plotly_chart(_barras(list(barras["rotulo"]), barras["valor"], barras["pct"], list(barras["hover"])),
                    config={"displayModeBar": False})

    opcoes_un = dict(zip(res.cod_orgao, [d.rotulo_orgao(r.orgao, r.sigla) for r in res.itertuples()]))
    cod_un = st.columns([2, 3])[0].selectbox("Ver as unidades de", list(opcoes_un), format_func=opcoes_un.get,
                                             key="po_unidades")
    total_org = res.set_index("cod_orgao").loc[cod_un, "valor"]
    un = u[u["cod_orgao"] == cod_un].sort_values(col, ascending=False)
    nomes_un = [d.nome_unidade(n) for n in un["unidade_orcamentaria"]]
    un = _primeiros(pd.DataFrame({"rotulo": nomes_un, "valor": un[col].values, "pct": 100 * un[col].values / total_org,
                                  "hover": nomes_un}), 10, "Outras {n} unidades")
    st.caption(f"{opcoes_un[cod_un]} em {ano}: {d.fmt_reais(total_org)}. A porcentagem é do órgão.")
    st.plotly_chart(_barras(list(un["rotulo"]), un["valor"], un["pct"], list(un["hover"])),
                    config={"displayModeBar": False})

    ant = d.resumo_orgaos(df, ano - 1, col).set_index("cod_orgao")["valor"] if ano - 1 in anos else pd.Series(dtype=float)
    tabela = pd.DataFrame({
        "Órgão": res["orgao"], "Sigla": res["sigla"].fillna(""), "Valor": res["valor"], "% do total": res["pct"],
        "Área principal": [f"{a} ({d.fmt_pct(p)})" for a, p in zip(res.area_principal, res.pct_area_principal)],
    })
    variacao = f"Variação frente a {ano - 1}"
    if d.anos_comparaveis(ano, meta) and d.anos_comparaveis(ano - 1, meta) and len(ant):
        tabela[variacao] = 100 * (res["valor"].values / res["cod_orgao"].map(ant).values - 1)
    st.dataframe(dados_bairros.tabela_br(tabela, reais=["Valor"], pct={"% do total": 1}, pct_sinal={variacao: 1}),
                 hide_index=True, width="stretch")
    st.caption("Área principal: a função de governo em que o órgão mais empenhou no ano, com a parte do valor dele. "
               "O órgão inclui as unidades ligadas a ele no orçamento: a Secretaria da Administração inclui o IPM "
               "(previdência), e a de Gestão Governamental inclui a Emlur e a Semob, por isso as áreas delas aparecem ali.")

    st.subheader("Quem gasta em cada área")
    st.caption("Escolha uma área (função de governo) para ver quanto dela saiu de cada órgão no ano.")
    areas = a.groupby("funcao")[col].sum().sort_values(ascending=False)
    areas = list(areas[areas > 0].index)
    # abre na área dividida entre mais órgãos (Saúde e Educação saem quase só de uma secretaria)
    n_orgaos = a[a[col] > 0].groupby("funcao")["cod_orgao"].nunique()
    inicial = max(areas, key=lambda f: (n_orgaos.get(f, 0), -areas.index(f)))
    area = st.columns([2, 3])[0].selectbox("Área", areas, index=areas.index(inicial), key="po_area")
    oa = d.orgaos_da_area(df, ano, col, area)
    barras = _primeiros(pd.DataFrame({
        "rotulo": [s_ if isinstance(s_, str) and s_ else n for n, s_ in zip(oa.orgao, oa.sigla)],
        "valor": oa["valor"].values, "pct": oa["pct"].values,
        "hover": [d.rotulo_orgao(n, s_) for n, s_ in zip(oa.orgao, oa.sigla)]}), 12, "Outros {n} órgãos")
    st.plotly_chart(_barras(list(barras["rotulo"]), barras["valor"], barras["pct"], list(barras["hover"])),
                    config={"displayModeBar": False})

    st.subheader("Um órgão ao longo dos anos")
    st.caption(tema.texto(f"De {info['ano_inicial']} em diante. Barras claras: ano em andamento.", T))
    opcoes = dict(zip(res.cod_orgao, [d.rotulo_orgao(r.orgao, r.sigla) for r in res.itertuples()]))
    cod = st.columns([2, 3])[0].selectbox("Órgão", list(opcoes), format_func=opcoes.get, key="po_orgao")
    serie = df[df["cod_orgao"] == cod].groupby("ano")[col].sum()
    cores = [T["azul"] if d.status_ano(x, meta) is None else T["azul_claro"] for x in serie.index]
    fig = go.Figure(go.Bar(
        x=list(serie.index), y=serie.values / 1e6, marker=dict(color=cores, cornerradius=4),
        hovertext=[f"<b>{x}</b><br>{d.fmt_reais(v)}" for x, v in serie.items()],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    fig = _layout(fig, 280, "R$ milhões")
    fig.update_xaxes(dtick=1)
    st.plotly_chart(fig, config={"displayModeBar": False})

    with st.expander("De onde vêm os nomes dos órgãos"):
        st.markdown(
            "O arquivo do TCE-PB traz só o código da unidade orçamentária e uma sigla (\"SEDEC - AÇÕES DE GOVERNO\"). "
            "O órgão são os dois primeiros dígitos do código (10101 → órgão 10). Os nomes por extenso vêm da "
            "**LOA 2024** (Lei 15.066/2024, quadro por órgão) e, para os órgãos criados em 2025, das **leis de "
            "criação** (Leis 15.467, 15.468 e 15.469/2025), todas no SAPL da Câmara Municipal. A grafia foi ajustada "
            "só em maiúsculas, acentos e abreviações; a da lei aparece abaixo. Antes de 2022 a estrutura era outra e o "
            "arquivo só traz nomes de diretorias, por isso a divisão por órgão começa em 2022."
        )
        st.dataframe(pd.DataFrame([
            {"Código": c, "Sigla no TCE-PB": v["sigla"] or "", "Nome": v["nome"], "Como está na fonte": v["nome_na_fonte"],
             "Fonte": v["fonte_do_nome"]}
            for c, v in info["orgaos"].items()]), hide_index=True, width="stretch")
        st.caption("Nomes de unidades que terminam em \"…\" foram cortados pelo TCE-PB em 50 caracteres.")


def aba_fornecedores(dados, metrica, corrigido, meta, poder):
    T = tema.atual()
    cred = dados["credores"]
    if poder != "Todos":
        cred = cred[cred["cod_ug"].map(lambda c: UNIDADES_GESTORAS[c][1]) == poder]
    col = d.coluna(metrica, corrigido)
    _pergunta(
        "Quais empresas mais recebem?",
        "Só empresas e entidades com CNPJ. Pessoas físicas não aparecem em rankings nem na busca. "
        "Folha de pagamento, encargos e aposentadorias ficam de fora, porque não são compras de "
        "fornecedores. Estar na lista não indica nenhuma irregularidade: mostra apenas quem recebeu.",
    )
    anos = sorted(cred["ano"].unique())
    c1, c2, c3 = st.columns([3, 1, 2])
    periodo = c1.select_slider("Período", options=anos, value=(max(anos[0], anos[-1] - 4), anos[-1]), key="fo_periodo")
    n = c2.selectbox("Mostrar", [10, 15, 25], index=1, key="fo_n", format_func=lambda x: f"{x} empresas")
    publicos = c3.toggle("Incluir entidades públicas", value=False, key="fo_pub",
                         help="Ministérios, tribunais (precatórios), INSS e outros órgãos que recebem repasses ou tributos.")
    if any(d.status_ano(a, meta) for a in range(periodo[0], periodo[1] + 1)):
        st.info("O período inclui 2016 (incompleto no TCE-PB) ou o ano em andamento.")
    rk = d.ranking_fornecedores(cred, periodo, col, n, publicos)
    fatia = d.fatia_do_ranking(cred, rk, periodo, col, publicos)
    st.info(
        f"As {len(rk)} empresas abaixo ficaram com **{d.fmt_pct(fatia)}** do valor {metrica} a fornecedores "
        f"com CNPJ no período. Valores {_rotulo_valor(corrigido, meta)}.",
        icon="💡",
    )
    st.subheader(f"Maiores fornecedores, {periodo[0]}–{periodo[1]}" if periodo[0] != periodo[1] else f"Maiores fornecedores em {periodo[0]}")
    fig = go.Figure(go.Bar(
        x=rk[col] / 1e6, y=rk["nome_credor"].str.slice(0, 45), orientation="h",
        marker=dict(color=T["azul"], cornerradius=4),
        text=rk[col].map(d.fmt_reais), textposition="outside", cliponaxis=False,
        hovertext=[f"<b>{nm}</b><br>CNPJ {c}<br>{d.fmt_reais_inteiro(v)}" for nm, c, v in zip(rk.nome_credor, rk.cnpj_formatado, rk[col])],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    fig = _layout(fig, 34 * len(rk) + 40)
    fig.update_layout(yaxis=dict(autorange="reversed", gridcolor="rgba(0,0,0,0)"), xaxis=dict(visible=False), margin=dict(r=90))
    st.plotly_chart(fig, config={"displayModeBar": False})

    st.subheader("Buscar empresa por nome ou CNPJ")
    st.caption("Veja quanto uma empresa recebeu em todos os anos, de quais órgãos, e em quais arquivos do TCE-PB isso está.")
    termo = st.text_input("Nome ou CNPJ (mínimo 3 caracteres)", key="fo_busca", placeholder="ex.: Energisa ou 09.095.183")
    achados = d.buscar_credores(cred, termo)
    if termo and achados.empty:
        st.write("Nenhuma empresa encontrada.")
    if not achados.empty:
        opcoes = dict(zip(achados.cnpj, achados.nome_credor + " — " + achados.cnpj_formatado))
        cnpj = st.selectbox(f"{len(achados)} resultado(s)", list(opcoes), format_func=opcoes.get, key="fo_sel")
        r = d.resumo_credor(cred, cnpj, col)
        a, b = st.columns(2)
        a.metric(f"Total {metrica} ({min(r['por_ano'].index)}–{max(r['por_ano'].index)})", d.fmt_reais(r["total"]))
        b.metric("Empenhos", f"{r['n_empenhos']:,}".replace(",", "."))
        g1, g2 = st.columns(2, gap="large")
        with g1:
            st.markdown("**Por ano**")
            pa = r["por_ano"]
            fig = go.Figure(go.Bar(
                x=list(pa.index), y=pa.values / 1e6, marker=dict(color=T["azul"], cornerradius=4),
                hovertext=[f"<b>{a}</b><br>{d.fmt_reais_inteiro(v)}" for a, v in pa.items()],
                hovertemplate="%{hovertext}<extra></extra>",
            ))
            st.plotly_chart(_layout(fig, 260, "R$ milhões"), config={"displayModeBar": False})
        with g2:
            st.markdown("**Por órgão pagador**")
            po = r["por_orgao"]
            po = po[po > 0]
            st.dataframe(
                dados_bairros.tabela_br(
                    pd.DataFrame({"Órgão": [UNIDADES_GESTORAS[c][0] for c in po.index], "Valor": po.values}),
                    reais=["Valor"]),
                hide_index=True, width="stretch",
            )
        st.caption("Arquivos de origem (TCE-PB): " + ", ".join(r["arquivos"]))


def aba_licitacao(df, col, corrigido, meta):
    T = tema.atual()
    _pergunta(
        "Como as compras e contratações são feitas?",
        "Cada barra é um ano, dividida pela modalidade de licitação dos empenhos (soma 100%). "
        "Passe o mouse (ou toque) numa faixa para ver o percentual; a tabela completa está logo abaixo.",
    )
    with st.expander("O que significa cada modalidade?"):
        st.markdown(MODALIDADES_EXPLICADAS)
    sem_pessoal = st.toggle(
        "Excluir folha de pagamento e encargos", value=True, key="li_pessoal",
        help="Salários, encargos e benefícios não passam por licitação e dominariam a categoria 'Sem licitação'.",
    )
    part = d.participacao_licitacao(df, col, sem_pessoal)
    ref = max(a for a in part.index if d.status_ano(a, meta) is None)
    st.info(f"Em {ref}, as maiores fatias foram: {d.resumo_licitacao(part, ref)}.", icon="💡")
    # Legenda em HTML acima do gráfico: a do Plotly ficava por cima dos anos (embaixo) ou das barras (em cima)
    # e não quebra linha bem no celular. Mesma ordem das faixas, de baixo para cima.
    itens = "".join(
        f'<span style="display:inline-flex;align-items:center;gap:0.35rem;margin:0 0.9rem 0.3rem 0;'
        f'white-space:nowrap"><span style="width:0.8rem;height:0.8rem;border-radius:0.15rem;'
        f'background:{T["cat"][i]};display:inline-block"></span>{m}</span>'
        for i, m in enumerate(d.ORDEM_LICITACAO))
    st.markdown(f'<div style="display:flex;flex-wrap:wrap;font-size:0.88rem;margin:0.4rem 0 -0.2rem">{itens}</div>',
                unsafe_allow_html=True)
    fig = go.Figure()
    for i, m in enumerate(d.ORDEM_LICITACAO):
        fig.add_trace(go.Bar(
            x=list(part.index), y=part[m], name=m, marker=dict(color=T["cat"][i], line=dict(color=T["superficie"], width=1)),
            hovertemplate=f"<b>{m}</b><br>%{{x}}: %{{y:.1f}}%<extra></extra>",
        ))
    fig = _layout(fig, 420, "% do valor do ano")
    fig.update_layout(barmode="stack", showlegend=False)
    # todos os anos no desktop; no celular, um a cada três (senão os rótulos se sobrepõem)
    celular = dados_bairros.eh_celular(st.context.headers.get("User-Agent"))
    fig.update_xaxes(dtick=3 if celular else 1, tickangle=0)
    st.plotly_chart(fig, config={"displayModeBar": False})
    st.caption("2016 está incompleto no TCE-PB; o ano em andamento é parcial. As participações são proporções do próprio ano.")
    with st.expander("Ver em tabela"):
        st.dataframe(dados_bairros.tabela_br(part.rename_axis("Ano"), pct={c: 1 for c in part.columns}),
                     width="stretch")


def aba_mapa(dados, geo, corrigido, meta):
    T = tema.atual()
    _pergunta(
        "Onde o dinheiro aparece nos bairros?",
        tema.texto("Bairros mais escuros têm mais valor em empenhos que os citam. Bairros sem cor não são citados no "
                   "período.", T),
    )
    aj = dados_bairros.ajuste_mapa(dados_bairros.eh_celular(st.context.headers.get("User-Agent")), 620, 11.3)
    st.warning(
        "**Estimativa parcial e experimental.** O mapa mostra só empenhos cujo texto de descrição cita "
        "o nome de um bairro (ex.: \"pavimentação no bairro de Mangabeira\"). A maior parte do gasto, "
        "como folha, saúde e educação em rede, não cita bairro e não aparece aqui.",
        icon="🧪",
    )
    bairros, cob = dados["bairros"], dados["cobertura"]
    anos = sorted(cob["ano"].unique())
    periodo = st.select_slider("Período", options=anos, value=(max(anos[0], anos[-1] - 4), anos[-1]), key="ma_periodo")
    cobp = cob[cob["ano"].between(*periodo)]
    cobertura = 100 * cobp["um_bairro"].sum() / cobp["total"].sum()
    col = "empenhado_corrigido" if corrigido else "empenhado"
    v = bairros[bairros["ano"].between(*periodo)].groupby(["cd_bairro", "nm_bairro"], as_index=False)[col].sum()

    k1, k2, k3 = st.columns(3)
    k1.metric("Cobertura do valor empenhado", f"{cobertura:.1f}%".replace(".", ","),
              help="Parte do valor total empenhado no período cujo texto cita exatamente um bairro. "
                   "É o que aparece no mapa.")
    k2.metric("Associado a um único bairro (no mapa)", d.fmt_reais(v[col].sum()))
    k3.metric("Empenhos que citam 2 ou mais bairros (não entram no mapa)", d.fmt_reais(cobp["varios_bairros"].sum()),
              help="Empenhos cujo texto cita mais de um bairro de João Pessoa, como \"ruas em Mangabeira e "
                   "no Valentina\". O texto não diz quanto foi para cada bairro, e dividir o valor seria "
                   "inventar uma distribuição; por isso ficam fora do mapa.")

    todos = pd.DataFrame(
        [(f["properties"]["cd_bairro"], f["properties"]["nm_bairro"]) for f in geo["features"]],
        columns=["cd_bairro", "nm_bairro"],
    )
    m = todos.merge(v[["cd_bairro", col]], on="cd_bairro", how="left")
    com = m[m[col] > 0]
    sem = m[~(m[col] > 0)]
    fig = go.Figure()
    fig.add_trace(go.Choroplethmap(
        geojson=geo, featureidkey="properties.cd_bairro", locations=sem.cd_bairro, z=[0] * len(sem),
        colorscale=[[0, T["vazio"]], [1, T["vazio"]]], showscale=False,
        marker_line_color=T["eixo"], marker_line_width=1,
        hovertext=sem.nm_bairro + "<br>nenhum empenho cita o bairro", hovertemplate="%{hovertext}<extra></extra>",
    ))
    zmax = float((com[col] / 1e6).max()) if len(com) else 1.0
    fig.add_trace(go.Choroplethmap(
        geojson=geo, featureidkey="properties.cd_bairro", locations=com.cd_bairro, z=com[col] / 1e6,
        zmin=0, zmax=zmax, colorscale=tema.escala(T), marker_opacity=0.85,
        marker_line_color=T["superficie"], marker_line_width=1,
        colorbar=tema.barra_de_cor(aj, T, 0, zmax, lambda x: dados_bairros.fmt_dec(x, 0 if zmax >= 10 else 1), "R$ mi"),
        hovertext=[f"<b>{n}</b><br>{d.fmt_reais(x)}" for n, x in zip(com.nm_bairro, com[col])],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    tema.layout_mapa(fig, T, aj, dict(lat=-7.147, lon=-34.875))
    st.plotly_chart(fig, config={"scrollZoom": True, "displaylogo": False,
                                 "modeBarButtonsToRemove": ["select2d", "lasso2d"]})
    st.caption(
        "Regras: nomes que também são palavras comuns ou nomes de pessoas (Centro, Torre, José Américo...) "
        "só contam depois da palavra \"bairro\"; nomes precedidos de rua, avenida, praça ou escola não contam; "
        "empenhos que citam mais de um bairro ficam fora do mapa. Detalhes no README."
    )
    t = v.sort_values(col, ascending=False)
    st.dataframe(
        dados_bairros.tabela_br(pd.DataFrame({"Bairro": t["nm_bairro"].values, "Valor citado": t[col].values}),
                                reais=["Valor citado"]),
        hide_index=True, width="stretch",
    )


def _nota_receitas(ano: int, rmeta: dict) -> str:
    s = d.status_ano(ano, rmeta)
    if s == "incompleto":
        return f"⚠️ {ano}: {rmeta['anos_incompletos'][str(ano)]}."
    if s == "parcial":
        a, m = rmeta["ultimo_mes"].split("-")
        return f"⏳ {ano} está em andamento: receitas até {m}/{a}."
    return ""


def aba_receitas(dados, corrigido, meta, sem_intra):
    T = tema.atual()
    _pergunta(
        "De onde vem o dinheiro?",
        "Receitas arrecadadas pela Prefeitura e pelos demais órgãos municipais: impostos do próprio município, "
        "transferências da União e do Estado, empréstimos e outras receitas.",
    )
    if "receitas" not in dados:
        st.info("As receitas ainda não foram processadas (python -m src.process.receitas).")
        return
    rmeta = dados["receitas_meta"]
    col = "valor_corrigido" if corrigido else "valor"
    rec = d.receitas_filtradas(dados["receitas"], sem_intra)
    st.caption(
        "Valem aqui as opções de inflação e de repasses internos (com ela ligada, ficam de fora as receitas "
        "intraorçamentárias, como a contribuição patronal da Prefeitura ao IPM). As opções de valor mostrado "
        "e de poder são só das despesas: aqui entram todos os órgãos."
    )
    serie = d.receitas_por_ano(rec, col).set_index("ano")
    anos = list(serie.index)
    ano = st.columns([1, 4])[0].selectbox("Ano", anos[::-1], index=1 if len(anos) > 1 else 0, key="dr_ano")
    if nota := _nota_receitas(ano, rmeta):
        st.warning(nota)
    linha = serie.loc[ano]
    per_cap = d.por_habitante(serie["liquida"], dados["populacao"])
    frase = (f"Em {ano}, a receita líquida dos órgãos municipais foi de **{d.fmt_reais(linha['liquida'])}**")
    if pd.notna(per_cap[ano]):
        frase += f" ({d.fmt_reais_inteiro(round(per_cap[ano])).replace(',00', '')} por habitante)"
    frase += (f". Sem contar os empréstimos, **{d.fmt_pct(linha['pct_transferencias'])}** vieram de transferências "
              f"da União e do Estado e **{d.fmt_pct(linha['pct_proprios'])}** de impostos e taxas do próprio município.")
    st.info(_md(frase + f" Valores {_rotulo_valor(corrigido, meta)}."), icon="💡")
    k1, k2, k3 = st.columns(3)
    k1.metric(f"Receita líquida em {ano}", d.fmt_reais(linha["liquida"]),
              help="Receitas menos as deduções (sobretudo a parte que vai para o FUNDEB). É o número que o "
                   "município declara ao Tesouro.")
    k2.metric("Deduções", d.fmt_reais(linha["deducoes"]),
              help="Parte da receita que não fica com o município: a contribuição ao FUNDEB, que volta como "
                   "transferência do fundo, e outras deduções.")
    k3.metric("Empréstimos (operações de crédito)", d.fmt_reais(linha["Operações de crédito"]),
              help="Dinheiro de empréstimos e financiamentos. Entra no caixa, mas não é arrecadação: "
                   "será pago depois, com juros.")

    c1, c2 = st.columns(2, gap="large")
    with c1:
        st.subheader("Por grupo")
        st.caption(_md(f"Receita de {ano} antes das deduções. Valores {_rotulo_valor(corrigido, meta)}."))
        g = pd.DataFrame({"rotulo": d.GRUPOS_RECEITA, "valor": [linha[x] for x in d.GRUPOS_RECEITA]})
        g = g[g["valor"] > 0]
        g["pct"] = 100 * g["valor"] / g["valor"].sum()
        st.plotly_chart(_barras(list(g["rotulo"]), g["valor"], g["pct"], resto_claro=False), config={"displayModeBar": False},
                        key="dr_grupos")
    with c2:
        st.subheader("Principais fontes")
        st.caption(_md(f"Receita de {ano} antes das deduções, por item."))
        itens = d.receitas_do_ano(rec, ano, col)
        itens["rotulo"] = itens["item"]
        itens["hover"] = itens["item"] + " (" + itens["grupo"] + ")"
        itens = _primeiros(itens, 10, "Outras {n} fontes")
        st.plotly_chart(_barras(list(itens["rotulo"]), itens["valor"], itens["pct"], list(itens["hover"])),
                        config={"displayModeBar": False}, key="dr_itens")

    st.subheader("Dependência de transferências, ano a ano")
    st.caption("Parte da receita (sem empréstimos e antes das deduções) que vem de transferências e de impostos "
               "e taxas próprios. Só anos completos; 2016 fica de fora (dados incompletos).")
    # anos fora (2016, ano em andamento) ficam vazios, para a linha não ligar 2015 a 2017
    comp = serie.where(pd.Series([d.status_ano(a, rmeta) is None for a in serie.index], index=serie.index), axis=0)
    comp = comp[comp.index != rmeta["ano_parcial"]]
    fig = go.Figure()
    for coluna_, nome, cor in [("pct_transferencias", "Transferências", T["azul"]),
                               ("pct_proprios", "Impostos e taxas próprios", T["verde"])]:
        fig.add_trace(go.Scatter(
            x=list(comp.index), y=comp[coluna_], mode="lines+markers", name=nome, connectgaps=False,
            line=dict(color=cor, width=2), marker=dict(size=7, color=cor),
            hovertext=[f"<b>{a}</b><br>{nome}: {d.fmt_pct(v, 1)}" if pd.notna(v) else "" for a, v in comp[coluna_].items()],
            hovertemplate="%{hovertext}<extra></extra>",
        ))
    fig = _layout(fig, eixo_y="% da receita")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=1.12, x=0, font=dict(color=T["tinta"])),
                      yaxis=dict(range=[0, 100]))
    st.plotly_chart(fig, config={"displayModeBar": False}, key="dr_dependencia")

    with st.expander("Tabela por ano"):
        t = serie.reset_index()
        st.dataframe(
            pd.DataFrame({
                "Ano": t["ano"].astype(str),
                "Impostos e taxas próprios": t["Impostos e taxas próprios"],
                "Transferências": t["Transferências"],
                "Outras receitas": t["Outras receitas"],
                "Empréstimos": t["Operações de crédito"],
                "Deduções": t["deducoes"],
                "Receita líquida": t["liquida"],
                "Situação": [d.status_ano(a, rmeta) or "" for a in t["ano"]],
            }).iloc[::-1].pipe(dados_bairros.tabela_br, reais=["Impostos e taxas próprios", "Transferências",
                                                                "Outras receitas", "Empréstimos", "Deduções",
                                                                "Receita líquida"]),
            hide_index=True, width="stretch",
        )
    with st.expander("Conferência com o Tesouro e arquivos de origem"):
        st.markdown(
            "Receita líquida anual do TCE-PB frente à declarada ao Tesouro (SICONFI, DCA Anexo I-C), com todos os "
            "órgãos e as receitas intraorçamentárias. O Tesouro tem essa declaração de 2014 em diante."
        )
        v = dados["receitas_validacao"].dropna(subset=["siconfi_liquida"]).copy()
        exc = {int(k): x for k, x in rmeta["excecoes_siconfi"].items()}
        tol = d.fmt_pct(rmeta["tolerancia_siconfi_pct"], 1)
        st.dataframe(
            pd.DataFrame({
                "Ano": v["ano"].astype(str).values,
                "TCE-PB": v["tce_liquida"].values,
                "SICONFI": v["siconfi_liquida"].values,
                "Diferença": v["diferenca_pct"].values,
                "Situação": [exc.get(a, f"dentro da tolerância de {tol}") for a in v["ano"]],
            }).pipe(dados_bairros.tabela_br, reais=["TCE-PB", "SICONFI"], pct_sinal={"Diferença": 2}),
            hide_index=True, width="stretch",
        )
        st.dataframe(pd.DataFrame([{"arquivo": k, "baixado em (UTC)": x["baixado_em"], "url": x["url"]}
                                   for k, x in rmeta["arquivos_brutos"].items()]),
                     hide_index=True, width="stretch")
        st.caption(f"Receitas processadas em {rmeta['gerado_em']} (UTC). Regras e limitações em "
                   f"[docs/receitas.md]({tema.REPOSITORIO}/blob/main/docs/receitas.md).")


def _tabela_orcamento(df: pd.DataFrame, primeira: dict) -> None:
    nomes = primeira | {"dotacao_inicial": "Dotação inicial (LOA)", "dotacao_atualizada": "Dotação atualizada",
                        "variacao_dotacao": "Variação da dotação", "empenhado": "Empenhado",
                        "pct_empenhado": "% empenhado", "liquidado": "Liquidado", "pct_liquidado": "% liquidado"}
    t = df[list(nomes)].rename(columns=nomes)
    st.dataframe(dados_bairros.tabela_br(t, reais=["Dotação inicial (LOA)", "Dotação atualizada", "Empenhado",
                                                   "Liquidado"],
                                         pct={"% empenhado": 0, "% liquidado": 0},
                                         pct_sinal={"Variação da dotação": 0}),
                 hide_index=True, width="stretch")


def aba_orcamento(dados):
    _pergunta(
        "Quanto foi orçado e quanto foi executado em cada área?",
        "O orçamento aprovado pela Câmara (LOA), como ficou depois das mudanças do ano e quanto foi de fato "
        "empenhado e liquidado, por função de governo, como o município declara ao Tesouro Nacional (RREO).",
    )
    if "orcamento" not in dados:
        st.info("O orçamento por função ainda não foi processado (python -m src.process.orcamento).")
        return
    fun, tot, ometa = dados["orcamento"], dados["orcamento_total"], dados["orcamento_meta"]
    st.caption("Município inteiro (Prefeitura, fundos, autarquias e Câmara), sem as despesas intraorçamentárias. "
               "Valores **declarados** e sem correção pela inflação: as opções do topo da página não se aplicam a "
               "esta aba.")
    with st.expander("O que significa cada coluna?"):
        st.markdown(
            "- **Dotação inicial:** o valor que a Lei Orçamentária Anual (LOA) aprovou para a área.\n"
            "- **Dotação atualizada:** a dotação depois dos créditos adicionais (suplementares, especiais e "
            "extraordinários) e dos remanejamentos do ano. A Prefeitura pode remanejar parte do orçamento por "
            "decreto, dentro do limite que a própria LOA autoriza.\n"
            "- **Empenhado:** despesa comprometida (contratos e reservas).\n"
            "- **Liquidado:** despesa com a entrega ou o serviço já reconhecidos.\n"
            "- **% empenhado:** empenhado sobre a dotação atualizada. Abaixo de 100% não quer dizer dinheiro "
            "guardado: a dotação é um teto de gasto, e parte dela depende de receitas que podem não se confirmar."
        )
    anos = sorted(tot["ano"].unique(), reverse=True)
    ano = st.columns([1, 4])[0].selectbox("Ano", anos, key="or_ano")
    linha = tot[tot["ano"] == ano].iloc[0]
    if not bool(linha["ano_completo"]):
        st.warning(f"⏳ {ano} está em andamento: empenhado e liquidado vão até o {int(linha['bimestre'])}º bimestre.")
    t = dor.com_percentuais(tot[tot["ano"] == ano]).iloc[0]
    k = st.columns(4)
    k[0].metric("Dotação inicial (LOA)", d.fmt_reais(t["dotacao_inicial"]))
    k[1].metric("Dotação atualizada", d.fmt_reais(t["dotacao_atualizada"]),
                delta=dados_bairros.fmt_pct(t["variacao_dotacao"], 1, sinal=True), delta_color="off",
                help="Variação em relação à dotação inicial.")
    k[2].metric("Empenhado", d.fmt_reais(t["empenhado"]),
                help=f"{d.fmt_pct(t['pct_empenhado'], 1)} da dotação atualizada")
    k[3].metric("Liquidado", d.fmt_reais(t["liquidado"]),
                help=f"{d.fmt_pct(t['pct_liquidado'], 1)} da dotação atualizada")
    st.caption(_md(f"Empenhado: {d.fmt_pct(t['pct_empenhado'], 1)} da dotação atualizada; liquidado: "
                   f"{d.fmt_pct(t['pct_liquidado'], 1)}."))

    st.markdown(f"#### Por função em {ano}")
    f = dor.do_ano(fun, ano)
    _tabela_orcamento(f, {"funcao": "Função"})
    avisos = f[f["aviso"] != ""]
    for _, a in avisos.iterrows():
        st.caption(_md(f"⚠️ {a['funcao']}: {a['aviso']}; o número fica como declarado."))

    st.markdown(f"#### O que mais mudou entre a LOA e a dotação atualizada em {ano}")
    ganhos, perdas = dor.maiores_variacoes(fun, ano)
    c1, c2 = st.columns(2)
    for col, df_, titulo in ((c1, ganhos, "Ganharam dotação"), (c2, perdas, "Perderam dotação")):
        with col:
            st.markdown(f"**{titulo}**")
            if df_.empty:
                st.caption("Nenhuma função.")
                continue
            st.dataframe(dados_bairros.tabela_br(
                df_[["funcao", "dotacao_inicial", "diferenca", "variacao_dotacao"]].rename(columns={
                    "funcao": "Função", "dotacao_inicial": "LOA", "diferenca": "Diferença",
                    "variacao_dotacao": "Variação"}),
                reais=["LOA", "Diferença"], pct_sinal={"Variação": 0}), hide_index=True, width="stretch")
    st.caption(_md("Só funções com pelo menos R$ 1 milhão na LOA. A Reserva de Contingência existe para cobrir "
                   "despesas imprevistas e costuma ser remanejada para outras funções ao longo do ano. Mudança grande "
                   "na dotação não é irregular: créditos adicionais são previstos em lei (Lei 4.320/1964, arts. 40 a "
                   "46) e podem vir de receitas novas, como convênios e empréstimos."))

    st.markdown("#### Ano a ano (município inteiro)")
    aa = dor.ano_a_ano(tot)
    parciais = aa.loc[~aa["ano_completo"].astype(bool)]
    aa["ano"] = [f"{a}*" if not c else str(a) for a, c in zip(aa["ano"], aa["ano_completo"])]
    _tabela_orcamento(aa, {"ano": "Ano"})
    for _, pz in parciais.iterrows():
        st.caption(f"\* {int(pz['ano'])}: empenhado e liquidado até o {int(pz['bimestre'])}º bimestre.")
    with st.expander("Limitações e arquivos de origem"):
        st.markdown(
            "- **Só por função, não por órgão:** a dotação por secretaria está só no texto da LOA, que no SAPL da "
            "Câmara é imagem digitalizada. O gasto por órgão está na aba \"Por órgão\".\n"
            "- **Diferença para as outras abas:** as demais abas somam os empenhos declarados ao TCE-PB; esta usa o "
            "relatório entregue ao Tesouro. A soma das funções confere com o total do relatório em todos os anos.\n"
            "- **Inconsistências da fonte:** em 2016 e 2021 a Previdência Social tem liquidado maior que o "
            "empenhado, e em 2021 a função Legislativa tem empenhado maior que a dotação atualizada. Os números "
            "ficam como declarados.")
        st.dataframe(pd.DataFrame([{"arquivo": k, "baixado em (UTC)": x["baixado_em"], "url": x["url"]}
                                   for k, x in ometa["arquivos_brutos"].items()]), hide_index=True, width="stretch")
        st.caption(f"Processado em {ometa['gerado_em']} (UTC). Regras completas em "
                   f"[docs/orcamento.md]({tema.REPOSITORIO}/blob/main/docs/orcamento.md).")


def _barra_limite(pct: float, alerta: float, prudencial: float, maximo: float, T: dict) -> str:
    """Barra do % de pessoal até o limite máximo, com as marcas de alerta e prudencial."""
    escala = max(maximo, pct) * 1.05

    def pos(x):
        return 100 * x / escala

    cor = T["verde"] if pct <= alerta else T["vermelho"]
    marcas = "".join(
        f"<div style='position:absolute;left:{pos(v):.1f}%;top:-3px;width:2px;height:16px;background:{c}'></div>"
        for v, c in ((alerta, T["cat"][1]), (prudencial, T["cat"][1]), (maximo, T["tinta"]))
    )
    rotulos = (
        f"<div style='position:relative;height:1.2rem;font-size:.8rem;opacity:.8'>"
        f"<span style='position:absolute;left:0'>0%</span>"
        f"<span style='position:absolute;left:{pos(alerta):.1f}%;transform:translateX(-100%);color:{T['cat'][1]}'>"
        f"Alerta {d.fmt_pct(alerta, 1)}</span>"
        f"<span style='position:absolute;left:{pos(maximo):.1f}%;transform:translateX(-50%)'>Máx. {d.fmt_pct(maximo)}</span>"
        f"</div>"
    )
    return (f"<div style='position:relative;background:{T['grade']};border-radius:6px;height:10px;margin:.6rem 0 .3rem'>"
            f"<div style='width:{pos(pct):.1f}%;background:{cor};height:10px;border-radius:6px'></div>"
            f"{marcas}</div>{rotulos}")


def _situacao(texto: str, ok: bool, T: dict) -> str:
    cor = T["verde"] if ok else T["vermelho"]
    return (f"<p style='opacity:.7;margin-bottom:.2rem'>Situação</p>"
            f"<p style='color:{cor};font-weight:600;font-size:1.1rem'>{texto}</p>")


def aba_contas(dados):
    T = tema.atual()
    _pergunta(
        "A Prefeitura cumpre os limites e mínimos da lei?",
        "Índices que o Poder Executivo declara ao Tesouro Nacional (SICONFI) nos relatórios fiscais exigidos pela "
        "Lei de Responsabilidade Fiscal: o RGF, a cada quadrimestre, e o RREO, a cada bimestre.",
    )
    if "contas" not in dados:
        st.info("A prestação de contas ainda não foi processada (python -m src.process.contas).")
        return
    cmeta = dados["contas_meta"]
    st.caption("Valores **declarados** pelo município, na versão mais recente de cada relatório. Comparar com o "
               "limite da lei não é juízo de regularidade: o TCE-PB analisa as contas e pode calcular de outra forma. "
               "As opções do topo da página não se aplicam a esta aba.")
    with st.expander("O que significa cada índice?"):
        st.markdown(
            "- **Receita Corrente Líquida (RCL):** a receita do ano (últimos 12 meses), descontadas as "
            "transferências obrigatórias. É a base dos limites.\n"
            "- **Despesa com pessoal:** salários, encargos e aposentadorias do Executivo nos últimos 12 meses, em % "
            "da RCL. Limite máximo de **54%** (LRF, art. 20, III, b). Acima de 90% do limite (**48,6%**), o Tribunal "
            "de Contas emite alerta; acima de 95% (**51,3%**, limite prudencial), ficam proibidos novos cargos e "
            "aumentos (art. 22).\n"
            "- **Dívida consolidada líquida:** dívidas de longo prazo menos o dinheiro em caixa. Negativa quando o "
            "caixa é maior que a dívida. Limite de **120% da RCL** (Resolução do Senado 40/2001).\n"
            "- **Saúde:** parte da receita de impostos aplicada em ações e serviços públicos de saúde. Mínimo de "
            "**15%** (Lei Complementar 141/2012, art. 7º).\n"
            "- **Educação:** parte da receita de impostos aplicada na manutenção e no desenvolvimento do ensino. "
            "Mínimo de **25%** (Constituição, art. 212).\n"
            "- **FUNDEB na remuneração:** parte do FUNDEB paga aos profissionais da educação. Mínimo de **60%** até "
            "2020 e **70%** desde 2021 (Lei 14.113/2020, art. 26).\n"
            "- **Resultado primário:** receitas menos despesas, sem juros da dívida, comparado à meta da Lei de "
            "Diretrizes Orçamentárias (LDO)."
        )
    anual = d.contas_por_ano(dados["contas"]).set_index("ano")
    anos = list(anual.index)
    ano = st.columns([1, 4])[0].selectbox("Ano", anos[::-1], index=1 if len(anos) > 1 else 0, key="dc_ano")
    r = anual.loc[ano]
    parcial = r["rreo_periodo"] != "6º bimestre" or r["rgf_periodo"] != "3º quadrimestre"
    if parcial:
        st.warning(f"⏳ {ano} está em andamento: RGF do {r['rgf_periodo']} e RREO do {r['rreo_periodo']}. Os mínimos "
                   "de saúde, educação e FUNDEB valem para o ano inteiro; o percentual ainda não é o final.")

    with st.container(border=True):
        st.markdown(f"**Despesa com pessoal do Executivo** · RGF do {r['rgf_periodo']} de {ano}")
        sit = d.situacao_pessoal(r["rgf_pessoal_pct"], r["rgf_limite_alerta_pct"], r["rgf_limite_prudencial_pct"],
                                 r["rgf_limite_maximo_pct"])
        k = st.columns(3)
        k[0].metric("Gasto com pessoal (12 meses)", d.fmt_reais(r["rgf_pessoal_valor"]))
        k[1].metric("% da Receita Corrente Líquida", d.fmt_pct(r["rgf_pessoal_pct"], 2),
                    help="Até 2016, sobre a RCL; desde 2017, sobre a RCL ajustada, como o próprio relatório.")
        k[2].markdown(_situacao(sit, sit == "Dentro do limite", T), unsafe_allow_html=True)
        st.markdown(_barra_limite(r["rgf_pessoal_pct"], r["rgf_limite_alerta_pct"], r["rgf_limite_prudencial_pct"],
                                  r["rgf_limite_maximo_pct"], T), unsafe_allow_html=True)
        st.caption(_md(f"Marcas: alerta ({d.fmt_pct(r['rgf_limite_alerta_pct'], 1)}), prudencial "
                       f"({d.fmt_pct(r['rgf_limite_prudencial_pct'], 1)}) e máximo "
                       f"({d.fmt_pct(r['rgf_limite_maximo_pct'])}). RCL usada no cálculo: {d.fmt_reais(r['rgf_pessoal_base'])}."))

    st.markdown(f"**Mínimos constitucionais e legais** · RREO do {r['rreo_periodo']} de {ano}")
    cols = st.columns(3)
    minimos = [("Saúde", r["rreo_saude_pct"], 15.0), ("Educação", r["rreo_educacao_pct"], 25.0),
               ("FUNDEB na remuneração", r["rreo_fundeb_pct"], r["rreo_fundeb_minimo_pct"] if pd.notna(
                   r["rreo_fundeb_minimo_pct"]) else (60.0 if ano <= 2020 else 70.0))]
    for c, (nome, pct, minimo) in zip(cols, minimos):
        with c.container(border=True):
            st.metric(nome, "—" if pd.isna(pct) else d.fmt_pct(pct, 2), help=f"Mínimo: {d.fmt_pct(minimo)}.")
            sit = d.situacao_minimo(pct, minimo)
            if parcial and pd.notna(pct):
                st.caption(f"Mínimo de {d.fmt_pct(minimo)} no ano; ano em andamento.")
            elif pd.isna(pct):
                st.caption(f"Mínimo de {d.fmt_pct(minimo)}. Não informado no relatório deste ano.")
            else:
                st.markdown(_situacao(f"{sit} de {d.fmt_pct(minimo)}", sit == "Acima do mínimo", T),
                            unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1.container(border=True):
        st.markdown(f"**Dívida consolidada líquida** · RGF do {r['rgf_periodo']}")
        k = st.columns(2)
        k[0].metric("Valor", "—" if pd.isna(r["rgf_divida_valor"]) else d.fmt_reais(r["rgf_divida_valor"]))
        k[1].metric("% da RCL", "—" if pd.isna(r["rgf_divida_pct"]) else d.fmt_pct(r["rgf_divida_pct"], 2).replace("-", "−"),
                    help="Limite de 120% da RCL (Resolução do Senado 40/2001).")
        if bool(r["rgf_divida_inconsistente"]):
            st.warning("Neste relatório, o % publicado não corresponde ao valor dividido pela RCL. O painel mostra "
                       "os dois como declarados.")
        elif pd.isna(r["rgf_divida_pct"]):
            st.caption("O relatório deste ano não traz o % da dívida sobre a RCL.")
        else:
            st.caption("Negativa: o dinheiro em caixa é maior que a dívida." if r["rgf_divida_pct"] < 0
                       else "Limite de 120% da RCL.")
    with c2.container(border=True):
        st.markdown(f"**Resultado primário (sem RPPS)** · RREO do {r['rreo_periodo']}")
        if pd.isna(r["rreo_primario_valor"]):
            st.caption("Só de 2023 em diante: antes, a metodologia era outra e a série não é comparável.")
        else:
            k = st.columns(2)
            k[0].metric("Apurado", d.fmt_reais(r["rreo_primario_valor"]))
            k[1].metric("Meta da LDO", "—" if pd.isna(r["rreo_primario_meta"]) else d.fmt_reais(r["rreo_primario_meta"]))
            if pd.isna(r["rreo_primario_meta"]):
                st.caption("O relatório deste ano não traz a meta.")
            elif r["rreo_primario_valor"] < 0:
                st.caption("Negativo: as despesas primárias (sem juros da dívida) foram maiores que as receitas primárias.")
            else:
                st.caption("Positivo: as receitas primárias foram maiores que as despesas primárias (sem juros da dívida).")

    st.subheader("Despesa com pessoal, quadrimestre a quadrimestre")
    st.caption("% da RCL nos últimos 12 meses, com os limites da LRF.")
    rgf = dados["contas"][dados["contas"]["relatorio"] == "RGF"].dropna(subset=["pessoal_pct"])
    rotulo = rgf["ano"].astype(str) + " " + rgf["periodo"].str[0] + "º q."
    fig = go.Figure(go.Scatter(
        x=rotulo, y=rgf["pessoal_pct"], mode="lines+markers", line=dict(color=T["azul"], width=2),
        marker=dict(size=6, color=T["azul"]),
        hovertext=[f"<b>{a}</b><br>{d.fmt_pct(v, 2)} da RCL" for a, v in zip(rotulo, rgf["pessoal_pct"])],
        hovertemplate="%{hovertext}<extra></extra>",
    ))
    for v, nome, cor in ((54, "máximo 54%", T["vermelho"]), (51.3, "prudencial 51,3%", T["cat"][1]),
                         (48.6, "alerta 48,6%", T["cat"][1])):
        fig.add_hline(y=v, line=dict(color=cor, width=1, dash="dot"), annotation_text=nome,
                      annotation_position="top left", annotation_font=dict(color=cor, size=11))
    fig = _layout(fig, eixo_y="% da RCL")
    fig.update_xaxes(tickangle=-45, nticks=12)
    fig.update_yaxes(range=[40, 62])
    st.plotly_chart(fig, config={"displayModeBar": False}, key="dc_pessoal")

    with st.expander("Tabela por ano"):
        t = anual.reset_index()
        st.dataframe(
            pd.DataFrame({
                "Ano": t["ano"].astype(str),
                "Pessoal (% RCL)": t["rgf_pessoal_pct"],
                "Dívida (% RCL)": t["rgf_divida_pct"],
                "Saúde": t["rreo_saude_pct"],
                "Educação": t["rreo_educacao_pct"],
                "FUNDEB": t["rreo_fundeb_pct"],
                "Relatórios": "RGF " + t["rgf_periodo"].str[0] + "º q. · RREO " + t["rreo_periodo"].str[0] + "º bim.",
            }).iloc[::-1].pipe(dados_bairros.tabela_br, pct={"Pessoal (% RCL)": 2, "Dívida (% RCL)": 2, "Saúde": 2,
                                                             "Educação": 2, "FUNDEB": 2}),
            hide_index=True, width="stretch",
        )
    with st.expander("Limitações, base legal e arquivos de origem"):
        obs = cmeta["observacoes"]
        st.markdown(
            f"- **Valores:** {obs['valores']}.\n"
            f"- **Base do % de pessoal:** {obs['pessoal_base']}.\n"
            f"- **Dívida:** {obs['divida_2017_2018']}. Em alguns relatórios o % publicado não corresponde ao valor "
            "dividido pela RCL (sinal trocado ou % de outra versão); o painel avisa quando o ano escolhido é um deles.\n"
            f"- **FUNDEB:** {obs['fundeb_2019_2020']}.\n"
            f"- **Resultado primário:** {obs['primario']}.\n"
            "- **Prazo de entrega:** o Tesouro guarda só a data da versão atual de cada relatório; não dá para dizer "
            "se a original saiu no prazo.\n"
            "- **Parecer prévio do TCE-PB sobre as contas do prefeito:** não está nos dados abertos do Tribunal; a "
            "consulta é pelo [Tramita](https://tramita.tce.pb.gov.br/tramita/)."
        )
        st.dataframe(pd.DataFrame([{"índice": k, "limite ou mínimo": v["limite"], "base legal": v["base_legal"]}
                                   for k, v in cmeta["limites"].items()]), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame([{"arquivo": k, "baixado em (UTC)": x["baixado_em"], "url": x["url"]}
                                   for k, x in cmeta["arquivos_brutos"].items()]), hide_index=True, width="stretch")
        st.caption(f"Processado em {cmeta['gerado_em']} (UTC). Regras completas em "
                   f"[docs/contas.md]({tema.REPOSITORIO}/blob/main/docs/contas.md).")


def aba_sobre(dados, meta):
    st.markdown(
        f"""
{AVISO} O painel mostra **para onde vai o dinheiro**; não faz juízo sobre a regularidade de nenhuma despesa.

**Fonte.** Empenhos de todos os órgãos municipais de João Pessoa (Prefeitura, fundos, autarquias,
fundações e Câmara) no portal de dados abertos do TCE-PB, de 2009 a {pd.Timestamp(meta['ultima_data_de_empenho']).strftime('%d/%m/%Y')}.
O valor **empenhado** é o compromisso de gasto; o **pago** é o que de fato saiu do caixa.
Anulações já vêm descontadas pelo TCE-PB.

**Transferências entre órgãos do município** (por exemplo, a contribuição da Prefeitura à previdência
municipal) contam o mesmo dinheiro duas vezes; por padrão ficam de fora (opção no topo da página).

**Correção pela inflação:** IPCA (IBGE) até {meta['ipca']['mes_referencia']}. Todos os gráficos dizem se o
valor é nominal ou corrigido.

**Pessoas físicas:** CPF mascarado e nome omitido; não há rankings nem busca de pessoas.
"""
    )
    st.markdown("**Conferência com o total declarado ao Tesouro (SICONFI)**")
    v = dados["validacao"].dropna(subset=["siconfi_empenhado"]).copy()
    v["Situação"] = v["ano"].map(lambda a: EXCECOES_SICONFI.get(a, "dentro da tolerância de 0,2%"))
    st.dataframe(
        pd.DataFrame({
            "Ano": v["ano"].astype(str).values,
            "TCE-PB": v["tce_empenhado"].values,
            "SICONFI": v["siconfi_empenhado"].values,
            "Diferença": v["diferenca_pct"].values,
            "Situação": v["Situação"].values,
        }).pipe(dados_bairros.tabela_br, reais=["TCE-PB", "SICONFI"], pct_sinal={"Diferença": 2}),
        hide_index=True, width="stretch",
    )
    arquivos = pd.DataFrame(
        [{"arquivo": k, "baixado em (UTC)": x["baixado_em"], "url": x["url"]}
         for k, x in meta["arquivos_brutos"].items() if k.startswith("tce_pb/despesas")]
    )
    with st.expander("Arquivos de origem"):
        st.dataframe(arquivos, hide_index=True, width="stretch")
    st.caption(f"Dados processados em {meta['gerado_em']} (UTC). Metodologia completa no [README do repositório]({tema.REPOSITORIO}#readme).")


def main() -> None:
    dados, geo = _carregar()
    meta = dados["meta"]
    tema.preparar_pagina(tema.atual())
    ult = pd.Timestamp(meta["ultima_data_de_empenho"]).strftime("%d/%m/%Y")
    tema.cabecalho("Para onde vai o dinheiro de João Pessoa",
                   f"Despesas dos órgãos municipais, de 2009 a {ult}. {AVISO}", pagina="dinheiro")
    with st.expander("Entenda os termos usados nesta página"):
        st.markdown(GLOSSARIO)

    filtros = st.container(border=True)
    filtros.markdown('<p class="rx-kicker">Opções (valem para todas as abas)</p>', unsafe_allow_html=True)
    c1, c2, c3, c4 = filtros.columns([1.3, 1.6, 1.8, 2])
    metrica = c1.radio(
        "Valor mostrado", ["empenhado", "pago"],
        format_func={"empenhado": "Empenhado", "pago": "Pago"}.get, horizontal=True, key="g_metrica",
        help="Empenhado: dinheiro reservado para a despesa (compromisso). Pago: o que já saiu do caixa.",
    )
    corrigido = c2.radio(
        "Inflação", [True, False], format_func=lambda x: "Corrigido pelo IPCA" if x else "Sem correção",
        horizontal=True, key="g_corr",
        help="Corrigido: todos os anos no poder de compra de hoje, bom para comparar anos. "
             "Sem correção: valores da época.",
    )
    poder = c3.selectbox("Poder", list(ORGAOS), format_func=ORGAOS.get, key="g_poder")
    sem_intra = c4.toggle(
        "Sem dupla contagem de repasses internos", value=True, key="g_intra",
        help="Repasses entre órgãos do próprio município, como a contribuição da Prefeitura à previdência "
             "dos servidores (IPM), aparecem como gasto da Prefeitura e depois como gasto do IPM. Com a "
             "opção ligada, o mesmo dinheiro não é contado duas vezes.",
    )
    col = d.coluna(metrica, corrigido)
    df = d.filtrar(dados["cubo"], poder, sem_intra)

    abas = st.tabs(["Visão geral", "Por área", "Por órgão", "Fornecedores", "Licitação", "Mapa (experimental)",
                    "De onde vem o dinheiro", "Orçado × executado", "Prestação de contas", "Sobre os dados"])
    with abas[0]:
        aba_visao_geral(df, dados, col, corrigido, meta, metrica)
    with abas[1]:
        aba_por_area(df, col, corrigido, meta)
    with abas[2]:
        aba_por_orgao(dados, col, corrigido, meta, poder, sem_intra)
    with abas[3]:
        aba_fornecedores(dados, metrica, corrigido, meta, poder)
    with abas[4]:
        aba_licitacao(df, col, corrigido, meta)
    with abas[5]:
        aba_mapa(dados, geo, corrigido, meta)
    with abas[6]:
        aba_receitas(dados, corrigido, meta, sem_intra)
    with abas[7]:
        aba_orcamento(dados)
    with abas[8]:
        aba_contas(dados)
    with abas[9]:
        aba_sobre(dados, meta)
