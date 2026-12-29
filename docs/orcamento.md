# Orçamento por função: fontes, regras e limitações

[← Voltar ao README](../README.md)

Quanto o município orçou e quanto executou em cada área (função de governo), ano a ano, como declarado ao Tesouro
Nacional. A investigação das fontes está na [issue #59](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/59).

## No painel

Aba **"Orçado × executado"** da página "Para onde vai o dinheiro": cartões do ano escolhido (dotação inicial,
atualizada, empenhado e liquidado), tabela por função com a variação da dotação e o percentual empenhado e
liquidado, as funções que mais ganharam e mais perderam dotação no ano e a tabela ano a ano do município. As
opções do topo da página (empenhado ou pago, correção pela inflação) não se aplicam a esta aba.

## Fonte

API do SICONFI, RREO Anexo 02 (despesa por função e subfunção), 6º bimestre de cada ano de 2015 em diante e o
último bimestre publicado do ano corrente. Coleta: `python -m src.collect.siconfi`.

| Coluna | O que é |
|---|---|
| dotação inicial | o que a LOA aprovou |
| dotação atualizada | a LOA mais os créditos adicionais e menos as anulações |
| empenhado | despesa comprometida até o bimestre |
| liquidado | despesa com o serviço ou a entrega reconhecidos até o bimestre |

## Arquivos gerados (`data/processed/orcamento/`)

| Arquivo | Conteúdo |
|---|---|
| `orcamento_funcao.csv` | uma linha por ano e função |
| `orcamento_total.csv` | o total do município por ano (linha "Despesas (exceto intraorçamentárias)") |
| `metadados.json` | regras, conferência da soma das funções com o total e arquivos brutos usados |

## Regras e limitações

- **Município inteiro.** Prefeitura, fundos, autarquias e Câmara, sem as despesas intraorçamentárias.
- **Só por função, não por órgão.** A dotação por órgão está só na LOA, que no SAPL é imagem digitalizada.
- **Conferência.** O pipeline para se a soma das funções diferir do total do relatório em mais de R$ 1.
- **Inconsistências da fonte, mantidas.** Em três linhas o relatório publicado já vem incoerente e o número fica
  como declarado: Previdência Social em 2016 e 2021 (liquidado maior que o empenhado) e Legislativa em 2021
  (empenhado maior que a dotação atualizada). O teste lista essas exceções e avisa se aparecer outra.
- **Ano corrente parcial.** Empenhado e liquidado vão até o último bimestre publicado.
- Valores nominais, sem correção pela inflação.
