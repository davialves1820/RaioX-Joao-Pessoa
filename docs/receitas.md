# De onde vem o dinheiro: fontes, regras e limitações

[← Voltar ao README](../README.md)

Receitas arrecadadas pela Prefeitura e pelos demais órgãos municipais (fundos, autarquias, instituto de
previdência e o fundo da Câmara), declaradas ao TCE-PB. A investigação das fontes está na
[issue #55](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/55).

## No painel

Aba **"De onde vem o dinheiro"** da página "Para onde vai o dinheiro":

- receita líquida, deduções e empréstimos do ano escolhido, e a receita líquida por habitante;
- receita por grupo e as principais fontes (FPM, SUS, ISS, FUNDEB, ICMS...);
- dependência de transferências, ano a ano: parte da receita (sem empréstimos, antes das deduções) que vem
  de transferências e de impostos e taxas próprios, só nos anos completos;
- tabela por ano e a conferência com o Tesouro, com os arquivos de origem.

Valem as opções de inflação e de repasses internos do topo da página (com ela ligada, as receitas
intraorçamentárias ficam de fora). As opções de valor mostrado e de poder são só das despesas.

## Fontes

| Fonte | O que traz | Coleta |
|---|---|---|
| TCE-PB, dados abertos do SAGRES (`receitas-AAAA.zip`) | receita por mês, órgão, natureza da receita e fonte de recurso, de 2009 em diante | `python -m src.collect.tce_pb` |
| Tesouro Nacional, SICONFI (DCA Anexo I-C) | receita bruta, deduções e receita líquida que o município declara ao Tesouro, de 2014 em diante | `python -m src.collect.siconfi` |
| IPCA e população | os mesmos das despesas (`data/processed/despesas/ipca.csv` e `populacao.csv`) | `python -m src.process.despesas`, antes |

## Arquivos gerados (`data/processed/receitas/`)

| Arquivo | Conteúdo |
|---|---|
| `receitas_cubo.parquet` | valor por ano, mês, órgão, grupo e item, com as receitas intraorçamentárias e as deduções marcadas; nominal e corrigido pelo IPCA |
| `validacao_siconfi.csv` | receita líquida anual do TCE-PB frente à declarada ao Tesouro |
| `metadados.json` | regras, exceções e arquivos brutos usados (URL, data e SHA-256) |

## Regras

**Grupos.** O código da natureza da receita mudou em 2018, mas os dois primeiros dígitos (a origem) seguem a
mesma lógica nos dois períodos. As regras estão em `src/process/receitas_regras.py`:

- **Impostos e taxas próprios:** IPTU, ISS, ITBI, IR retido na fonte (dos servidores municipais), taxas, outros
  tributos e a contribuição de iluminação pública. Os impostos são identificados pela descrição. Até 2017, a
  dívida ativa e as multas dos impostos tinham código próprio, fora dos impostos; aqui vão para o imposto, como
  no código novo, para a série não ter um degrau em 2018.
- **Transferências:** FPM, ICMS, FUNDEB, SUS, IPVA e outras (salário-educação, convênios, royalties...).
- **Operações de crédito:** empréstimos, mostrados à parte, porque não são arrecadação.
- **Outras receitas:** rendimentos de aplicações, contribuições previdenciárias, multas e demais.

**Receita líquida.** Receitas, com os estornos e ajustes (que vêm negativos), menos as deduções, sobretudo a
parte que vai para o FUNDEB. Até 2019, as deduções têm código iniciado em 9; desde 2020, vêm em linhas próprias.

**Receitas intraorçamentárias.** Valores de um órgão municipal para outro, como a contribuição patronal ao IPM
(R$ 130 milhões em 2025). Ficam marcadas no cubo; o painel as deixa de fora por padrão, como faz com os repasses
internos nas despesas.

**Correção pelo IPCA.** Mês a mês, até o mesmo mês de referência das despesas.

## Conferência com o Tesouro

A receita líquida anual do TCE-PB bate com a declarada ao Tesouro em até 0,02% em 2014, 2015, 2017 a 2019 e 2022
a 2025. Exceções (o teste aceita só estas fora da tolerância de 0,1%):

- **2016:** dados incompletos no TCE-PB (−28,9%), como nas despesas desse ano.
- **2020:** o TCE-PB tem R$ 9,9 milhões a menos de receita bruta que a declaração ao Tesouro (−0,38%); origem não
  identificada.
- **2021:** a declaração ao Tesouro traz como receita bruta o valor já líquido das deduções; o total do TCE-PB
  bate exatamente com essa receita bruta (+9,1% frente à "líquida" do Tesouro).

O Tesouro não tem a declaração de receitas de 2009 a 2013; o ano corrente está em andamento.
