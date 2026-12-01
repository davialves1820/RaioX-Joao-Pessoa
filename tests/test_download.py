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
