"""Coleta: TCE-PB, GeoPB (sistema de georreferenciamento de obras públicas), obras de João Pessoa.

Os órgãos municipais cadastram cada obra no GeoPB (RN TCE/PB 10/2023): descrição, tipo, endereço, valor
contratado, situação, datas, medições e a localização (ponto ou traçado). O número da obra é o mesmo do
campo `numero_obra` dos empenhos do TCE-PB, o que liga a obra ao que foi empenhado e pago.

A API pública (a mesma do site geopb.tce.pb.gov.br, sem login) não filtra por município: a lista vem
inteira (obras de toda a Paraíba, em páginas) e aqui só ficam as dos órgãos municipais de João Pessoa.
Para cada uma, baixa as condições (localização) e as medições.

Saídas (data/raw/geopb/):
- obras-jp.json       lista das obras dos órgãos municipais de João Pessoa
- condicoes-jp.json   {id da obra: condições (localização inicial e atualizações)}
- medicoes-jp.json    {id da obra: medições (período, valor, liquidações)}
- kml/<id>.kml        traçado das condições sem ponto (a API traz só a referência ao arquivo)

As fotos e os documentos (projeto, planilha, ordem de serviço) ficam no GeoPB; só os nomes vêm na lista.

Uso: python -m src.collect.geopb
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from src.collect.download import download, registrar
from src.config import DATA_RAW

API = "https://geopb.tce.pb.gov.br/api/v1"
FONTE = "TCE-PB - GeoPB (georreferenciamento de obras públicas), API pública"
# código do município de João Pessoa no GeoPB (não é o do IBGE nem o do SAGRES)
MUNICIPIO_GEOPB = 96
ARQUIVOS = "https://download.tce.pb.gov.br/geopb/"  # onde o site do GeoPB baixa os anexos (campo token)
POR_PAGINA = 500
TENTATIVAS = 6
SAIDA = DATA_RAW / "geopb"


def _get(url: str) -> object:
    req = urllib.request.Request(url, headers={"User-Agent": "raio-x-jp/0.1"})
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return json.loads(resp.read())
        except (OSError, json.JSONDecodeError) as e:  # timeout, reset, resposta vazia
            if tentativa == TENTATIVAS:
                raise
            espera = 5 * tentativa
            print(f"[erro] {url}: {e}; nova tentativa em {espera}s ({tentativa}/{TENTATIVAS})")
            time.sleep(espera)
    raise AssertionError("inalcançável")


def municipal_de_jp(obra: dict) -> bool:
    """Obra de órgão municipal de João Pessoa (Prefeitura, secretarias, fundos e Câmara).

    O município 96 também tem obras de órgãos estaduais e federais feitas na cidade (CAGEPA, Polícia
    Militar...): ficam de fora, porque não são da Prefeitura.
    """
    return obra.get("municipioId") == MUNICIPIO_GEOPB and "joão pessoa" in (obra.get("nomeJurisdicionado") or "").lower()


def baixar_lista() -> list[dict]:
    obras, offset, total = [], 0, None
    while total is None or offset < total:
        d = _get(f"{API}/obras/listaCompleta/?limit={POR_PAGINA}&offset={offset}")
        total = d["metadata"]["total"]
        if not d["obras"]:
            break
        obras += [o for o in d["obras"] if municipal_de_jp(o)]
        offset += POR_PAGINA
        print(f"[geopb] {min(offset, total)}/{total} obras lidas, {len(obras)} de João Pessoa")
    return obras


def _gravar(nome: str, dados: object, url: str) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    caminho = SAIDA / nome
    tmp = caminho.with_name(caminho.name + ".part")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(caminho)
    registrar(caminho, url, FONTE)


def main() -> None:
    obras = baixar_lista()
    if not obras:
        raise SystemExit("GeoPB: nenhuma obra de João Pessoa na lista; a API mudou? Nada foi gravado.")
    _gravar("obras-jp.json", obras, f"{API}/obras/listaCompleta/ (filtrado: municipioId {MUNICIPIO_GEOPB}, órgãos municipais)")
    condicoes, medicoes = {}, {}
    for i, o in enumerate(obras, 1):
        condicoes[str(o["id"])] = _get(f"{API}/obras/{o['id']}/condicoes")
        medicoes[str(o["id"])] = _get(f"{API}/obras/{o['id']}/medicoes")
        if i % 50 == 0:
            print(f"[geopb] condições e medições: {i}/{len(obras)}")
    _gravar("condicoes-jp.json", condicoes, f"{API}/obras/{{id}}/condicoes")
    _gravar("medicoes-jp.json", medicoes, f"{API}/obras/{{id}}/medicoes")
    baixar_kmls(condicoes)


def caminho_kml(condicao: dict) -> Path:
    return Path("geopb/kml") / f"{condicao['id']}.kml"


def baixar_kmls(condicoes: dict) -> None:
    """Traçado (KML) das condições que não trazem ponto: o GeoPB guarda só a referência ao arquivo."""
    n = 0
    for lista in condicoes.values():
        for c in lista or []:
            kml = c.get("kml")
            if isinstance(kml, dict) and kml.get("token"):
                download(ARQUIVOS + kml["token"], caminho_kml(c), fonte=FONTE, tentativas=TENTATIVAS)
                n += 1
    print(f"[geopb] {n} traçados (KML)")


if __name__ == "__main__":
    main()
