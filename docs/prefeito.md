# Prefeito e vice: fontes, regras e limitações

[← Voltar ao README](../README.md)

Eleição municipal de 2024 em João Pessoa e quem está no cargo de prefeito e de vice. A investigação das fontes está
na [issue #53](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/53).

## No painel

Página **"Prefeitura"** (`/prefeitura`), em abas:

- **Prefeito e vice:** quem aparece no cargo na folha mais recente, quem ocupou cada cargo neste mandato (primeiro e
  último mês na folha) e o valor pago a cada mês, com o arquivo de origem;
- **Eleição de 2024:** resultado do 1º e do 2º turno (votos e % dos votos dados a candidatos), votos por zona
  eleitoral e composição das coligações;
- **Campanha:** receitas de cada candidato por origem (Fundo Partidário, Fundo Eleitoral, partido, pessoas físicas,
  recursos próprios), despesas contratadas e despesas por tipo de gasto;
- **Bens declarados:** bens do prefeito e do vice eleitos, por tipo;
- **Sobre os dados:** o que ainda não está no painel (decretos, portarias e frota, sem fonte acessível; ver [Fontes](fontes.md#temas-sem-fonte-acessível)), fontes, regras e limitações.

Tabelas e listas, sem gráficos. Candidatos aparecem em ordem de votos só no resultado da eleição; nas demais
tabelas, em ordem alfabética. O painel mostra o **número de doações** de pessoas físicas, não o de doadores, porque
o mesmo doador pode aparecer em uma doação em dinheiro e em outra estimável.

## Fontes

**Tribunal Superior Eleitoral**, Portal de Dados Abertos (`cdn.tse.jus.br/estatistica/sead/odsele/`), eleição de
2024. Os arquivos são nacionais (o da prestação de contas tem 1,3 GB), com um CSV por UF dentro do zip. O
servidor aceita leitura por partes, então a coleta baixa só os CSVs da Paraíba. Coleta: `python -m src.collect.tse`.

| Arquivo (zip → CSV) | O que traz |
|---|---|
| `consulta_cand_2024.zip` → `consulta_cand_2024_PB.csv` | candidaturas: nome, partido, coligação, resultado em cada turno |
| `votacao_candidato_munzona_2024.zip` → `votacao_candidato_munzona_2024_PB.csv` | votos por candidato, turno e zona eleitoral |
| `bem_candidato_2024.zip` → `bem_candidato_2024_PB.csv` | bens declarados na candidatura |
| `prestacao_de_contas_eleitorais_candidatos_2024.zip` → `receitas_candidatos_2024_PB.csv` e `despesas_contratadas_candidatos_2024_PB.csv` | receitas e despesas de campanha (prestação de contas final) |

No manifesto (`data/raw/manifest.json`), a URL de cada CSV é a do zip seguida de `#` e o nome do CSV.

**TCE-PB**, folha de pessoal da Prefeitura (`servidores-AAAA.zip`, a mesma coleta da folha da Câmara): quem
recebeu como prefeito e como vice em cada mês.

João Pessoa tem o código **20516** no TSE (não é o código do IBGE).

## Arquivos gerados (`data/processed/prefeito/`)

| Arquivo | Conteúdo |
|---|---|
| `candidatos.csv` | uma linha por chapa para prefeito: nome de urna, nome, partido, coligação e sua composição, vice e resultado no 1º e no 2º turno |
| `votos_zona.csv` | votos por candidato, turno e zona eleitoral (zonas 1, 64, 70, 76 e 77) |
| `campanha_receitas.csv` | receitas por candidato, origem (partido, pessoas físicas, recursos próprios...), fonte (Fundo Partidário, Fundo Eleitoral, outros recursos) e natureza (financeira ou estimável), com o número de lançamentos e de doadores |
| `campanha_despesas.csv` | despesas contratadas por candidato e tipo de gasto |
| `bens.csv` | bens declarados pela chapa eleita: tipo e valor |
| `mandato.csv` | prefeito e vice em cada mês, pela folha do TCE-PB, com o valor pago no mês e o arquivo de origem |
| `metadados.json` | chapa eleita, último mês da folha, regras e arquivos brutos usados |

## Regras

- **Privacidade:** CPF, título de eleitor e e-mail dos candidatos não entram nos arquivos processados.
  - Doações de pessoas físicas entram só somadas, com o número de doadores: sem nome nem CPF.
  - Dos bens, ficam só o tipo e o valor. A descrição escrita pelo candidato fica de fora, porque pode trazer endereço.
  - Prefeito e vice aparecem pelo nome, como os vereadores: são agentes eleitos.
- **Bens** são os valores declarados à Justiça Eleitoral na candidatura, não um patrimônio auditado. O valor de um
  imóvel costuma ser o de compra, não o de mercado.
- **Campanha:** valores da prestação de contas final declarada ao TSE (16/11/2024 para a chapa eleita).
  - Receita **estimável** é bem ou serviço doado, sem dinheiro (por exemplo, cessão de um carro); a financeira é
    dinheiro.
  - Despesa contratada não é necessariamente despesa paga.
- **Mandato:** a folha diz em que mês cada pessoa recebeu como prefeito ou vice, não o dia da posse. O código do
  cargo muda entre os anos na folha (04020101 era Conselheiro Tutelar até 2024 e virou Prefeito em 2025). Por isso o
  cargo é reconhecido pela descrição.

## O que os dados mostram

- **Chapa eleita:** Cícero Lucena (PP) e Léo Bezerra (PSB), coligação "João Pessoa no Caminho Certo", no 2º turno,
  contra Marcelo Queiroga (PL).
- **Troca no cargo em 2026:**
  - em abril, os dois aparecem como prefeito na folha;
  - de maio em diante, só Léo Bezerra, e ninguém no cargo de vice;
  - Cícero Lucena foi candidato a governador em 2026 (TSE, `consulta_cand_2026`). Para isso, prefeitos precisam
    deixar o cargo seis meses antes da eleição (Constituição, art. 14, § 6º).

## Limitações

- **Data da posse:** o dia exato não está na folha. Viria do ato da Câmara Municipal (sessão de posse), ainda não
  coletado.
- **Meses sem dado na folha:**
  - de janeiro a junho de 2021, o vice não aparece;
  - dezembro de 2025 não está no arquivo do TCE-PB.
- **Conferência:** a consulta do TSE na web (DivulgaCandContas) bloqueia acesso automatizado, então os totais não são
  conferidos com ela. Os testes conferem os totais processados com a soma direta dos arquivos do TSE, e o eleito com
  o prefeito na folha de janeiro de 2025.
- **Só a eleição de 2024.** Para a de 2028, mude `ANO` na coleta e no processamento.

## Testes (`tests/test_prefeito.py`)

- Nenhum CPF, título, e-mail, nome de doador ou descrição de bem nos arquivos processados.
- Uma chapa eleita, com vice, e vencedora do 2º turno pela soma dos votos por zona.
- Receitas de pessoas físicas só somadas: uma linha por origem, fonte e natureza.
- Bens só da chapa eleita.
- O eleito é o prefeito da folha em janeiro de 2025; no máximo um mês com dois prefeitos (a troca).
- Totais de receita e de votos iguais à soma dos arquivos do TSE (quando os arquivos brutos existem).
