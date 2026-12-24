# Prestação de contas da Prefeitura: fontes, regras e limitações

[← Voltar ao README](../README.md)

Índices da Lei de Responsabilidade Fiscal do Poder Executivo de João Pessoa, como o município os declara ao Tesouro
Nacional. A investigação das fontes está na [issue #56](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/56).

## No painel

Aba **"Prestação de contas"** da página "Para onde vai o dinheiro":

- despesa com pessoal do ano escolhido, com a situação frente aos limites de alerta, prudencial e máximo;
- mínimos de saúde, educação e FUNDEB (no ano em andamento, sem situação: o mínimo vale para o ano inteiro);
- dívida consolidada líquida e resultado primário (com a meta da LDO, de 2023 em diante);
- despesa com pessoal quadrimestre a quadrimestre, com as linhas dos limites;
- tabela por ano, limitações, base legal e arquivos de origem.

A situação ("Dentro do limite", "Acima do mínimo"...) compara o valor declarado com o número da lei. Não é juízo
de regularidade: quem analisa as contas é o TCE-PB.

## Fontes

API do SICONFI (`apidatalake.tesouro.gov.br/ords/siconfi/tt`), de 2015 em diante (a API não tem RREO nem RGF de
João Pessoa antes disso). Coleta: `python -m src.collect.siconfi`.

| Relatório | Anexo | O que traz |
|---|---|---|
| RGF (Relatório de Gestão Fiscal), Poder Executivo, por quadrimestre | 01 | despesa total com pessoal e os limites |
| | 06 (simplificado) | receita corrente líquida (RCL) e dívida consolidada líquida (DCL) |
| RREO (Relatório Resumido da Execução Orçamentária), 6º bimestre de cada ano e último bimestre publicado do ano corrente | 14 (simplificado) | aplicação em saúde, educação e FUNDEB; resultado primário |
| | 06 | resultado primário detalhado (baixado para conferência) |

Os anexos completos de saúde (12) e de educação (8) não estão na API: vêm do SIOPS e do SIOPE. Os municípios
retificam relatórios até anos depois; a coleta sempre rebaixa o ano corrente e o anterior.

## Indicadores e limites legais

| Indicador | Limite ou mínimo | Base legal |
|---|---|---|
| Despesa com pessoal do Executivo, em % da RCL ajustada (até 2016, da RCL) | máximo 54%; prudencial 51,3%; alerta 48,6% | LRF (LC 101/2000), art. 20, III, b; art. 22, parágrafo único; art. 59, § 1º, II |
| Dívida consolidada líquida, em % da RCL | 120% | Resolução do Senado Federal 40/2001, art. 3º, II |
| Ações e serviços públicos de saúde | mínimo de 15% da receita de impostos | LC 141/2012, art. 7º |
| Manutenção e desenvolvimento do ensino | mínimo de 25% da receita de impostos | Constituição Federal, art. 212 |
| FUNDEB na remuneração dos profissionais da educação | 60% até 2020; 70% desde 2021 | Lei 11.494/2007, art. 22; Lei 14.113/2020, art. 26 |
| Resultado primário (sem RPPS) | meta da LDO | LRF, art. 4º, § 1º, e art. 9º |

## Arquivos gerados (`data/processed/contas/`)

| Arquivo | Conteúdo |
|---|---|
| `indicadores.csv` | uma linha por relatório (RGF por quadrimestre, RREO por ano), com os valores e o arquivo de origem |
| `metadados.json` | limites, observações e arquivos brutos usados (URL, data e SHA-256) |

## Regras e limitações

- **Valores declarados, sem recálculo.** O painel mostra o percentual publicado pelo município. O teste confere
  que o percentual de pessoal é a despesa dividida pela RCL do mesmo relatório (bate em todos os relatórios).
  Mostrar o valor declarado não é juízo de regularidade: o TCE-PB pode calcular de outra forma.
- **Dívida:** em 2017 o relatório não traz a DCL; em 2018, só o valor, sem o %. Em cinco relatórios (2019 1º e 2º
  quadrimestres, 2020 1º, 2021 3º e 2023 1º) o % publicado não corresponde ao valor dividido pela RCL (sinal trocado
  ou % de outra versão). Ficam marcados em `divida_inconsistente`.
- **FUNDEB:** o RREO Anexo 14 de 2019 e 2020 não traz o indicador.
- **Resultado primário:** só de 2023 em diante. A metodologia mudou em 2018 e em 2023, e a série anterior não é
  comparável. O relatório de 2024 não traz a meta.
- **RCL:** em 2019 a RCL do RREO é R$ 2,96 milhões (0,14%) menor que a do RGF; nos outros anos as duas são iguais.
- **Ano corrente:** usa o último bimestre ou quadrimestre publicado. Os mínimos de saúde e educação valem para o
  ano inteiro; no meio do ano, o percentual ainda não é o final.
- **Prazo de entrega:** o extrato de entregas do Tesouro guarda só a data da versão atual de cada relatório, então
  não dá para dizer se a versão original saiu no prazo.
- **Parecer prévio do TCE-PB sobre as contas do prefeito:** não está nos dados abertos do TCE-PB. A consulta é
  pelo [Tramita](https://tramita.tce.pb.gov.br/tramita/).
