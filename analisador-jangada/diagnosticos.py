"""Erros e avisos encontrados nas três fases da análise."""

from __future__ import annotations

from dataclasses import dataclass

LEXICO, SINTATICO, SEMANTICO = "léxico", "sintático", "semântico"
ORDEM_DAS_FASES = {LEXICO: 0, SINTATICO: 1, SEMANTICO: 2}


@dataclass(frozen=True)
class Diagnostico:
    fase: str
    linha: int
    coluna: int
    mensagem: str
    aviso: bool = False

    def __str__(self) -> str:
        tipo = "aviso" if self.aviso else "erro"
        return f"{self.linha}:{self.coluna}  {tipo} {self.fase}: {self.mensagem}"


def ordenar(diagnosticos):
    """Erros antes de avisos; dentro de cada grupo, pela posição no código."""
    return sorted(diagnosticos, key=lambda d: (d.aviso, d.linha, d.coluna, ORDEM_DAS_FASES[d.fase]))
