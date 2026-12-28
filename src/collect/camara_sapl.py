"""Coleta: SAPL da Câmara Municipal de João Pessoa (API aberta).

O SAPL (https://sapl.joaopessoa.pb.leg.br/api/) é o sistema legislativo da Câmara: matérias
(projetos, requerimentos, indicações...), autoria, normas jurídicas, parlamentares, mandatos,
sessões e presença. Cada consulta é salva como recebida, numa lista JSON, em data/raw/camara_sapl/,
e registrada no manifesto.

- Cadastros (parlamentares, mandatos, filiações, autores, tipos): um arquivo cada.
- Matérias e normas: um arquivo por ano, de ANO_INICIAL_CAMARA ao ano corrente.
- Tramitações: só dos projetos de lei (ordinária e complementar), um arquivo por ano, no formato
  {id da matéria: [tramitações]}. A API não filtra tramitações por ano, então a consulta é feita
  matéria por matéria.
- Sessões plenárias e presença: um arquivo cada (todas as sessões cadastradas).

As listas são pedidas em ordem de id (`o=id`): sem isso, a paginação de algumas listas repete
registros e perde outros.

O servidor derruba conexões com frequência e responde 503 quando sobrecarregado: as consultas usam
no máximo 2 conexões simultâneas, e cada página é tentada até 8 vezes.

Uso: python -m src.collect.camara_sapl [--force] [--atualizar]
  --force      rebaixa tudo
  --atualizar  rebaixa os cadastros, as sessões e o ano corrente (as tramitações de projetos que já
               saíram de tramitação são reaproveitadas do arquivo anterior)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from src.collect.download import espera_apos_erro, registrar
from src.config import ANO_INICIAL_CAMARA, DATA_RAW

API = "https://sapl.joaopessoa.pb.leg.br/api/"
FONTE = "Câmara Municipal de João Pessoa - SAPL (API de dados abertos)"
PASTA = DATA_RAW / "camara_sapl"
TENTATIVAS = 8
TENTATIVAS_CONSULTA = 3
POR_PAGINA = 100
# Conexões simultâneas. A atualização automática usa 1 (SAPL_PARALELO=1): na primeira rodada no GitHub, com
# 2 conexões, o servidor passou a responder 503 a quase tudo depois dos cadastros.
PARALELO = int(os.environ.get("SAPL_PARALELO", "2"))

CADASTROS = {
    "parlamentares": "parlamentares/parlamentar/",
    "legislaturas": "parlamentares/legislatura/",
    "mandatos": "parlamentares/mandato/",
    "filiacoes": "parlamentares/filiacao/",
    "partidos": "parlamentares/partido/",
    "autores": "base/autor/",
    "tipos_autor": "base/tipoautor/",
    "tipos_materia": "materia/tipomaterialegislativa/",
    "status_tramitacao": "materia/statustramitacao/",
    "tipos_norma": "norma/tiponormajuridica/",
    "tipos_sessao": "sessao/tiposessaoplenaria/",
}
SESSOES = {
    "sessoes": "sessao/sessaoplenaria/",
    "presencas": "sessao/sessaoplenariapresenca/",
}
# Projeto de Lei Ordinária e Projeto de Lei Complementar (ids em materia/tipomaterialegislativa)
TIPOS_PROJETO = (1, 5)


def _get(caminho: str, **params) -> dict:
    url = API + caminho + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "raio-x-jp/0.1"})
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except OSError as e:  # URLError, reset de conexão, timeout
            if tentativa == TENTATIVAS:
                raise
            espera = espera_apos_erro(e, tentativa)
            print(f"[erro] {e}; nova tentativa em {espera}s ({tentativa}/{TENTATIVAS})")
            time.sleep(espera)


def consultar(caminho: str, paralelo: int = PARALELO, **params) -> list[dict]:
    """Todas as páginas de uma consulta à API, ordenadas por id.

    Sem ordenação explícita, algumas listas (a ordem do dia, por exemplo) mudam de ordem entre uma
    página e outra: registros vêm repetidos e outros somem, com o total certo. Por isso a consulta
    pede `o=id` e confere que nenhum id se repete.

    Se a lista muda durante a consulta (votos registrados numa reunião em andamento, por exemplo), o
    total da primeira página não bate com as linhas recebidas:
    - linhas a mais, sem repetição: registros novos, que entram no fim da lista (ordenada por id); nada
      foi pulado, e a consulta é aceita com um aviso;
    - linhas a menos ou repetidas: algo foi apagado ou reordenado no meio e uma linha pode ter sido
      pulada; a consulta inteira é refeita, até TENTATIVAS_CONSULTA vezes, antes de desistir.
    """
    params.setdefault("o", "id")
    for tentativa in range(1, TENTATIVAS_CONSULTA + 1):
        primeira = _get(caminho, page_size=POR_PAGINA, page=1, **params)
        total = primeira["pagination"]["total_entries"]
        paginas = math.ceil(total / POR_PAGINA)
        with ThreadPoolExecutor(paralelo) as ex:
            res = [primeira["results"]] + list(ex.map(
                lambda p: _get(caminho, page_size=POR_PAGINA, page=p, **params)["results"], range(2, paginas + 1)))
        linhas = [r for pagina in res for r in pagina]
        ids = [r["id"] for r in linhas if "id" in r]
        if len(linhas) >= total and len(ids) == len(set(ids)):
            if len(linhas) > total:
                print(f"[aviso] {caminho} {params}: {len(linhas) - total} registro(s) novo(s) durante a consulta "
                      f"({len(linhas)} linhas, a API informava {total}); aceito, nada foi pulado")
            return linhas
        problema = (f"{len(linhas)} linhas, a API informa {total}" if len(linhas) != total
                    else f"{len(ids) - len(set(ids))} registros repetidos entre as páginas")
        if tentativa < TENTATIVAS_CONSULTA:
            print(f"[aviso] {caminho} {params}: {problema}; a lista mudou durante a consulta, refazendo "
                  f"({tentativa}/{TENTATIVAS_CONSULTA})")
            time.sleep(60)
    raise RuntimeError(f"{caminho} {params}: {problema}")


def _salvar(nome: str, dados, url: str) -> None:
    dest = PASTA / nome
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    tmp.replace(dest)
    registrar(dest, url, FONTE)


def _precisa(nome: str, force: bool) -> bool:
    if (PASTA / nome).exists() and not force:
        print(f"[ok] já existe: camara_sapl/{nome}")
        return False
    return True


def tramitacoes(ids: list[int]) -> dict[str, list[dict]]:
    def uma(i):
        return str(i), consultar("materia/tramitacao/", paralelo=1, materia=i)
    with ThreadPoolExecutor(PARALELO) as ex:
        return dict(ex.map(uma, ids))


def reaproveitar(projetos: list[dict], anteriores: dict[str, list]) -> tuple[dict[str, list], list[int]]:
    """Na atualização, as tramitações de projetos que já saíram de tramitação (em_tramitacao falso) e já
    foram baixadas antes são reaproveitadas; só as dos demais são consultadas de novo. Consultar as de
    todos os projetos do ano, uma por projeto, levava horas com o SAPL limitando as requisições."""
    guardadas = {str(p["id"]): anteriores[str(p["id"])] for p in projetos
                 if not p.get("em_tramitacao") and str(p["id"]) in anteriores}
    return guardadas, [p["id"] for p in projetos if str(p["id"]) not in guardadas]


def main(force: bool = False, atualizar: bool = False) -> None:
    ano_corrente = date.today().year
    for nome, caminho in {**CADASTROS, **SESSOES}.items():
        if _precisa(f"{nome}.json", force or atualizar):
            _salvar(f"{nome}.json", consultar(caminho), API + caminho)
    for ano in range(ANO_INICIAL_CAMARA, ano_corrente + 1):
        refazer = force or (atualizar and ano == ano_corrente)
        if _precisa(f"materias-{ano}.json", refazer):
            _salvar(f"materias-{ano}.json", consultar("materia/materialegislativa/", ano=ano),
                    f"{API}materia/materialegislativa/?ano={ano}")
        if _precisa(f"normas-{ano}.json", refazer):
            _salvar(f"normas-{ano}.json", consultar("norma/normajuridica/", ano=ano),
                    f"{API}norma/normajuridica/?ano={ano}")
        nome = f"tramitacoes_projetos-{ano}.json"
        if _precisa(nome, refazer):
            materias = json.loads((PASTA / f"materias-{ano}.json").read_text(encoding="utf-8"))
            projetos = [m for m in materias if m["tipo"] in TIPOS_PROJETO]
            anteriores = (json.loads((PASTA / nome).read_text(encoding="utf-8"))
                          if not force and (PASTA / nome).exists() else {})
            guardadas, buscar = reaproveitar(projetos, anteriores)
            print(f"[tramitações {ano}] {len(buscar)} projetos consultados, {len(guardadas)} reaproveitados "
                  "(fora de tramitação, já baixados)")
            _salvar(nome, {**guardadas, **tramitacoes(buscar)},
                    f"{API}materia/tramitacao/?materia=<id> (projetos de lei de {ano})")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--force", action="store_true")
    p.add_argument("--atualizar", action="store_true")
    a = p.parse_args()
    main(a.force, a.atualizar)
