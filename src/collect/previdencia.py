"""Coleta: Ministério da Previdência Social, dados dos regimes próprios (RPPS), para o IPM de João Pessoa.

A API do CADPREV está parada desde 22/07/2023 (aviso do Ministério). No lugar dela:

- Suplemento do Servidor Público, Estados e Municípios (.zip de planilhas, uma linha por ente): segurados,
  resultado atuarial (DRAA), resultado financeiro, contribuições, remuneração e idade médias, alíquotas.
  Publicado uma vez por ano; o link muda a cada edição e é lido da página de estatísticas.
- Situação do CRP (Certificado de Regularidade Previdenciária) dos estados e capitais: um PDF por mês. Todos
  os PDFs listados na página do Ministério são baixados (os já baixados não são baixados de novo).

Saídas: data/raw/previdencia/suplemento-<edição>.zip, data/raw/previdencia/crp/<nome do PDF>.pdf
e as duas páginas (.html), para registrar de onde vieram os links.

Uso: python -m src.collect.previdencia [--force]
"""

from __future__ import annotations

import argparse
import html
import re
import urllib.error
from pathlib import Path
from urllib.parse import urljoin, urlparse

from src.collect.download import download

PAGINA_ESTATISTICAS = ("https://www.gov.br/previdencia/pt-br/assuntos/rpps/estatisticas-e-informacoes-dos-rpps-1/"
                       "estatisticas-informacoes-dos-rpps")
PAGINA_CRP = ("https://www.gov.br/previdencia/pt-br/assuntos/rpps/"
              "situacao-do-certificado-de-regularidade-previdenciaria-crp-dos-estados-e-capitais")
FONTE_SUPLEMENTO = "Ministério da Previdência Social - Suplemento do Servidor Público (RPPS de estados e municípios)"
FONTE_CRP = "Ministério da Previdência Social - Situação do CRP dos estados e capitais (PDF mensal)"
FONTE_PAGINA = "Ministério da Previdência Social - página com os links dos arquivos"


def links(pagina: str, base: str) -> list[tuple[str, str]]:
    """(texto, URL absoluta) de cada link da página, na ordem em que aparecem."""
    out = []
    for href, texto in re.findall(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', pagina, re.S):
        texto = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", texto))).strip()
        out.append((texto, urljoin(base, html.unescape(href))))
    return out


def link_suplemento(pagina: str) -> str:
    """Link do Suplemento de estados e municípios mais recente (o primeiro da página)."""
    for texto, url in links(pagina, PAGINA_ESTATISTICAS):
        if (texto.lower().startswith("suplemento do servidor público") and "estados e munic" in texto.lower()
                and url.lower().endswith(".zip")):
            return url
    raise SystemExit("Página de estatísticas dos RPPS: link do Suplemento de estados e municípios não encontrado.")


def links_crp(pagina: str) -> list[str]:
    urls = []
    for _, url in links(pagina, PAGINA_CRP):
        nome = Path(urlparse(url).path).name
        if url.lower().endswith(".pdf") and "crp" in nome.lower() and "capita" in nome.lower() and url not in urls:
            urls.append(url)
    return urls


def nome_suplemento(url: str) -> str:
    """suplemento-2026.zip para .../arquivos/2026/1estadosemunicipios.zip (a pasta é a edição)."""
    ano = re.search(r"/(20\d\d)(?:_Aeps)?/", url)
    return f"suplemento-{ano.group(1) if ano else 'sem-ano'}.zip"


def main(force: bool = False) -> None:
    pag = download(PAGINA_ESTATISTICAS, Path("previdencia/pagina-estatisticas.html"), fonte=FONTE_PAGINA, force=True)
    url = link_suplemento(pag.read_text(encoding="utf-8", errors="ignore"))
    download(url, Path("previdencia") / nome_suplemento(url), fonte=FONTE_SUPLEMENTO, force=force)

    pag = download(PAGINA_CRP, Path("previdencia/pagina-crp.html"), fonte=FONTE_PAGINA, force=True)
    urls = links_crp(pag.read_text(encoding="utf-8", errors="ignore"))
    if not urls:
        raise SystemExit("Página do CRP: nenhum PDF encontrado.")
    quebrados = []
    for u in urls:
        try:
            download(u, Path("previdencia/crp") / Path(urlparse(u).path).name, fonte=FONTE_CRP, force=force,
                     tentativas=2)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            quebrados.append(u)  # link quebrado na própria página do Ministério
    for u in quebrados:
        print(f"[aviso] link quebrado na página do CRP (404): {u}")
    print(f"[previdencia] {len(urls) - len(quebrados)} PDFs do CRP ({len(quebrados)} links quebrados); suplemento: {url}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--force", action="store_true")
    main(p.parse_args().force)
