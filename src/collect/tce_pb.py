"""Coleta: TCE-PB, dados abertos do SAGRES, despesas (empenhos) de João Pessoa.

O portal dados-abertos.tce.pb.gov.br publica um .zip por município, conjunto e ano,
com um CSV de empenhos de todas as unidades gestoras do município (Prefeitura,
fundos, autarquias e Câmara). João Pessoa é o código 095.

Baixa também a listagem do repositório de arquivos (formato S3), que traz a data
em que o TCE-PB gerou cada arquivo, e a folha de pessoal (servidores-AAAA.zip, mensal,
com nome, cargo e valor; o CPF já vem mascarado pelo TCE-PB), usada no módulo da Câmara (de 2021) e nos servidores do Executivo (de 2013), as receitas
(receitas-AAAA.zip: arrecadação por mês, órgão e natureza da receita) e as licitações
(licitacoes-AAAA.zip: uma linha por proposta vencedora, com objeto, modalidade e CPF/CNPJ do vencedor).

Uso: python -m src.collect.tce_pb [--force] [--atualizar] [--so-ano-corrente]
  --force            rebaixa todos os arquivos
  --atualizar        rebaixa só o que muda com o tempo: o ano corrente e a listagem
  --so-ano-corrente  baixa só a listagem e os arquivos do ano corrente (usado pela atualização
                     automática da Câmara, que precisa só das despesas recentes)
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from src.collect.download import download
from src.config import (ANO_INICIAL_CAMARA, ANO_INICIAL_DESPESAS, ANO_INICIAL_LICITACOES, ANO_INICIAL_SERVIDORES,
                        COD_MUNICIPIO_TCE)

BASE = "https://download.tce.pb.gov.br/dados-abertos"
FONTE = "TCE-PB - Dados Abertos do SAGRES - Despesas por município"
FONTE_RECEITAS = "TCE-PB - Dados Abertos do SAGRES - Receitas por município"
FONTE_LICITACOES = "TCE-PB - Dados Abertos do SAGRES - Licitações por município (propostas vencedoras)"
FONTE_SERVIDORES = "TCE-PB - Dados Abertos do SAGRES - Servidores (folha de pessoal) por município"
# O servidor do TCE-PB derruba conexões com frequência; insistimos mais.
TENTATIVAS = 8


def url_despesas(ano: int) -> str:
    return f"{BASE}/dados-por-municipio/{COD_MUNICIPIO_TCE}/despesas/despesas-{ano}.zip"


def main(force: bool = False, atualizar: bool = False, so_ano_corrente: bool = False) -> None:
    ano_corrente = date.today().year
    inicio_despesas = ano_corrente if so_ano_corrente else ANO_INICIAL_DESPESAS
    inicio_licitacoes = ano_corrente if so_ano_corrente else ANO_INICIAL_LICITACOES
    inicio_servidores = ano_corrente if so_ano_corrente else ANO_INICIAL_SERVIDORES
    download(
        f"{BASE}/?prefix=dados-por-municipio/{COD_MUNICIPIO_TCE}/",
        Path("tce_pb/listagem.xml"),
        fonte="TCE-PB - listagem do repositório de dados abertos (datas de geração)",
        force=force or atualizar,
        tentativas=TENTATIVAS,
    )
    for ano in range(inicio_despesas, ano_corrente + 1):
        download(
            url_despesas(ano),
            Path(f"tce_pb/despesas-{ano}.zip"),
            fonte=FONTE,
            force=force or (atualizar and ano == ano_corrente),
            tentativas=TENTATIVAS,
        )
    # Receitas arrecadadas, por mês, órgão e natureza da receita (página "De onde vem o dinheiro", issue #55)
    for ano in range(inicio_despesas, ano_corrente + 1):
        download(
            f"{BASE}/dados-por-municipio/{COD_MUNICIPIO_TCE}/receitas/receitas-{ano}.zip",
            Path(f"tce_pb/receitas-{ano}.zip"),
            fonte=FONTE_RECEITAS,
            force=force or (atualizar and ano == ano_corrente),
            tentativas=TENTATIVAS,
        )
    # Licitações homologadas (só as propostas vencedoras), usadas na Câmara (issue #50) e na Prefeitura (#57), de 2015
    for ano in range(inicio_licitacoes, ano_corrente + 1):
        download(
            f"{BASE}/dados-por-municipio/{COD_MUNICIPIO_TCE}/licitacoes/licitacoes-{ano}.zip",
            Path(f"tce_pb/licitacoes-{ano}.zip"),
            fonte=FONTE_LICITACOES,
            force=force or (atualizar and ano == ano_corrente),
            tentativas=TENTATIVAS,
        )
    for ano in range(inicio_servidores, ano_corrente + 1):
        download(
            f"{BASE}/dados-por-municipio/{COD_MUNICIPIO_TCE}/servidores/servidores-{ano}.zip",
            Path(f"tce_pb/servidores-{ano}.zip"),
            fonte=FONTE_SERVIDORES,
            force=force or (atualizar and ano == ano_corrente),
            tentativas=TENTATIVAS,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--force", action="store_true")
    p.add_argument("--atualizar", action="store_true")
    p.add_argument("--so-ano-corrente", action="store_true")
    a = p.parse_args()
    main(a.force, a.atualizar, a.so_ano_corrente)
