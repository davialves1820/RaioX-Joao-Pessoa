# Servidores do Executivo: fontes, regras e limitações

[← Voltar ao README](../README.md)

Quantas pessoas trabalham no Executivo de João Pessoa, com que tipo de vínculo e quanto a folha custa, em números
agregados. A investigação das fontes está na [issue #54](https://github.com/davialves1820/RaioX-Joao-Pessoa/issues/54).

## No painel

Aba **"Servidores"** da página "Prefeitura" (`/prefeitura`):

- **Mês da folha:** começa no último mês com todos os órgãos (`ultimo_mes_completo`). Num mês com órgão faltando,
  um aviso diz quais.
- **Números do mês:**
  - vínculos ativos e aposentados e pensionistas, peso dos comissionados entre os ativos e folha bruta;
  - por tipo de vínculo;
  - por órgão, com o % de comissionados;
  - detalhe de um órgão, com pessoas e valor mediano.
- **Ano a ano:** média mensal de vínculos (ativos, comissionados, aposentados e pensionistas) e total bruto do ano,
  sem correção pela inflação.
- **Cargos:** por ano e órgão, com busca pelo nome do cargo.
- **Conferência com o RGF:** só os anos com os 12 meses na folha.

Tudo em tabelas. Os grupos com menos de 5 pessoas aparecem com "—" no lugar dos valores.

## Fonte

**TCE-PB**, folha de pessoal declarada pelo município ao SAGRES (`servidores-AAAA.zip`, de 2013 em diante, mensal).
É a mesma coleta da folha da Câmara (`python -m src.collect.tce_pb`).

- Cada linha é **um vínculo em um mês**: quem tem duas matrículas aparece duas vezes.
- `valor_vantagem` é o **valor bruto do mês** do vínculo, sem separar rubricas. Dezembro tem cerca do dobro dos
  outros meses porque inclui o 13º.
- O CPF já vem mascarado pelo TCE-PB (`***.123.456-**`).
- A **Câmara Municipal** fica de fora: tem página própria.

Para a conferência: RGF do Poder Executivo, Anexo 01, 3º quadrimestre (SICONFI, `rgf-executivo-AAAA-q3.json`).

## Arquivos gerados (`data/processed/servidores/`)

| Arquivo | Conteúdo |
|---|---|
| `mensal.csv` | por mês, unidade gestora e tipo de vínculo: vínculos, pessoas, total bruto e mediana do valor |
| `cargos_ano.csv` | por ano, unidade gestora, tipo de vínculo e cargo: pessoas, vínculos-mês, total e mediana |
| `conferencia_rgf.csv` | total anual da folha (ativos e inativos) frente ao RGF, com a diferença em % |
| `metadados.json` | anos, último mês, meses ausentes, meses com órgão faltando, unidades gestoras, regras e arquivos brutos |

## Regras

- **Privacidade:** nenhum nome, CPF ou matrícula nos arquivos processados.
  - *Pessoas* conta pares distintos de CPF mascarado e nome em cada grupo; os dois campos são descartados depois
    da contagem.
  - Cargos com menos de **5 pessoas** no ano entram somados em "Outros cargos".
  - Qualquer grupo (mês ou cargo) com menos de 5 pessoas fica **sem total e sem mediana** (`valor_omitido`), para
    não revelar o que uma pessoa recebe. O número de vínculos e de pessoas continua.
- **Tipos de vínculo:** o TCE-PB mudou a grafia ao longo dos anos ("Efetivo" e "Efetivos", "Inativos / Pensionistas"
  e "Inativos/Pensionistas"...); todas são reunidas em: efetivos, comissionados, contratados por tempo determinado
  (excepcional interesse público), eletivos, cedidos de outros órgãos, função de confiança e inativos e pensionistas.
- **Cargo:** a descrição sem o código numérico, que muda de um ano para outro.

## Conferência com o RGF

O RGF é o que a Prefeitura declara ao Tesouro para os limites da Lei de Responsabilidade Fiscal. A comparação usa
"Vencimentos, Vantagens e Outras Despesas Variáveis" (ativos) e "Pessoal Inativo e Pensionistas" (12 meses).

| Ano | Ativos: folha | Ativos: RGF | Diferença | Inativos: folha | Inativos: RGF | Diferença |
|---|---:|---:|---:|---:|---:|---:|
| 2018 | R$ 844,1 mi | R$ 799,9 mi | +5,5% | R$ 222,5 mi | — | — |
| 2019 | R$ 882,1 mi | R$ 843,7 mi | +4,6% | R$ 251,2 mi | — | — |
| 2020 | R$ 975,7 mi | R$ 956,3 mi | +2,0% | R$ 284,4 mi | R$ 277,9 mi | +2,3% |
| 2021 | R$ 1.059,1 mi | R$ 1.026,4 mi | +3,2% | R$ 290,7 mi | R$ 280,9 mi | +3,5% |
| 2022 | R$ 1.227,9 mi | R$ 1.193,4 mi | +2,9% | R$ 344,4 mi | R$ 333,1 mi | +3,4% |
| 2023 | R$ 1.411,4 mi | R$ 1.369,5 mi | +3,1% | R$ 398,3 mi | R$ 385,1 mi | +3,4% |
| 2024 | R$ 1.552,7 mi | R$ 1.503,4 mi | +3,3% | R$ 445,9 mi | R$ 431,2 mi | +3,4% |

- A folha fica de 2% a 5,5% acima do RGF, de forma estável. A fonte não permite separar a causa: o RGF conta a
  despesa liquidada nos 12 meses, e a folha, o bruto declarado de cada mês. Nenhum número é ajustado.
- O RGF ainda soma as **obrigações patronais** (R$ 273 mi em 2024), que não estão na folha.
- **Inativos antes de 2020:** o RGF do Executivo quase não trazia inativos (R$ 3 mi), enquanto a folha do IPM já os
  pagava. A comparação dos inativos só vale de 2020 em diante.
- **2025** fica de fora da comparação: falta dezembro na folha.
- Antes de 2018 o RGF não traz a coluna dos 12 meses com essa abertura.

## Limitações

- **Sem secretaria:** a folha não traz a lotação. A unidade "Prefeitura Municipal" reúne todas as secretarias da
  administração direta; a Saúde, a previdência (IPM), Emlur, STTrans, Funjope e outros têm unidade própria.
- **Meses e órgãos ausentes** (`metadados.json`):
  - dezembro de 2025 não está no arquivo;
  - em 2016 só a Prefeitura está no arquivo (o total cai pela metade);
  - o mês mais recente pode estar incompleto, porque cada órgão envia a folha no seu prazo
    (`ugs_faltando_no_mes`; `ultimo_mes_completo` é o último sem órgão faltando).
- **Valor bruto**, não líquido: inclui o que depois é descontado (imposto de renda, previdência).

## Testes (`tests/test_servidores.py`)

- Nenhuma coluna de nome, CPF ou matrícula, e nenhum CPF (mascarado ou não) no texto dos arquivos.
- Grupos com menos de 5 pessoas sem total nem mediana; nenhum cargo nomeado com menos de 5 pessoas.
- Sem a Câmara; todos os tipos de vínculo reconhecidos.
- Folha e RGF a menos de 6% de diferença nos anos completos (2018 a 2024; inativos de 2020 em diante).
- Dezembro com cerca do dobro de novembro (13º).
- Metadados: começo em 2013, dezembro de 2025 ausente, último mês completo sem órgão faltando.
