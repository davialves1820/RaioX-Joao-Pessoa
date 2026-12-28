"""Testes da paginação da API do SAPL (src/collect/camara_sapl.consultar), sem rede."""

import pytest

from src.collect import camara_sapl


def _api(paginas_por_tentativa, totais):
    """Simula _get: em cada tentativa, a primeira página informa um total e as páginas trazem os ids dados."""
    estado = {"tentativa": -1}

    def _get(caminho, page_size, page, **params):
        if page == 1:
            estado["tentativa"] += 1
        t = estado["tentativa"]
        pagina = paginas_por_tentativa[t][page - 1]
        return {"pagination": {"total_entries": totais[t]}, "results": [{"id": i} for i in pagina]}
    return _get


@pytest.fixture(autouse=True)
def sem_espera(monkeypatch):
    monkeypatch.setattr(camara_sapl.time, "sleep", lambda s: None)
    monkeypatch.setattr(camara_sapl, "POR_PAGINA", 3)


def test_registro_novo_no_fim_e_aceito(monkeypatch):
    # total 5 na primeira página; um registro novo (id 6) entrou antes da última página
    monkeypatch.setattr(camara_sapl, "_get", _api([[[1, 2, 3], [4, 5, 6]]], [5]))
    assert [r["id"] for r in camara_sapl.consultar("x/", paralelo=1)] == [1, 2, 3, 4, 5, 6]


def test_linha_a_menos_refaz_e_depois_aceita(monkeypatch):
    # 1ª tentativa: um registro apagado no meio faz o id 4 "subir" de página e sumir
    monkeypatch.setattr(camara_sapl, "_get", _api([[[1, 2, 3], [5, 6]], [[1, 2, 3], [5, 6]]], [6, 5]))
    assert [r["id"] for r in camara_sapl.consultar("x/", paralelo=1)] == [1, 2, 3, 5, 6]


def test_repetidos_refaz_ate_desistir(monkeypatch):
    rep = [[1, 2, 3], [3, 4, 5]]
    monkeypatch.setattr(camara_sapl, "_get", _api([rep] * 3, [6] * 3))
    with pytest.raises(RuntimeError, match="repetidos"):
        camara_sapl.consultar("x/", paralelo=1)


def test_sempre_a_menos_desiste(monkeypatch):
    monkeypatch.setattr(camara_sapl, "_get", _api([[[1, 2, 3], [4]]] * 3, [5] * 3))
    with pytest.raises(RuntimeError, match="4 linhas, a API informa 5"):
        camara_sapl.consultar("x/", paralelo=1)
