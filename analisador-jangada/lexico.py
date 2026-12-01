"""Especificação léxica da linguagem Jangada (o equivalente ao arquivo .flex).

O gerador PLY (ply.lex) lê os nomes `t_...` deste módulo e monta, a partir das
expressões regulares, o analisador léxico. Assim como no JFlex:
- as regras escritas como função são tentadas na ordem em que aparecem no arquivo;
- as escritas como texto vêm depois, das mais longas para as mais curtas
  (por isso `<=` é reconhecido antes de `<`, e `==` antes de `=`).

Cada erro léxico é registrado com linha e coluna, e a análise continua.
"""

from __future__ import annotations

import ply.lex as lex

from diagnosticos import LEXICO, Diagnostico

# ---------------------------------------------------------------- palavras reservadas
RESERVADAS = {
    "var": "VAR",
    "int": "INT", "real": "REAL", "bool": "BOOL", "texto": "TEXTO",
    "se": "SE", "senao": "SENAO", "senão": "SENAO",
    "enquanto": "ENQUANTO",
    "escreva": "ESCREVA",
    "verdadeiro": "VERDADEIRO", "falso": "FALSO",
    "e": "E", "ou": "OU", "nao": "NAO", "não": "NAO",
}

# ---------------------------------------------------------------- tokens
tokens = (
    "ID", "NUM_INT", "NUM_REAL", "CADEIA",
    "MAIS", "MENOS", "VEZES", "DIVIDE", "RESTO",
    "IGUAL", "DIFERENTE", "MENOR", "MENOR_IGUAL", "MAIOR", "MAIOR_IGUAL",
    "ATRIB", "ABRE_PAR", "FECHA_PAR", "ABRE_CHAVE", "FECHA_CHAVE",
    "PONTO_VIRGULA", "DOIS_PONTOS",
) + tuple(sorted(set(RESERVADAS.values())))

# Símbolos simples (regras em texto)
t_MAIS = r"\+"
t_MENOS = r"-"
t_VEZES = r"\*"
t_DIVIDE = r"/"
t_RESTO = r"%"
t_IGUAL = r"=="
t_DIFERENTE = r"!="
t_MENOR_IGUAL = r"<="
t_MAIOR_IGUAL = r">="
t_MENOR = r"<"
t_MAIOR = r">"
t_ATRIB = r"="
t_ABRE_PAR = r"\("
t_FECHA_PAR = r"\)"
t_ABRE_CHAVE = r"\{"
t_FECHA_CHAVE = r"\}"
t_PONTO_VIRGULA = r";"
t_DOIS_PONTOS = r":"

t_ignore = " \t\r"                      # espaços são descartados


def coluna(texto: str, posicao: int) -> int:
    """Coluna (a partir de 1) do caractere na posição `posicao` do texto."""
    return posicao - texto.rfind("\n", 0, posicao)


def _erro(t, mensagem: str) -> None:
    t.lexer.diagnosticos.append(
        Diagnostico(LEXICO, t.lineno, coluna(t.lexer.lexdata, t.lexpos), mensagem))


# ---------------------------------------------------------------- regras (em ordem)
def t_COMENTARIO(t):
    r"//[^\n]*"
    # comentário até o fim da linha: não gera token


def t_NUMERO_MALFORMADO(t):
    r"\d+\.(?!\d)|\d+(\.\d+)?[eE](?![+-]?\d)[+-]?"
    _erro(t, f"número malformado '{t.value}' (faltam dígitos depois de '.' ou do expoente)")
    t.type = "NUM_REAL"                 # segue como número para não gerar erros em cascata
    return t


def t_NUM_REAL(t):
    r"\d+\.\d+([eE][+-]?\d+)?|\d+[eE][+-]?\d+"
    return t


def t_NUM_INT(t):
    r"\d+"
    return t


ESCAPES_VALIDOS = {'"', "\\", "n", "t"}


def t_CADEIA(t):
    r'"([^"\\\n]|\\.)*"'
    i = 1
    while i < len(t.value) - 1:
        if t.value[i] == "\\":
            if t.value[i + 1] not in ESCAPES_VALIDOS:
                _erro(t, f"escape inválido '\\{t.value[i + 1]}' na cadeia (use \\\" \\\\ \\n ou \\t)")
            i += 2
        else:
            i += 1
    return t


def t_CADEIA_NAO_TERMINADA(t):
    r'"([^"\\\n]|\\.)*'
    _erro(t, "cadeia não terminada (falta a aspa de fechamento nesta linha)")
    t.type = "CADEIA"                   # segue como cadeia para não gerar erros em cascata
    return t


def t_ID(t):
    r"[^\W\d]\w*"
    t.type = RESERVADAS.get(t.value, "ID")
    return t


def t_nova_linha(t):
    r"\n+"
    t.lexer.lineno += len(t.value)


def t_error(t):
    _erro(t, f"caractere inválido '{t.value[0]}'")
    t.lexer.skip(1)


# ---------------------------------------------------------------- uso
_BASE = lex.lex(errorlog=lex.NullLogger())


def novo_lexer(texto: str):
    """Um analisador léxico novo, já com o texto, a linha 1 e a lista de erros vazia."""
    lx = _BASE.clone()
    lx.lineno = 1
    lx.diagnosticos = []
    lx.input(texto)
    return lx


def tokenizar(texto: str):
    """Lista de tokens e lista de erros léxicos (usado no modo --tokens e nos testes)."""
    lx = novo_lexer(texto)
    lista = list(iter(lx.token, None))
    return lista, lx.diagnosticos
