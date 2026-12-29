"""Processamento: regime próprio de previdência (IPM) de João Pessoa (issue #59).

Entradas (src/collect/previdencia.py), em data/raw/previdencia/:
- suplemento-<edição>.zip: planilhas do Suplemento do Servidor Público, uma linha por ente;
- crp/*.pdf: situação do CRP dos estados e capitais, um PDF por mês.

Saídas em data/processed/previdencia/:
- suplemento.csv  tema, arquivo, aba, indicador, valor: a linha de João Pessoa de cada planilha usada, no
                  formato longo (cada número com o arquivo e a coluna de onde veio)
- crp.csv         base (AAAA-MM), arquivo, colunas marcadas para João Pessoa e a situação resumida
- metadados.json  edição do Suplemento, planilhas usadas e deixadas de fora, arquivos de origem

Uso: python -m src.process.previdencia
"""

from __future__ import annotations

from datetime import datetime, timezone
import io
import json
import re
import unicodedata
import zipfile
from pathlib import Path

import pandas as pd
import pypdf

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW

RAW = DATA_RAW / "previdencia"
SAIDA = DATA_PROCESSED / "previdencia"
ENTE = "JOÃO PESSOA - PB"
CAPITAL = "João Pessoa"

# tema -> trecho do nome da planilha (todas são "ESTADOS E MUNICÍPIOS", massa civil quando há separação)
PLANILHAS = {
    "segurados": "NÚMERO DE SEGURADOS - ESTADOS E MUNICÍPIOS - CIVIS",
    "resultado_atuarial": "RESULTADO ATUARIAL - ESTADOS E MUNICÍPIOS - CIVIS",
    "cobertura": "COBERTURA PREVIDENCIÁRIA - ESTADOS E MUNICÍPIOS - CIVIS",
    "resultado_financeiro": "RESULTADO FINANCEIRO - ESTADOS E MUNICÍPIOS - CIVIS",
    "contribuicoes": "RECEITA DE CONTRIBUIÇÕES DOS SEGURADOS E PATRONAIS - ESTADOS E MUNICÍPIOS - CIVIS",
    "evolucao_contribuicoes": "EVOLUÇÃO DE RECEITAS DE CONTRIBUIÇÕES - ESTADOS E MUNICÍPIOS - CIVIS",
    "remuneracao_media": "REMUNERAÇÃO MÉDIA - ESTADOS E MUNICÍPIOS - CIVIS",
    "idade_media": "MÉDIA DE IDADE - ESTADOS E MUNICÍPIOS - CIVIS",
    "parcelamento": "RECURSOS E SALDO DE PARCELAMENTO - ESTADOS E MUNICÍPIOS",
}
FORA = {
    "EVOLUÇÃO DE DESPESA COM BENEFÍCIOS": "a série de João Pessoa salta de R$ 11,7 mi (2023) para R$ 429,0 mi (2024): os "
                                          "anos anteriores parecem cobrir só parte do regime; fica de fora até o "
                                          "Ministério explicar a quebra",
    "ALÍQUOTAS": "duas tabelas lado a lado, em layout diferente das outras planilhas; não usada no painel",
}

MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
         "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
# colunas do PDF do CRP (classe -> descrição); a ordem é a do PDF
COLUNAS_CRP = {
    "adm": "CRP administrativo",
    "jud": "CRP judicial",
    "jud_gescon": "CRP judicial via GESCON",
    "baixa": "pediu a baixa do CRP, ou o CRP não foi renovado no vencimento",
    "pro_regularidade": "aderiu ao Programa Pró-Regularidade",
}


def _sem_acento(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


# --- Suplemento


def _texto(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)  # anos no cabeçalho vêm como 2020.0
    return re.sub(r"\s+", " ", str(v)).strip()


def linha_do_ente(df: pd.DataFrame, ente: str = ENTE) -> list[tuple[str, object]]:
    """(indicador, valor) da linha do ente, com o nome da coluna montado das linhas de cabeçalho.

    O cabeçalho vai da linha que começa com "ENTE" até a primeira linha de dados. Células mescladas vêm
    vazias, então o texto de um nível é repetido para a direita até o próximo.
    """
    col0 = df.iloc[:, 0].map(_texto)
    inicio = col0[col0.str.upper() == "ENTE"].index
    if inicio.empty:
        raise ValueError("planilha sem a linha de cabeçalho ENTE")
    i0 = inicio[0]
    dados = col0[(col0.index > i0) & col0.str.contains(r" - [A-Z]{2}$")].index
    i1 = dados[0]
    niveis = []
    for i in range(i0, i1):
        textos = [_texto(v) for v in df.iloc[i]]
        cheio, ultimo = [], ""
        for j, t in enumerate(textos):
            # repete o texto do nível de cima só nas colunas de valores (não nas de identificação)
            ultimo = t or (ultimo if i == i0 and j > 0 else "")
            cheio.append(ultimo if i == i0 else t)
        niveis.append(cheio)
    nomes = []
    for j in range(df.shape[1]):
        partes = []
        for nivel in niveis:
            if nivel[j] and nivel[j] not in partes:
                partes.append(nivel[j])
        nomes.append(" / ".join(partes))
    achadas = col0[col0 == ente].index
    if len(achadas) != 1:
        raise ValueError(f"esperava 1 linha de {ente}, achei {len(achadas)}")
    linha = df.iloc[achadas[0]]
    out = []
    for j, nome in enumerate(nomes):
        v = linha.iloc[j]
        if j == 0 or not nome or _texto(v) == "":
            continue
        out.append((nome, v))
    return out


def ler_suplemento(caminho: Path) -> pd.DataFrame:
    linhas = []
    with zipfile.ZipFile(caminho) as z:
        nomes = z.namelist()
        for tema, trecho in PLANILHAS.items():
            achados = [n for n in nomes if trecho in n]
            if len(achados) != 1:
                raise ValueError(f"{caminho.name}: esperava 1 planilha com '{trecho}', achei {achados}")
            planilhas = pd.read_excel(io.BytesIO(z.read(achados[0])), header=None, sheet_name=None)
            aba, df = next(iter(planilhas.items()))  # a primeira aba é o ano mais recente
            for indicador, valor in linha_do_ente(df):
                linhas.append({"tema": tema, "arquivo": f"{caminho.name}/{achados[0]}", "aba": aba,
                               "indicador": indicador, "valor": valor})
    return pd.DataFrame(linhas)


# --- CRP


def _itens_pdf(caminho: Path) -> list[tuple[str, float, float]]:
    """(texto, x, y) de cada trecho de texto da primeira página."""
    out = []

    def visitor(text, cm, tm, _fd, _fs):
        t = text.strip()
        if t:
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            out.append((t, x, y))

    pypdf.PdfReader(caminho).pages[0].extract_text(visitor_text=visitor)
    return out


def _classe(texto: str) -> str | None:
    t = texto
    if "GESCON" in t or "JUDICIAL via" in t:
        return "jud_gescon"
    if any(k in t for k in ("vencimento", "renovado", "Solicitou a baixa", "ADMINISTRATIVO", "não foi")):
        return "baixa"
    if any(k in t for k in ("Regularidade", "Programa Pró", "Aderiu")):
        return "pro_regularidade"
    if re.search(r"\bADM\b", t):
        return "adm"
    if re.search(r"\bJUD\b", t):
        return "jud"
    return None


def _agrupar(xs: list[float], folga: float = 15.0) -> list[list[float]]:
    """Agrupa posições x próximas (marcas da mesma coluna)."""
    grupos: list[list[float]] = []
    for x in xs:
        if grupos and x - grupos[-1][-1] <= folga:
            grupos[-1].append(x)
        else:
            grupos.append([x])
    return grupos


def base_do_pdf(caminho: Path, texto: str) -> tuple[str, str]:
    """Mês de referência (AAAA-MM) e de onde veio: a linha "Base: Mês/Ano" ou, sem ela, o nome do arquivo."""
    m = re.search(r"Base:\s*([A-Za-zçÇ]+)\s*/\s*(\d{4})", texto)
    if m:
        return f"{m.group(2)}-{MESES[_sem_acento(m.group(1))]:02d}", "linha Base do PDF"
    nome = _sem_acento(caminho.stem)
    for mes, n in MESES.items():
        for chave in (mes, mes[:3]):
            m = re.search(chave + r"[._ -]?(20\d\d)", nome)
            if m:
                return f"{m.group(1)}-{n:02d}", "nome do arquivo"
    raise ValueError(f"{caminho.name}: mês de referência não encontrado")


def ler_crp(caminho: Path) -> dict:
    itens = _itens_pdf(caminho)
    jp = [i for i in itens if i[0] == CAPITAL]
    if len(jp) != 1:
        raise ValueError(f"{caminho.name}: esperava 1 linha de {CAPITAL}, achei {len(jp)}")
    _, xj, yj = jp[0]
    # cabeçalhos das colunas da parte das capitais: à direita do nome da capital e acima da primeira capital
    centros: dict[str, list[float]] = {}
    for t, x, y in itens:
        c = _classe(t)
        if c and x > xj and y > yj:
            centros.setdefault(c, []).append(x)
    colunas = "cabeçalho do PDF"
    if not {"adm", "jud"} <= set(centros) and not {"adm", "jud_gescon"} <= set(centros):
        # alguns PDFs trazem o cabeçalho como imagem, sem texto. Se as marcas das capitais formam exatamente
        # duas colunas, é o layout de duas colunas (CRP ADM e CRP JUD, nessa ordem) dos outros PDFs da época
        grupos = _agrupar(sorted(x for t, x, y in itens if t.lower() == "x" and x > xj))
        if len(grupos) != 2:
            raise ValueError(f"{caminho.name}: colunas do CRP não reconhecidas ({sorted(centros)}, {len(grupos)} grupos)")
        centros = {"adm": grupos[0], "jud": grupos[1]}
        colunas = "inferidas pela posição (cabeçalho do PDF sem texto)"
    media = {c: sum(v) / len(v) for c, v in centros.items()}
    marcas = [x for t, x, y in itens if t.lower() == "x" and abs(y - yj) < 4 and x > xj]
    if not marcas:
        raise ValueError(f"{caminho.name}: linha de {CAPITAL} sem nenhuma marca")
    marcadas = sorted({min(media, key=lambda c: abs(media[c] - x)) for x in marcas}, key=list(COLUNAS_CRP).index)
    texto = " ".join(t for t, _, _ in itens)
    base, origem = base_do_pdf(caminho, texto)
    return {"base": base, "origem_base": origem, "colunas": colunas, "arquivo": caminho.name, **{c: c in marcadas for c in COLUNAS_CRP},
            "situacao": "; ".join(COLUNAS_CRP[c] for c in marcadas)}


def tabela_crp(pdfs: list[Path]) -> pd.DataFrame:
    df = pd.DataFrame([ler_crp(p) for p in pdfs]).sort_values(["base", "arquivo"])
    # a página às vezes lista o mesmo mês duas vezes (cópia do arquivo): precisa dizer a mesma coisa
    conflito = df.groupby("base")["situacao"].nunique()
    if (conflito > 1).any():
        raise ValueError(f"PDFs do mesmo mês com situações diferentes: {list(conflito[conflito > 1].index)}")
    return df.drop_duplicates("base", keep="last").reset_index(drop=True)


def main() -> None:
    sups = sorted(RAW.glob("suplemento-*.zip"))
    pdfs = sorted((RAW / "crp").glob("*.pdf"))
    if not sups or not pdfs:
        raise SystemExit("Sem data/raw/previdencia: rode python -m src.collect.previdencia")
    sup = sups[-1]
    s = ler_suplemento(sup)
    crp = tabela_crp(pdfs)
    SAIDA.mkdir(parents=True, exist_ok=True)
    s.to_csv(SAIDA / "suplemento.csv", index=False)
    crp.to_csv(SAIDA / "crp.csv", index=False)
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fonte": "Ministério da Previdência Social: Suplemento do Servidor Público e situação do CRP dos estados e capitais",
        "suplemento": sup.name,
        "planilhas_usadas": PLANILHAS,
        "planilhas_fora": FORA,
        "crp_meses": [crp["base"].min(), crp["base"].max()],
        "regras": {
            "cadprev": "a API do CADPREV está parada desde 22/07/2023 (aviso do Ministério); por isso o Suplemento",
            "massa": "massa civil (o IPM não tem militares)",
            "crp": "lido do PDF pela posição de cada marca nas colunas da parte das capitais",
        },
        "arquivos_brutos": {k: v for k, v in manifest.items() if k.startswith("previdencia/")},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str) + "\n",
                                          encoding="utf-8")
    ult = crp.iloc[-1]
    print(f"[previdência] {sup.name}: {len(s)} números de {s['tema'].nunique()} planilhas; "
          f"CRP {crp['base'].min()} a {ult['base']} ({len(crp)} meses), último: {ult['situacao']}")


if __name__ == "__main__":
    main()
