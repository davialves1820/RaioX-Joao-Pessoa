"""Testes dos servidores do Executivo (src/process/servidores.py): folha do TCE-PB só em números agregados."""

import json
import re

import pandas as pd
import pytest

from src.config import DATA_PROCESSED
from src.process import servidores

P = DATA_PROCESSED / "servidores"


@pytest.fixture(scope="module")
def men():
    return pd.read_csv(P / "mensal.csv", dtype={"ano_mes": str, "codigo_unidade_gestora": str})


@pytest.fixture(scope="module")
def car():
    return pd.read_csv(P / "cargos_ano.csv", dtype={"codigo_unidade_gestora": str})


@pytest.fixture(scope="module")
def conf():
    return pd.read_csv(P / "conferencia_rgf.csv")


def test_sem_nome_cpf_nem_matricula():
    for f in P.glob("*.csv"):
        df = pd.read_csv(f, nrows=5)
        for proibido in ("nome", "cpf", "matricula", "nome_servidor", "cpf_cnpj"):
            assert not any(proibido in c.lower() for c in df.columns), f"{f.name}: coluna {proibido}"
        assert "pessoa" not in df.columns
        texto = f.read_text(encoding="utf-8")
        assert not re.search(r"\*\*\*\.\d{3}\.\d{3}-\*\*|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", texto), f"{f.name}: CPF"


def test_grupos_pequenos_sem_valor(men, car):
    for df in (men, car):
        peq = df[df["pessoas"] < servidores.MIN_PESSOAS]
        assert peq["valor_omitido"].all()
        assert peq["total"].isna().all() and peq["mediana"].isna().all()
        assert df.loc[~df["valor_omitido"], "total"].notna().all()
    # cargos pequenos somados em "Outros cargos": nenhum cargo nomeado com menos pessoas que o mínimo
    nomeados = car[car["cargo"] != servidores.OUTROS_CARGOS]
    assert (nomeados["pessoas"] >= servidores.MIN_PESSOAS).all()


def test_sem_camara_e_vinculos_conhecidos(men):
    assert servidores.UG_CAMARA not in set(men["codigo_unidade_gestora"])
    assert "Outros" not in set(men["vinculo"])
    assert set(men["vinculo"]) <= set(servidores.VINCULOS.values())


def test_conferencia_com_rgf(conf):
    """Anos completos (12 meses) com todos os órgãos: folha até 6% acima ou abaixo do RGF."""
    ok = conf[conf["completo"] & (conf["ugs_na_folha"] >= 8)]
    assert len(ok) >= 7
    assert ok["dif_ativos_pct"].abs().max() < 6
    ina = ok.dropna(subset=["dif_inativos_pct"])
    assert len(ina) >= 5 and ina["dif_inativos_pct"].abs().max() < 6
    assert conf.loc[conf["ano"] < servidores.ANO_INICIAL_INATIVOS_RGF, "dif_inativos_pct"].isna().all()


def test_dezembro_com_13o(men):
    """O valor é o bruto do mês: dezembro tem cerca do dobro de novembro (13º)."""
    tot = men[men["vinculo"] == "Efetivos"].groupby("ano_mes")["total"].sum()
    for ano in (2022, 2023, 2024):
        assert 1.6 < tot[f"{ano}12"] / tot[f"{ano}11"] < 2.4


def test_metadados(men):
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert meta["ultimo_mes"] == men["ano_mes"].max()
    assert "202512" in meta["meses_ausentes"]
    assert meta["anos"][0] == 2013


def test_cargo_sem_codigo_e_vinculo():
    assert servidores.cargo_sem_codigo("04021621 - COMISSIONADOS DAS-2") == "COMISSIONADOS DAS-2"
    assert servidores.vinculo("Inativos / Pensionistas") == servidores.vinculo("Inativos/Pensionistas")
    assert servidores.vinculo("Cargo Comissionado") == servidores.vinculo("Comissionado") == "Comissionados"


def test_mes_incompleto_marcado():
    meta = json.loads((P / "metadados.json").read_text(encoding="utf-8"))
    assert meta["ultimo_mes_completo"] not in meta["ugs_faltando_no_mes"]
    assert meta["ultimo_mes_completo"] <= meta["ultimo_mes"]
