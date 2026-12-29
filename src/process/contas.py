"""Prestação de contas do Poder Executivo de João Pessoa (issue #56): índices da Lei de Responsabilidade Fiscal.

Entradas (src/collect/siconfi.py): data/raw/siconfi/rgf-executivo-AAAA-qN.json e rreo-anexo-{06,14}-AAAA-bN.json.

Saídas (data/processed/contas/):
- indicadores.csv: um valor por linha (ano, período, indicador, valor, mínimo ou limite legal, arquivo de origem).
- metadados.json

Valores **declarados** pelo município ao Tesouro, sem recálculo: o painel mostra o percentual publicado. O teste
confere que o percentual de pessoal é a despesa dividida pela RCL do próprio relatório.

Indicadores e onde estão:
- pessoal: RGF Anexo 01. Despesa total com pessoal (DTP) em % da RCL ajustada (até 2016, da RCL), com os limites
  máximo (54%, art. 20, III, b, da LRF), prudencial (95% do máximo, art. 22) e de alerta (90%, art. 59, § 1º, II).
- divida: RGF Anexo 06. Dívida consolidada líquida (DCL) em % da RCL; limite de 120% (Resolução do Senado 40/2001,
  art. 3º, II). Em 2017 o relatório não traz a DCL; em 2018, só o valor, sem o %. Em alguns relatórios quadrimestrais o
  valor e o % não batem (sinal trocado, ou o % de outra versão); ficam marcados em divida_inconsistente.
- saude, educacao e fundeb: RREO Anexo 14. Aplicação em ações e serviços públicos de saúde (mínimo de 15% da
  receita de impostos, LC 141/2012, art. 7º), em manutenção e desenvolvimento do ensino (25%, art. 212 da
  Constituição) e parte do FUNDEB na remuneração dos profissionais da educação (60% até 2020, Lei 11.494/2007;
  70% desde 2021, Lei 14.113/2020). Em 2019 e 2020 o relatório não traz o FUNDEB.
- primario: RREO Anexo 14, resultado primário sem RPPS apurado e a meta da LDO, de 2023 em diante. Antes, a
  metodologia mudou duas vezes (2018 e 2023) e a série não é comparável; fica de fora.
- rcl: receita corrente líquida (RGF Anexo 06).

Uso: python -m src.process.contas
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import pandas as pd

from src.collect.download import load_manifest
from src.config import DATA_PROCESSED, DATA_RAW

RAW = DATA_RAW / "siconfi"
SAIDA = DATA_PROCESSED / "contas"

# A RCL do RREO (6º bimestre) e a do RGF (3º quadrimestre) deveriam ser iguais; diferenças conhecidas:
RCL_DIVERGENTE = {2019: "RCL do RREO R$ 2,96 milhões menor que a do RGF (0,14%)"}
TOLERANCIA_DIVIDA_PP = 1.0  # a RCL do limite de endividamento pode ter pequenos ajustes

LIMITES = {
    "pessoal": ("54% da RCL (máximo); 51,3% (prudencial); 48,6% (alerta)",
                "LRF (Lei Complementar 101/2000), art. 20, III, b; art. 22, parágrafo único; art. 59, § 1º, II"),
    "divida": ("120% da RCL", "Resolução do Senado Federal 40/2001, art. 3º, II"),
    "saude": ("mínimo de 15% da receita de impostos", "Lei Complementar 141/2012, art. 7º"),
    "educacao": ("mínimo de 25% da receita de impostos", "Constituição Federal, art. 212"),
    "fundeb": ("mínimo de 60% (até 2020) ou 70% (desde 2021) do FUNDEB",
               "Lei 11.494/2007, art. 22 (até 2020); Lei 14.113/2020, art. 26 (desde 2021)"),
    "primario": ("meta fixada na LDO", "LRF, art. 4º, § 1º, e art. 9º"),
}


def _itens(caminho) -> list[dict]:
    return json.loads(caminho.read_text(encoding="utf-8"))["items"]


def _um(itens, anexo: str, conta: str, coluna: str, cod: str | None = None) -> float | None:
    """Valor da primeira linha que casa com as expressões; None se não houver."""
    for x in itens:
        if x["anexo"] != anexo or (cod and x["cod_conta"] != cod):
            continue
        if re.search(conta, x["conta"], re.I) and re.search(coluna, x["coluna"], re.I):
            return float(x["valor"])
    return None


def do_rgf(itens: list[dict], q: int) -> dict:
    a1, a6 = "RGF-Anexo 01", "RGF-Anexo 06"
    base_aj = _um(itens, a1, "", "^Valor$", "ReceitaCorrenteLiquidaAjustada")
    return {
        "pessoal_pct": _um(itens, a1, "", "%", "DespesaComPessoalTotal"),
        "pessoal_valor": _um(itens, a1, "", "^Valor$", "DespesaComPessoalTotal"),
        "pessoal_base": base_aj if base_aj is not None else _um(itens, a1, "", "^Valor$", "ReceitaCorrenteLiquidaLimiteLegal"),
        "pessoal_base_ajustada": base_aj is not None,
        "limite_maximo_pct": _um(itens, a1, "", "%", "LimiteMaximoDespesaComPessoalTotal"),
        "limite_prudencial_pct": _um(itens, a1, "", "%", "LimitePrudencialDespesaComPessoalTotal"),
        "limite_alerta_pct": _um(itens, a1, "", "%", "LimiteDeAlertaDespesaComPessoalTotal"),
        "divida_pct": _um(itens, a6, r"^D[íi]vida Consolidada L[íi]quida", "%"),
        # 2018 traz uma coluna por quadrimestre ("Até o 3º Quadrimestre"), sem o %
        "divida_valor": _um(itens, a6, r"^D[íi]vida Consolidada L[íi]quida", rf"^VALOR|At[ée] o {q}º Quadrimestre"),
        "rcl": _um(itens, a6, r"^Receita Corrente L[íi]quida$", rf"VALOR|Valor At[ée] o Quadrimestre|At[ée] o {q}º Quadrimestre"),
    }


def do_rreo14(itens: list[dict], ano: int) -> dict:
    a = "RREO-Anexo 14"
    d = {
        "saude_pct": _um(itens, a, r"Sa[úu]de", "% Aplicado"),
        "educacao_pct": _um(itens, a, r"Manuten[çc][ãa]o e Desenvolvimento do En", "% Aplicado"),
        "fundeb_pct": _um(itens, a, r"FUNDEB", "% Aplicado"),
        "fundeb_minimo_pct": _um(itens, a, r"FUNDEB", "% M[íi]nimo"),
        "rcl": _um(itens, a, r"^Receita Corrente L[íi]quida$", ""),
    }
    if ano >= 2023:
        d["primario_valor"] = _um(itens, a, r"RESULTADO PRIM[ÁA]RIO \(SEM RPPS\)", "Apurado")
        d["primario_meta"] = _um(itens, a, r"RESULTADO PRIM[ÁA]RIO \(SEM RPPS\)", "Meta")
    return d


def coletar() -> pd.DataFrame:
    linhas = []
    for f in sorted(RAW.glob("rgf-executivo-*.json")):
        ano, q = re.search(r"(\d{4})-q(\d)", f.name).groups()
        linhas.append({"ano": int(ano), "periodo": f"{q}º quadrimestre", "relatorio": "RGF", "arquivo": f"siconfi/{f.name}",
                       **do_rgf(_itens(f), int(q))})
    for f in sorted(RAW.glob("rreo-anexo-14-*.json")):
        ano, b = re.search(r"(\d{4})-b(\d)", f.name).groups()
        linhas.append({"ano": int(ano), "periodo": f"{b}º bimestre", "relatorio": "RREO", "arquivo": f"siconfi/{f.name}",
                       **do_rreo14(_itens(f), int(ano))})
    df = pd.DataFrame(linhas)
    # Em alguns relatórios o % da DCL publicado não corresponde ao valor dividido pela RCL do mesmo relatório (sinal
    # trocado ou % de outra versão). Não dá para saber qual está certo: ficam marcados, e o painel avisa.
    calc = 100 * df["divida_valor"] / df["rcl"]
    df["divida_inconsistente"] = ((calc - df["divida_pct"]).abs() > TOLERANCIA_DIVIDA_PP).fillna(False)
    return df


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    df = coletar().sort_values(["relatorio", "ano", "periodo"], ignore_index=True)
    df.to_csv(SAIDA / "indicadores.csv", index=False)
    manifest = load_manifest()
    meta = {
        "gerado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "anos": sorted(int(a) for a in df["ano"].unique()),
        "limites": {k: {"limite": v[0], "base_legal": v[1]} for k, v in LIMITES.items()},
        "observacoes": {
            "valores": "declarados pelo município ao Tesouro (SICONFI), na versão mais recente de cada relatório",
            "pessoal_base": "RCL ajustada desde 2017; RCL até 2016 (o relatório não tinha a ajustada)",
            "divida_2017_2018": "2017: o relatório não traz a DCL; 2018: só o valor, sem o % sobre a RCL",
            "divida_inconsistente": "relatórios em que o % da DCL publicado não corresponde ao valor dividido pela RCL "
                                    "do mesmo relatório (diferença maior que 1 ponto); o painel mostra os dois e avisa",
            "fundeb_2019_2020": "o RREO Anexo 14 desses anos não traz o FUNDEB",
            "primario": "só de 2023 em diante (antes, metodologia diferente)",
            "rcl_divergente": {str(k): v for k, v in RCL_DIVERGENTE.items()},
            "ano_corrente": "o ano corrente usa o último bimestre ou quadrimestre publicado",
            "parecer_tce": "o parecer prévio do TCE-PB sobre as contas do prefeito não está nos dados abertos; "
                           "fica no Tramita (tramita.tce.pb.gov.br)",
        },
        "arquivos_brutos": {k: v for k, v in manifest.items()
                            if k.startswith(("siconfi/rgf-executivo-", "siconfi/rreo-anexo-06-", "siconfi/rreo-anexo-14-"))},
    }
    (SAIDA / "metadados.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    fim = df[df["periodo"].isin(["3º quadrimestre", "6º bimestre"])]
    print(fim.groupby("ano").first()[["pessoal_pct", "divida_pct", "saude_pct", "educacao_pct", "fundeb_pct",
                                      "primario_valor"]].to_string())


if __name__ == "__main__":
    main()
