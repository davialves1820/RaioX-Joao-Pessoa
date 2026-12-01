"""Resumo, em Markdown, do que mudou nos dados da Câmara (corpo do PR da atualização automática).

Compara os metadados e as tabelas de data/processed/camara/ com a versão do último commit (git show).

Uso: python .github/scripts/resumo_camara.py > resumo.md
"""

from __future__ import annotations

import io
import json
import subprocess
from pathlib import Path

import pandas as pd

PASTA = Path("data/processed/camara")


def _antes(nome: str) -> bytes | None:
    r = subprocess.run(["git", "show", f"HEAD:{PASTA / nome}"], capture_output=True, check=False)
    return r.stdout if r.returncode == 0 else None


def _linhas(nome: str) -> tuple[int | None, int]:
    leitor = pd.read_parquet if nome.endswith(".parquet") else pd.read_csv
    antes = _antes(nome)
    return (len(leitor(io.BytesIO(antes))) if antes else None), len(leitor(PASTA / nome))


def _meta(nome: str) -> tuple[dict, dict]:
    antes = _antes(nome)
    return (json.loads(antes) if antes else {}), json.loads((PASTA / nome).read_text(encoding="utf-8"))


def main() -> None:
    tabelas = {
        "projetos.parquet": "Projetos de lei", "materias.parquet": "Outras matérias (indicações, requerimentos...)",
        "normas.parquet": "Leis, resoluções e decretos legislativos", "sessoes.csv": "Sessões",
        "requerimentos_bairros.parquet": "Pedidos por bairro (linhas)", "emendas.parquet": "Emendas impositivas",
        "emendas_empenhos.parquet": "Empenhos ligados a emendas", "atas_presenca.csv": "Atas lidas",
        "presencas.parquet": "Registros de presença", "votos_comissoes.parquet": "Votos nas comissões",
    }
    print("Atualização automática dos dados da Câmara (SAPL e despesas do TCE-PB do ano corrente).\n")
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
    a, d = _meta("metadados.json")
    print(f"Folha, despesas e RGF não são atualizados aqui (folha até {d.get('ultimo_mes_folha')}).")


if __name__ == "__main__":
    main()
