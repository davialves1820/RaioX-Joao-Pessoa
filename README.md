<div align="center">

# Raio-X dos Bairros de João Pessoa

**Painel aberto com dados públicos sobre João Pessoa (PB): os 64 bairros, o acesso a serviços
públicos, o dinheiro do município, a Prefeitura e a Câmara Municipal.**

[![Abrir no Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://raio-x-joao-pesoa.streamlit.app/)
[![Testes](https://github.com/davialves1820/RaioX-Joao-Pessoa/actions/workflows/testes.yml/badge.svg)](https://github.com/davialves1820/RaioX-Joao-Pessoa/actions/workflows/testes.yml)
![Python 3.12 | 3.13](https://img.shields.io/badge/python-3.12%20%7C%203.13-2a78d6)
![Dados públicos](https://img.shields.io/badge/dados-100%25%20p%C3%BAblicos-1baf7a)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-555)](LICENSE)

**[Acessar o painel →](https://raio-x-joao-pesoa.streamlit.app/)**

<img src="docs/img/servicos.jpg" alt="Mapa de João Pessoa com escolas públicas e UBS, bairros coloridos pelo índice de acesso, no tema escuro" width="100%">

</div>

---

## Sumário

- [Sobre o projeto](#sobre-o-projeto)
- [O que o painel mostra](#o-que-o-painel-mostra)
- [Princípios](#princípios)
- [Fontes de dados](#fontes-de-dados)
- [Como rodar](#como-rodar)
- [Arquitetura](#arquitetura)
- [Qualidade e testes](#qualidade-e-testes)
- [Usar os dados](#usar-os-dados)
- [Documentação](#documentação)
- [Créditos e licenças das fontes](#créditos-e-licenças-das-fontes)
- [Licença](#licença)

## Sobre o projeto

O **Raio-X dos Bairros de João Pessoa** reúne num só lugar dados oficiais que hoje estão espalhados
por IBGE, INEP, Ministério da Saúde, TCE-PB, Tesouro Nacional, TSE, Receita Federal, Ministério da
Previdência, Prefeitura e Câmara Municipal. O objetivo é responder perguntas concretas sobre a cidade:

- quantas pessoas moram em cada bairro e como isso mudou;
- quanto quem mora ali anda até a escola pública ou a UBS mais próxima;
- de onde vem e para onde vai o dinheiro do município, e o que foi orçado frente ao executado;
- quem vence as licitações, que obras estão em andamento e como está a previdência dos servidores;
- o que cada vereador propôs, pediu e votou, e quanto custa a Câmara.

Cada número do site pode ser rastreado até o arquivo de origem, com URL, data de download e SHA-256
registrados em [`data/raw/manifest.json`](data/raw/manifest.json). Fontes e limitações aparecem no
próprio painel, ao lado dos números.

## O que o painel mostra

### Bairros e população

<img src="docs/img/bairros.jpg" alt="Mapa da população por bairro com o painel de detalhe de Mangabeira" width="100%">

- População nos Censos 2010 e 2022, variação no período e densidade.
- Renda mediana do responsável pelo domicílio e domicílios com esgoto ligado à rede (Censo 2022).
- Bairros que mais cresceram e mais perderam moradores, só entre os que têm limites comparáveis nos
  dois censos.
- Tabela completa com download em CSV e link direto para um bairro (`?bairro=mangabeira`).

[Metodologia, fontes e limitações →](docs/bairros.md)

### Serviços e acesso

- Escolas públicas, unidades de saúde do SUS, praças, parques e matas no mapa, em camadas.
- **Distância até a escola e a UBS/USF mais próximas**, a partir de onde as pessoas moram (setores
  censitários, com média ponderada pela população), em linha reta e pelas ruas (OpenStreetMap).
- Equipes de Saúde da Família, matrículas por criança, área verde por morador e um índice de acesso
  de 0 a 100, com análise de sensibilidade aos pesos.
- Comparação de dois bairros lado a lado e cruzamento com a renda.

[Metodologia, fontes e limitações →](docs/servicos.md)

### Para onde vai o dinheiro

<img src="docs/img/dinheiro_orgaos.jpg" alt="Barras horizontais com o gasto de 2025 por órgão, da Secretaria de Saúde à Câmara, com valor e porcentagem" width="100%">

- Despesas de todos os órgãos municipais declaradas ao TCE-PB, de 2009 até o ano corrente, empenhadas
  ou pagas, nominais ou corrigidas pelo IPCA.
- Gasto por ano e por habitante, por área de governo, **por órgão** (com os nomes oficiais da LOA e
  das leis de criação), por fornecedor (só empresas) e por modalidade de licitação.
- Totais anuais conferidos com o que o município declara ao Tesouro Nacional (SICONFI).
- **De onde vem o dinheiro:** receitas por grupo (impostos próprios, transferências, empréstimos) e
  principais fontes, dependência de transferências ano a ano e conferência com o Tesouro
  ([regras e limitações](docs/receitas.md)).
- **Prestação de contas:** despesa com pessoal, dívida, saúde, educação e FUNDEB do Executivo, como
  declarados ao Tesouro, frente aos limites da lei ([regras e limitações](docs/contas.md)).
- **Orçado × executado:** dotação inicial (LOA), dotação atualizada, empenhado e liquidado por função, de 2015 em
  diante, e o que mais ganhou ou perdeu dotação no ano ([regras e limitações](docs/orcamento.md)).

[Metodologia, fontes e limitações →](docs/despesas.md)

### Prefeitura

<img src="docs/img/prefeitura_obras.jpg" alt="Aba Obras da página Prefeitura, com filtros, cartões de valor contratado, medido e pago e a tabela por situação" width="100%">

- **Prefeito e vice:** eleição de 2024 (votos por zona, campanha, bens declarados) e quem está no cargo, pela folha
  declarada ao TCE-PB ([regras e limitações](docs/prefeito.md)).
- **Servidores:** vínculos e folha bruta do Executivo por mês, órgão, tipo de vínculo e cargo, de 2013 em diante, só
  em números agregados, conferidos com o RGF ([regras e limitações](docs/servidores.md)).
- **Licitações:** licitações homologadas do Executivo de 2015 em diante, por modalidade e órgão, quem mais venceu,
  busca por empresa e sinais de atenção (empresas ligadas por sócios na mesma licitação, concentração, dispensas
  repetidas, empresas recém-abertas), sempre com "padrão não é irregularidade"
  ([regras e limitações](docs/licitacoes.md)).
- **Leis:** leis municipais de 2021 em diante, com busca, origem (vereadores, Executivo, medidas provisórias, Mesa),
  bairros citados e emendas à Lei Orgânica ([regras e limitações](docs/leis.md)).
- **Obras:** obras municipais cadastradas no GeoPB do TCE-PB, com situação, medições, empenhos e pagamentos ligados
  pelo número da obra, bairro só quando a localização é precisa e pontos de atenção (obras paradas, medição acima do
  contrato) ([regras e limitações](docs/obras.md)).
- **Previdência:** o regime próprio dos servidores (IPM): segurados, resultado atuarial e financeiro, contribuições,
  onde estão os recursos e a situação do CRP mês a mês ([regras e limitações](docs/previdencia.md)).

<img src="docs/img/prefeitura_previdencia.jpg" alt="Aba Previdência, com a situação do CRP, segurados, resultado atuarial e financeiro e a tabela de quem está no regime" width="100%">

[Fontes, regras e limitações →](docs/prefeito.md)

### Câmara Municipal

<img src="docs/img/camara_pedidos.jpg" alt="Seção Pedidos por bairro da Câmara, com filtros, cartões e o mapa de pedidos por mil moradores" width="100%">

- Um card por vereador (18ª e 19ª legislaturas), em ordem alfabética, e o perfil de cada um: subsídio,
  projetos de lei (quantos viraram lei), indicações, requerimentos, presença e votos nas comissões, com link para o SAPL.
- Listas pesquisáveis de projetos de lei, indicações, requerimentos, votos de aplauso e pesar, leis,
  resoluções, decretos legislativos e sessões (com pauta e ata), filtráveis por ano e por vereador.
- Emendas impositivas dos vereadores: valor, beneficiário e os empenhos que as executam.
- Presença de cada vereador nas sessões, pela lista oficial das atas, e os votos nominais nas comissões.
- Pedidos de obras dos vereadores no mapa, por bairro e tema, com renda e saneamento de cada bairro na tabela.
- Servidores por cargo (sem nomes), despesas e maiores fornecedores, diárias e a despesa com pessoal
  frente ao limite da Lei de Responsabilidade Fiscal.

[Fontes, regras e limitações →](docs/camara.md)

<img src="docs/img/celular.jpg" alt="Página de bairros no celular, com o menu em botões e o mapa" width="280" align="right">

O painel tem identidade visual própria ("Sol nascente"), tema claro e escuro e funciona no celular:
o menu vira botões, as colunas se empilham, os mapas ficam mais baixos e só as tabelas largas rolam
na horizontal. Os links
podem ser compartilhados, porque o bairro, o vereador e a seção aberta vão para a URL
(`?bairro=mangabeira`, `?vereador=ID`, `?secao=Presença`). Detalhes em [Interface](docs/interface.md).

<br clear="right">

## Princípios

- **Nada é inventado ou estimado.** Se uma fonte não está acessível, o dado fica de fora e isso é dito.
  Coordenadas que faltam não são adivinhadas pelo endereço.
- **Tudo é rastreável.** Cada arquivo bruto está no manifesto, e os dados processados trazem o arquivo
  de origem.
- **Nada é descartado em silêncio.** Pontos sem coordenada, fora dos bairros ou com problema são
  contados e listados.
- **O pipeline para em vez de adivinhar.** Uma categoria nova na fonte interrompe o processamento até
  ser tratada com fonte.
- **Privacidade.** Pessoas físicas não aparecem: CPF mascarado, nome omitido e nenhum ranking de pessoas.
- **Linguagem neutra.** O site mostra os dados; não acusa nem dá nota a ninguém.
- **Transparência no próprio site.** Fontes, datas e limitações aparecem ao lado dos números, não só na
  documentação.

## Fontes de dados

| Fonte | O que traz | Página |
|---|---|---|
| IBGE: Censos 2010 e 2022, SIDRA | população por bairro e setor, malhas, renda, saneamento, IPCA e estimativas de população | todas |
| INEP: Catálogo de Escolas e microdados do Censo Escolar | escolas públicas, coordenadas e matrículas | Serviços |
| Ministério da Saúde: CNES e DATASUS | unidades de saúde do SUS e equipes de Saúde da Família | Serviços |
| Prefeitura de João Pessoa: Filipeia | praças, parques, quadras e bairros | Serviços |
| OpenStreetMap | ruas e caminhos, matas e áreas protegidas | Serviços |
| TCE-PB: SAGRES | empenhos, receitas e folha de pessoal de todos os órgãos municipais | Dinheiro, Prefeitura e Câmara |
| TCE-PB: licitações | licitações homologadas e vencedores | Prefeitura |
| Receita Federal: dados abertos do CNPJ | empresas e sócios dos fornecedores das licitações (recorte manual) | Prefeitura |
| Tesouro Nacional: SICONFI | RREO, RGF e contas anuais: conferência dos totais, prestação de contas e orçado × executado | Dinheiro e Câmara |
| TSE | candidaturas, votos, bens e prestação de contas da eleição de 2024 | Prefeitura |
| TCE-PB: GeoPB | obras municipais, localização e medições | Prefeitura |
| Ministério da Previdência Social | Suplemento do Servidor Público e situação do CRP | Prefeitura |
| Câmara Municipal: SAPL | vereadores, matérias, normas, sessões, atas, votos e emendas; LOA e leis de criação dos órgãos | Câmara, Prefeitura e Dinheiro |

Datas, forma de obtenção e o uso pontual do geodata-jp estão em [Fontes dos dados](docs/fontes.md).

## Como rodar

**Requisitos:** Python 3.12 ou superior (as versões fixadas em `requirements.txt` não existem para o 3.11).

```bash
git clone https://github.com/davialves1820/RaioX-Joao-Pessoa.git
cd RaioX-Joao-Pessoa
pip install -r requirements-dev.txt
```

**Só o painel.** Os dados processados já estão no repositório:

```bash
streamlit run streamlit_app.py   # http://localhost:8501
```

**Pipeline completo**, da coleta ao painel:

```bash
python -m src.collect                # baixa os dados brutos para data/raw/
python -m src.process.build          # bairros e população
python -m src.process.despesas       # despesas (depende do build)
python -m src.process.censo_bairros  # renda, saneamento e idade por bairro (depende do build)
python -m src.process.servicos       # serviços (depende do build e do censo_bairros)
pytest
```

As demais páginas têm um processamento por tema (`receitas`, `contas`, `orcamento`, `licitacoes`,
`servidores`, `prefeito`, `obras`, `previdencia`, `leis` e os da Câmara), cada um com a ordem e as
dependências descritas em [Manutenção](docs/manutencao.md#atualizar-os-dados). Exemplo:

```bash
python -m src.collect.geopb && python -m src.process.obras
```

Se uma fonte sair do ar, os arquivos brutos que podem ser redistribuídos estão guardados no release
[`dados-2026-10`](https://github.com/davialves1820/RaioX-Joao-Pessoa/releases/tag/dados-2026-10) e são
restaurados com `python -m src.collect.restaurar`, que confere o SHA-256 de cada arquivo. TCE-PB, base
completa do CNES, recorte do CNPJ da Receita, Filipeia e geodata-jp ficam fora da cópia ([por quê](docs/manutencao.md#cópia-dos-dados-brutos)).

**Atualização.** Um workflow do GitHub ([`atualizar-dados.yml`](.github/workflows/atualizar-dados.yml))
atualiza a Câmara às segundas e quintas e, todo dia 15, despesas, receitas, folha, licitações, SICONFI,
IPCA, obras e o CRP da previdência. Ele roda os testes e **abre um PR para revisão**; nada vai ao ar sem
merge. O resto é manual: CNES todo mês, Filipeia a cada seis meses, INEP, OpenStreetMap e o Suplemento
da previdência uma vez por ano, CNPJ a cada trimestre e o TSE a cada eleição (o portal Filipeia bloqueia
acesso automatizado, e o Catálogo de Escolas do INEP é exportado por navegador automatizado). Calendário,
comandos, bibliotecas e deploy em [Manutenção](docs/manutencao.md).

## Arquitetura

```mermaid
flowchart LR
    A["Fontes oficiais<br/>IBGE · INEP · CNES · TCE-PB · GeoPB<br/>SICONFI · TSE · Receita · Previdência<br/>Filipeia · OSM · Câmara"] -->|src/collect| B[("data/raw<br/>+ manifest.json")]
    B -->|src/process| C[("data/processed<br/>CSV · Parquet · GeoJSON<br/>+ metadados.json")]
    C -->|src/app| D["Painel Streamlit"]
    C -->|tests| E["pytest + CI"]
```

```
streamlit_app.py   entrada do Streamlit: liga as cinco páginas
src/collect/       um script de coleta por fonte (+ download.py, que mantém o manifesto)
src/process/       limpeza, junções e cálculo dos indicadores
src/app/           páginas do painel, tema claro/escuro e funções de apoio (detalhes em docs/manutencao.md)
data/raw/          dados brutos, uma pasta por fonte (só o manifest.json é versionado)
data/interim/      tabela de empenhos linha a linha (não versionada; cerca de 40 MB)
data/processed/    dados prontos para o painel (versionados)
docs/              documentação detalhada e imagens
certs/             certificado intermediário público usado na coleta do INEP
notebooks/         exploração inicial das fontes
tests/             testes do pipeline, dos dados e das funções do painel
static/            fontes, logotipo e favicon
.github/workflows/ testes em todo PR e atualização periódica dos dados
```

**Stack:** pandas, GeoPandas, Shapely e pyproj para os dados; Plotly e Streamlit para o painel; pytest
e GitHub Actions para os testes. As versões das bibliotecas são fixadas em `requirements.txt`.

## Qualidade e testes

O `pytest` roda em todo pull request e em todo push na `main`, com Python 3.12 e 3.13. Além das
funções, os testes conferem os próprios dados, por exemplo:

- a soma dos bairros fica a até 1% do total do município, e as geometrias são válidas e sem sobreposição;
- cada escola ou unidade de saúde atribuída a um bairro cai dentro dele, e as contagens batem com a fonte;
- o total anual de despesas bate com o SICONFI (tolerância de 0,2%, com as exceções documentadas);
- nenhum CPF aparece nos dados processados;
- a soma das funções do orçado × executado bate com o total do RREO;
- cada empenho fica ligado a uma obra só, e os totais de cada obra batem com as tabelas de medições e
  empenhos;
- todo número da previdência aponta para o arquivo de origem, e há um CRP por mês.

A lista completa está em [Manutenção › O que os testes conferem](docs/manutencao.md#o-que-os-testes-conferem).

## Usar os dados

O projeto não tem uma API. Os dados prontos estão em `data/processed/` (CSV, Parquet e GeoJSON) e
podem ser lidos direto do GitHub:

```python
import pandas as pd

url = ("https://raw.githubusercontent.com/davialves1820/RaioX-Joao-Pessoa/"
       "main/data/processed/indicadores_bairros.csv")
bairros = pd.read_csv(url, dtype={"cd_bairro": str})  # código IBGE do bairro, como texto
```

Cada pasta tem um `metadados.json` com a origem de cada coluna, as regras e os arquivos brutos usados.
O conteúdo de cada arquivo está na seção "Dados processados" da documentação de cada página. No painel,
a tabela de bairros e a do índice de acesso têm botão "Baixar CSV".

## Documentação

| Documento | Conteúdo |
|---|---|
| [Bairros e população](docs/bairros.md) | fontes, comparabilidade 2010 → 2022, correspondência de nomes e arquivos gerados |
| [Serviços e acesso](docs/servicos.md) | o que entra, pontos sem coordenada, distâncias, índice de acesso, matrículas, renda e limitações |
| [Para onde vai o dinheiro](docs/despesas.md) | unidades gestoras, correção pelo IPCA, privacidade, gasto por órgão e conferência com o SICONFI |
| [De onde vem o dinheiro](docs/receitas.md) | receitas por grupo (impostos, transferências, empréstimos), deduções, receitas intraorçamentárias e conferência com o SICONFI |
| [Licitações e fornecedores](docs/licitacoes.md) | licitações do Executivo (só vencedores), modalidades, privacidade, grupos de empresas por sócios em comum e sinais de atenção |
| [Leis municipais](docs/leis.md) | leis do SAPL de 2021 em diante, origem (vereadores, Executivo, Mesa), bairros citados e limitações |
| [Prestação de contas](docs/contas.md) | despesa com pessoal, dívida, saúde, educação e FUNDEB do Executivo (RREO e RGF do SICONFI), com os limites legais |
| [Prefeito e vice](docs/prefeito.md) | eleição de 2024 no TSE (resultado, campanha, bens) e quem está no cargo pela folha do TCE-PB |
| [Servidores do Executivo](docs/servidores.md) | folha do TCE-PB em números agregados: vínculos, pessoas e valores por órgão, tipo de vínculo e cargo, com a conferência com o RGF |
| [Obras públicas](docs/obras.md) | obras do GeoPB ligadas aos empenhos, bairro só com localização precisa, medições e limitações |
| [Orçamento por função](docs/orcamento.md) | dotação inicial e atualizada, empenhado e liquidado por função (RREO Anexo 02), com a conferência do total |
| [Previdência (IPM)](docs/previdencia.md) | segurados, resultado atuarial e financeiro, contribuições e situação do CRP mês a mês |
| [Fontes dos dados](docs/fontes.md) | todas as fontes, datas, forma de obtenção e uso do geodata-jp |
| [Manutenção](docs/manutencao.md) | coleta, atualização dos dados, testes, bibliotecas e deploy |
| [Câmara Municipal](docs/camara.md) | vereadores, produção legislativa, situação dos projetos, subsídio, folha, emendas e presença pelas atas: fontes, regras e limitações |
| [Interface](docs/interface.md) | identidade visual, organização das páginas, tema claro e escuro e uso no celular |

## Créditos e licenças das fontes

- **IBGE, INEP, Ministério da Saúde (CNES), TCE-PB (SAGRES e GeoPB), Tesouro Nacional (SICONFI), TSE,
  Receita Federal e Ministério da Previdência Social:** dados públicos oficiais, citados em cada página
  com link e data.
- **Prefeitura de João Pessoa, Filipeia:** dados públicos do portal da Prefeitura.
- **Câmara Municipal de João Pessoa, SAPL:** matérias, normas, sessões e atas (atos oficiais), usadas
  na página da Câmara, nas leis da Prefeitura e nos nomes dos órgãos.
- **OpenStreetMap:** © colaboradores do OpenStreetMap, sob a licença
  [ODbL](https://opendatacommons.org/licenses/odbl/). O crédito aparece no mapa sempre que a camada de
  matas está ligada. O mapa de fundo também usa dados do OpenStreetMap, com base da CARTO.
- **Fontes tipográficas:** Inter e Bricolage Grotesque, sob a SIL Open Font License, servidas pelo app
  (`static/fonts`, com as licenças).
- **geodata-jp:** cópia de camadas da Prefeitura e do INEP. O repositório não declara licença; o uso e
  as conferências estão em [Fontes dos dados](docs/fontes.md#onde-o-geodata-jp-ainda-é-usado).

Os valores de despesa são os **declarados** pelos órgãos municipais ao TCE-PB e podem mudar após a
análise do Tribunal. O painel mostra para onde vai o dinheiro; não faz juízo sobre a regularidade de
nenhuma despesa.

## Licença

O código deste repositório está sob a [licença MIT](LICENSE). Os dados continuam sujeitos às
condições das fontes de origem, listadas em [Créditos e licenças das fontes](#créditos-e-licenças-das-fontes):
por exemplo, o que vem do OpenStreetMap segue a ODbL e exige o crédito aos colaboradores.
