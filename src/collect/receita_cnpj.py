"""Coleta: recorte dos dados abertos de CNPJ da Receita Federal para os fornecedores das licitações (issue #57).

A Receita publica todo mês a base inteira de CNPJ (cerca de 7,5 GB compactados) no compartilhamento oficial
`arquivos.receitafederal.gov.br` (pasta AAAA-MM). Este coletor baixa um arquivo por vez para uma pasta temporária,
lê o CSV dentro do zip em fluxo e guarda só as linhas dos CNPJs que venceram licitações de João Pessoa
(data/raw/tce_pb/licitacoes-AAAA.zip). O zip é apagado em seguida.

Saídas (data/raw/receita_cnpj/AAAA-MM/, fora do repositório como todo data/raw):
- empresas.csv: razão social, natureza jurídica, capital social e porte, por CNPJ básico (8 dígitos);
- estabelecimentos.csv: CNPJ completo, matriz ou filial, situação cadastral, data de início da atividade, CNAE
  principal, UF e município. Endereço, telefone e e-mail ficam de fora (num MEI, são os da pessoa);
- socios.csv: sócios dos CNPJs (o CPF de sócio pessoa física já vem mascarado pela Receita);
- cnaes.csv, naturezas.csv, qualificacoes.csv: tabelas de códigos.

Demora cerca de 2h30 (o servidor entrega perto de 1 MB/s). Não entra na rodada automática: rodar à mão a cada
trimestre (docs/manutencao.md) e depois `python -m src.process.licitacoes`.

Um recorte já pronto não é refeito: se a coleta for interrompida, rodar de novo continua do arquivo que faltou.
Para refazer um mês, apague a pasta dele.

Uso: python -m src.collect.receita_cnpj [--mes AAAA-MM]   (padrão: a pasta mais recente)
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import time
import urllib.request
import zipfile
from base64 import b64encode
from pathlib import Path

from src.collect.download import espera_apos_erro, registrar
from src.config import DATA_RAW

BASE = "https://arquivos.receitafederal.gov.br/public.php/webdav"
COMPARTILHAMENTO = "YggdBLfdninEJX9"  # token público do compartilhamento "CNPJ" da Receita (página de dados abertos)
FONTE = "Receita Federal - Dados Abertos do CNPJ"
PASTA = DATA_RAW / "receita_cnpj"
TENTATIVAS = 6

# Colunas de cada arquivo (layout da Receita, "NOVOLAYOUTDOSDADOSABERTOSDOCNPJ.pdf")
EMPRESAS = ["cnpj_basico", "razao_social", "natureza_juridica", "qualificacao_responsavel", "capital_social",
            "porte", "ente_federativo"]
ESTABELECIMENTOS = ["cnpj_basico", "cnpj_ordem", "cnpj_dv", "matriz_filial", "nome_fantasia", "situacao_cadastral",
                    "data_situacao_cadastral", "motivo_situacao", "cidade_exterior", "pais", "data_inicio_atividade",
                    "cnae_principal", "cnae_secundaria", "tipo_logradouro", "logradouro", "numero", "complemento",
                    "bairro", "cep", "uf", "municipio", "ddd1", "telefone1", "ddd2", "telefone2", "ddd_fax", "fax",
                    "email", "situacao_especial", "data_situacao_especial"]
ESTABELECIMENTOS_GUARDA = ["cnpj_basico", "cnpj_ordem", "cnpj_dv", "matriz_filial", "nome_fantasia",
                           "situacao_cadastral", "data_situacao_cadastral", "data_inicio_atividade", "cnae_principal",
                           "uf", "municipio"]
SOCIOS = ["cnpj_basico", "identificador_socio", "nome_socio", "cnpj_cpf_socio", "qualificacao_socio",
          "data_entrada_sociedade", "pais", "representante_legal", "nome_representante",
          "qualificacao_representante", "faixa_etaria"]
SOCIOS_GUARDA = ["cnpj_basico", "identificador_socio", "nome_socio", "cnpj_cpf_socio", "qualificacao_socio",
                 "data_entrada_sociedade", "faixa_etaria"]
TABELAS = {"Cnaes": "cnaes", "Naturezas": "naturezas", "Qualificacoes": "qualificacoes"}


def _req(caminho: str, metodo: str = "GET", headers: dict | None = None) -> urllib.request.Request:
    auth = b64encode(f"{COMPARTILHAMENTO}:".encode()).decode()
    return urllib.request.Request(f"{BASE}/{caminho}", method=metodo,
                                  headers={"Authorization": f"Basic {auth}", "User-Agent": "raio-x-jp/0.1",
                                           **(headers or {})})


def listar(caminho: str = "") -> list[str]:
    req = _req(caminho, "PROPFIND", {"Depth": "1"})
    with urllib.request.urlopen(req, timeout=120) as r:
        xml = r.read().decode("utf-8")
    nomes = re.findall(r"<d:href>/public\.php/webdav/([^<]*)</d:href>", xml)
    return [n for n in nomes if n and n != caminho]


def mes_mais_recente() -> str:
    meses = sorted(n.strip("/") for n in listar() if re.fullmatch(r"\d{4}-\d{2}/", n))
    return meses[-1]


def baixar(caminho: str, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(_req(caminho), timeout=600) as r, tmp.open("wb") as out:
                esperado = int(r.headers.get("Content-Length") or 0)
                while bloco := r.read(1 << 20):
                    out.write(bloco)
            if esperado and tmp.stat().st_size != esperado:
                raise OSError(f"{caminho}: {tmp.stat().st_size} de {esperado} bytes")
            tmp.replace(dest)
            return
        except OSError as e:
            if tentativa == TENTATIVAS:
                tmp.unlink(missing_ok=True)
                raise
            espera = espera_apos_erro(e, tentativa)
            print(f"[erro] {e}; nova tentativa em {espera}s ({tentativa}/{TENTATIVAS})")
            time.sleep(espera)


def _linhas(zip_path: Path):
    with zipfile.ZipFile(zip_path) as z, z.open(z.namelist()[0]) as f:
        yield from csv.reader(io.TextIOWrapper(f, encoding="latin1", newline=""), delimiter=";", quotechar='"')


def cnpjs_das_licitacoes() -> set[str]:
    import pandas as pd

    cnpjs = set()
    for f in sorted((DATA_RAW / "tce_pb").glob("licitacoes-*.zip")):
        with zipfile.ZipFile(f) as z, z.open(z.namelist()[0]) as arq:
            doc = pd.read_csv(arq, sep=";", dtype=str, encoding="utf-8-sig", usecols=["cpf_cnpj_proponente"])
        d = doc["cpf_cnpj_proponente"].fillna("").str.replace(r"\D", "", regex=True)
        cnpjs |= set(d[d.str.len() == 14])
    return cnpjs


def recortar(mes: str, prefixo: str, colunas: list[str], guarda: list[str], filtro, saida: Path, tmp: Path) -> int:
    if saida.exists():  # recorte já feito (a coleta pode ser retomada depois de uma interrupção)
        print(f"[ok] já existe: {saida.name}")
        return 0
    arquivos = sorted(n for n in listar(f"{mes}/") if re.fullmatch(rf"{mes}/{prefixo}\d\.zip", n))
    if not arquivos:
        raise RuntimeError(f"nenhum arquivo {prefixo}N.zip em {mes}")
    idx = [colunas.index(c) for c in guarda]
    # um recorte por arquivo da Receita, em tmp/: se a coleta parar, os arquivos já recortados não são rebaixados
    partes = []
    for caminho in arquivos:
        parte = tmp / (Path(caminho).stem + ".csv")
        partes.append(parte)
        if parte.exists():
            print(f"[ok] já recortado: {caminho}")
            continue
        print(f"[baixando] {caminho}")
        z = tmp / Path(caminho).name
        baixar(caminho, z)
        with parte.with_name(parte.name + ".part").open("w", encoding="utf-8", newline="") as out:
            w = csv.writer(out)
            for linha in _linhas(z):
                if len(linha) == len(colunas) and filtro(linha):
                    w.writerow([linha[i] for i in idx])
        parte.with_name(parte.name + ".part").replace(parte)
        z.unlink()
        print(f"[ok] {caminho}")
    n = 0
    with saida.with_name(saida.name + ".part").open("w", encoding="utf-8", newline="") as out:
        out.write(",".join(guarda) + "\n")
        for parte in partes:
            texto = parte.read_text(encoding="utf-8")
            n += texto.count("\n")
            out.write(texto)
    saida.with_name(saida.name + ".part").replace(saida)
    for parte in partes:
        parte.unlink()
    registrar(saida, f"{BASE}/{mes}/{prefixo}*.zip (recorte)", FONTE)
    print(f"[ok] {saida.name}: {n} linhas")
    return n


def main(mes: str | None = None) -> None:
    mes = mes or mes_mais_recente()
    pasta = PASTA / mes
    pasta.mkdir(parents=True, exist_ok=True)
    tmp = pasta / "_tmp"
    tmp.mkdir(exist_ok=True)
    cnpjs = cnpjs_das_licitacoes()
    basicos = {c[:8] for c in cnpjs}
    print(f"Pasta {mes}: {len(cnpjs)} CNPJs ({len(basicos)} básicos) das licitações")
    for prefixo, nome in TABELAS.items():
        if (pasta / f"{nome}.csv").exists():
            continue
        z = tmp / f"{prefixo}.zip"
        baixar(f"{mes}/{prefixo}.zip", z)
        with (pasta / f"{nome}.csv").open("w", encoding="utf-8", newline="") as out:
            w = csv.writer(out)
            w.writerow(["codigo", "descricao"])
            w.writerows(_linhas(z))
        z.unlink()
        registrar(pasta / f"{nome}.csv", f"{BASE}/{mes}/{prefixo}.zip", FONTE)
    recortar(mes, "Empresas", EMPRESAS, EMPRESAS, lambda r: r[0] in basicos, pasta / "empresas.csv", tmp)
    recortar(mes, "Socios", SOCIOS, SOCIOS_GUARDA, lambda r: r[0] in basicos, pasta / "socios.csv", tmp)
    recortar(mes, "Estabelecimentos", ESTABELECIMENTOS, ESTABELECIMENTOS_GUARDA,
             lambda r: r[0] in basicos and (r[0] + r[1] + r[2]) in cnpjs, pasta / "estabelecimentos.csv", tmp)
    tmp.rmdir()
    print(f"Recorte de {mes} pronto em {pasta}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mes", help="pasta AAAA-MM da Receita (padrão: a mais recente)")
    main(p.parse_args().mes)
