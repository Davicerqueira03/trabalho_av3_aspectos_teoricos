"""Analisador integrado (léxico + sintático + semântico) da linguagem Jangada.

Uso:
    python analisador.py ARQUIVO [ARQUIVO ...]   analisa arquivos .jg (aceita curingas: exemplos/*.jg)
    python analisador.py --tokens ARQUIVO        também lista os tokens
    python analisador.py --resumo ARQUIVO ...    só o resultado de cada arquivo
    python analisador.py --gramatica             imprime a gramática gerada e o tamanho da tabela LALR
    python analisador.py --lalr                  grava parser.out (estados e ações LALR gerados pelo PLY)

Código de saída: 0 = nenhum erro (avisos são permitidos), 1 = algum erro, 2 = erro de uso.
"""

from __future__ import annotations

import argparse
import glob
import sys
from dataclasses import dataclass, field

import arvore
import lexico
import sintatico
from diagnosticos import LEXICO, SEMANTICO, SINTATICO, ordenar
from semantico import AnalisadorSemantico, TabelaDeSimbolos


@dataclass
class Resultado:
    texto: str
    arvore: object = None
    tabela: TabelaDeSimbolos | None = None
    diagnosticos: list = field(default_factory=list)

    @property
    def erros(self):
        return [d for d in self.diagnosticos if not d.aviso]

    @property
    def avisos(self):
        return [d for d in self.diagnosticos if d.aviso]

    def erros_da_fase(self, fase):
        return [d for d in self.erros if d.fase == fase]

    @property
    def semantica_executada(self) -> bool:
        return self.tabela is not None


def analisar(texto: str) -> Resultado:
    """As três fases em sequência. A semântica só roda sobre uma árvore sem erros."""
    raiz, diagnosticos = sintatico.analisar(texto)
    r = Resultado(texto, raiz, None, list(diagnosticos))
    if r.erros or raiz is None:
        return r
    semantica = AnalisadorSemantico()
    semantica.analisar(raiz)
    r.tabela = semantica.tabela
    r.diagnosticos += semantica.diagnosticos
    return r


# ------------------------------------------------------------------ impressão
def secao(titulo: str) -> None:
    print(f"\n=== {titulo} ===")


def mostrar_codigo(texto: str) -> None:
    linhas = texto.split("\n")
    if linhas and linhas[-1] == "":
        linhas.pop()
    for i, linha in enumerate(linhas, 1):
        print(f"{i:>4} | {linha}")


def mostrar_tokens(texto: str) -> None:
    lista, _ = lexico.tokenizar(texto)
    print(f"{'#':>4}  {'pos':<7} {'token':<14} lexema")
    for i, t in enumerate(lista, 1):
        print(f"{i:>4}  {f'{t.lineno}:{lexico.coluna(texto, t.lexpos)}':<7} {t.type:<14} {t.value}")


def mostrar_tabela(tabela: TabelaDeSimbolos) -> None:
    if not tabela.simbolos:
        print("(nenhuma variável declarada)")
        return
    cab = ["nome", "tipo", "escopo", "nível", "declarada", "inicializada", "usos"]
    linhas = [[s.nome, s.tipo, s.escopo, str(s.nivel), s.declarada_em,
               "sim" if s.inicializada else "não", str(s.usos)] for s in tabela.simbolos]
    larguras = [max(len(c), *(len(l[i]) for l in linhas)) for i, c in enumerate(cab)]
    print("  ".join(c.ljust(w) for c, w in zip(cab, larguras)).rstrip())
    print("  ".join("-" * w for w in larguras))
    for l in linhas:
        print("  ".join(v.ljust(w) for v, w in zip(l, larguras)).rstrip())


def resumo_dos_erros(r: Resultado) -> str:
    partes = []
    for fase in (LEXICO, SINTATICO, SEMANTICO):
        n = len(r.erros_da_fase(fase))
        if n:
            partes.append(f"{n} {fase}" + ("s" if n > 1 else ""))
    return ", ".join(partes)


def processar(caminho: str, texto: str, com_tokens: bool, resumido: bool) -> Resultado:
    r = analisar(texto)
    if resumido:
        return r
    print("=" * 72)
    print(f"ARQUIVO: {caminho}")
    print("=" * 72)
    mostrar_codigo(texto)

    secao("ANÁLISE LÉXICA")
    if com_tokens:
        mostrar_tokens(texto)
    n_tokens = len(lexico.tokenizar(texto)[0])
    print(f"{n_tokens} tokens, {len(r.erros_da_fase(LEXICO))} erro(s) léxico(s)")

    secao("ÁRVORE SINTÁTICA" + (" (anotada com os tipos)" if r.semantica_executada else ""))
    if r.erros_da_fase(LEXICO) or r.erros_da_fase(SINTATICO) or r.arvore is None:
        print("(não exibida: o código tem erros léxicos ou sintáticos, então a árvore está incompleta)")
    else:
        print(arvore.desenhar(r.arvore))

    secao("TABELA DE SÍMBOLOS")
    if r.semantica_executada:
        mostrar_tabela(r.tabela)
    else:
        print("(não preenchida: a análise semântica só roda sem erros léxicos e sintáticos)")

    secao("ERROS E AVISOS")
    if r.diagnosticos:
        for d in ordenar(r.diagnosticos):
            print(f"  {d}")
    else:
        print("(nenhum)")

    secao("RESULTADO")
    avisos = f" ({len(r.avisos)} aviso(s))" if r.avisos else ""
    if r.erros:
        print(f"COM ERROS — {len(r.erros)} erro(s): {resumo_dos_erros(r)}{avisos}")
    else:
        print(f"SEM ERROS — código aceito nas três fases{avisos}")
    print()
    return r


def mostrar_gramatica() -> None:
    print("=== GRAMÁTICA (produções registradas pelo PLY) ===")
    for i, prod in enumerate(sintatico.gramatica(), 1):
        print(f"  ({i:2}) {prod}")
    conflitos = [m for m in sintatico.MENSAGENS_DO_GERADOR.mensagens if "conflict" in m]
    print(f"\nTabela LALR(1): {sintatico.numero_de_estados()} estados, "
          f"{len(conflitos)} conflito(s)")


def ler(caminho: str) -> str:
    with open(caminho, encoding="utf-8-sig") as f:      # utf-8-sig descarta o BOM do Windows
        return f.read()


def main(argv=None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")            # acentos e ├── no console do Windows

    ap = argparse.ArgumentParser(description="Analisador léxico, sintático e semântico da linguagem Jangada.")
    ap.add_argument("arquivos", nargs="*", help="arquivos .jg (aceita curingas)")
    ap.add_argument("--tokens", action="store_true", help="lista os tokens de cada arquivo")
    ap.add_argument("--resumo", action="store_true", help="só o resultado de cada arquivo")
    ap.add_argument("--gramatica", action="store_true", help="imprime a gramática e a tabela LALR")
    ap.add_argument("--lalr", action="store_true", help="grava parser.out com os estados LALR")
    args = ap.parse_args(argv)

    if args.gramatica:
        mostrar_gramatica()
        return 0
    if args.lalr:
        caminho = sintatico.gerar_relatorio_lalr(".")
        print(f"tabela LALR gravada em {caminho} ({sintatico.numero_de_estados()} estados)")
        return 0
    if not args.arquivos:
        ap.print_usage()
        print("informe ao menos um arquivo, por exemplo: python analisador.py exemplos/valido_media.jg")
        return 2

    caminhos = []
    for padrao in args.arquivos:
        achados = sorted(glob.glob(padrao))
        caminhos.extend(achados if achados else [padrao])

    resultados = []
    for c in caminhos:
        try:
            texto = ler(c)
        except OSError as erro:
            print(f"não foi possível abrir {c}: {erro.strerror}", file=sys.stderr)
            return 2
        resultados.append((c, processar(c, texto, args.tokens, args.resumo)))

    if len(resultados) > 1 or args.resumo:
        print("=== RESUMO ===")
        for c, r in resultados:
            situacao = f"COM ERROS ({resumo_dos_erros(r)})" if r.erros else "SEM ERROS"
            avisos = f", {len(r.avisos)} aviso(s)" if r.avisos else ""
            print(f"{situacao + avisos:<40} {c}")
    return 1 if any(r.erros for _, r in resultados) else 0


if __name__ == "__main__":
    sys.exit(main())
