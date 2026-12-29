"""Coleta: Tesouro Nacional, SICONFI, de João Pessoa.

- DCA Anexo I-D (despesa por natureza): o total de despesa que o município declara ao Tesouro na
  Declaração de Contas Anuais. Usado só para conferir os totais anuais calculados a partir do TCE-PB.
- DCA Anexo I-C (receita por natureza): o mesmo para as receitas (conferência da página "De onde vem
  o dinheiro"). O Tesouro tem essa declaração de 2014 em diante.
- RGF Anexo 01 do Poder Legislativo (Câmara Municipal): despesa com pessoal frente à Receita
  Corrente Líquida e aos limites da Lei de Responsabilidade Fiscal, por quadrimestre, de
  ANO_INICIAL_CAMARA em diante. Só quadrimestres encerrados há mais de 30 dias (prazo de publicação).
- Prestação de contas do Poder Executivo (issue #56), de 2015 em diante (antes disso a API não tem):
  - RGF completo do Executivo, por quadrimestre (Anexo 01, pessoal; Anexo 06, resumo com dívida e RCL);
  - RREO Anexos 06 (resultado primário) e 14 (resumo: saúde, educação, FUNDEB, restos a pagar), do
    6º bimestre de cada ano e do último bimestre publicado do ano corrente.
- RREO Anexo 02 (despesa por função e subfunção, com a dotação inicial e a atualizada): orçado × executado
  (issue #59), nos mesmos anos e bimestres.
  Os municípios retificam relatórios até anos depois; o ano corrente e o anterior são sempre rebaixados.

Uso: python -m src.collect.siconfi [--force]
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

from src.collect.download import download
from src.config import ANO_INICIAL_CAMARA, ANO_INICIAL_DESPESAS, COD_MUNICIPIO

API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca"
FONTE = "Tesouro Nacional - SICONFI - DCA Anexo I-D"
FONTE_RECEITAS = "Tesouro Nacional - SICONFI - DCA Anexo I-C (receitas)"
API_RGF = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf"
FONTE_RGF = "Tesouro Nacional - SICONFI - RGF Anexo 01 (despesa com pessoal), Poder Legislativo"
API_RREO = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo"
FONTE_RGF_EXECUTIVO = "Tesouro Nacional - SICONFI - RGF do Poder Executivo"
FONTE_RREO = "Tesouro Nacional - SICONFI - RREO (Anexos 02, 06 e 14)"
ANO_INICIAL_CONTAS = 2015
ANEXOS_RREO = {"02": "RREO-Anexo%2002", "06": "RREO-Anexo%2006", "14": "RREO-Anexo%2014"}
# Último mês de cada quadrimestre
FIM_QUADRIMESTRE = {1: 4, 2: 8, 3: 12}


def quadrimestre_publicado(ano: int, q: int, hoje: date) -> bool:
    fim = date(ano + (FIM_QUADRIMESTRE[q] == 12), FIM_QUADRIMESTRE[q] % 12 + 1, 1)
    return hoje >= fim + timedelta(days=30)


def bimestre_publicado(ano: int, b: int, hoje: date) -> bool:
    """RREO: publicado até 30 dias após o fim do bimestre (art. 52 da LRF)."""
    fim = date(ano + (b == 6), (2 * b) % 12 + 1, 1)
    return hoje >= fim + timedelta(days=30)


def prestacao_de_contas(force: bool = False, hoje: date | None = None) -> None:
    hoje = hoje or date.today()
    for ano in range(ANO_INICIAL_CONTAS, hoje.year + 1):
        rebaixar = force or ano >= hoje.year - 1
        for q in FIM_QUADRIMESTRE:
            if quadrimestre_publicado(ano, q, hoje):
                download(
                    f"{API_RGF}?an_exercicio={ano}&in_periodicidade=Q&nr_periodo={q}&co_tipo_demonstrativo=RGF"
                    f"&co_esfera=M&co_poder=E&id_ente={COD_MUNICIPIO}",
                    Path(f"siconfi/rgf-executivo-{ano}-q{q}.json"),
                    fonte=FONTE_RGF_EXECUTIVO,
                    force=rebaixar,
                )
        publicados = [b for b in range(1, 7) if bimestre_publicado(ano, b, hoje)]
        if not publicados:
            continue
        b = publicados[-1]
        for anexo, nome in ANEXOS_RREO.items():
            download(
                f"{API_RREO}?an_exercicio={ano}&nr_periodo={b}&co_tipo_demonstrativo=RREO"
                f"&no_anexo={nome}&id_ente={COD_MUNICIPIO}",
                Path(f"siconfi/rreo-anexo-{anexo}-{ano}-b{b}.json"),
                fonte=FONTE_RREO,
                force=rebaixar,
            )


def main(force: bool = False) -> None:
    # A DCA de um ano é entregue no ano seguinte: baixamos até o ano anterior.
    for ano in range(ANO_INICIAL_DESPESAS, date.today().year):
        download(
            f"{API}?an_exercicio={ano}&no_anexo=DCA-Anexo%20I-D&id_ente={COD_MUNICIPIO}",
            Path(f"siconfi/dca-anexo-I-D-{ano}.json"),
            fonte=FONTE,
            force=force,
        )
        download(
            f"{API}?an_exercicio={ano}&no_anexo=DCA-Anexo%20I-C&id_ente={COD_MUNICIPIO}",
            Path(f"siconfi/dca-anexo-I-C-{ano}.json"),
            fonte=FONTE_RECEITAS,
            force=force,
        )
    hoje = date.today()
    for ano in range(ANO_INICIAL_CAMARA, hoje.year + 1):
        for q in FIM_QUADRIMESTRE:
            if not quadrimestre_publicado(ano, q, hoje):
                continue
            download(
                f"{API_RGF}?an_exercicio={ano}&in_periodicidade=Q&nr_periodo={q}&co_tipo_demonstrativo=RGF"
                f"&no_anexo=RGF-Anexo%2001&co_esfera=M&co_poder=L&id_ente={COD_MUNICIPIO}",
                Path(f"siconfi/rgf-legislativo-{ano}-q{q}.json"),
                fonte=FONTE_RGF,
                force=force,
            )
    prestacao_de_contas(force)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--force", action="store_true")
    main(p.parse_args().force)
