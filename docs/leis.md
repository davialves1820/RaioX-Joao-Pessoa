# Leis municipais: fontes, regras e limitações

[← Voltar ao README](../README.md)

Leis ordinárias, leis complementares e emendas à Lei Orgânica de João Pessoa, com a origem de cada uma (projeto de
vereador, do Executivo ou da Mesa Diretora) e os bairros citados. As normas são aprovadas pela Câmara e
sancionadas pelo prefeito, então aparecem nas duas seções do painel. A investigação está na
[issue #58](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/58).

## No painel

Aba **"Leis"** da página Prefeitura:

- filtros por ano, tipo e origem, e busca na ementa (sem diferenciar acentos) ou pelo número;
- quantas leis, quantas do Executivo (e quantas vieram de medida provisória) e quantas de vereadores;
- lista das leis com o projeto de origem, a autoria e os links para o texto oficial e para o SAPL;
- tabela ano a ano por origem;
- leis que citam cada bairro;
- emendas à Lei Orgânica, com o aviso de que a versão consolidada não está nos dados.

## Fonte

SAPL da Câmara Municipal (`sapl.joaopessoa.pb.leg.br`): normas jurídicas e matérias legislativas, com autoria.
A coleta é a mesma da página da Câmara (`python -m src.collect.camara_sapl`, automática às segundas e quintas),
de 2021 em diante. O processamento (`python -m src.process.leis`) lê os arquivos que `src.process.camara` já gera.

**Cobertura:** de 2021 a dezembro de 2026, 2.101 leis:

| Tipo | Leis |
|---|---:|
| Lei ordinária | 2.032 |
| Lei complementar | 56 |
| Emenda à Lei Orgânica | 13 |

**Antes de 2021:** não coletado. Quando a investigação foi feita (12/2026), o SAPL respondia 429 (acesso bloqueado)
a este projeto, e não foi possível conferir até que ano o SAPL tem normas nem com que qualidade.

**Lei Orgânica do Município:** a versão consolidada não está nos dados. O SAPL não pôde ser consultado, e o site da
Câmara não tem página da Lei Orgânica. As 13 emendas de 2021 em diante estão na lista.

## Regras

### Origem

A origem é a do autor da matéria que virou a lei, como o SAPL registra:

| Origem | Leis |
|---|---:|
| Parlamentar (vereadores) | 1.394 |
| Executivo (projetos do prefeito e 81 medidas provisórias) | 633 |
| Mesa Diretora | 34 |
| Sem matéria coletada | 39 |
| Sem autor registrado | 1 |

- **Sem matéria coletada:** a lei de 2021 em diante veio de uma matéria apresentada antes de 2021, que não está nos
  dados (30 delas são de 2021). A origem não é inferida.
- **Sem autor registrado:** uma medida provisória está sem autor no SAPL. Fica assim, embora medida provisória seja
  do Executivo por definição.
- Cada lei traz a matéria de origem (sigla, número e ano) e os autores, com o link para o SAPL.

### Bairros citados

O bairro só conta quando vem logo depois da palavra "bairro" na ementa ("localizada no bairro de Mangabeira",
"entre os bairros de Manaíra e Bessa"). Os nomes são os oficiais dos bairros, com as mesmas variações de grafia
aceitas nos pedidos dos vereadores (página da Câmara).

- **Por que a exigência:** sem ela, palavras comuns viravam bairros ("estabelecimentos **bancários**" virava o
  bairro Bancários; "feira de Jaguaribe" é um lugar, mas a ementa não diz que a lei é sobre o bairro).
- **Resultado:** 66 leis citam bairro, quase todas denominações de ruas, praças, escolas e equipamentos. Todas as 66
  foram conferidas à mão em 12/2026.
- **Ficam de fora:** nomes que não são bairros oficiais (Novais, Colinas do Sul), grafias erradas ("Jardimveneza") e
  leis que citam o lugar sem a palavra "bairro".
- Uma lei pode citar mais de um bairro.

## Arquivos gerados

Em `data/processed/leis/`:

| Arquivo | Uma linha por |
|---|---|
| `leis.csv` | lei: tipo, número, data, ementa, origem, medida provisória, autores, matéria de origem, links para o texto oficial e para o SAPL |
| `leis_bairros.csv` | lei e bairro citado (com o código do bairro) |
| `metadados.json` | contagens, regras e arquivos de origem do SAPL (com data de download) |

Cada lei tem o link para o texto oficial no SAPL (`link_texto`) e para a página da norma (`link_sapl`).
