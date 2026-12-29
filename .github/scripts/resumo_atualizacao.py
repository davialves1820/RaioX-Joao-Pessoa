"""Resumo, em Markdown, do que mudou nos dados (corpo do PR da atualização automática).

Compara os metadados e as tabelas de data/processed/ com a versão do main (origin/main; sem ele, o
último commit), para o PR mostrar tudo o que muda, mesmo depois de várias rodadas.

Uso: python .github/scripts/resumo_atualizacao.py [camara|completo] > resumo.md
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

PASTA = Path("data/processed/camara")
DESPESAS = Path("data/processed/despesas")
_TEM_MAIN = subprocess.run(["git", "rev-parse", "--verify", "-q", "origin/main"], capture_output=True).returncode == 0
REF = "origin/main" if _TEM_MAIN else "HEAD"


def _antes(nome: str, pasta: Path = PASTA) -> bytes | None:
    r = subprocess.run(["git", "show", f"{REF}:{pasta / nome}"], capture_output=True, check=False)
    return r.stdout if r.returncode == 0 else None


def _linhas(nome: str) -> tuple[int | None, int]:
    leitor = pd.read_parquet if nome.endswith(".parquet") else pd.read_csv
    antes = _antes(nome)
    return (len(leitor(io.BytesIO(antes))) if antes else None), len(leitor(PASTA / nome))


def _meta(nome: str, pasta: Path = PASTA) -> tuple[dict, dict]:
    antes = _antes(nome, pasta)
    return (json.loads(antes) if antes else {}), json.loads((pasta / nome).read_text(encoding="utf-8"))


def main(modo: str = "camara") -> None:
    tabelas = {
        "projetos.parquet": "Projetos de lei", "materias.parquet": "Outras matérias (indicações, requerimentos...)",
        "normas.parquet": "Leis, resoluções e decretos legislativos", "sessoes.csv": "Sessões",
        "requerimentos_bairros.parquet": "Pedidos por bairro (linhas)", "emendas.parquet": "Emendas impositivas",
        "emendas_empenhos.parquet": "Empenhos ligados a emendas", "atas_presenca.csv": "Atas lidas",
        "presencas.parquet": "Registros de presença", "votos_comissoes.parquet": "Votos nas comissões",
    }
    if modo == "completo":
        print("Atualização automática completa: SAPL da Câmara, despesas, folha e licitações do TCE-PB, IPCA e população "
              "(IBGE), SICONFI, obras (GeoPB) e previdência.\n")
    else:
        print("Atualização automática dos dados da Câmara (SAPL e despesas do TCE-PB do ano corrente).\n")
    print(f"Comparação com `{REF}`.\n")
    print("| Tabela | Antes | Agora | Diferença |\n|---|---:|---:|---:|")
    for nome, rotulo in tabelas.items():
        if not (PASTA / nome).exists():
            continue
        a, d = _linhas(nome)
        dif = "" if a is None else f"{d - a:+,}".replace(",", ".")
        print(f"| {rotulo} | {'' if a is None else f'{a:,}'.replace(',', '.')} | {f'{d:,}'.replace(',', '.')} | {dif} |")
    a, d = _meta("metadados_sessoes.json")
    print(f"\nAtas conferidas: {a.get('atas_conferidas', '?')} → {d['atas_conferidas']} "
          f"(de {d['atas_lidas']} lidas).")
    a, d = _meta("metadados_emendas.json")
    print(f"Emendas com empenho encontrado: {a.get('com_empenho', '?')} → {d['com_empenho']}; "
          f"empenhos até {d.get('ultima_data_de_empenho')}.")
    a, d = _meta("metadados.json", Path("data/processed/leis"))
    print(f"Leis municipais (página Prefeitura): {a.get('leis', '?')} → {d.get('leis')}, até {d.get('ultima_data')}.")
    a, d = _meta("metadados.json")
    if modo == "completo":
        print(f"Folha da Câmara: até {a.get('ultimo_mes_folha', '?')} → até {d.get('ultimo_mes_folha')}.")
        a, d = _meta("metadados.json", DESPESAS)
        print(f"Despesas (página \"Para onde vai o dinheiro\"): empenhos até {a.get('ultima_data_de_empenho', '?')} → "
              f"até {d.get('ultima_data_de_empenho')}; IPCA até {d.get('ipca', {}).get('mes_referencia')}.")
        a, d = _meta("metadados.json", Path("data/processed/receitas"))
        print(f"Receitas (página \"De onde vem o dinheiro\"): até {a.get('ultimo_mes', '?')} → até {d.get('ultimo_mes')}.")
        a, d = _meta("metadados.json", Path("data/processed/contas"))
        print(f"Prestação de contas (RREO e RGF do Executivo): {len(a.get('arquivos_brutos', {}))} → "
              f"{len(d.get('arquivos_brutos', {}))} relatórios.")
        a, d = _meta("metadados.json", Path("data/processed/prefeito"))
        print(f"Prefeito na folha do TCE-PB: até {a.get('folha_ultimo_mes', '?')} → até {d.get('folha_ultimo_mes')} "
              f"({d.get('prefeito_na_folha')}).")
        a, d = _meta("metadados.json", Path("data/processed/servidores"))
        print(f"Servidores do Executivo (folha do TCE-PB): até {a.get('ultimo_mes', '?')} → até {d.get('ultimo_mes')} "
              f"(último mês com todos os órgãos: {d.get('ultimo_mes_completo')}).")
        a, d = _meta("metadados.json", Path("data/processed/licitacoes"))
        print(f"Licitações do Executivo (TCE-PB): {a.get('licitacoes', '?')} → {d.get('licitacoes')}, homologadas até "
              f"{d.get('ultima_homologacao')}; recorte do CNPJ (Receita, manual): {d.get('receita_cnpj')}.")
        a, d = _meta("metadados.json", Path("data/processed/orcamento"))
        tot = pd.read_csv("data/processed/orcamento/orcamento_total.csv").iloc[-1]
        print(f"Orçamento por função (RREO Anexo 02): {len(a.get('anos', []))} → {len(d.get('anos', []))} anos; "
              f"{int(tot['ano'])} até o {int(tot['bimestre'])}º bimestre.")
        a, d = _meta("metadados.json", Path("data/processed/obras"))
        ca, cd = a.get("checagens", {}), d["checagens"]
        print(f"Obras (GeoPB): {ca.get('obras', '?')} → {cd['obras']}; com empenho ligado: "
              f"{ca.get('obras_com_empenho', '?')} → {cd['obras_com_empenho']}.")
        a, d = _meta("metadados.json", Path("data/processed/previdencia"))
        print(f"Previdência: CRP até {(a.get('crp_meses') or ['?', '?'])[1]} → até {d['crp_meses'][1]}; "
              f"Suplemento {d['suplemento']}.")
    else:
        print(f"Folha, despesas por órgão e RGF não são atualizados nesta rodada (folha até "
              f"{d.get('ultimo_mes_folha')}); a rodada mensal (dia 15) atualiza.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "camara")
