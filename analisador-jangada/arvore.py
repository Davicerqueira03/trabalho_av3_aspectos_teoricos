"""Árvore sintática abstrata (AST) e a sua impressão em forma de árvore."""

from __future__ import annotations

from dataclasses import dataclass, field

EXPRESSOES = {"Binaria", "Unaria", "Literal", "Variavel"}

# Papel de cada filho, mostrado entre colchetes na impressão.
PAPEIS = {
    "Se": ["condição", "então", "senão"],
    "Enquanto": ["condição", "corpo"],
    "Declaracao": ["valor inicial"],
}


@dataclass(eq=False)
class No:
    tipo: str                       # Programa, Declaracao, Atribuicao, Se, Enquanto, Escreva,
                                    # Bloco, Binaria, Unaria, Literal, Variavel
    linha: int
    coluna: int
    valor: object = None            # nome da variável, operador ou lexema do literal
    filhos: list = field(default_factory=list)
    tipo_declarado: str | None = None   # só em Declaracao
    tipo_dado: str | None = None        # tipo da expressão (preenchido pela análise semântica)

    def rotulo(self) -> str:
        if self.tipo == "Declaracao":
            texto = f"Declaracao {self.valor}: {self.tipo_declarado}"
        elif self.tipo in ("Atribuicao", "Variavel", "Literal"):
            texto = f"{self.tipo} {self.valor}"
        elif self.tipo in ("Binaria", "Unaria"):
            texto = f"{self.tipo} '{self.valor}'"
        else:
            texto = self.tipo
        if self.tipo in EXPRESSOES and self.tipo_dado:
            texto += f" : {self.tipo_dado}"
        return f"{texto}  [{self.linha}:{self.coluna}]"


def desenhar(raiz: No) -> str:
    """Árvore em texto, com ├── └── │ e o papel de cada filho quando houver."""
    linhas = [raiz.rotulo()]

    def visitar(no: No, prefixo: str) -> None:
        papeis = PAPEIS.get(no.tipo, [])
        for i, filho in enumerate(no.filhos):
            ultimo = i == len(no.filhos) - 1
            papel = f"[{papeis[i]}] " if i < len(papeis) else ""
            linhas.append(prefixo + ("└── " if ultimo else "├── ") + papel + filho.rotulo())
            visitar(filho, prefixo + ("    " if ultimo else "│   "))

    visitar(raiz, "")
    return "\n".join(linhas)


def contar_nos(raiz: No) -> int:
    return 1 + sum(contar_nos(f) for f in raiz.filhos)
