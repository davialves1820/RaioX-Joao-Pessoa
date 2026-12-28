# Licitações e fornecedores da Prefeitura: fontes, regras e limitações

[← Voltar ao README](../README.md)

Licitações homologadas pelos órgãos do Executivo de João Pessoa (Prefeitura, fundos, autarquias e fundações), quem
venceu e como as empresas vencedoras se ligam por sócios. A investigação das fontes está na
[issue #57](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/57).

**Padrão não é irregularidade.** Concentração, dispensas repetidas, empresa recém-aberta ou sócios em comum
apontam onde olhar, não concluem nada: quem julga a regularidade de uma licitação é o TCE-PB.

## No painel

Aba **"Licitações"** da página Prefeitura, com filtro por ano e por órgão:

- licitações homologadas, valor das propostas vencedoras e parcela de contratação direta (em número e em valor);
- tabela por modalidade;
- empresas que mais venceram (pessoas físicas e empresários individuais só somados);
- busca de empresa por nome ou CNPJ, com as licitações que venceu e as empresas ligadas a ela por sócios;
- sinais de atenção: empresas ligadas por sócios que venceram a mesma licitação, concentração por órgão,
  dispensas repetidas e empresas abertas pouco antes da primeira vitória;
- lista das licitações, com busca no objeto;
- tabela ano a ano.

**Empresário individual (inclui o MEI):** a razão social é o nome da pessoa (por exemplo, "12.345.678 Fulano de
Tal"). No painel ele é tratado como pessoa física: não aparece em rankings, buscas nem listas, só nas somas. Os
arquivos processados mantêm esses CNPJs (são dados públicos da Receita e do TCE-PB), com a natureza jurídica.

## Fontes

| Fonte | O que traz | Coleta |
|---|---|---|
| TCE-PB, `licitacoes-AAAA.zip` (dados por município), de 2015 em diante | órgão, número, protocolo no TCE-PB, modalidade, objeto, data de homologação, vencedor (nome e CPF/CNPJ) e valor ofertado | `python -m src.collect.tce_pb` (automática, dia 15 de cada mês) |
| Receita Federal, dados abertos do CNPJ (`arquivos.receitafederal.gov.br`, pasta mensal) | razão social, natureza jurídica, porte, situação cadastral, data de início da atividade, CNAE e quadro de sócios | `python -m src.collect.receita_cnpj` (**manual, a cada trimestre**) |

### Licitações (TCE-PB)

- **Só vencedores.** Em todos os anos, todas as linhas têm situação "Vencedora": o arquivo não traz quem perdeu.
  Por isso não há número de participantes, empresas que só perdem nem empresas que disputaram entre si. O PNCP
  também publica só o resultado.
- **Uma licitação, vários vencedores.** Licitações por lote ou item (registro de preços, sobretudo) têm um vencedor
  por lote; o valor de cada linha é o valor de cada vencedor. O valor somado de uma licitação é a soma dos
  vencedores, não o valor contratado nem o pago (que estão nas despesas).
- **A licitação** é identificada por órgão + número + modalidade + protocolo no TCE-PB: o mesmo número se repete
  entre processos diferentes.
- **2009 a 2014:** o TCE-PB não publica o arquivo (404). **2016:** só a Prefeitura e o Fundo Municipal de Saúde
  aparecem, como na folha de pessoal; a queda daquele ano é da fonte.
- **A Câmara Municipal fica de fora:** as licitações dela estão na página da Câmara.

### Recorte do CNPJ (Receita Federal)

A base inteira tem cerca de 7,5 GB compactados e o servidor da Receita entrega perto de 1 MB/s (umas 2h30). Por
isso a coleta não entra na rodada automática: `src/collect/receita_cnpj.py` baixa um arquivo por vez, guarda só as
linhas dos CNPJs que aparecem nas licitações e apaga o zip. O processamento grava o que interessa em dois
arquivos pequenos, sem nenhum sócio (`receita_empresas.csv` e `receita_ligacoes.csv`), e as rodadas automáticas
usam esses arquivos. Uma empresa que vença pela primeira vez depois do último recorte aparece sem os dados da
Receita até o recorte seguinte (`fornecedores_fora_do_recorte` em `metadados.json`).

## Regras

### Modalidades

As modalidades do TCE-PB (com a lei: 8.666/1993, 10.520/2002 e 14.133/2021) são agrupadas:

| Grupo | Modalidades |
|---|---|
| Pregão | pregão eletrônico e presencial (Lei 10.520) e pregão (Lei 14.133) |
| Concorrência | concorrência (as duas leis) |
| Tomada de preços e convite | só na Lei 8.666 |
| Concurso | concurso (as duas leis) |
| Dispensa | dispensa (as duas leis), dispensa COVID-19 (Lei 13.979/2020) e alienação de bens dispensada |
| Inexigibilidade | inexigibilidade (as duas leis) |
| Credenciamento e chamada pública | credenciamento e chamada pública |
| Adesão a ata de registro de preços | adesão a ata (as duas leis) |
| Outras | licitação internacional e RDC |

**Contratação direta** são as dispensas e as inexigibilidades (sem disputa entre fornecedores).

### Privacidade

- **Pessoa física vencedora:** o arquivo do TCE-PB traz o CPF completo. Aqui o nome vira "Pessoa física" e o CPF
  é mascarado (`***.456.789-**`). Pessoas físicas não entram em rankings, só em somas.
- **CPF dentro de texto:** o nome de MEI costuma trazer o CPF do dono ("FULANO 12345678901"); esse CPF é
  mascarado no nome e no objeto.
- **Sócios:** a Receita publica o nome e o CPF mascarado (`***123456**`) dos sócios pessoas físicas. Eles servem
  só para ligar empresas e não saem do processamento: nenhum arquivo processado traz nome ou CPF de sócio.
- **Endereço, telefone e e-mail** da Receita não são guardados (num MEI, são os da pessoa).
- O recorte bruto da Receita fica fora da cópia dos dados brutos (traz nome de sócios).

### Grupos de empresas

Duas empresas vencedoras ficam ligadas quando:

- têm um **sócio pessoa física em comum**, reconhecido pelo **nome + CPF mascarado** (a Receita não publica o CPF
  inteiro); ou
- têm uma **empresa sócia em comum** (pelo CNPJ); ou
- **uma é sócia da outra**.

Um grupo reúne as empresas ligadas direta ou indiretamente (A ligada a B e B ligada a C formam um grupo de três).
Um consórcio vencedor tem como sócias as empresas que o formam, então consórcio e consorciadas ficam no mesmo
grupo: é uma ligação formal e pública, não oculta (`fornecedores.csv` marca os consórcios na coluna `consorcio`).

No recorte de 12/2026: 210 grupos reúnem 500 das 4.989 empresas vencedoras (157 grupos de 2 empresas; o maior tem
7), e 51 pares de empresas de um mesmo grupo venceram na mesma licitação (42 licitações).

Limitações:

- dois homônimos com os mesmos 6 dígitos centrais do CPF seriam tratados como a mesma pessoa (raro, mas possível);
- o quadro de sócios é o atual (do mês do recorte): quem saiu da sociedade antes não aparece, e quem entrou depois
  da licitação aparece;
- parentesco e sócios ocultos não aparecem em dado aberto nenhum.

**Mesma licitação:** `pares_mesma_licitacao.csv` lista os pares de empresas de um mesmo grupo que venceram itens
da mesma licitação. Como o arquivo só traz vencedores, não se sabe se elas disputaram o mesmo lote.

### Sinais de atenção

| Sinal | Regra |
|---|---|
| Concentração | por ano e órgão, a parcela do valor vencido por empresas que ficou com a maior e com as 5 maiores (pessoas físicas só somadas, à parte) |
| Dispensas repetidas | 3 ou mais dispensas da mesma empresa no mesmo órgão e no mesmo ano |
| Empresa recente | início da atividade (Receita) até 180 dias antes da primeira vitória dela nos dados. Consórcios ficam de fora: são abertos para executar o contrato que venceram, então a abertura logo depois da vitória é o esperado. Alguns CNPJs (consórcios e empresários individuais) têm início da atividade depois da primeira vitória; ficam com `dias_ate_primeira_vitoria` negativo e fora do sinal |

Os limites legais de valor da dispensa (art. 75 da Lei 14.133 e decretos de atualização; art. 24 da Lei 8.666)
não são aplicados: mudam por decreto e por tipo de objeto, e só entram depois de conferidos no texto oficial.

## Arquivos gerados

Em `data/processed/licitacoes/` (`python -m src.process.licitacoes`):

| Arquivo | Uma linha por |
|---|---|
| `licitacoes.csv` | licitação: órgão, número, protocolo, modalidade, grupo, lei, objeto, homologação, vencedores e valor somado |
| `vencedores.csv` | proposta vencedora (pessoa física sem nome e com CPF mascarado) |
| `fornecedores.csv` | empresa vencedora: licitações, vitórias, valor, órgãos, primeira e última homologação e dados da Receita |
| `grupos.csv` | empresa que está num grupo (2 ou mais empresas ligadas por sócios) |
| `pares_mesma_licitacao.csv` | par de empresas do mesmo grupo que venceram na mesma licitação |
| `concentracao.csv` | ano e órgão |
| `dispensas_repetidas.csv` | empresa, órgão e ano com 3 ou mais dispensas |
| `receita_empresas.csv` | CNPJ do recorte da Receita (sem sócios) |
| `receita_ligacoes.csv` | par de CNPJs básicos ligados por sócio (só a contagem de sócios em comum) |
| `metadados.json` | anos, recorte da Receita usado, regras e arquivos de origem (com data de download) |

Cada linha de `licitacoes.csv` tem o arquivo do TCE-PB de onde veio (`arquivo`), e o protocolo no TCE-PB permite
achar o processo no portal do Tribunal.
