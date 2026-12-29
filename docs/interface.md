# Interface do site

[← Voltar ao README](../README.md)

Como as páginas estão organizadas, o tema claro e escuro e o uso no celular.

## Identidade visual

O site tem uma identidade própria, chamada **Sol nascente**: João Pessoa é a cidade onde o sol nasce
primeiro nas Américas. A marca é um sol nascendo sobre o mar, em azul-marinho e laranja.

- **Marca:** `static/logo-icone.svg` (ícone, usado no canto do menu, no rodapé e como favicon,
  `static/favicon.png`) e `static/logo.svg` / `static/logo-escuro.svg` (ícone com o nome, para o tema claro
  e o escuro). O nome está em contornos, então o arquivo não depende de fonte instalada.
- **Fontes:** *Bricolage Grotesque* nos títulos e nos números em destaque, *Inter* no texto, nas tabelas e
  nos controles. As duas são servidas pelo próprio app (`static/fonts`, `server.enableStaticServing`),
  sem chamada ao Google Fonts, e estão sob a licença SIL Open Font License (`static/fonts/OFL-*.txt`).
- **Cores da marca** (`marca_*` em `src/app/tema.py`): azul-marinho `#0f2440` nos títulos e no texto do
  tema claro; laranja do sol `#e8692f` (claro) e `#f07a3e` (escuro) só em detalhes, como o ponto do
  marcador, o traço dos títulos de seção e a linha do horizonte; para texto em laranja, tons com contraste
  de pelo menos 4,5:1 (`#b4501c` no claro, `#f39a6b` no escuro). As cores dos mapas e dos gráficos
  continuam as da paleta validada: a identidade não muda o significado de nenhuma cor de dado.
- **Cabeçalho das páginas** (`tema.cabecalho`): um marcador com o tema da página (Território e população,
  Serviços públicos, Orçamento da cidade, Poder Executivo, Poder Legislativo), o título, o resumo em texto
  maior e a "linha do horizonte", um traço cinza com o começo em laranja.
- **Componentes:** cantos arredondados (0,75 rem) e botões em pílula; títulos de seção (`####`) com um traço
  laranja à esquerda; números (`st.metric`) com o valor na fonte dos títulos; cabeçalho das tabelas em
  fundo azulado; aba selecionada e página atual do menu destacadas.
- **Rodapé:** a marca, o que é o projeto e três links (código, metodologia e fontes, sugerir ou reportar
  um erro).

## Organização das páginas

Nas páginas de bairros, serviços e despesas, o mapa (ou as opções, na de despesas) fica na primeira tela, e o resto fica em abas
logo abaixo, em vez de uma página longa:

- **Bairros e população:** cor do mapa numa lista; painel do bairro em três cartões (população,
  território, renda e saneamento); abas *Quem cresceu e quem perdeu*, *Tabela completa* e *Sobre os dados*.
- **Serviços e acesso:** indicadores agrupados na lista "Cor do mapa" (distância, saúde, educação);
  painel do bairro em cartões (índice e área verde, distâncias, serviços por 10 mil moradores); abas
  *Mais gente, menos serviços*, *Índice de acesso*, *Matrículas*, *Renda e acesso*, *Gasto em saúde e
  educação* e *Fontes e limitações*.
- **Para onde vai o dinheiro:** as opções que valem para todas as abas ficam num quadro próprio. Em *Por
  área* e *Por órgão*, barras horizontais da maior para a menor, com valor e porcentagem escritos (as 14
  maiores e o resto somado), e um seletor logo abaixo para ver as subfunções da área ou as unidades do
  órgão. Esses gráficos eram mapas de retângulos (treemap), em que dois ou três retângulos ocupavam
  quase tudo e os demais ficavam ilegíveis. Em *Licitação*, a legenda fica acima do gráfico, em HTML,
  quebrando linha no celular (a do Plotly cobria os anos ou as barras). *Orçado × executado* é só de tabelas
  (por função, o que mais mudou entre a LOA e a dotação atualizada, ano a ano), com os valores do RREO.
- **Prefeitura:** abas *Prefeito e vice*, *Servidores*, *Licitações*, *Obras*, *Leis*, *Previdência*, *Eleição
  de 2024*, *Campanha*, *Bens declarados* e *Sobre os dados*. *Obras* tem filtros (situação, órgão, bairro e
  busca), cartões, tabelas e o detalhe de uma obra (medições e empenhos por credor, com link para o GeoPB);
  *Previdência*, cartões (CRP, segurados, resultados atuarial e financeiro) e tabelas.
- **Câmara Municipal:** seções em dois níveis no topo: seis grupos (*Vereadores*, *Produção
  legislativa*, *Plenário e comissões*, *Bairros e emendas*, *Gestão e contas*, *Sobre os dados*) e, dentro
  de cada grupo, as seções. A seção aberta vai para a URL (`?secao=Presença`), para o link poder ser
  compartilhado. Listas em vez de gráficos agregados. Em *Vereadores*, busca por nome ou partido e cards
  em ordem alfabética, em fileiras de três (no celular, um embaixo do outro, na mesma ordem), com os
  números numa grade de três colunas também no celular; e o perfil de cada vereador ("Ver perfil", com
  link direto `?vereador=ID`). Em *Produção legislativa*, a *Visão geral* mostra os projetos de lei por origem (quantos viraram lei e a mediana de dias até a lei), os temas dos projetos e as matérias por tipo e ano, em tabelas. Em *Gestão e contas*, *Licitações* lista cada licitação da Câmara com modalidade, objeto, data e vencedores, com busca e filtros. As listas (projetos, indicações, requerimentos, votos, leis, resoluções, decretos
  legislativos) têm busca sem acento, filtro de ano e de vereador, 20 itens por página e os mais recentes primeiro. *Pedidos por
  bairro* mostra no mapa os requerimentos de obras por bairro, e *Emendas impositivas*, o valor de cada
  emenda e os empenhos que a citam. *Pautas e atas* traz a ata, o vídeo (quando cadastrado) e a presença
  na ata de cada sessão; *Presença*, uma tabela por vereador em ordem alfabética; *Votações nas
  comissões*, os votos nominais com filtro de comissão, vereador e votos contrários. *Servidores*,
  *Despesas*, *Diárias* e *Prestação de contas* completam a página.
- **Mapas:** a escala de cor mostra os números no padrão brasileiro (60.000, e não 60,000), com a unidade
  no topo e "≥" na última marca quando a cor satura; o zoom e a posição se mantêm ao trocar de indicador;
  um clique na legenda esconde ou mostra uma camada.

## Modo claro e escuro

O site abre no tema do sistema (claro ou escuro), e o botão do canto superior direito (lua ou sol)
troca entre **Claro** e **Escuro**. É o único botão do topo: o menu ⋮ do Streamlit e os botões do
Streamlit Cloud (Share, estrela, editar, que só o dono do app vê) ficam escondidos por CSS. Mapas e gráficos trocam de cor junto: no escuro, o mapa de fundo é o
CARTO *Dark Matter* e as cores vêm da mesma paleta, em tons escolhidos para o fundo escuro
(`src/app/tema.py`), e não de uma inversão automática.

- **Escala sequencial (azul):** no claro vai do azul-claro (pouco) ao azul-escuro (muito); no escuro, ao
  contrário, para o tom de "pouco" se confundir com o fundo. As legendas que falam de tom ("mais escuro =
  mais longe") trocam junto.
- **Camadas de pontos no escuro:** amarelo `#e09a00`, violeta `#9085e9` e vermelho `#e66767`, com anel da
  cor do fundo. O amarelo da paleta escura (`#c98500`) ficava parecido demais com o vermelho (validador:
  ΔE 13,0, abaixo do mínimo de 15); `#e09a00` dá 15,7. Ele sai um pouco da faixa de luminosidade da
  paleta escura, o que foi aceito porque são pontos sobre o mapa, com legenda e contagem.
- **Treemap de despesas:** mesma rampa nos dois temas, só nos tons em que o texto branco é legível.
- **Como o botão funciona:** o Streamlit não deixa o Python trocar o tema, então o botão usa a opção
  Claro/Escuro do menu ⋮, que continua na página, invisível. O Streamlit só informa o novo tema ao Python
  na próxima atualização (issue [#11920](https://github.com/streamlit/streamlit/issues/11920)); um
  observador na página percebe a troca e pede essa atualização (atalho "R"), no máximo duas vezes a cada
  10 segundos, para nunca entrar em ciclo.
- **O que não dá para esconder:** no Streamlit Cloud, os selos do canto inferior direito (a foto do dono e
  o logo do Streamlit, e o "Manage app" que só o dono vê) ficam fora do app e não podem ser tirados pelo
  código.

## No celular

O Streamlit não informa a largura da tela, então o app usa o navegador (User-Agent) para reconhecer
celulares. Neles, os mapas ficam mais baixos (460 px), com zoom menor para a cidade inteira caber na
largura, e a escala de cor fica deitada no rodapé do mapa. As colunas empilham sozinhas, e a página não
rola na horizontal (conferido a 390 px de largura); só as tabelas largas rolam dentro delas.

Ajustes de CSS para telas de até 640 px (`_CSS` em `src/app/tema.py`):

- **Menu de páginas no topo:** o menu do Streamlit vai para trás do ícone da barra lateral no celular, e
  quem chega por um link podia nunca ver as outras páginas. `tema.cabecalho(..., pagina=...)` mostra, só no
  celular, links para Bairros, Serviços, Dinheiro e Câmara, com a página atual destacada.
- **Números lado a lado:** fileiras de até 3 números (`st.metric` em `st.columns`) continuam lado a lado,
  em vez de um embaixo do outro, com o rótulo em mais de uma linha se precisar. A regra vale só para
  colunas que têm o número direto nelas, para não espremer o layout mapa | detalhe.
- **Botões em pílula** (`st.pills`) quebram linha: antes, as camadas do mapa de serviços que não cabiam
  sumiam pela direita, sem como chegar nelas.

## Rodapé

Todas as páginas terminam com o mesmo rodapé (`tema.rodape()`, chamado em `streamlit_app.py`): a marca, o
que é o projeto e as fontes, o convite para contribuir e os links para o código, a metodologia e as issues.
