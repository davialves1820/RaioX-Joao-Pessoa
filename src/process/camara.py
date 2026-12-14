"""Processa os dados da Câmara Municipal: vereadores, produção legislativa, projetos, subsídio e
folha de pessoal.

A presença nas sessões vem das atas, em src/process/camara_sessoes.py.

Entradas: data/raw/camara_sapl/*.json (src/collect/camara_sapl.py), data/raw/tce_pb/servidores-AAAA.zip
(src/collect/tce_pb.py), data/raw/siconfi/rgf-legislativo-*.json (src/collect/siconfi.py) e
data/interim/empenhos.parquet (gerado por src.process.despesas, que deve rodar antes).

Saídas (data/processed/camara/):
- vereadores.csv     um mandato por linha (18ª e 19ª legislaturas), com partido atual
- producao.csv       matérias por vereador, ano e grupo de tipo (coautoria conta para cada autor)
- projetos.parquet   projetos de lei (ordinária e complementar), com autores e situação
- subsidio.csv       valor bruto mensal pago a cada vereador (folha do TCE-PB)
- materias.parquet   demais matérias (indicações, requerimentos, votos, resoluções...), com autores
- normas.parquet     leis, resoluções e decretos legislativos, com link para o texto
- sessoes.csv        sessões e reuniões, com links da pauta e da ata
- folha_cargos.csv   folha da Câmara por mês, vínculo e cargo: pessoas e total, sem nomes
- despesas_por_elemento.csv, diarias.csv  despesas da Câmara (TCE-PB); diárias só em totais mensais
- rgf.csv            despesa com pessoal da Câmara e limites da LRF (RGF do SICONFI)
- licitacoes.parquet licitações da Câmara (TCE-PB), uma linha por proposta vencedora
- metadados.json

Uso: python -m src.process.camara [--so-sapl]
  --so-sapl  refaz só o que vem do SAPL (vereadores, matérias, projetos, normas, sessões) e mantém
             subsídio, folha, despesas e RGF como estão; usado pela atualização automática semanal,
             que não baixa a folha, os empenhos de todos os anos nem o SICONFI
"""

from __future__ import annotations

import argparse
import json
import re
import zipfile
from datetime import date, datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import ANO_INICIAL_CAMARA, DATA_INTERIM, DATA_PROCESSED, DATA_RAW, LEGISLATURAS_CAMARA
from src.process.despesas_regras import centavos, formatar_cnpj, mascarar_cpf, mascarar_cpf_no_texto, normalizar

RAW = DATA_RAW / "camara_sapl"
RAW_TCE = DATA_RAW / "tce_pb"
SAIDA = DATA_PROCESSED / "camara"
SAPL = "https://sapl.joaopessoa.pb.leg.br"
UG_CAMARA = "Câmara Municipal de João Pessoa"
# Unidades gestoras da Câmara nos empenhos do TCE-PB: a Câmara e o fundo da Câmara (FEJP)
UGS_CAMARA = ("101095", "614095")

# Temas dos projetos de lei pela ementa (o SAPL não classifica: a indexação vem vazia ou só com o número da
# mensagem). Só as categorias claras; o resto fica em "Demais". A primeira que casar vale. Numa amostra
# aleatória de 60 projetos conferida à mão (issue #47), 59 estavam certos; o erro foi uma ementa com palavra
# repetida ("INSTITUI A A SEMANA..."), que ficou em "Demais".
_INICIO_EMENTA = r"^(?:EMENTA:\s*)?"
TEMAS_PROJETOS = [
    ("Datas comemorativas", re.compile(
        r"13\.?768|DATAS? COMEMORATIVA|CALENDARIO OFICIAL|\bINSTITUI(?:R)?(?:,? NO [A-Z ]+,)? (?:O|A) [\"“]?"
        r"(?:DIA|SEMANA|MES|QUINZENA)\b")),
    ("Denominações", re.compile(
        r"13\.?679|ARTERIAS? PUBLICAS?|" + _INICIO_EMENTA + r"(?:DENOMINA\b|DA (?:O )?NOME\b|DA DENOMINACAO|"
        r"ATRIBUI (?:O )?NOME|DISPOE SOBRE A DENOMINACAO|ALTERA A DENOMINACAO)")),
    ("Utilidade pública", re.compile(r"UTILIDADE PUBLICA")),
    ("Patrimônio cultural", re.compile(
        r"\b(?:RECONHECE|DECLARA|CONSIDERA|TORNA|ELEVA)\b.{0,200}\bPATRIMONIO (?:CULTURAL|IMATERIAL|HISTORICO)")),
    ("Orçamento", re.compile(
        r"CREDITO (?:ADICIONAL|ESPECIAL|SUPLEMENTAR)|REALOCACAO DE (?:DOTAC|ACOES DE GOVERNO)|REMANEJAMENTO|"
        r"DIRETRIZES ORCAMENTARIAS|ORCAMENTO ANUAL|PLANO PLURIANUAL|ESTIMA A RECEITA")),
]
TEMAS = [n for n, _ in TEMAS_PROJETOS] + ["Demais"]


def tema_do_projeto(ementa: str) -> str:
    e = normalizar(ementa or "")
    for nome, regra in TEMAS_PROJETOS:
        if regra.search(e):
            return nome
    return "Demais"

# Siglas dos tipos de matéria do SAPL -> grupo exibido. Siglas fora daqui vão para "Outros".
GRUPOS = {
    "PLO": "Projetos de lei", "PLC": "Projetos de lei",
    "PELO": "Propostas de emenda à Lei Orgânica",
    "PRE": "Projetos de resolução",
    "PDL": "Projetos de decreto legislativo",
    "IND": "Indicações", "PI": "Indicações",
    "R-OSM": "Requerimentos de obras e serviços",
    # O SAPL de João Pessoa não tem o tipo "moção"; os votos de aplauso, pesar etc. são
    # requerimentos (art. 171, X, do Regimento Interno).
    "R-VOT": "Votos de aplauso, pesar e similares",
    "ELO-I": "Emendas impositivas ao orçamento", "EI-CO": "Emendas impositivas ao orçamento",
}
GRUPO_REQUERIMENTO = "Outros requerimentos"
GRUPO_EMENDA = "Emendas e substitutivos"
GRUPO_OUTROS = "Outros"
TIPOS_PROJETO = {"PLO", "PLC"}

SITUACOES = ["Virou lei", "Vetado", "Rejeitado em plenário", "Retirado pelo autor", "Arquivado",
             "Em tramitação", "Sem conclusão registrada"]

# Vínculos da folha do TCE-PB, cujos nomes mudam entre os anos
VINCULOS = {
    "ELETIVO": "Eletivo", "ELETIVOS": "Eletivo",
    "COMISSIONADO": "Comissionado", "CARGO COMISSIONADO": "Comissionado",
    "EFETIVO": "Efetivo", "EFETIVOS": "Efetivo",
    "A DISPOSICAO": "À disposição",
    "INATIVOS/PENSIONISTAS": "Inativos e pensionistas", "INATIVOS / PENSIONISTAS": "Inativos e pensionistas",
}

# Eletivos da folha cujo nome não é igual ao nome completo do SAPL (o SAPL às vezes abrevia ou
# grafa diferente). Cada par foi conferido pelo período: os meses na folha caem dentro do mandato
# registrado no SAPL.
CORRESPONDENCIA_FOLHA = {
    "ANTONIO FABIO SOARES CARNEIRO": 508,             # Fábio Carneiro, 19ª, desde 01/2025
    "EDER CAXIAS MENESES MAIA": 515,                  # Eder da Jampa, suplente, 08/05 a 08/09/2026
    "FABIO NOBREGA LOPES": 507,                       # Fábio Lopes, 19ª, desde 01/2025
    "FABIOLA LEVI MEIRA": 486,                        # Fabíola Rezende, suplente desde 05/04/2022
    "FERNANDO PAULO CARRILHO MILANES NETO": 455,      # Milanez Neto (Milanez com z no SAPL)
    "FRANCISCO RINALDO MARANHAO DE FIGUEIREDO": 489,  # Rinaldo Maranhão, suplente, 07/07 a 31/12/2022
    "ICARO FERNANDO DE OLIVEIRA CHAVES": 510,         # Ícaro Chaves, 19ª, desde 01/2025
    "JAILMA VASCONCELOS DE CARVALHO": 506,            # Jailma Carvalho, 19ª, desde 01/2025
    "KLEBER GERALDO LAURENTINO DOS SANTOS": 514,      # Kleber Geraldo, suplente desde 07/01/2026
    "MOISES FIGUEREDO FERREIRA LIMA": 505,            # Mô Lima, suplente (08–11/2024 e desde 03/2025)
    "PAULO TARCISIO PESSOA JARDIM": 484,              # Tarcísio Jardim
    "RAISSA GOMES LACERDA R DE AQUINO": 349,          # Raíssa Lacerda, suplente, 12/05/2023 a 21/10/2024
    "RICARDO DA SILVA ALMEIDA": 512,                  # Guguinha Moov Jampa ("Ricardo Almeida" na biografia do SAPL)
    "ROMULO LOPES DANTAS COELHO": 509,                # Rômulo Dantas, 19ª, desde 01/2025
    "VALDIR TRINDADE DOS SANTOS": 511,                # Valdir Trindade, 19ª, desde 01/2025
}


def _ler(nome: str):
    return json.loads((RAW / nome).read_text(encoding="utf-8"))


def _anos() -> list[int]:
    anos = sorted(int(re.search(r"(\d{4})", f.name)[1]) for f in RAW.glob("materias-*.json"))
    return [a for a in anos if a >= ANO_INICIAL_CAMARA]


def grupo(sigla: str) -> str:
    if sigla in GRUPOS:
        return GRUPOS[sigla]
    if sigla == "REQ" or sigla.startswith("R-"):
        return GRUPO_REQUERIMENTO
    if sigla.startswith(("E-", "ELO-")) or sigla in {"EMEND", "SUBEM", "SUBS"}:
        return GRUPO_EMENDA
    return GRUPO_OUTROS


# --- Cadastros


def cadastros() -> dict:
    autores = {a["id"]: a for a in _ler("autores.json")}
    tipos_autor = {t["id"]: t["descricao"] for t in _ler("tipos_autor.json")}
    return {
        "parlamentares": {p["id"]: p for p in _ler("parlamentares.json")},
        "autores": autores,
        "tipos_autor": tipos_autor,
        "tipos": {t["id"]: t for t in _ler("tipos_materia.json")},
        "status": {s["id"]: s for s in _ler("status_tramitacao.json")},
        "tipos_norma": {t["id"]: t["descricao"] for t in _ler("tipos_norma.json")},
        "partidos": {p["id"]: p["sigla"] for p in _ler("partidos.json")},
    }


def parlamentar_do_autor(autor: dict) -> int | None:
    """O autor do tipo 'Parlamentar' aponta para o parlamentar pelo object_id."""
    return int(autor["object_id"]) if autor["tipo"] == 1 else None


def vereadores(c: dict) -> pd.DataFrame:
    filiacoes = pd.DataFrame(_ler("filiacoes.json"))
    atual = (filiacoes[filiacoes["data_desfiliacao"].isna()].sort_values("data")
             .groupby("parlamentar")["partido"].last())
    linhas = []
    for m in _ler("mandatos.json"):
        if m["legislatura"] not in LEGISLATURAS_CAMARA:
            continue
        p = c["parlamentares"][m["parlamentar"]]
        linhas.append({
            "id_parlamentar": p["id"],
            "nome_parlamentar": p["nome_parlamentar"].strip(),
            "nome_completo": p["nome_completo"].strip(),
            "legislatura": m["legislatura"],
            "titular": m["titular"],
            "inicio_mandato": m["data_inicio_mandato"],
            "fim_mandato": m["data_fim_mandato"],
            "partido_atual": c["partidos"].get(atual.get(p["id"])),
            "foto": p["fotografia"],
            "link_sapl": f"{SAPL}/parlamentar/{p['id']}",
        })
    return pd.DataFrame(linhas).sort_values(["legislatura", "nome_parlamentar", "inicio_mandato"])


# --- Matérias


def materias(c: dict, anos: list[int]) -> pd.DataFrame:
    linhas = []
    for ano in anos:
        for m in _ler(f"materias-{ano}.json"):
            sigla = c["tipos"][m["tipo"]]["sigla"]
            linhas.append({
                "id_materia": m["id"], "ano": m["ano"], "numero": m["numero"], "sigla": sigla,
                "tipo": c["tipos"][m["tipo"]]["descricao"], "grupo": grupo(sigla),
                "data_apresentacao": m["data_apresentacao"], "ementa": " ".join(m["ementa"].split()),
                "em_tramitacao": m["em_tramitacao"], "autores": m["autores"],
            })
    return pd.DataFrame(linhas)


def autoria(mat: pd.DataFrame, c: dict) -> pd.DataFrame:
    """Uma linha por matéria e autor, com o tipo do autor e o parlamentar (se for vereador)."""
    a = mat[["id_materia", "ano", "grupo", "sigla", "autores"]].explode("autores").dropna(subset=["autores"])
    a["autores"] = a["autores"].astype(int)
    a["tipo_autor"] = [c["tipos_autor"][c["autores"][i]["tipo"]] for i in a["autores"]]
    a["id_parlamentar"] = [parlamentar_do_autor(c["autores"][i]) for i in a["autores"]]
    return a.rename(columns={"autores": "id_autor"})


def producao(aut: pd.DataFrame) -> pd.DataFrame:
    v = aut.dropna(subset=["id_parlamentar"]).astype({"id_parlamentar": int})
    return (v.groupby(["id_parlamentar", "ano", "grupo"]).size().rename("materias").reset_index()
            .sort_values(["id_parlamentar", "ano", "grupo"]))


# --- Projetos de lei e situação


def situacao(em_tramitacao: bool, ultima: dict | None, status: dict) -> tuple[str, str]:
    """Situação de um projeto que não virou lei, pela última tramitação. Devolve (situação, último status)."""
    if ultima is None:
        return ("Em tramitação" if em_tramitacao else "Sem conclusão registrada"), ""
    desc = status[ultima["status"]]["descricao"]
    txt = normalizar(f"{desc} {ultima['texto']}")
    if em_tramitacao:
        return "Em tramitação", desc
    if "VETO" in txt:
        return "Vetado", desc
    if desc == "Rejeitado em Votação Plenária":
        return "Rejeitado em plenário", desc
    if "PEDIDO DO AUTOR" in txt or desc == "Retirado a pedido do autor(ra)":
        return "Retirado pelo autor", desc
    if "ARQUIV" in txt:
        return "Arquivado", desc
    return "Sem conclusão registrada", desc


def _normas(anos: list[int]) -> pd.DataFrame:
    return pd.DataFrame([n for ano in range(anos[0], date.today().year + 1)
                         if (RAW / f"normas-{ano}.json").exists() for n in _ler(f"normas-{ano}.json")])


def autores_por_materia(aut: pd.DataFrame, c: dict) -> pd.DataFrame:
    """Por matéria: nomes dos autores (nome parlamentar para vereadores), ids dos vereadores e origem
    (tipo do primeiro autor)."""
    a = aut.copy()
    vereador = a["id_parlamentar"].notna()
    a["nome"] = [c["parlamentares"][int(p)]["nome_parlamentar"].strip() if v else c["autores"][i]["nome"]
                 for p, v, i in zip(a["id_parlamentar"], vereador, a["id_autor"])]
    g = a.groupby("id_materia", sort=False)
    out = pd.DataFrame({
        "autores": g["nome"].agg("; ".join),
        "origem": g["tipo_autor"].first(),
    })
    out["autores_ids"] = (a[vereador].groupby("id_materia")["id_parlamentar"]
                          .agg(lambda s: ";".join(str(int(x)) for x in s)))
    return out


def projetos(mat: pd.DataFrame, autores: pd.DataFrame, c: dict, anos: list[int]) -> pd.DataFrame:
    normas = _normas(anos)
    normas = normas[normas["materia"].notna()].sort_values("data").drop_duplicates("materia", keep="first")
    norma = normas.set_index("materia")
    tram = {int(k): v for ano in anos for k, v in _ler(f"tramitacoes_projetos-{ano}.json").items()}

    p = mat[mat["sigla"].isin(TIPOS_PROJETO)].copy()
    linhas = []
    for _, m in p.iterrows():
        ts = tram.get(m["id_materia"], [])
        ultima = max(ts, key=lambda t: (t["data_tramitacao"], t["id"])) if ts else None
        if m["id_materia"] in norma.index:
            n = norma.loc[m["id_materia"]]
            sit, ult = "Virou lei", ""
            lei = {"norma": f"{c['tipos_norma'][n['tipo']]} nº {n['numero']}/{n['ano']}",
                   "data_norma": n["data"], "link_norma": f"{SAPL}/norma/{n['id']}"}
        else:
            sit, ult = situacao(m["em_tramitacao"], ultima, c["status"])
            lei = {"norma": None, "data_norma": None, "link_norma": None}
        linhas.append({
            "id_materia": m["id_materia"], "sigla": m["sigla"], "numero": m["numero"], "ano": m["ano"],
            "data_apresentacao": m["data_apresentacao"], "ementa": m["ementa"],
            "situacao": sit, "ultimo_status": ult,
            "data_ultima_tramitacao": ultima["data_tramitacao"] if ultima else None,
            **lei, "link_sapl": f"{SAPL}/materia/{m['id_materia']}",
        })
    out = pd.DataFrame(linhas)
    a = autores.reindex(out["id_materia"])
    out["origem"] = a["origem"].fillna("Sem autor registrado").values
    out["autores"] = a["autores"].fillna("").values
    out["autores_ids"] = a["autores_ids"].values
    out["tema"] = out["ementa"].map(tema_do_projeto)
    # dias entre a apresentação e a norma (só os que viraram lei)
    out["dias_ate_lei"] = (pd.to_datetime(out["data_norma"]) - pd.to_datetime(out["data_apresentacao"])).dt.days
    return out.sort_values(["data_apresentacao", "id_materia"], ascending=False).reset_index(drop=True)


def lista_materias(mat: pd.DataFrame, autores: pd.DataFrame) -> pd.DataFrame:
    """Todas as matérias, uma por linha, para as listas do painel (sem os projetos de lei, que têm
    tabela própria com a situação)."""
    m = mat[~mat["sigla"].isin(TIPOS_PROJETO)].drop(columns="autores")
    a = autores.reindex(m["id_materia"])
    m = m.assign(origem=a["origem"].fillna("Sem autor registrado").values, autores=a["autores"].fillna("").values,
                 autores_ids=a["autores_ids"].values, link_sapl=[f"{SAPL}/materia/{i}" for i in m["id_materia"]])
    return m.sort_values(["data_apresentacao", "id_materia"], ascending=False).reset_index(drop=True)


def lista_normas(c: dict, anos: list[int]) -> pd.DataFrame:
    n = _normas(anos)
    return pd.DataFrame({
        "id_norma": n["id"], "tipo": n["tipo"].map(c["tipos_norma"]), "numero": n["numero"], "ano": n["ano"],
        "data": n["data"], "ementa": n["ementa"].map(lambda e: " ".join(str(e).split())),
        "id_materia": n["materia"],
        "link_texto": n["texto_integral"].map(_https),
        "link_sapl": [f"{SAPL}/norma/{i}" for i in n["id"]],
    }).sort_values(["data", "id_norma"], ascending=False).reset_index(drop=True)


def _https(url):
    return url.replace("http://", "https://", 1) if isinstance(url, str) and url else None


def lista_sessoes() -> pd.DataFrame:
    tipos = {t["id"]: t["nome"] for t in _ler("tipos_sessao.json")}
    s = pd.DataFrame(_ler("sessoes.json"))
    s = s[(s["data_inicio"] >= f"{ANO_INICIAL_CAMARA}-01-01") & (s["data_inicio"] <= date.today().isoformat())]
    return pd.DataFrame({
        "id_sessao": s["id"], "data": s["data_inicio"], "tipo": s["tipo"].map(tipos).map(lambda t: t.capitalize() if t.isupper() else t),
        "numero": s["numero"], "legislatura": s["legislatura"],
        "link_pauta": s["upload_pauta"].map(_https), "link_ata": s["upload_ata"].map(_https),
        "link_sapl": [f"{SAPL}/sessao/{i}" for i in s["id"]],
    }).sort_values(["data", "id_sessao"], ascending=False).reset_index(drop=True)


# --- Despesas da Câmara (empenhos do TCE-PB, gerados por src.process.despesas)


def despesas_camara() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Despesas da Câmara por ano e elemento, e diárias por mês (só totais: quem recebe diárias são
    pessoas físicas)."""
    caminho = DATA_INTERIM / "empenhos.parquet"
    if not caminho.exists():
        raise FileNotFoundError(f"{caminho} não existe: rode antes python -m src.process.despesas")
    e = pd.read_parquet(caminho, columns=["ano", "mes", "cod_ug", "elemento_despesa", "empenhado_c", "pago_c",
                                          "numero_empenho"])
    e = e[e["cod_ug"].isin(UGS_CAMARA) & (e["ano"] >= ANO_INICIAL_CAMARA)]
    por_elemento = (e.groupby(["ano", "elemento_despesa"])
                    .agg(empenhado=("empenhado_c", "sum"), pago=("pago_c", "sum"), empenhos=("numero_empenho", "size"))
                    .reset_index())
    d = e[e["elemento_despesa"].str.startswith("Diárias", na=False)]
    diarias = (d.groupby(["ano", "mes"])
               .agg(empenhado=("empenhado_c", "sum"), pago=("pago_c", "sum"), empenhos=("numero_empenho", "size"))
               .reset_index())
    for t in (por_elemento, diarias):
        t["empenhado"] /= 100
        t["pago"] /= 100
    return por_elemento, diarias


# --- Licitações da Câmara (TCE-PB)


def licitacoes_camara(anos: list[int]) -> pd.DataFrame:
    """Uma linha por proposta vencedora nas licitações da Câmara (o arquivo do TCE-PB só traz as vencedoras).

    O número da licitação se repete entre processos diferentes ("00002/2023" é a obra da nova sede e também
    uma compra de material de limpeza), então a licitação é identificada por unidade gestora, número,
    modalidade e protocolo no TCE-PB. Vencedor pessoa física (CPF): sem nome e com o CPF mascarado.
    """
    partes = []
    for ano in anos:
        caminho = RAW_TCE / f"licitacoes-{ano}.zip"
        if not caminho.exists():
            continue
        with zipfile.ZipFile(caminho) as z, z.open(z.namelist()[0]) as f:
            df = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
        partes.append(df[df["codigo_unidade_gestora"].isin(UGS_CAMARA)])
    if not partes:
        return pd.DataFrame()
    df = pd.concat(partes, ignore_index=True)
    doc = df["cpf_cnpj_proponente"].fillna("").str.replace(r"\D", "", regex=True)
    pf = doc.str.len() == 11
    chave = df[["codigo_unidade_gestora", "numero_licitacao", "modalidade", "numero_protocolo_tce"]].agg(" | ".join, axis=1)
    modalidade = df["modalidade"].str.extract(r"^(.*?)\s*\((Lei .*)\)\s*$")
    out = pd.DataFrame({
        "id_licitacao": pd.factorize(chave)[0] + 1,
        "chave": chave,
        "ano": df["ano_licitacao"].astype(int),
        "numero": df["numero_licitacao"].str.strip(),
        "protocolo_tce": df["numero_protocolo_tce"].str.strip(),
        "modalidade": modalidade[0].fillna(df["modalidade"]).str.strip(),
        "lei": modalidade[1],
        "objeto": df["objeto_licitacao"].fillna("").map(lambda t: " ".join(t.split())),
        "data_homologacao": pd.to_datetime(df["data_homologacao"], format="%d/%m/%Y", errors="coerce").dt.strftime("%Y-%m-%d"),
        "pessoa_fisica": pf,
        # nome de MEI traz o CPF do dono ("FULANO 07794079462"), mesmo com CNPJ: o CPF é mascarado
        "vencedor": df["nome_proponente"].fillna("").map(mascarar_cpf_no_texto).where(~pf, "Pessoa física").str.strip(),
        "documento": [mascarar_cpf(d) if p_ else (formatar_cnpj(d) if len(d) == 14 else d) for d, p_ in zip(doc, pf)],
        "valor_ofertado": df["valor_ofertado"].map(lambda v: centavos(v) / 100),
    })
    return out.sort_values(["data_homologacao", "id_licitacao"], ascending=False, na_position="last").reset_index(drop=True)


def _resumo_licitacoes() -> dict:
    caminho = SAIDA / "licitacoes.parquet"
    if not caminho.exists():
        return {}
    li = pd.read_parquet(caminho)
    return {"licitacoes": int(li["id_licitacao"].nunique()), "propostas_vencedoras": int(len(li)),
            "vencedores_pessoa_fisica": int(li["pessoa_fisica"].sum()),
            "anos": sorted(int(a) for a in li["ano"].unique())}


# --- Prestação de contas (RGF do Legislativo, SICONFI)


def rgf() -> pd.DataFrame:
    """Despesa com pessoal da Câmara frente à Receita Corrente Líquida e aos limites da LRF."""
    linhas = []
    for f in sorted((DATA_RAW / "siconfi").glob("rgf-legislativo-*.json")):
        itens = json.loads(f.read_text(encoding="utf-8"))["items"]
        if not itens:
            continue
        v = {}
        for r in itens:
            conta, col = r["conta"], r["coluna"]
            if conta.startswith("DESPESA TOTAL COM PESSOAL - DTP"):
                v["despesa_pessoal" if col == "Valor" else "pct_rcl"] = r["valor"]
            elif conta.startswith("= RECEITA CORRENTE LÍQUIDA AJUSTADA") and col == "Valor":
                v["rcl_ajustada"] = r["valor"]
            elif col == "% sobre a RCL Ajustada":
                for chave, ini in (("limite_maximo_pct", "LIMITE MÁXIMO"), ("limite_prudencial_pct", "LIMITE PRUDENCIAL"),
                                   ("limite_alerta_pct", "LIMITE DE ALERTA")):
                    if conta.startswith(ini):
                        v[chave] = r["valor"]
        faltam = {"despesa_pessoal", "pct_rcl", "rcl_ajustada", "limite_maximo_pct"} - set(v)
        if faltam:
            raise ValueError(f"{f.name}: linhas não encontradas no RGF: {sorted(faltam)}")
        linhas.append({"ano": itens[0]["exercicio"], "quadrimestre": itens[0]["periodo"], **v})
    return pd.DataFrame(linhas).sort_values(["ano", "quadrimestre"]).reset_index(drop=True)


# --- Folha de pessoal (TCE-PB)


def ler_folha(anos: list[int]) -> pd.DataFrame:
    partes = []
    for ano in anos:
        caminho = RAW_TCE / f"servidores-{ano}.zip"
        with zipfile.ZipFile(caminho) as z, z.open(z.namelist()[0]) as f:
            df = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
        partes.append(df[df["descricao_unidade_gestora"] == UG_CAMARA])
    df = pd.concat(partes, ignore_index=True)
    df["valor_centavos"] = df["valor_vantagem"].map(centavos)
    df["vinculo"] = df["tipo_cargo"].map(lambda t: VINCULOS.get(normalizar(t), "Outros"))
    return df


def grupo_cargo(vinculo: str, cargo: str) -> str:
    c = normalizar(cargo)
    if vinculo == "Eletivo":
        return "Vereadores"
    if vinculo == "À disposição":
        return "Cedidos por outros órgãos"
    if "VEREADOR" in c:
        return "Gabinetes dos vereadores"
    if "MESA" in c or "PRESIDEN" in c:
        return "Mesa Diretora e Presidência"
    if "COMISS" in c:
        return "Comissões"
    if "LIDERANCA" in c:
        return "Lideranças"
    if re.search(r"\bTV\b|RADIO|PORTAL|MIDIA|COMUNIC|CERIMONIAL", c):
        return "Comunicação e cerimonial"
    return "Administração e apoio"


def folha_cargos(df: pd.DataFrame) -> pd.DataFrame:
    """Pessoas e total bruto por mês, vínculo e cargo (sem o código do cargo e sem nomes)."""
    df = df.assign(grupo_cargo=[grupo_cargo(v, c) for v, c in zip(df["vinculo"], df["descricao_cargo"])],
                   cargo=df["descricao_cargo"].str.replace(r"^\s*\d+\s*-\s*", "", regex=True).str.strip())
    out = (df.groupby(["ano_mes", "vinculo", "grupo_cargo", "cargo"])
           .agg(pessoas=("matricula", "nunique"), total_centavos=("valor_centavos", "sum")).reset_index())
    out["total"] = out["total_centavos"] / 100
    return out.drop(columns="total_centavos")


def subsidio(df: pd.DataFrame, ver: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Valor bruto mensal de cada vereador na folha, ligado ao SAPL pelo nome completo ou pela
    tabela CORRESPONDENCIA_FOLHA."""
    el = df[df["vinculo"] == "Eletivo"].copy()
    por_nome = {normalizar(n): i for i, n in zip(ver["id_parlamentar"], ver["nome_completo"])}
    por_nome.update(CORRESPONDENCIA_FOLHA)
    el["id_parlamentar"] = el["nome_servidor"].map(lambda n: por_nome.get(normalizar(n)))
    sem = sorted(el.loc[el["id_parlamentar"].isna(), "nome_servidor"].map(normalizar).unique())
    el = el.dropna(subset=["id_parlamentar"]).astype({"id_parlamentar": int})
    el["cargo"] = el["descricao_cargo"].map(lambda c: "Presidente" if "PRESIDENTE" in normalizar(c) else "Vereador")
    out = (el.groupby(["id_parlamentar", "ano_mes", "cargo"])["valor_centavos"].sum() / 100).rename("valor").reset_index()
    return out, sem


def fora_do_periodo(sub: pd.DataFrame, ver: pd.DataFrame) -> list[dict]:
    """Meses pagos fora dos períodos de mandato registrados no SAPL: 13º ou acerto pago depois da
    saída, ou exercício que o SAPL não registra (a folha é a evidência do pagamento)."""
    ini = ver["inicio_mandato"].str[:7].str.replace("-", "")
    fim = ver["fim_mandato"].fillna("2100-12-31").str[:7].str.replace("-", "")
    linhas = []
    for _, s in sub.iterrows():
        m = ver["id_parlamentar"] == s["id_parlamentar"]
        if not ((ini[m] <= s["ano_mes"]) & (s["ano_mes"] <= fim[m])).any():
            linhas.append({"id_parlamentar": int(s["id_parlamentar"]), "ano_mes": s["ano_mes"], "valor": s["valor"]})
    return linhas


def checar(mat: pd.DataFrame, aut: pd.DataFrame, proj: pd.DataFrame, ver: pd.DataFrame) -> dict:
    """Checagens que interrompem o pipeline se falharem; devolve um resumo para os metadados."""
    sem_autor = int(mat["autores"].map(len).eq(0).sum())
    autores_vereadores = set(aut["id_parlamentar"].dropna().astype(int))
    fora = autores_vereadores - set(ver["id_parlamentar"])
    if fora:
        raise ValueError(f"autores parlamentares sem mandato nas legislaturas {LEGISLATURAS_CAMARA}: {sorted(fora)}")
    if not proj["situacao"].isin(SITUACOES).all():
        raise ValueError("situação desconhecida em projetos")
    return {
        "materias": int(len(mat)),
        "materias_sem_autor": sem_autor,
        "projetos_por_situacao": proj["situacao"].value_counts().to_dict(),
    }


def main(so_sapl: bool = False) -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    anos = _anos()
    c = cadastros()
    ver = vereadores(c)
    mat = materias(c, anos)
    aut = autoria(mat, c)
    autores = autores_por_materia(aut, c)
    proj = projetos(mat, autores, c, anos)
    resumo = checar(mat, aut, proj, ver)
    anterior = json.loads((SAIDA / "metadados.json").read_text(encoding="utf-8")) if so_sapl else {}
    if so_sapl:
        # subsídio, folha, despesas e RGF ficam como estão; o subsídio é relido para as checagens
        sub = pd.read_csv(SAIDA / "subsidio.csv", dtype={"ano_mes": str})
        ultimo_mes_folha, sem_par = anterior["ultimo_mes_folha"], anterior["eletivos_sem_correspondencia_no_sapl"]
    else:
        por_elemento, diarias = despesas_camara()
        contas = rgf()
        df_folha = ler_folha([a for a in anos if (RAW_TCE / f"servidores-{a}.zip").exists()])
        sub, sem_par = subsidio(df_folha, ver)
        ultimo_mes_folha = df_folha["ano_mes"].max()

    ver.to_csv(SAIDA / "vereadores.csv", index=False)
    producao(aut).to_csv(SAIDA / "producao.csv", index=False)
    proj.to_parquet(SAIDA / "projetos.parquet", index=False)
    lista_materias(mat, autores).to_parquet(SAIDA / "materias.parquet", index=False)
    lista_normas(c, anos).to_parquet(SAIDA / "normas.parquet", index=False)
    lista_sessoes().to_csv(SAIDA / "sessoes.csv", index=False)
    if not so_sapl:
        sub.to_csv(SAIDA / "subsidio.csv", index=False)
        folha_cargos(df_folha).to_csv(SAIDA / "folha_cargos.csv", index=False)
        por_elemento.to_csv(SAIDA / "despesas_por_elemento.csv", index=False)
        diarias.to_csv(SAIDA / "diarias.csv", index=False)
        contas.to_csv(SAIDA / "rgf.csv", index=False)
        licitacoes_camara(anos).to_parquet(SAIDA / "licitacoes.parquet", index=False)

    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": anos,
        "legislaturas": list(LEGISLATURAS_CAMARA),
        "ultimo_mes_folha": ultimo_mes_folha,
        "folha_despesas_rgf_gerados_em": anterior.get("folha_despesas_rgf_gerados_em", anterior.get("gerado_em"))
        if so_sapl else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "checagens": resumo,
        "temas_projetos": proj["tema"].value_counts().reindex(TEMAS, fill_value=0).to_dict(),
        "licitacoes": _resumo_licitacoes(),
        "eletivos_sem_correspondencia_no_sapl": sem_par,
        "subsidio_fora_do_periodo_no_sapl": fora_do_periodo(sub, ver),
        "regras": {
            "producao": "cada matéria conta uma vez para cada vereador autor ou coautor; grupos por tipo do SAPL",
            "situacao": ("'Virou lei' quando uma norma jurídica do SAPL aponta para o projeto; nos demais, "
                         "pela marcação 'em tramitação' e pelo status e texto da última tramitação"),
            "subsidio": "campo valor_vantagem da folha do TCE-PB: total bruto do mês (inclui 13º e meses proporcionais)",
            "folha": "pessoas distintas (matrícula) e total bruto por mês, vínculo e cargo; sem nomes",
            "despesas": ("empenhos da Câmara e do fundo da Câmara (FEJP) no TCE-PB, por ano e elemento de despesa; "
                         "diárias só em totais mensais, porque quem recebe são pessoas físicas"),
            "temas": ("pela ementa, só categorias claras (datas comemorativas, denominações, utilidade pública, "
                      "patrimônio cultural e orçamento); o resto em 'Demais'. Amostra aleatória de 60 conferida à mão: 59 certos"),
            "licitacoes": ("TCE-PB, licitacoes-AAAA.zip: só as propostas vencedoras; licitação identificada por unidade "
                           "gestora, número, modalidade e protocolo no TCE-PB; vencedor pessoa física sem nome e com CPF mascarado"),
            "rgf": ("RGF Anexo 01 do Poder Legislativo no SICONFI: despesa total com pessoal sobre a Receita "
                    "Corrente Líquida ajustada, nos últimos 12 meses, e os limites da LRF (art. 20 e 22)"),
            "subsidio_legal": {
                "norma": "Lei 14.702/2022",
                "link": f"{SAPL}/media/sapl/public/normajuridica/2022/19248/lei_no_14702-2022.pdf",
                "vereador": 26000.0, "presidente": 32000.0, "vigencia": "2025-01-01 a 2028-12-31",
            },
        },
        "arquivos_brutos": {
            # no modo só SAPL, os arquivos da folha e do RGF são os da última rodada completa
            **{k: v for k, v in anterior.get("arquivos_brutos", {}).items() if not k.startswith("camara_sapl/")},
            # atas e emendas (subpastas) ficam nos metadados de camara_sessoes e camara_emendas
            **{k: v for k, v in manifest.items()
               if (k.startswith("camara_sapl/") and k.count("/") == 1)
               or (not so_sapl and k.startswith(("tce_pb/servidores-", "tce_pb/licitacoes-", "siconfi/rgf-legislativo-")))},
        },
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(mat):,} matérias ({anos[0]}–{anos[-1]}), {len(proj):,} projetos de lei, "
          f"{ver['id_parlamentar'].nunique()} vereadores")
    print(resumo)
    if sem_par:
        print("Eletivos da folha sem correspondência no SAPL:", sem_par)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--so-sapl", action="store_true")
    main(p.parse_args().so_sapl)
