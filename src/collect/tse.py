"""Coleta: dados abertos do TSE da eleição municipal de 2024 (prefeito e vice de João Pessoa, issue #53).

Os arquivos do TSE são nacionais, com um CSV por UF dentro do zip (o da prestação de contas tem 1,3 GB). O
servidor aceita leitura por partes (HTTP Range), então só os CSVs da Paraíba são baixados:

- consulta_cand_2024_PB.csv: candidaturas (cargo, partido, coligação, resultado por turno);
- votacao_candidato_munzona_2024_PB.csv: votos por candidato e zona eleitoral;
- bem_candidato_2024_PB.csv: bens declarados na candidatura;
- receitas_candidatos_2024_PB.csv e despesas_contratadas_candidatos_2024_PB.csv: prestação de contas.

Ficam em data/raw/tse/, registrados no manifesto com a URL do zip e o nome do CSV (URL#membro). O TSE regera
os arquivos quase todo dia; a eleição de 2024 já está encerrada, então a coleta só rebaixa com --force.

Uso: python -m src.collect.tse [--force]
"""

from __future__ import annotations

import argparse
import io
import time
import urllib.request
import zipfile
from pathlib import Path

from src.collect.download import espera_apos_erro, registrar
from src.config import DATA_RAW

BASE = "https://cdn.tse.jus.br/estatistica/sead/odsele"
ANO = 2024
FONTE = "Tribunal Superior Eleitoral - Portal de Dados Abertos (eleições 2024)"
ARQUIVOS = {
    f"consulta_cand/consulta_cand_{ANO}.zip": [f"consulta_cand_{ANO}_PB.csv"],
    f"votacao_candidato_munzona/votacao_candidato_munzona_{ANO}.zip": [f"votacao_candidato_munzona_{ANO}_PB.csv"],
    f"bem_candidato/bem_candidato_{ANO}.zip": [f"bem_candidato_{ANO}_PB.csv"],
    f"prestacao_contas/prestacao_de_contas_eleitorais_candidatos_{ANO}.zip": [
        f"receitas_candidatos_{ANO}_PB.csv", f"despesas_contratadas_candidatos_{ANO}_PB.csv"],
}
PASTA = DATA_RAW / "tse"
TENTATIVAS = 6


class ArquivoRemoto(io.RawIOBase):
    """Arquivo remoto lido por partes (HTTP Range), para o zipfile abrir só o que precisa."""

    def __init__(self, url: str):
        self.url, self.pos = url, 0
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60) as r:
            self.tamanho = int(r.headers["Content-Length"])
            if r.headers.get("Accept-Ranges") != "bytes":
                raise OSError(f"{url}: o servidor não aceita leitura por partes")

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, deslocamento, de=0):
        self.pos = {0: deslocamento, 1: self.pos + deslocamento, 2: self.tamanho + deslocamento}[de]
        return self.pos

    def readinto(self, b):
        if self.pos >= self.tamanho:
            return 0
        fim = min(self.pos + len(b), self.tamanho) - 1
        req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{fim}",
                                                         "User-Agent": "raio-x-jp/0.1"})
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    dados = r.read()
                break
            except OSError as e:
                if tentativa == TENTATIVAS:
                    raise
                time.sleep(espera_apos_erro(e, tentativa))
        b[:len(dados)] = dados
        self.pos += len(dados)
        return len(dados)


def extrair(url: str, membro: str, dest: Path) -> None:
    with zipfile.ZipFile(io.BufferedReader(ArquivoRemoto(url), buffer_size=1 << 20)) as z:
        info = z.getinfo(membro)
        tmp = dest.with_name(dest.name + ".part")
        with z.open(info) as f, tmp.open("wb") as out:  # o zipfile confere o CRC ao terminar a leitura
            while bloco := f.read(1 << 20):
                out.write(bloco)
        if tmp.stat().st_size != info.file_size:
            tmp.unlink()
            raise OSError(f"{membro}: {tmp.stat().st_size} bytes, o zip informa {info.file_size}")
        tmp.replace(dest)


def main(force: bool = False) -> None:
    PASTA.mkdir(parents=True, exist_ok=True)
    for caminho, membros in ARQUIVOS.items():
        url = f"{BASE}/{caminho}"
        for membro in membros:
            dest = PASTA / membro
            if dest.exists() and not force:
                print(f"[ok] já existe: tse/{membro}")
                continue
            print(f"[baixando] {url} → {membro}")
            extrair(url, membro, dest)
            registrar(dest, f"{url}#{membro}", FONTE)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--force", action="store_true")
    main(p.parse_args().force)
