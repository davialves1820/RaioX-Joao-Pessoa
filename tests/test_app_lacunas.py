"""A aba Sobre os dados da Prefeitura explica os temas sem fonte acessível (issue #60)."""

from src.app import prefeitura


def test_lacunas_listam_os_temas_e_o_motivo():
    temas = [t for t, _, _ in prefeitura.LACUNAS]
    assert temas == ["Decretos e portarias", "Frota de veículos"]
    for _, onde, motivo in prefeitura.LACUNAS:
        assert onde and "403" in motivo


def test_lacunas_documentadas():
    from pathlib import Path
    doc = Path(__file__).parents[1] / "docs" / "fontes.md"
    texto = doc.read_text(encoding="utf-8")
    assert "## Temas sem fonte acessível" in texto
    assert "18/06/2026" in texto and "18/06/2026" in prefeitura.LACUNAS[0][2]
