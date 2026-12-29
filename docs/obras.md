# Obras públicas: fontes, regras e limitações

[← Voltar ao README](../README.md)

Obras dos órgãos municipais de João Pessoa cadastradas no GeoPB, o sistema de georreferenciamento de obras do
TCE-PB, ligadas ao que foi empenhado e pago. A investigação das fontes está na
[issue #59](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/59).

## No painel

Aba **"Obras"** da página Prefeitura: filtros por situação, órgão, bairro e busca na descrição ou no endereço;
cartões com o número de obras, o valor atualizado, o medido e o pago; tabelas por situação, por localização e por
bairro; pontos de atenção (obras declaradas paradas ou atrasadas e medição acima do valor atualizado); a lista de
obras e o detalhe de uma obra, com as medições, os empenhos somados por credor e o link para a obra no GeoPB.

## Fontes

| Fonte | O que traz | Coleta |
|---|---|---|
| TCE-PB, GeoPB (API pública do site geopb.tce.pb.gov.br, sem login) | cadastro de cada obra (número, órgão, descrição, tipo, endereço, valor contratado e atualizado, situação), localização (ponto ou traçado KML) e medições | `python -m src.collect.geopb` |
| TCE-PB, Sagres (empenhos de 2021 em diante) | o campo `numero_obra` de cada empenho, com valores empenhado, liquidado e pago | `python -m src.collect.tce_pb` |
| Bairros (`data/processed/bairros_jp.geojson`) | limites dos bairros | módulo de bairros |

A API do GeoPB não filtra por município: a coleta lê a lista da Paraíba inteira e guarda só as obras de órgãos
municipais de João Pessoa (município 96 e nome do órgão com "João Pessoa"), incluindo a Câmara. Fotos, projetos e
planilhas ficam no GeoPB; o traçado KML é baixado porque a API traz só a referência ao arquivo.

## Arquivos gerados (`data/processed/obras/`)

| Arquivo | Conteúdo |
|---|---|
| `obras.csv` | uma linha por obra: cadastro do GeoPB, situação da localização, bairro(s), soma das medições e dos empenhos ligados |
| `medicoes.csv` | uma linha por medição: período, valor medido e quantidade de notas fiscais informadas |
| `empenhos.csv` | os empenhos ligados a cada obra, com o arquivo de origem; credor só quando é empresa |
| `metadados.json` | regras, checagens (quantas obras com bairro, com empenho, números repetidos) e arquivos brutos usados |

## Regras e limitações

- **Ligação obra × empenho.** Pelo número da obra (formato NNNNAAAA, o mesmo nos dois sistemas) e pela unidade
  gestora do órgão: a administração direta empenha pela Prefeitura (201095), o Fundo Municipal de Saúde pela 610095
  e a Câmara pela 101095 ou pelo fundo especial (614095). O número se repete entre órgãos (ex.: 00012025 é uma obra
  da Seplan e outra da Câmara). Quando duas obras da mesma unidade gestora têm o mesmo número, os empenhos não são
  atribuídos a nenhuma das duas (aparecem em `metadados.json`, "empenhos_ambiguos_nao_atribuidos").
- **Empenhos sem obra no GeoPB.** Há empenhos com número de obra que não está no cadastro do GeoPB (obras antigas
  ou de cadastro não feito); ficam fora das tabelas por obra e são contados nos metadados.
- **Bairro só com localização precisa.** O bairro vem da localização mais recente que seja precisa: ponto com pelo
  menos 4 casas decimais (cerca de 10 m) ou vértices do traçado KML, dentro dos limites dos bairros. Muitas obras
  trazem coordenada digitada com 2 casas decimais (cerca de 1 km), pontos genéricos (um deles fora do Brasil) ou
  endereço "diversas ruas do município". Nesses casos o bairro **não é estimado**: a coluna `localizacao` diz
  "coordenada aproximada", "várias localidades", "sem localização" ou "fora dos limites dos bairros" (pontos na
  orla, além do limite do bairro).
- **Valores como declarados.** Valor contratado e atualizado vêm do cadastro do GeoPB; medido é a soma das
  medições lançadas pelo órgão. Em algumas obras o medido passa do valor atualizado (listadas nos metadados): o
  cadastro pode não ter os aditivos. Valores nominais, sem correção pela inflação.
- **Credores.** Só o nome de empresa aparece. Pessoa física e MEI (nome com CPF) ficam sem nome e com o CPF
  mascarado. Não há ranking de pessoas físicas.
- **Padrão não é irregularidade.** Obra parada, medição acima do contrato ou empenho sem cadastro no GeoPB são
  pontos para conferir na fonte, não conclusões: quem fiscaliza é o TCE-PB.
