# Previdência dos servidores (IPM): fontes, regras e limitações

[← Voltar ao README](../README.md)

Situação do regime próprio de previdência dos servidores municipais (Instituto de Previdência do Município, IPM),
como publicada pelo Ministério da Previdência Social. A investigação das fontes está na
[issue #59](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/59).

## No painel

Aba **"Previdência"** da página Prefeitura: cartões com a situação do CRP no mês mais recente, os segurados, o
resultado atuarial e o resultado financeiro; tabelas de quem está no regime (quantidade, remuneração ou benefício
médio e idade média), das contribuições por ano, da avaliação atuarial, de onde estão os recursos e da situação do
CRP mês a mês, com o PDF de origem de cada mês.

## Fontes

| Fonte | O que traz | Frequência |
|---|---|---|
| Suplemento do Servidor Público (AEPS), planilhas por ente | segurados (ativos, aposentados, pensionistas), resultado atuarial (DRAA), cobertura, resultado financeiro, contribuições (2020 em diante), remuneração e idade médias, parcelamentos | anual |
| Situação do CRP dos estados e capitais (PDF) | se o município tem Certificado de Regularidade Previdenciária administrativo, judicial ou nenhum | mensal (maio de 2023 em diante) |

Coleta: `python -m src.collect.previdencia` (lê as duas páginas do Ministério e baixa o zip do Suplemento e os
PDFs). A API do CADPREV está parada desde 22/07/2023, segundo aviso do próprio Ministério, por isso o Suplemento.
Um link de PDF da página do CRP (junho de 2023) dá erro 404 no site do Ministério: a coleta avisa e segue.

## Arquivos gerados (`data/processed/previdencia/`)

| Arquivo | Conteúdo |
|---|---|
| `suplemento.csv` | a linha de João Pessoa de cada planilha usada, no formato longo: tema, arquivo, aba, indicador, valor |
| `crp.csv` | um mês por linha: colunas marcadas para João Pessoa, situação resumida e o PDF de origem |
| `metadados.json` | edição do Suplemento, planilhas usadas e deixadas de fora e arquivos brutos usados |

## Regras e limitações

- **Massa civil.** O IPM não tem militares.
- **Série de despesa com benefícios fora.** A planilha de evolução da despesa salta de R$ 11,7 milhões (2023) para
  R$ 429,0 milhões (2024) em João Pessoa: os anos anteriores parecem cobrir só parte do regime. Fica de fora até o
  Ministério explicar a quebra. A planilha de alíquotas também fica de fora (duas tabelas lado a lado, em layout
  diferente).
- **CRP lido do PDF.** A marca de cada coluna é lida pela posição do texto na página. Quatro PDFs trazem o
  cabeçalho como imagem; neles, as duas colunas de marcas das capitais são CRP ADM e CRP JUD, na ordem dos demais
  PDFs da época (a coluna `colunas` diz quando foi assim). O mês vem da linha "Base: mês/ano" do PDF ou, sem ela,
  do nome do arquivo.
- **Resultado atuarial** é a projeção do DRAA (Demonstrativo de Resultados da Avaliação Atuarial): negativo quer
  dizer que os ativos do regime não cobrem os compromissos projetados. É uma estimativa atuarial do próprio
  município, não uma dívida vencida.
- **Padrão não é irregularidade.** CRP judicial ou déficit atuarial são situações para acompanhar na fonte, não
  conclusões.
