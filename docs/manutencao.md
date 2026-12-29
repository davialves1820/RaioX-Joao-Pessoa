# Manutenção: coleta, atualização, testes e deploy

[← Voltar ao README](../README.md)

Como baixar e atualizar os dados, rodar os testes, atualizar as bibliotecas e publicar o site.

## Estrutura do código

```
streamlit_app.py   entrada do Streamlit: liga as quatro páginas
src/collect/       um script de coleta por fonte (+ download.py, que mantém o manifesto);
                   python -m src.collect roda todos
src/process/       build.py (bairros e população), censo_bairros.py (renda e saneamento),
                   despesas.py + despesas_regras.py + despesas_bairros.py, servicos.py, camara.py
src/app/           app.py + dados.py (bairros), servicos.py + dados_servicos.py,
                   despesas.py + dados_despesas.py, camara.py + dados_camara.py;
                   tema.py (cores claro/escuro, mapa, estilo)
data/raw/          dados brutos, uma pasta por fonte (só o manifest.json é versionado)
data/interim/      tabela de empenhos linha a linha (não versionada; cerca de 40 MB)
data/processed/    dados prontos para o painel (versionados)
tests/             testes do pipeline, dos dados e das funções do painel
```

Ordem do processamento: `build` → `despesas` e `censo_bairros` → `servicos`; `camara` depois de `despesas`, e `camara_pedidos`, `camara_emendas` e `camara_sessoes` depois de `camara`.

## Coleta

- **Arquivo já baixado não é baixado de novo** (`--force` rebaixa tudo). Downloads interrompidos não
  deixam arquivos pela metade.
- **Dados que mudam com o tempo:** nada se atualiza sozinho; ver [Atualizar os dados](#atualizar-os-dados).
- **INEP:** o Catálogo de Escolas é exportado por um navegador automatizado (Playwright + Chromium);
  para atualizar, use `python -m src.collect.inep_catalogo --force`. Se o painel mudar, o docstring do
  script explica a exportação manual.
- **SAPL da Câmara:** a API derruba conexões e responde 503 quando sobrecarregada. O coletor usa no
  máximo 2 conexões simultâneas e a coleta completa leva dezenas de minutos. As tramitações são
  consultadas projeto a projeto; as de anos anteriores só são refeitas com `--force`.
- **Filipeia (Prefeitura):** o portal bloqueia acesso automatizado. As camadas são exportadas à mão para
  `data/raw/filipeia/` e registradas com `python -m src.collect.filipeia --registrar`; o docstring do
  script lista os arquivos.

Os dados brutos não ficam no git (são grandes e reprodutíveis); os processados ficam, porque o app usa só eles.

## Cópia dos dados brutos

Os arquivos brutos usados na versão atual dos dados estão no release
[`dados-2026-10`](https://github.com/davialves1820/RaioX-Joao-Pessoa/releases/tag/dados-2026-10): um `.zip`
por fonte, o `manifest.json` e o `SHA256SUMS`. Se uma fonte mudar ou sair do ar:

```bash
python -m src.collect.restaurar                 # todas as fontes da cópia
python -m src.collect.restaurar --fonte inep osm
```

Cada arquivo só é gravado em `data/raw/` se o SHA-256 bater com o de `data/raw/manifest.json`; o que já
existe e confere não é regravado (`--force` regrava).

| Na cópia | Base para redistribuir |
|---|---|
| IBGE (Censos 2010 e 2022, SIDRA), INEP, SICONFI, CNES (API, estabelecimentos de João Pessoa) | dados abertos do Executivo federal, de livre uso com citação da fonte (Decreto 8.777/2016, art. 2º, III) |
| Câmara Municipal (LOA 2024 e leis de 2024–2025) | texto de lei não tem proteção de direito autoral (Lei 9.610/1998, art. 8º, IV) |
| OpenStreetMap | ODbL, com crédito: © colaboradores do OpenStreetMap |

| Fora da cópia | Motivo | Como obter |
|---|---|---|
| TCE-PB (despesas) | traz CPF completo e nome de pessoas físicas credoras | `python -m src.collect.tce_pb` (o portal mantém 2009 em diante) |
| CNES, base nacional completa | traz nome, CPF parcial e Cartão Nacional de Saúde de todos os profissionais de saúde do país | `python -m src.collect.cnes_base --competencia 202609`, enquanto o DATASUS listar essa competência |
| Receita Federal (recorte do CNPJ) | traz nome de sócios de empresas | `python -m src.collect.receita_cnpj` (cerca de 2h30) |
| Filipeia (Prefeitura) | o portal não declara licença | exportação manual (ver `src/collect/filipeia.py`) |
| geodata-jp | o repositório de origem não declara licença | `python -m src.collect.geodata_jp` (commit fixo) |

Para um novo release, depois de atualizar os dados: `python -m src.collect.restaurar --empacotar PASTA`
gera os anexos (o comando para se algum arquivo local não bater com o manifesto); crie o release com
eles e atualize `TAG` em `src/collect/restaurar.py`.

## Atualizar os dados

O site lê os arquivos de `data/processed/` que estão no repositório e é publicado pelo Streamlit Cloud a
cada push na `main`. Parte dos dados é atualizada por um workflow do GitHub, que abre um PR para revisão
(seção seguinte); o resto é atualizado à mão: rode a coleta e o processamento, confira com os testes e faça
commit dos arquivos processados (o manifesto, `data/raw/manifest.json`, vai junto).

| Dado | Frequência na fonte | Atualização | Como (à mão) |
|---|---|---|---|
| Câmara: matérias, normas, sessões, atas, votos e emendas (SAPL) | contínua (toda semana há matérias novas) | **automática**, segundas e quintas | `python -m src.collect.camara_sapl --atualizar`, `python -m src.collect.camara_emendas --atualizar` e `python -m src.collect.camara_sessoes --atualizar`; depois `python -m src.process.camara`, `camara_pedidos`, `camara_emendas`, `camara_sessoes` e `leis` |
| Despesas do ano corrente (TCE-PB) | o TCE-PB regera o arquivo com frequência | **automática**: ano corrente às segundas e quintas (execução das emendas); página "Para onde vai o dinheiro" no dia 15 de cada mês | receita dos gastos, abaixo |
| Folha de pessoal e subsídio dos vereadores (TCE-PB) | mensal | **automática**, dia 15 de cada mês | `python -m src.collect.tce_pb --atualizar` e `python -m src.process.camara` |
| Receitas da Prefeitura e dos demais órgãos (TCE-PB) | mensal | **automática**, dia 15 de cada mês | `python -m src.collect.tce_pb --atualizar` e `python -m src.process.receitas` (depois de `src.process.despesas`) |
| Prestação de contas do Executivo (RREO e RGF, SICONFI) | bimestral (RREO) e quadrimestral (RGF) | **automática**, dia 15 de cada mês; o ano corrente e o anterior são rebaixados (retificações) | `python -m src.collect.siconfi` e `python -m src.process.contas` |
| Prefeito e vice no cargo (folha do TCE-PB) | mensal | **automática**, dia 15 de cada mês | `python -m src.collect.tce_pb --atualizar` e `python -m src.process.prefeito` |
| Eleição municipal (TSE): candidaturas, votos, bens e prestação de contas | a cada eleição (2028 é a próxima); o TSE regera os arquivos quase todo dia, sem mudar os números | **manual, a cada eleição**: mude `ANO` em `src/collect/tse.py` e `src/process/prefeito.py`. A rodada mensal só baixa os arquivos se faltarem | `python -m src.collect.tse --force` e `python -m src.process.prefeito` |
| Servidores do Executivo (folha do TCE-PB) | mensal | **automática**, dia 15 de cada mês | `python -m src.collect.tce_pb --atualizar` e `python -m src.process.servidores` (depois de `src.collect.siconfi`, para a conferência) |
| IPCA e estimativas de população (IBGE/SIDRA) | IPCA mensal; população anual | **automática**, dia 15 de cada mês | `python -m src.collect.ibge_sidra --atualizar` e `python -m src.process.despesas` |
| RGF do Legislativo e contas anuais (SICONFI) | RGF quadrimestral; DCA anual | **automática**, dia 15 de cada mês (baixa o que ainda não foi baixado) | `python -m src.collect.siconfi` |
| Licitações do Executivo (TCE-PB) | contínua | **automática**, dia 15 de cada mês | `python -m src.collect.tce_pb --atualizar` e `python -m src.process.licitacoes` |
| Obras (GeoPB do TCE-PB) | contínua (os órgãos lançam medições e atualizam a situação) | **automática**, dia 15 de cada mês | `python -m src.collect.geopb` e `python -m src.process.obras` (depois de `src.collect.tce_pb`) |
| Orçamento por função (RREO Anexo 02, SICONFI) | bimestral | **automática**, dia 15 de cada mês | `python -m src.collect.siconfi` e `python -m src.process.orcamento` |
| Previdência: situação do CRP (Ministério da Previdência) | mensal | **automática**, dia 15 de cada mês (baixa os PDFs novos da página) | `python -m src.collect.previdencia` e `python -m src.process.previdencia` |
| Previdência: Suplemento do Servidor Público | anual | **manual, uma vez por ano**, quando sair a nova edição (o nome do zip na página muda; a coleta grava `suplemento-<ano>.zip` e não rebaixa um ano que já tem). Conferir se as planilhas mantêm o layout | `python -m src.collect.previdencia` e `python -m src.process.previdencia` |
| Empresas e sócios dos fornecedores (CNPJ, Receita Federal) | mensal | **manual, a cada trimestre**. A base tem cerca de 7,5 GB e leva umas 2h30 para baixar; o recorte guarda só os fornecedores das licitações | `python -m src.collect.receita_cnpj` e depois `python -m src.process.licitacoes` ([detalhes](licitacoes.md#recorte-do-cnpj-receita-federal)) |
| Unidades de saúde e equipes (CNES) | mensal | **manual, todo mês** (pelo menos a cada trimestre). A base nacional de cada competência fica disponível no DATASUS por tempo limitado. Não é automática porque o processamento dos serviços depende da exportação manual do Filipeia | `python -m src.collect.cnes --atualizar` e `python -m src.collect.cnes_base --force`, depois `python -m src.process.servicos` |
| Escolas e matrículas (INEP) | anual | **manual, uma vez por ano**, quando sair a nova edição dos microdados do Censo Escolar (o link muda a cada edição) | `python -m src.collect.inep_catalogo --force`; para os microdados de outro ano, mude `ANO` em `src/collect/inep_microdados.py` (o processamento usa esse ano), rode `python -m src.collect.inep_microdados` e `python -m src.process.servicos` |
| Praças, parques e bairros da Prefeitura (Filipeia) | quando a Prefeitura atualizar | **manual, a cada 6 meses** (conferir se mudou). Exportação manual no portal, sem link fixo | ver `src/collect/filipeia.py`; depois `python -m src.process.servicos` |
| OpenStreetMap (ruas, praças, matas, escolas) | contínua | **manual, uma vez por ano**, revisando as distâncias antes de publicar (a malha de ruas muda o índice de acesso) | `--force` em `python -m src.collect.osm`, depois `python -m src.process.servicos` |
| Censos do IBGE (2010 e 2022) | só em novas divulgações | **manual, quando o IBGE divulgar** novos agregados do Censo 2022 por setor ou bairro | `--force` no script da fonte (`ibge_censo2022`), depois `python -m src.process.build` |
| Limites dos bairros (geodata-jp), leis e LOA da Câmara | estáticos | **manual, só se mudarem** | `--force` no script da fonte |
| Release com a cópia dos dados brutos | — | **manual, uma vez por ano** ou depois de uma atualização manual grande | ver "Cópia dos dados brutos", acima |

**Calendário das atualizações manuais:**
- **Todo mês:** CNES (unidades de saúde e equipes).
- **A cada 6 meses:** conferir o Filipeia (praças, parques e bairros).
- **Uma vez por ano:** INEP (nova edição do Censo Escolar), OpenStreetMap e o release de dados brutos.
- **Na virada do ano:** a versão final das despesas do ano que terminou (ver abaixo).
- **Quando o IBGE divulgar:** agregados novos do Censo 2022.
- **Quando a atualização automática falhar:** a rodada que falha não abre PR; veja a execução em *Actions*
  e rode à mão a parte que falhou.

`python -m src.collect --atualizar` rebaixa de uma vez tudo o que muda com o tempo (despesas do ano
corrente, IPCA, população, CNES, folha de pessoal e dados da Câmara).

**Receita dos gastos:**

```bash
python -m src.collect.tce_pb --atualizar     # ano corrente do TCE-PB e a listagem com as datas de geração
python -m src.collect.ibge_sidra --atualizar # IPCA e população mais recentes
python -m src.collect.siconfi                # anos que ainda não foram baixados para a conferência com o Tesouro
python -m src.process.despesas               # refaz data/processed/despesas/
pytest                                       # confere, entre outras coisas, os totais com o SICONFI
git add data/raw/manifest.json data/processed/despesas && git commit -m "dados: despesas até DD/MM/AAAA"
```

- **Virada do ano:** o `--atualizar` passa a baixar o arquivo do ano novo. O ano que terminou deixa de
  ser marcado "em andamento" na próxima vez que o processamento rodar. Para pegar a versão final dele,
  apague `data/raw/tce_pb/despesas-AAAA.zip` e rode o coletor de novo (`--force` rebaixa todos os anos).
- **O pipeline para em vez de adivinhar.** Uma modalidade de licitação nova (`MODALIDADES`), um órgão
  novo sem nome oficial (`NOMES_ORGAOS`, com a fonte), ambas em `src/process/despesas_regras.py`, ou um
  código de função desconhecido (`FUNCOES`, em `src/process/despesas.py`) interrompem o processamento,
  com a mensagem do que falta.
- **Teste que falha depois da atualização** (ex.: um ano novo fora da tolerância do SICONFI) é sinal de
  conferir a fonte antes de publicar, não de ajustar o teste.

## Atualização automática

O workflow `.github/workflows/atualizar-dados.yml` ("Atualizar dados") tem dois modos. Os dois rodam os
testes e, se algum dado mudou (além da data de geração nos metadados), abrem ou atualizam o PR da branch
`feat/atualizacao-dados`, com um resumo do que mudou em relação ao `main`
(`.github/scripts/resumo_atualizacao.py`). Nada vai direto para o `main`: o PR é revisado e mergeado à
mão, e o site se atualiza no merge.

| Modo | Quando | Coleta | Processamento |
|---|---|---|---|
| `camara` | segundas e quintas, 06:23 UTC (03:23 em João Pessoa) | SAPL (`camara_sapl`, `camara_emendas` e `camara_sessoes` com `--atualizar`) e despesas do TCE-PB do ano corrente (`tce_pb --atualizar --so-ano-corrente`) | `camara --so-sapl` (mantém subsídio, folha, despesas e RGF como estão), `camara_pedidos`, `camara_emendas`, `camara_sessoes` e `leis` |
| `completo` | dia 15 de cada mês, 05:47 UTC | o mesmo do SAPL, mais `tce_pb --atualizar` (despesas, receitas, folha e licitações; o ano corrente é rebaixado), `ibge_sidra --atualizar`, `siconfi` e `tse` (só o que faltar) | `despesas`, `receitas`, `contas`, `servidores`, `prefeito`, `licitacoes` (com o último recorte da Receita já processado), `camara` completo, `camara_pedidos`, `camara_emendas`, `camara_sessoes` e `leis` |

Os dois também podem ser disparados à mão em *Actions → Atualizar dados → Run workflow*, escolhendo o modo.

- **Testes como trava:** se algum teste falha (uma ata que não fecha, um total fora da tolerância do
  SICONFI, um órgão novo sem nome oficial), a rodada para e nada é proposto.
- **Várias rodadas antes do merge:** se o PR de atualização ainda está aberto, a rodada seguinte parte
  dele (com o `main` mesclado), para não descartar o que uma rodada anterior trouxe; sem PR aberto, a
  branch recomeça do `main`.
- **Arquivos brutos:** `data/raw/` não é versionado; o workflow guarda `camara_sapl`, `tce_pb`, `siconfi`
  e `ibge_sidra` no cache do Actions. A primeira rodada baixa tudo (dezenas de minutos); as seguintes, só o
  que mudou. O GitHub apaga o cache depois de 7 dias sem uso (por isso as duas rodadas por semana); se isso
  acontecer, a rodada seguinte baixa tudo de novo. O manifesto dos arquivos baixados numa rodada ainda não
  mergeada é recuperado de uma cópia no cache.
- **SAPL fora do ar ou sobrecarregado:** o SAPL limita as requisições vindas do GitHub (962 respostas 503
  numa rodada de 04/12/2026). A coleta usa uma conexão por vez no workflow (`SAPL_PARALELO=1`) e, quando
  o servidor responde 429, 502, 503 ou 504, espera mais antes de tentar de novo (segue o `Retry-After` ou
  vai de 15 s a 5 min; as 8 tentativas de uma página somam cerca de 17 min).
- **Coleta em partes:** com o cache vazio, a coleta completa não cabe no limite de 5h30 do job (em
  04/12/2026, chegou a 2024 em 5h30). Por isso ela para depois de 270 min: o cache guarda o que já foi
  baixado, a rodada termina com um aviso ("Coleta do SAPL incompleta") e sem processar, e a seguinte (ou
  um *Run workflow* à mão) continua dali. Os arquivos são gravados inteiros ou não são gravados, então
  uma coleta interrompida não deixa arquivo pela metade. Uma rodada que falha por erro também guarda o
  que já baixou.
- **Tramitações na atualização:** as dos projetos que já saíram de tramitação (`em_tramitacao` falso) e
  já foram baixadas são reaproveitadas; só as dos demais são consultadas de novo (`reaproveitar`, em
  `src/collect/camara_sapl.py`). `--force` consulta todas.
- **Configuração necessária no GitHub:** em *Settings → Actions → General → Workflow permissions*,
  marcar "Allow GitHub Actions to create and approve pull requests". Sem isso, o passo do PR falha.
- **CI no PR:** PRs abertos pelo token do Actions não disparam o workflow de testes; os testes já
  rodaram no próprio workflow de atualização (o link da execução vai no corpo do PR).
- **Modo `camara` e o subsídio:** um vereador que assumiu depois da última rodada completa aparece sem
  subsídio até a próxima rodada completa (dia 15).
- **Situação dos projetos de anos anteriores:** `--atualizar` rebaixa só as matérias e tramitações do
  ano corrente; projetos de anos anteriores que mudaram de situação só se atualizam com `--force` (à mão).

## Testes automáticos (CI)

O workflow [`.github/workflows/testes.yml`](../.github/workflows/testes.yml) roda o `pytest` em todo PR e em
todo push na `main`, com Python 3.12 e 3.13. Ele instala só `requirements.txt` e o pytest; os testes que
dependem de `data/raw/` (não versionado) são pulados, e os demais usam `data/processed/`. Um PR com teste
quebrado aparece com o check **Testes** em vermelho.

## O que os testes conferem

`pytest` roda os testes do pipeline e das funções do app. Os que recalculam a partir dos dados
brutos só rodam quando `data/raw/` está presente; os demais usam só `data/processed/`.

- **Bairros e população:**
  - soma dos bairros a até 1% do total do município (2010 e 2022);
  - nenhum bairro sem geometria, e geometrias válidas, sem sobreposição;
  - nenhuma população negativa, e variação e densidade consistentes;
  - valores sigilosos do IBGE ("X") interrompem o pipeline em vez de serem estimados.
- **Serviços:**
  - todo ponto num bairro tem exatamente um bairro válido e cai dentro dele; ids únicos;
  - pontos fora de bairro ou sem coordenada listados com o motivo;
  - contagens iguais ao total da fonte filtrada por João Pessoa (recalculado dos arquivos brutos quando
    presentes), e contagens por bairro iguais aos pontos;
  - nenhuma distância negativa ou ausente; área verde menor que a área do bairro; índice entre 0 e 100;
  - praças conferidas com a tabela oficial e as quadras do Filipeia; escolas com coordenada do OSM
    caem num bairro; matas fora do índice e dentro do município.
- **Dinheiro:**
  - total anual igual ao do SICONFI (tolerância de 0,2%, com 2016 e 2020 como exceções documentadas);
  - campos essenciais sem nulos e datas dentro do ano do arquivo;
  - nenhum CPF exposto nos dados processados, e ranking só com CNPJs válidos;
  - regras de limpeza, de bairros e de busca do dashboard.
- **Câmara:**
  - produção por vereador igual à soma das autorias nos arquivos brutos do SAPL;
  - só vereadores com mandato nas legislaturas do recorte; situação de projeto sempre numa categoria conhecida, e "Virou lei" sempre com a norma;
  - subsídio de 2025 em diante igual ao da Lei 14.702/2022, todo eletivo da folha ligado a um vereador do SAPL e pagamento só dentro do mandato;
  - folha sem nomes nem CPFs;
  - pedidos por bairro: trechos da amostra conferida à mão casam com o bairro certo, nomes ambíguos só
    com contexto, todo requerimento presente na saída e pelo menos 80% com um bairro;
  - emendas: extração do formulário (PDF e Word), citações de emenda no histórico (sem pegar emenda
    federal, processo ou termo), conferência da ligação, totais consistentes e nenhum CPF exposto.
- **Obras, orçamento e previdência:**
  - obras: bairro só com localização precisa (nunca estimado) e sempre um bairro da malha; somas por obra iguais
    às tabelas de empenhos e medições; cada empenho ligado a uma obra só; credor pessoa física ou MEI sem nome;
  - orçamento: soma das funções igual ao total do RREO em todo ano; inconsistências da fonte listadas uma a uma;
  - previdência: segurados somam o total, resultado atuarial igual a ativos menos provisões, um CRP por mês com
    situação reconhecida e a série de benefícios fora.

## Atualizar as bibliotecas

`requirements.txt` fixa as versões exatas, porque o Streamlit Community Cloud instala esse arquivo a cada
deploy e uma versão nova pode quebrar o site sem mudança no código. Para atualizar:

1. Num ambiente limpo, instale as versões novas (`pip install -U` das bibliotecas listadas).
2. Rode o pipeline e `pytest`, e abra o app para conferir as quatro páginas.
3. Copie as versões de `pip freeze` para `requirements.txt` e abra um PR: o CI testa nas duas versões
   do Python.

## Deploy no Streamlit Community Cloud

1. Em [share.streamlit.io](https://share.streamlit.io), clique em **Create app** e escolha este
   repositório e a branch `main`.
2. Em *Main file path*, use `streamlit_app.py` (é o padrão).
3. Em *Advanced settings*, escolha Python 3.12 ou 3.13 (as versões testadas no CI). Não há segredos a configurar.

O app lê apenas `data/processed/`; não é preciso rodar a coleta no deploy. Cada push na `main`
atualiza o site.

**ImportError depois de um deploy.** O Streamlit Cloud reaproveita o processo do app entre os pushes e
nem sempre recarrega módulos que já estavam importados. Se um push acrescenta um nome novo a um
módulo antigo (por exemplo, uma constante em `src/config.py`) e o site mostra `ImportError` apontando
para esse nome, reinicie o app: **Manage app** → menu **⋮** → **Reboot app**. Foi o que aconteceu no
deploy da página da Câmara (PRs #61 e #63). Desde então, `streamlit_app.py` recarrega `src/config.py`
a cada execução, o que evita o problema para as constantes do config; para outros módulos, o reboot
continua sendo a solução.
