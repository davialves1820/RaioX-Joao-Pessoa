"""Testes da conferência dos arquivos baixados (src/collect/download.py)."""

import io
import zipfile

import pytest

from src.collect.download import conferir


def _zip() -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("dados.csv", "a;b\n" + "1;2\n" * 5000)
    return b.getvalue()


def test_zip_inteiro_passa(tmp_path):
    f = tmp_path / "servidores-2024.zip.part"
    f.write_bytes(_zip())
    conferir(f, f.stat().st_size, formato=".zip")


def test_zip_cortado_falha(tmp_path):
    # o TCE-PB às vezes encerra a transferência sem erro no meio do arquivo
    f = tmp_path / "servidores-2024.zip.part"
    dados = _zip()
    f.write_bytes(dados[: len(dados) // 2])
    with pytest.raises(OSError, match="zip"):
        conferir(f, None, formato=".zip")


def test_tamanho_diferente_do_informado_falha(tmp_path):
    f = tmp_path / "lista.json.part"
    f.write_text("[1, 2, 3]")
    with pytest.raises(OSError, match="incompleto"):
        conferir(f, 1000, formato=".json")
    conferir(f, None, formato=".json")  # sem Content-Length e sem formato conferível: aceita


def test_espera_maior_para_servidor_sobrecarregado():
    import urllib.error
    from email.message import Message

    from src.collect.download import espera_apos_erro

    def erro(codigo, retry=None):
        h = Message()
        if retry:
            h["Retry-After"] = retry
        return urllib.error.HTTPError("https://x", codigo, "erro", h, None)

    assert [espera_apos_erro(erro(503), t) for t in range(1, 9)] == [15, 30, 60, 120, 240, 300, 300, 300]
    assert espera_apos_erro(erro(503, "90"), 1) == 90
    assert espera_apos_erro(erro(404), 3) == 8
    assert espera_apos_erro(ConnectionResetError(), 6) == 30


def test_tramitacoes_reaproveitadas_so_fora_de_tramitacao():
    from src.collect.camara_sapl import reaproveitar

    projetos = [{"id": 1, "em_tramitacao": False}, {"id": 2, "em_tramitacao": True},
                {"id": 3, "em_tramitacao": False}]
    anteriores = {"1": [{"id": 10}], "2": [{"id": 20}]}
    guardadas, buscar = reaproveitar(projetos, anteriores)
    assert guardadas == {"1": [{"id": 10}]}  # 2 está em tramitação; 3 não foi baixado antes
    assert buscar == [2, 3]
