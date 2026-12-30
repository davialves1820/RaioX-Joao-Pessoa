# Fontes dos dados

[← Voltar ao README](../README.md)

Todas as fontes usadas, como são obtidas e onde entram. Os detalhes e as limitações de cada uma estão na página que a usa: [bairros](bairros.md), [serviços](servicos.md) e [despesas](despesas.md), [obras](obras.md), [orçamento](orcamento.md) e [previdência](previdencia.md).

As datas exatas (UTC), as URLs e os SHA-256 de cada arquivo estão em
[`data/raw/manifest.json`](../data/raw/manifest.json).

| Fonte | Usada em | Como é obtida | Data dos dados |
|---|---|---|---|
| IBGE, Censo 2022 (bairros, setores e malhas) | as três páginas | download do FTP do IBGE | 2022 |
| IBGE, Censo 2010 (setores) | Bairros | download do FTP do IBGE | 2010 |
| IBGE, SIDRA (IPCA e estimativas de população do município) | Dinheiro | API do SIDRA | IPCA até set/2026 |
| INEP, Catálogo de Escolas | Serviços | exportação do painel por navegador automatizado | situação do Censo Escolar 2024 |
| INEP, microdados do Censo Escolar (matrículas) | Serviços | download do portal do INEP | Censo Escolar 2024 |
| Ministério da Saúde, CNES | Serviços | API de dados abertos | cadastros até 16/10/2026 |
| Ministério da Saúde, DATASUS, base completa do CNES (equipes de Saúde da Família) | Serviços | download do DATASUS | competência 09/2026 |
| Prefeitura, Filipeia (parques, praças, quadras, bairros) | Serviços | exportação manual pelo navegador | parques: 2021; praças: intervenções até 2018 |
| OpenStreetMap (matas, áreas protegidas, 2 escolas) | Serviços (só no mapa e em 2 coordenadas) | Overpass API e API do OSM | consulta de 23/10/2026 |
| OpenStreetMap (ruas e caminhos) | Serviços (distância pelas ruas) | Overpass API | base de 15/07/2026 |
| geodata-jp (cópia de camadas da Prefeitura e do INEP) | Bairros e Serviços, como apoio | download do GitHub (commit fixo) | fev/2022 |
| TCE-PB, SAGRES (empenhos) | Dinheiro | download do portal de dados abertos | 2009 a 09/10/2026 |
| Tesouro Nacional, SICONFI | Dinheiro (conferência dos totais) | API do SICONFI | 2014–2025 |
| Câmara Municipal, SAPL (LOA 2024 e leis de 2024–2025) | Dinheiro (nomes oficiais dos órgãos) | download do SAPL | leis de 2024 e 2025 |
| Câmara Municipal, SAPL (matérias, normas, tramitações, parlamentares, sessões e presença) | Câmara | API do SAPL | 2021 em diante, consulta de 04/11/2026 |
| TCE-PB, SAGRES (folha de pessoal) | Câmara | download do portal de dados abertos | 2021 a 09/2026 |
| TCE-PB, licitações (só vencedores) | Prefeitura (licitações) | download do portal de dados abertos | 2015 a 2026 |
| Receita Federal, dados abertos do CNPJ (recorte dos fornecedores) | Prefeitura (licitações) | download do compartilhamento oficial da Receita, recorte manual | pasta de 12/2026 |
| TCE-PB, GeoPB (obras: cadastro, localização e medições) | Prefeitura (obras) | API pública do GeoPB | consulta de 28/12/2026 |
| Tesouro Nacional, SICONFI, RREO Anexo 02 (despesa por função) | Dinheiro (orçado × executado) | API do SICONFI | 2015 a 2026 (5º bimestre) |
| Ministério da Previdência Social, Suplemento do Servidor Público | Prefeitura (previdência) | download do zip da página de estatísticas dos RPPS | edição 2026 (DRAA 2025, dados financeiros de 2024) |
| Ministério da Previdência Social, situação do CRP dos estados e capitais | Prefeitura (previdência) | download dos PDFs mensais | 05/2023 a 12/2026 |

## Onde o geodata-jp ainda é usado

O [geodata-jp](https://github.com/paulovitorweb/geodata-jp) é um repositório que copiou, em fevereiro
de 2022, camadas do Filipeia (Prefeitura) e do Catálogo de Escolas do INEP. O repositório **não declara
licença**, por isso ele só entra onde não há alternativa oficial acessível, e sempre conferido:

| Uso | Por que não a fonte oficial | Como é conferido |
|---|---|---|
| **Correspondência de nomes** entre os bairros do IBGE e os da Prefeitura (`crosswalk_bairros.csv`); não aparece no mapa | na época, o Filipeia não era acessível | — (pode ser trocado pelo `bairros.zip` oficial do Filipeia, de 2026) |
| **Contornos das 214 praças** (área verde da página de serviços) | o Filipeia oferece só a tabela das praças, sem o shapefile | o pipeline exige nome e área idênticos aos da tabela oficial, senão para; 160 das 162 praças com código de quadra ficam na quadra indicada pelo cadastro de 2026 |
| **Coordenadas de 3 escolas** que o INEP publica sem localização | o INEP atual não tem a coordenada | só coordenadas que não se repetem em outras escolas (o geodata-jp põe 12 escolas num mesmo ponto genérico, descartado) |

Os parques, que antes também vinham do geodata-jp, agora vêm do shapefile oficial do Filipeia, idêntico ao anterior.

## Temas sem fonte acessível

Temas da seção Prefeitura que ficam fora do painel por falta de uma fonte oficial acessível
([issue #60](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/60)). O painel mostra a lacuna e o
motivo na aba *Sobre os dados* da página Prefeitura; nada é estimado no lugar. Investigação de 29/12/2026:

| Tema | Onde é publicado | O que foi tentado | Resultado |
|---|---|---|---|
| Decretos e portarias | Diário Oficial do Município (Semanário Oficial), no portal da Prefeitura; as edições recentes são assinadas na plataforma 1Doc | portal `joaopessoa.pb.gov.br` | HTTP 403 (firewall contra acesso automatizado), o mesmo bloqueio do Filipeia |
| | | plataforma 1Doc (`joaopessoa.1doc.com.br`) | exige login; só a verificação de assinatura de um documento é pública |
| | | [Querido Diário](https://queridodiario.org.br/) (Open Knowledge Brasil), API pública, território 2507507 | cópias de 4.219 edições, de 04/01/2013 a 18/06/2026 (sem edições novas desde então); as edições recentes são imagens escaneadas (a de 18/06/2026 tem 42 páginas e 17 mil caracteres de texto, sem nenhum decreto legível), e o texto extraído mistura o expediente de gestões diferentes. Ler as imagens (OCR) daria uma lista com erros e sem garantia de estar completa. A API respondeu com erro (520, 403 ou tempo esgotado) em cerca de metade das consultas |
| Frota de veículos | Portal da Transparência da Prefeitura | `transparencia.joaopessoa.pb.gov.br` | HTTP 403 |
| | | dados abertos do TCE-PB (repositório `download.tce.pb.gov.br/dados-abertos`, município 095) | só há despesas, receitas, servidores e licitações; nenhum conjunto de frota |

Caminhos possíveis: um pedido pela Lei de Acesso à Informação (e-SIC da Prefeitura) com a lista em planilha, ou
uma nova fonte oficial acessível. Se o Querido Diário voltar a receber edições com texto, os decretos podem ser
extraídos de lá, conferindo cada um com o PDF de origem.
