"""Especificação sintática da linguagem Jangada (o equivalente ao arquivo .cup).

O gerador PLY (ply.yacc) lê as produções escritas nas docstrings das funções `p_...`,
monta as tabelas LALR(1) e devolve o analisador sintático. Cada função é a ação
semântica da sua produção: ela constrói o nó da árvore sintática (AST).

A tabela `precedence` resolve as ambiguidades das expressões, do menos para o mais
prioritário, como a seção `precedence` de um arquivo .cup.
"""

from __future__ import annotations

import ply.yacc as yacc

from arvore import No
from diagnosticos import SINTATICO, Diagnostico
from lexico import coluna, novo_lexer, tokens  # noqa: F401  (o PLY precisa de `tokens`)

start = "programa"

precedence = (
    ("left", "OU"),
    ("left", "E"),
    ("right", "NAO"),
    ("nonassoc", "IGUAL", "DIFERENTE", "MENOR", "MENOR_IGUAL", "MAIOR", "MAIOR_IGUAL"),
    ("left", "MAIS", "MENOS"),
    ("left", "VEZES", "DIVIDE", "RESTO"),
    ("right", "UMENOS"),            # menos unário (pseudo-token usado com %prec)
)


def _pos(p, i):
    """Linha e coluna do i-ésimo símbolo (terminal) da produção."""
    return p.lineno(i), coluna(p.lexer.lexdata, p.lexpos(i))


# ---------------------------------------------------------------- programa e comandos
def p_programa(p):
    "programa : lista_comandos"
    p[0] = No("Programa", 1, 1, filhos=p[1])


def p_lista_comandos(p):
    """lista_comandos : lista_comandos comando
                      | vazio"""
    if len(p) == 3:
        if p[2] is not None:            # comando com erro sintático não entra na árvore
            p[1].append(p[2])
        p[0] = p[1]
    else:
        p[0] = []


def p_vazio(p):
    "vazio :"


def p_comando(p):
    """comando : declaracao
               | atribuicao
               | condicional
               | repeticao
               | escrita
               | bloco"""
    p[0] = p[1]


def p_comando_erro(p):
    "comando : error PONTO_VIRGULA"
    # recuperação de erro: descarta tudo até o próximo ';' e segue analisando
    p[0] = None


def p_declaracao(p):
    """declaracao : VAR ID DOIS_PONTOS tipo PONTO_VIRGULA
                  | VAR ID DOIS_PONTOS tipo ATRIB expressao PONTO_VIRGULA"""
    no = No("Declaracao", *_pos(p, 2), valor=p[2], tipo_declarado=p[4])
    if len(p) == 8:
        no.filhos.append(p[6])
    p[0] = no


def p_tipo(p):
    """tipo : INT
            | REAL
            | BOOL
            | TEXTO"""
    p[0] = p[1]


def p_atribuicao(p):
    "atribuicao : ID ATRIB expressao PONTO_VIRGULA"
    p[0] = No("Atribuicao", *_pos(p, 1), valor=p[1], filhos=[p[3]])


def p_condicional(p):
    """condicional : SE ABRE_PAR expressao FECHA_PAR bloco
                   | SE ABRE_PAR expressao FECHA_PAR bloco SENAO bloco
                   | SE ABRE_PAR expressao FECHA_PAR bloco SENAO condicional"""
    p[0] = No("Se", *_pos(p, 1), filhos=[p[3], p[5]] + ([p[7]] if len(p) == 8 else []))


def p_repeticao(p):
    "repeticao : ENQUANTO ABRE_PAR expressao FECHA_PAR bloco"
    p[0] = No("Enquanto", *_pos(p, 1), filhos=[p[3], p[5]])


def p_escrita(p):
    "escrita : ESCREVA ABRE_PAR expressao FECHA_PAR PONTO_VIRGULA"
    p[0] = No("Escreva", *_pos(p, 1), filhos=[p[3]])


def p_bloco(p):
    "bloco : ABRE_CHAVE lista_comandos FECHA_CHAVE"
    p[0] = No("Bloco", *_pos(p, 1), filhos=p[2])


# ---------------------------------------------------------------- expressões
def p_expressao_binaria(p):
    """expressao : expressao OU expressao
                 | expressao E expressao
                 | expressao IGUAL expressao
                 | expressao DIFERENTE expressao
                 | expressao MENOR expressao
                 | expressao MENOR_IGUAL expressao
                 | expressao MAIOR expressao
                 | expressao MAIOR_IGUAL expressao
                 | expressao MAIS expressao
                 | expressao MENOS expressao
                 | expressao VEZES expressao
                 | expressao DIVIDE expressao
                 | expressao RESTO expressao"""
    p[0] = No("Binaria", *_pos(p, 2), valor=p[2], filhos=[p[1], p[3]])


def p_expressao_unaria(p):
    """expressao : NAO expressao
                 | MENOS expressao %prec UMENOS"""
    p[0] = No("Unaria", *_pos(p, 1), valor=p[1], filhos=[p[2]])


def p_expressao_parenteses(p):
    "expressao : ABRE_PAR expressao FECHA_PAR"
    p[0] = p[2]


TIPO_DO_LITERAL = {"NUM_INT": "int", "NUM_REAL": "real", "CADEIA": "texto",
                   "VERDADEIRO": "bool", "FALSO": "bool"}


def p_expressao_literal(p):
    """expressao : NUM_INT
                 | NUM_REAL
                 | CADEIA
                 | VERDADEIRO
                 | FALSO"""
    tipo = TIPO_DO_LITERAL[p.slice[1].type]
    p[0] = No("Literal", *_pos(p, 1), valor=p[1], tipo_dado=tipo)


def p_expressao_variavel(p):
    "expressao : ID"
    p[0] = No("Variavel", *_pos(p, 1), valor=p[1])


# ---------------------------------------------------------------- erros sintáticos
NOME_DO_TOKEN = {
    "PONTO_VIRGULA": "';'", "DOIS_PONTOS": "':'", "ATRIB": "'='",
    "ABRE_PAR": "'('", "FECHA_PAR": "')'", "ABRE_CHAVE": "'{'", "FECHA_CHAVE": "'}'",
    "MAIS": "'+'", "MENOS": "'-'", "VEZES": "'*'", "DIVIDE": "'/'", "RESTO": "'%'",
    "IGUAL": "'=='", "DIFERENTE": "'!='", "MENOR": "'<'", "MENOR_IGUAL": "'<='",
    "MAIOR": "'>'", "MAIOR_IGUAL": "'>='",
    "ID": "identificador", "NUM_INT": "número", "NUM_REAL": "número", "CADEIA": "cadeia",
    "$end": "fim do arquivo",
}
INICIO_DE_EXPRESSAO = {"ID", "NUM_INT", "NUM_REAL", "CADEIA", "VERDADEIRO", "FALSO",
                       "ABRE_PAR", "MENOS", "NAO"}
INICIO_DE_COMANDO = {"VAR", "ID", "SE", "ENQUANTO", "ESCREVA", "ABRE_CHAVE"}
OPERADORES = {"MAIS", "MENOS", "VEZES", "DIVIDE", "RESTO", "IGUAL", "DIFERENTE", "MENOR",
              "MENOR_IGUAL", "MAIOR", "MAIOR_IGUAL", "E", "OU"}
TIPOS = {"INT", "REAL", "BOOL", "TEXTO"}


def nome_do_token(nome: str) -> str:
    return NOME_DO_TOKEN.get(nome, f"'{nome.lower()}'")


def descrever_esperados(esperados: set) -> str:
    """Resume em português os tokens que a tabela LALR aceitaria naquele ponto."""
    esperados = set(esperados) - {"error"}
    partes = []
    if INICIO_DE_COMANDO <= esperados:
        partes.append("um comando")
        esperados -= INICIO_DE_COMANDO
    if INICIO_DE_EXPRESSAO <= esperados:
        partes.append("uma expressão")
        esperados -= INICIO_DE_EXPRESSAO
    if {"MAIS", "VEZES"} <= esperados:
        partes.append("um operador")
        esperados -= OPERADORES
    if TIPOS <= esperados:
        partes.append("um tipo (int, real, bool, texto)")
        esperados -= TIPOS
    partes += sorted(nome_do_token(t) for t in esperados)
    if len(partes) > 6:
        partes = partes[:6] + ["…"]
    return " ou ".join(partes)


def descrever_token(t) -> str:
    if t.type in ("ID", "NUM_INT", "NUM_REAL", "CADEIA"):
        return f"{nome_do_token(t.type)} '{t.value}'"
    return f"'{t.value}'"


def _viavel(pilha_de_estados: list, token: str) -> bool:
    """O parser conseguiria consumir `token` a partir desta pilha? Simula as reduções
    (sem alterar a pilha real) até um deslocamento (sim) ou uma ausência de ação (não)."""
    pilha = list(pilha_de_estados)
    for _ in range(1000):
        acao = _PARSER.action[pilha[-1]].get(token)
        if acao is None:
            return False
        if acao >= 0:                   # deslocamento (> 0) ou aceitação (0)
            return True
        producao = _PARSER.productions[-acao]
        if producao.len:
            del pilha[-producao.len:]
        destino = _PARSER.goto[pilha[-1]].get(producao.name)
        if destino is None:
            return False
        pilha.append(destino)
    return False


def tokens_esperados() -> set:
    """Tokens que seriam aceitos no ponto do erro (calculado sobre a pilha LALR atual)."""
    candidatos = set(tokens) | {"$end"}
    return {t for t in candidatos if _viavel(_PARSER.statestack, t)}


def p_error(t):
    lx = _contexto["lexer"]
    esperado = descrever_esperados(tokens_esperados())
    if t is None:
        texto = lx.lexdata
        linha = texto.count("\n") + 1
        col = len(texto) - texto.rfind("\n")
        mensagem = "fim do arquivo inesperado"
    else:
        linha, col = t.lineno, coluna(lx.lexdata, t.lexpos)
        mensagem = f"{descrever_token(t)} inesperado"
    if esperado:
        mensagem += f"; esperado {esperado}"
    lx.diagnosticos.append(Diagnostico(SINTATICO, linha, col, mensagem))


# ---------------------------------------------------------------- geração do analisador
class _Registro:
    """Recebe as mensagens do gerador (conflitos, tokens não usados etc.)."""

    def __init__(self):
        self.mensagens = []

    def _guardar(self, msg, *args, **kwargs):
        self.mensagens.append(msg % args if args else msg)

    debug = info = warning = error = critical = _guardar


MENSAGENS_DO_GERADOR = _Registro()
_PARSER = yacc.yacc(start=start, write_tables=False, debug=False,
                    errorlog=MENSAGENS_DO_GERADOR)
_contexto = {"lexer": None}


def gramatica() -> list[str]:
    """Produções numeradas, como o PLY as registrou (a produção 0 é a inicial aumentada)."""
    return [str(prod) for prod in _PARSER.productions[1:]]


def numero_de_estados() -> int:
    return len(_PARSER.action)


def gerar_relatorio_lalr(pasta: str) -> str:
    """Gera o arquivo parser.out do PLY (estados e ações LALR) na pasta indicada."""
    import os
    registro = _Registro()
    yacc.yacc(start=start, write_tables=False, debug=True, debugfile="parser.out",
              outputdir=pasta, errorlog=registro)
    return os.path.join(pasta, "parser.out")


def analisar(texto: str):
    """Análise léxica + sintática. Devolve (árvore ou None, lista de diagnósticos)."""
    lx = novo_lexer(texto)
    _contexto["lexer"] = lx
    arvore = _PARSER.parse(lexer=lx)
    return arvore, lx.diagnosticos
