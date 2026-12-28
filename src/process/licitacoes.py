"""Licitações do Executivo de João Pessoa (TCE-PB) e fornecedores (recorte do CNPJ da Receita). Issue #57.

Entradas:
- data/raw/tce_pb/licitacoes-AAAA.zip (src/collect/tce_pb.py), de 2015 em diante. O TCE-PB publica **só as
  propostas vencedoras**: não há como saber quantos participaram nem quem perdeu.
- data/raw/receita_cnpj/AAAA-MM/ (src/collect/receita_cnpj.py, recorte manual e trimestral), a pasta mais recente.
  O que interessa dele vai para dois arquivos processados, sem nenhum sócio: receita_empresas.csv (dados de cada
  CNPJ) e receita_ligacoes.csv (pares de empresas com sócio em comum e quantos). Na rodada automática, sem o
  recorte bruto, o processamento usa esses dois arquivos; empresas que venceram depois do recorte aparecem sem os
  dados da Receita até o próximo.

A Câmara Municipal fica de fora (tem página própria, com as licitações dela).

Saídas (data/processed/licitacoes/):
- licitacoes.csv: uma linha por licitação (órgão, número, protocolo no TCE-PB, modalidade, lei, objeto, data de
  homologação, número de vencedores, valor somado).
- vencedores.csv: uma linha por proposta vencedora. Pessoa física: sem nome e com o CPF mascarado.
- fornecedores.csv: empresas vencedoras (só CNPJ), com o que venceram e, quando há recorte da Receita, situação,
  data de início da atividade, CNAE, natureza jurídica e porte.
- grupos.csv: empresas vencedoras ligadas por sócio em comum (ou uma sócia da outra), em grupos conectados.
- pares_mesma_licitacao.csv: pares de empresas de um mesmo grupo que venceram itens da mesma licitação.
- concentracao.csv: por ano e órgão, o peso do maior fornecedor e dos 5 maiores (só empresas).
- dispensas_repetidas.csv: empresas com DISPENSAS_REPETIDAS ou mais dispensas no mesmo órgão e ano.
- receita_empresas.csv e receita_ligacoes.csv: o que veio do recorte da Receita (ver acima).
- metadados.json

Sócios não saem daqui: nem nome nem CPF (que a Receita já publica mascarado). Servem só para ligar empresas.
Padrão não é irregularidade: estas tabelas apontam onde olhar, não concluem nada.

Uso: python -m src.process.licitacoes
"""

from __future__ import annotations

import json
import re
import zipfile
from datetime import datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW
from src.process.despesas_regras import centavos, formatar_cnpj, mascarar_cpf, mascarar_cpf_no_texto

RAW_TCE = DATA_RAW / "tce_pb"
RAW_RECEITA = DATA_RAW / "receita_cnpj"
SAIDA = DATA_PROCESSED / "licitacoes"
UG_CAMARA = "101095"
DISPENSAS_REPETIDAS = 3
DIAS_EMPRESA_RECENTE = 180

# Grupos de modalidade. "Contratação direta" (sem disputa) são as dispensas e inexigibilidades.
GRUPOS = [
    ("Pregão", r"^PREGAO"),
    ("Concorrência", r"^CONCORRENCIA"),
    ("Tomada de preços e convite", r"^(TOMADA DE PRECOS|CONVITE)"),
    ("Concurso", r"^CONCURSO"),
    ("Dispensa", r"^(DISPENSA|ALIENACAO DE BENS, DISPENSADA)"),
    ("Inexigibilidade", r"^INEXIGIBILIDADE"),
    ("Credenciamento e chamada pública", r"^(CREDENCIAMENTO|CHAMADA PUBLICA)"),
    ("Adesão a ata de registro de preços", r"^ADESAO A ATA"),
]
OUTRAS = "Outras (licitação internacional, RDC)"
DIRETA = {"Dispensa", "Inexigibilidade"}
SITUACAO = {"01": "Nula", "02": "Ativa", "03": "Suspensa", "04": "Inapta", "08": "Baixada"}
PORTE = {"00": "Não informado", "01": "Microempresa", "03": "Empresa de pequeno porte", "05": "Demais"}


def _sem_acento(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", t.upper()) if not unicodedata.combining(c))


def grupo_modalidade(modalidade: str) -> str:
    m = _sem_acento(str(modalidade))
    for grupo, padrao in GRUPOS:
        if re.search(padrao, m):
            return grupo
    return OUTRAS


def ler_tce(anos: list[int]) -> pd.DataFrame:
    partes = []
    for ano in anos:
        with zipfile.ZipFile(RAW_TCE / f"licitacoes-{ano}.zip") as z, z.open(z.namelist()[0]) as f:
            df = pd.read_csv(f, sep=";", dtype=str, encoding="utf-8-sig")
        partes.append(df.assign(arquivo=f"tce_pb/licitacoes-{ano}.zip"))
    df = pd.concat(partes, ignore_index=True)
    return df[df["codigo_unidade_gestora"] != UG_CAMARA].reset_index(drop=True)


def vencedores(df: pd.DataFrame) -> pd.DataFrame:
    doc = df["cpf_cnpj_proponente"].fillna("").str.replace(r"\D", "", regex=True)
    pf = doc.str.len() == 11
    # o número se repete entre processos diferentes: a licitação é órgão + número + modalidade + protocolo
    chave = df[["codigo_unidade_gestora", "numero_licitacao", "modalidade", "numero_protocolo_tce"]].fillna("") \
        .agg(" | ".join, axis=1)
    mod = df["modalidade"].str.extract(r"^(.*?)\s*\((.*)\)\s*$")
    out = pd.DataFrame({
        "chave": chave,
        "ano": df["ano_licitacao"].astype(int),
        "codigo_unidade_gestora": df["codigo_unidade_gestora"],
        "orgao": df["descricao_unidade_gestora"].str.strip(),
        "numero": df["numero_licitacao"].str.strip(),
        "protocolo_tce": df["numero_protocolo_tce"].str.strip(),
        "modalidade": mod[0].fillna(df["modalidade"]).str.strip(),
        "lei": mod[1].str.replace(r"^Lei (Nº )?", "Lei ", regex=True),
        "grupo_modalidade": df["modalidade"].map(grupo_modalidade),
        "objeto": df["objeto_licitacao"].fillna("").map(lambda t: mascarar_cpf_no_texto(" ".join(t.split()))),
        "data_homologacao": pd.to_datetime(df["data_homologacao"], format="%d/%m/%Y", errors="coerce")
        .dt.strftime("%Y-%m-%d"),
        "pessoa_fisica": pf,
        "vencedor": df["nome_proponente"].fillna("").map(mascarar_cpf_no_texto).where(~pf, "Pessoa física")
        .str.strip(),
        "documento": [mascarar_cpf(d) if p else (formatar_cnpj(d) if len(d) == 14 else "") for d, p in zip(doc, pf)],
        "cnpj": doc.where(doc.str.len() == 14, ""),
        "valor": df["valor_ofertado"].map(centavos) / 100,
        "arquivo": df["arquivo"],
    })
    out["contratacao_direta"] = out["grupo_modalidade"].isin(DIRETA)
    ids = {k: i + 1 for i, k in enumerate(sorted(out["chave"].unique()))}
    out.insert(0, "id_licitacao", out["chave"].map(ids))
    return out.drop(columns="chave")


def licitacoes(v: pd.DataFrame) -> pd.DataFrame:
    cab = ["id_licitacao", "ano", "codigo_unidade_gestora", "orgao", "numero", "protocolo_tce", "modalidade", "lei",
           "grupo_modalidade", "contratacao_direta", "objeto", "data_homologacao", "arquivo"]
    g = v.groupby("id_licitacao").agg(vencedores=("valor", "size"), vencedores_pf=("pessoa_fisica", "sum"),
                                      valor=("valor", "sum"))
    return v.drop_duplicates("id_licitacao")[cab].merge(g, on="id_licitacao").sort_values(
        ["data_homologacao", "id_licitacao"], ascending=False, ignore_index=True)


# --- Receita


def pasta_receita():
    meses = sorted(p for p in RAW_RECEITA.glob("*-*") if (p / "estabelecimentos.csv").exists()
                   and (p / "socios.csv").exists() and (p / "empresas.csv").exists())
    return meses[-1] if meses else None


def ler_receita(pasta) -> dict[str, pd.DataFrame]:
    ler = lambda n: pd.read_csv(pasta / f"{n}.csv", dtype=str, keep_default_na=False)  # noqa: E731
    est = ler("estabelecimentos")
    est["cnpj"] = est["cnpj_basico"] + est["cnpj_ordem"] + est["cnpj_dv"]
    return {"empresas": ler("empresas"), "estabelecimentos": est, "socios": ler("socios"), "cnaes": ler("cnaes"),
            "naturezas": ler("naturezas")}


def _data(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.where(s.str.fullmatch(r"\d{8}") & (s != "00000000")), format="%Y%m%d", errors="coerce")


def receita_empresas(rec: dict) -> pd.DataFrame:
    """Dados da Receita de cada CNPJ do recorte (sem sócios, sem endereço)."""
    est = rec["estabelecimentos"].drop_duplicates("cnpj")
    emp = rec["empresas"].drop_duplicates("cnpj_basico").set_index("cnpj_basico")
    cnae = rec["cnaes"].set_index("codigo")["descricao"]
    nat = rec["naturezas"].set_index("codigo")["descricao"]
    b = est["cnpj_basico"]
    return pd.DataFrame({
        "cnpj": est["cnpj"],
        "razao_social": b.map(emp["razao_social"]).fillna("").map(mascarar_cpf_no_texto),
        "natureza_juridica": b.map(emp["natureza_juridica"]).map(nat),
        "porte": b.map(emp["porte"]).map(PORTE),
        "matriz_filial": est["matriz_filial"].map({"1": "Matriz", "2": "Filial"}),
        "situacao_cadastral": est["situacao_cadastral"].map(SITUACAO),
        "data_situacao_cadastral": _data(est["data_situacao_cadastral"]).dt.strftime("%Y-%m-%d"),
        "data_inicio_atividade": _data(est["data_inicio_atividade"]).dt.strftime("%Y-%m-%d"),
        "cnae_principal": est["cnae_principal"],
        "cnae_descricao": est["cnae_principal"].map(cnae),
        "uf": est["uf"],
    }).sort_values("cnpj", ignore_index=True)


def receita_ligacoes(rec: dict, basicos: set[str]) -> pd.DataFrame:
    """Pares de CNPJs básicos ligados por sócio em comum ou por um ser sócio do outro, com quantas ligações."""
    s = rec["socios"][rec["socios"]["cnpj_basico"].isin(basicos)].copy()
    s["socio"] = _chave_socio(s)
    s = s[s["socio"].str.len() > 3].drop_duplicates(["cnpj_basico", "socio"])
    arestas: dict[tuple, int] = {}
    for _, g in s.groupby("socio"):
        emp = sorted(g["cnpj_basico"].unique())
        for i, a in enumerate(emp):
            for b in emp[i + 1:]:
                arestas[(a, b)] = arestas.get((a, b), 0) + 1
    socia: set[tuple] = set()
    pj = s[(s["identificador_socio"] == "1") & s["cnpj_cpf_socio"].str[:8].isin(basicos)]
    for a, b in zip(pj["cnpj_basico"], pj["cnpj_cpf_socio"].str[:8]):
        if a != b:
            socia.add(tuple(sorted((a, b))))
    pares = sorted(set(arestas) | socia)
    return pd.DataFrame({"cnpj_basico_a": [a for a, _ in pares], "cnpj_basico_b": [b for _, b in pares],
                         "socios_em_comum": [arestas.get(p, 0) for p in pares],
                         "uma_socia_da_outra": [p in socia for p in pares]})


def fornecedores(v: pd.DataFrame, rec_emp: pd.DataFrame | None) -> pd.DataFrame:
    pj = v[v["cnpj"] != ""]
    f = pj.groupby("cnpj").agg(nome_tce=("vencedor", "last"), licitacoes=("id_licitacao", "nunique"),
                               vitorias=("valor", "size"), valor=("valor", "sum"),
                               primeira_homologacao=("data_homologacao", "min"),
                               ultima_homologacao=("data_homologacao", "max"),
                               orgaos=("orgao", "nunique"), primeiro_ano=("ano", "min"),
                               ultimo_ano=("ano", "max")).reset_index()
    f["documento"] = f["cnpj"].map(formatar_cnpj)
    if rec_emp is None or rec_emp.empty:
        f["na_receita"] = False
        f["razao_social"] = f["nome_tce"]
        return f
    e = rec_emp.set_index("cnpj")
    f["na_receita"] = f["cnpj"].isin(e.index)
    for c in e.columns:
        f[c] = f["cnpj"].map(e[c])
    f["razao_social"] = f["razao_social"].replace("", pd.NA).fillna(f["nome_tce"])
    inicio = pd.to_datetime(f["data_inicio_atividade"], errors="coerce")
    dias = (pd.to_datetime(f["primeira_homologacao"]) - inicio).dt.days
    f["dias_ate_primeira_vitoria"] = dias
    # consórcio é aberto para executar o contrato que venceu: abertura logo depois da vitória é o esperado
    f["consorcio"] = f["natureza_juridica"].fillna("").str.startswith("Consorcio")
    f["empresa_recente"] = dias.between(0, DIAS_EMPRESA_RECENTE) & ~f["consorcio"]
    return f


def _chave_socio(s: pd.DataFrame) -> pd.Series:
    """Pessoa física: nome + CPF mascarado (a Receita não publica o CPF inteiro). Empresa: o CNPJ."""
    pj = s["identificador_socio"] == "1"
    return ("PJ:" + s["cnpj_cpf_socio"]).where(pj, "PF:" + s["nome_socio"].str.strip() + "|" + s["cnpj_cpf_socio"])


def grupos(forn: pd.DataFrame, lig: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int], dict[tuple, int]]:
    """Grupos de empresas vencedoras ligadas por sócio em comum ou por uma ser sócia da outra (componentes
    conectados). Devolve os grupos (com 2 ou mais empresas), o grupo de cada CNPJ básico e o número de sócios em
    comum de cada par de CNPJs básicos."""
    basicos = set(forn["cnpj"].str[:8])
    lig = lig[lig["cnpj_basico_a"].isin(basicos) & lig["cnpj_basico_b"].isin(basicos)]
    arestas = {(a, b): int(n) for a, b, n in zip(lig["cnpj_basico_a"], lig["cnpj_basico_b"], lig["socios_em_comum"])}
    pai = {}

    def raiz(x):
        while pai.get(x, x) != x:
            pai[x] = pai.get(pai[x], pai[x])
            x = pai[x]
        return x

    for a, b in arestas:
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            pai[max(ra, rb)] = min(ra, rb)
    membros: dict[str, list[str]] = {}
    for x in {x for par in arestas for x in par}:
        membros.setdefault(raiz(x), []).append(x)
    grupo_de, linhas = {}, []
    ordem = sorted(membros.values(), key=lambda m: (-len(m), min(m)))
    for gid, m in enumerate(ordem, start=1):
        for x in sorted(m):
            grupo_de[x] = gid
    f = forn.assign(cnpj_basico=forn["cnpj"].str[:8])
    f = f[f["cnpj_basico"].isin(grupo_de)]
    for _, r in f.iterrows():
        linhas.append({"grupo": grupo_de[r["cnpj_basico"]], "cnpj": r["cnpj"], "documento": r["documento"],
                       "razao_social": r["razao_social"], "licitacoes": r["licitacoes"], "valor": r["valor"]})
    g = pd.DataFrame(linhas, columns=["grupo", "cnpj", "documento", "razao_social", "licitacoes", "valor"])
    tam = g.groupby("grupo")["cnpj"].transform("size")
    return g.assign(empresas_no_grupo=tam).sort_values(["grupo", "razao_social"], ignore_index=True), grupo_de, arestas


def pares_mesma_licitacao(v: pd.DataFrame, grupo_de: dict, arestas: dict) -> pd.DataFrame:
    pj = v[v["cnpj"] != ""].assign(b=lambda d: d["cnpj"].str[:8])
    pj = pj[pj["b"].isin(grupo_de)]
    linhas = []
    for lid, g in pj.groupby("id_licitacao"):
        emp = sorted(g["b"].unique())
        for i, a in enumerate(emp):
            for b in emp[i + 1:]:
                if grupo_de[a] != grupo_de[b]:
                    continue
                va = g[g["b"] == a]
                vb = g[g["b"] == b]
                linhas.append({"id_licitacao": lid, "grupo": grupo_de[a],
                               "cnpj_a": va["cnpj"].iloc[0], "empresa_a": va["vencedor"].iloc[0],
                               "valor_a": va["valor"].sum(), "cnpj_b": vb["cnpj"].iloc[0],
                               "empresa_b": vb["vencedor"].iloc[0], "valor_b": vb["valor"].sum(),
                               "ligacao_direta": (a, b) in arestas, "socios_em_comum": arestas.get((a, b), 0)})
    return pd.DataFrame(linhas, columns=["id_licitacao", "grupo", "cnpj_a", "empresa_a", "valor_a", "cnpj_b",
                                         "empresa_b", "valor_b", "ligacao_direta", "socios_em_comum"])


def concentracao(v: pd.DataFrame) -> pd.DataFrame:
    """Por ano e órgão: peso do maior fornecedor e dos 5 maiores no valor vencido por empresas."""
    pj = v[v["cnpj"] != ""]
    linhas = []
    for (ano, ug, orgao), g in pj.groupby(["ano", "codigo_unidade_gestora", "orgao"]):
        por = g.groupby("cnpj")["valor"].sum().sort_values(ascending=False)
        total = por.sum()
        if total <= 0:
            continue
        linhas.append({"ano": ano, "codigo_unidade_gestora": ug, "orgao": orgao, "fornecedores": len(por),
                       "valor_empresas": total, "maior_cnpj": por.index[0],
                       "maior_nome": g.loc[g["cnpj"] == por.index[0], "vencedor"].iloc[0],
                       "pct_maior": 100 * por.iloc[0] / total, "pct_5_maiores": 100 * por.iloc[:5].sum() / total,
                       "valor_pf": v[(v["ano"] == ano) & (v["codigo_unidade_gestora"] == ug)
                                     & v["pessoa_fisica"]]["valor"].sum()})
    return pd.DataFrame(linhas)


def dispensas_repetidas(v: pd.DataFrame) -> pd.DataFrame:
    d = v[(v["grupo_modalidade"] == "Dispensa") & (v["cnpj"] != "")]
    g = d.groupby(["ano", "codigo_unidade_gestora", "orgao", "cnpj"]).agg(
        empresa=("vencedor", "last"), dispensas=("id_licitacao", "nunique"), valor=("valor", "sum")).reset_index()
    g = g[g["dispensas"] >= DISPENSAS_REPETIDAS]
    g["documento"] = g["cnpj"].map(formatar_cnpj)
    return g.sort_values(["ano", "orgao", "dispensas"], ascending=[False, True, False], ignore_index=True)


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    anos = sorted(int(re.search(r"(\d{4})", f.name)[1]) for f in RAW_TCE.glob("licitacoes-*.zip"))
    v = vencedores(ler_tce(anos))
    lic = licitacoes(v)
    pasta = pasta_receita()
    tipos = {"cnpj": str, "cnae_principal": str, "cnpj_basico_a": str, "cnpj_basico_b": str}
    if pasta is not None:  # recorte bruto presente: refaz os dois arquivos da Receita
        rec = ler_receita(pasta)
        rec_emp = receita_empresas(rec)
        lig = receita_ligacoes(rec, set(rec["empresas"]["cnpj_basico"]))
        rec_emp.to_csv(SAIDA / "receita_empresas.csv", index=False)
        lig.to_csv(SAIDA / "receita_ligacoes.csv", index=False)
        recorte = pasta.name
    elif (SAIDA / "receita_empresas.csv").exists():  # rodada automática: usa o último recorte processado
        rec_emp = pd.read_csv(SAIDA / "receita_empresas.csv", dtype=tipos)
        lig = pd.read_csv(SAIDA / "receita_ligacoes.csv", dtype=tipos)
        anterior = json.loads((SAIDA / "metadados.json").read_text(encoding="utf-8"))
        recorte = anterior.get("receita_cnpj")
    else:
        rec_emp, lig, recorte = None, None, None
    forn = fornecedores(v, rec_emp)
    saidas = {"licitacoes": lic, "vencedores": v.drop(columns=["objeto", "arquivo"]), "fornecedores": forn,
              "concentracao": concentracao(v), "dispensas_repetidas": dispensas_repetidas(v)}
    if lig is not None:
        g, grupo_de, arestas = grupos(forn, lig)
        saidas["grupos"] = g
        saidas["pares_mesma_licitacao"] = pares_mesma_licitacao(v, grupo_de, arestas)
    for nome, df in saidas.items():
        df.round(2).to_csv(SAIDA / f"{nome}.csv", index=False)  # centavos (a soma de floats deixa resíduo)
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": anos,
        "ultima_homologacao": lic["data_homologacao"].max(),
        "licitacoes": len(lic),
        "vencedores": len(v),
        "receita_cnpj": recorte,
        "fornecedores_fora_do_recorte": int((~forn["na_receita"]).sum()),
        "regras": {
            "fonte": "o TCE-PB publica só as propostas vencedoras; a Câmara fica de fora (página própria)",
            "licitacao": "órgão + número + modalidade + protocolo no TCE-PB (o número se repete entre processos)",
            "contratacao_direta": "dispensas e inexigibilidades",
            "pessoa_fisica": "sem nome, CPF mascarado; CPF dentro do nome de MEI e do objeto também mascarado",
            "grupos": "empresas ligadas por sócio em comum (pessoa física: nome + CPF mascarado pela Receita; "
                      "empresa: CNPJ) ou por uma ser sócia da outra; sócios não saem do processamento",
            "dispensas_repetidas": f"{DISPENSAS_REPETIDAS} ou mais dispensas da mesma empresa no mesmo órgão e ano",
            "empresa_recente": f"início da atividade até {DIAS_EMPRESA_RECENTE} dias antes da primeira vitória; "
                               "consórcios fora (são abertos para executar o contrato vencido)",
            "aviso": "padrão não é irregularidade",
        },
        "arquivos_brutos": {k: x for k, x in manifest.items()
                            if k.startswith("tce_pb/licitacoes-")
                            or (recorte is not None and k.startswith(f"receita_cnpj/{recorte}/"))},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(lic)} licitações e {len(v)} vencedores de {anos[0]} a {anos[-1]}; "
          f"{len(forn)} empresas; Receita: {meta['receita_cnpj']}")
    if lig is not None:
        print(f"{saidas['grupos']['grupo'].nunique()} grupos com {len(saidas['grupos'])} empresas; "
              f"{len(saidas['pares_mesma_licitacao'])} pares na mesma licitação")


if __name__ == "__main__":
    main()
