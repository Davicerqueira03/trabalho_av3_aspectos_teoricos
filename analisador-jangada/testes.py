"""Testes do analisador. Execução: python testes.py   (ou: python -m unittest -v)

Só usa a biblioteca padrão (o PLY vem junto, na pasta ply/).
"""

from __future__ import annotations

import contextlib
import glob
import io
import os
import random
import unittest

import analisador
import lexico
import sintatico
from arvore import desenhar
from diagnosticos import LEXICO, SEMANTICO, SINTATICO

AQUI = os.path.dirname(os.path.abspath(__file__))


def erros(texto, fase=None):
    r = analisador.analisar(texto)
    return [d for d in r.erros if fase is None or d.fase == fase]


def avisos(texto):
    return analisador.analisar(texto).avisos


def simbolos(texto):
    r = analisador.analisar(texto)
    return [(s.nome, s.tipo, s.escopo, s.nivel, s.inicializada, s.usos) for s in r.tabela.simbolos]


# ====================================================================== léxico
class TestLexico(unittest.TestCase):
    def tipos(self, texto):
        lista, diag = lexico.tokenizar(texto)
        return [t.type for t in lista], diag

    def test_palavras_reservadas_e_identificadores(self):
        t, d = self.tipos("var x: int; se senao enquanto escreva verdadeiro falso e ou nao variavel")
        self.assertEqual(t, ["VAR", "ID", "DOIS_PONTOS", "INT", "PONTO_VIRGULA", "SE", "SENAO",
                             "ENQUANTO", "ESCREVA", "VERDADEIRO", "FALSO", "E", "OU", "NAO", "ID"])
        self.assertEqual(d, [])

    def test_acentos_em_identificadores_e_palavras(self):
        t, d = self.tipos("média senão não")
        self.assertEqual((t, d), (["ID", "SENAO", "NAO"], []))

    def test_numeros(self):
        for texto, tipo in [("0", "NUM_INT"), ("42", "NUM_INT"), ("3.14", "NUM_REAL"),
                            ("1e5", "NUM_REAL"), ("2.5E-3", "NUM_REAL"), ("7e+2", "NUM_REAL")]:
            with self.subTest(texto):
                lista, d = lexico.tokenizar(texto)
                self.assertEqual([(x.type, x.value) for x in lista], [(tipo, texto)])
                self.assertEqual(d, [])

    def test_numeros_malformados(self):
        for texto in ["1.", "2e", "3e+", "4.5e"]:
            with self.subTest(texto):
                _, d = lexico.tokenizar(texto)
                self.assertEqual(len(d), 1)
                self.assertIn("número malformado", d[0].mensagem)

    def test_operadores_de_dois_caracteres_vem_antes(self):
        t, _ = self.tipos("<= < >= > == = != + - * / %")
        self.assertEqual(t, ["MENOR_IGUAL", "MENOR", "MAIOR_IGUAL", "MAIOR", "IGUAL", "ATRIB",
                             "DIFERENTE", "MAIS", "MENOS", "VEZES", "DIVIDE", "RESTO"])

    def test_cadeias(self):
        for texto in ['""', '"abc"', r'"a\"b"', r'"\\"', r'"linha\nnova\t!"']:
            with self.subTest(texto):
                t, d = self.tipos(texto)
                self.assertEqual((t, d), (["CADEIA"], []))

    def test_cadeia_com_erro(self):
        _, d = lexico.tokenizar('"sem fim')
        self.assertIn("não terminada", d[0].mensagem)
        _, d = lexico.tokenizar(r'"\q"')
        self.assertIn("escape inválido", d[0].mensagem)

    def test_comentarios_sao_descartados(self):
        t, _ = self.tipos("x // comentário com ; e }\ny")
        self.assertEqual(t, ["ID", "ID"])

    def test_caractere_invalido_com_linha_e_coluna(self):
        lista, d = lexico.tokenizar("x = 1;\n  y @ 2;")
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0].linha, d[0].coluna, d[0].fase), (2, 5, LEXICO))
        self.assertEqual(len(lista), 7)                 # o @ é pulado; o resto segue

    def test_linhas_e_colunas(self):
        texto = "var a: int;\n\n  a = 10;"
        lista, _ = lexico.tokenizar(texto)
        pos = [(t.value, t.lineno, lexico.coluna(texto, t.lexpos)) for t in lista]
        self.assertEqual(pos[5:], [("a", 3, 3), ("=", 3, 5), ("10", 3, 7), (";", 3, 9)])


# ====================================================================== sintático
class TestSintatico(unittest.TestCase):
    def arvore(self, texto):
        raiz, diag = sintatico.analisar(texto)
        self.assertEqual(diag, [], diag)
        return raiz

    def expr(self, texto):
        """Árvore da expressão em forma de lista aninhada: [op, esq, dir] ou o valor."""
        def forma(no):
            if no.tipo in ("Literal", "Variavel"):
                return no.valor
            return [no.valor] + [forma(f) for f in no.filhos]
        return forma(self.arvore(f"x = {texto};").filhos[0].filhos[0])

    def test_gramatica_sem_conflitos_nem_avisos(self):
        self.assertEqual(sintatico.MENSAGENS_DO_GERADOR.mensagens, [])
        self.assertEqual(len(sintatico.gramatica()), 46)
        self.assertEqual(sintatico.numero_de_estados(), 89)

    def test_precedencia_aritmetica(self):
        self.assertEqual(self.expr("1 + 2 * 3"), ["+", "1", ["*", "2", "3"]])
        self.assertEqual(self.expr("(1 + 2) * 3"), ["*", ["+", "1", "2"], "3"])
        self.assertEqual(self.expr("8 - 4 - 2"), ["-", ["-", "8", "4"], "2"])   # à esquerda
        self.assertEqual(self.expr("-a * b"), ["*", ["-", "a"], "b"])

    def test_precedencia_logica(self):
        self.assertEqual(self.expr("a ou b e c"), ["ou", "a", ["e", "b", "c"]])
        self.assertEqual(self.expr("nao a e b"), ["e", ["nao", "a"], "b"])
        self.assertEqual(self.expr("a < b e c == d"), ["e", ["<", "a", "b"], ["==", "c", "d"]])

    def test_relacionais_nao_encadeiam(self):
        self.assertTrue(erros("x = 1 < 2 < 3;", SINTATICO))

    def test_comandos(self):
        raiz = self.arvore("""
            var a: int = 1;  var b: real;  var c: bool;  var d: texto = "x";
            a = a + 1;
            se (c) { escreva(a); }
            se (c) { } senao { b = 2.0; }
            se (c) { } senao se (nao c) { } senao { }
            enquanto (a < 10) { a = a + 1; }
            { var interno: int; }
        """)
        self.assertEqual([n.tipo for n in raiz.filhos],
                         ["Declaracao"] * 4 + ["Atribuicao", "Se", "Se", "Se", "Enquanto", "Bloco"])
        senao_se = raiz.filhos[7].filhos[2]
        self.assertEqual((senao_se.tipo, len(senao_se.filhos)), ("Se", 3))

    def test_programa_vazio(self):
        self.assertEqual(self.arvore("").filhos, [])
        self.assertEqual(self.arvore("// só comentário\n").filhos, [])

    def test_erros_com_posicao_e_esperado(self):
        casos = [
            ("var x: int = 1\nx = 2;", (2, 1), "esperado um operador ou ';'"),
            ("se (x > ) { }", (1, 9), "esperado uma expressão"),
            ("var x int;", (1, 7), "esperado ':'"),
            ("enquanto x > 0 { }", (1, 10), "esperado '('"),
            ("se (c) { } senao x = 1;", (1, 18), "esperado 'se' ou '{'"),
            ("var : int;", (1, 5), "esperado identificador"),
            ("{ x = 1;", (1, 9), "fim do arquivo inesperado"),
            ("}", (1, 1), "'}' inesperado"),
            ("x = 1 2;", (1, 7), "número '2' inesperado"),
            ("var x: inteiro;", (1, 8), "esperado um tipo"),
        ]
        for texto, pos, trecho in casos:
            with self.subTest(texto):
                e = erros(texto, SINTATICO)
                self.assertTrue(e)
                self.assertEqual((e[0].linha, e[0].coluna), pos)
                self.assertIn(trecho, e[0].mensagem)

    def test_recuperacao_reporta_varios_erros(self):
        texto = "x = ;\ny = 2 2;\nz = 3;\nescreva(;"
        e = erros(texto, SINTATICO)
        self.assertEqual([(d.linha, d.coluna) for d in e], [(1, 5), (2, 7), (4, 9)])

    def test_sem_semantica_quando_ha_erro_sintatico(self):
        r = analisador.analisar("x = ;")
        self.assertIsNone(r.tabela)
        self.assertFalse(r.erros_da_fase(SEMANTICO))


# ====================================================================== semântico
class TestSemantico(unittest.TestCase):
    def regra(self, texto):
        """Códigos das regras violadas, na ordem."""
        return [d.mensagem[-3:-1] for d in erros(texto, SEMANTICO)]

    def test_programa_correto_nao_tem_erros(self):
        texto = """var a: int = 1; var b: real = a * 2.5; var t: texto = "x" + "y";
                   var ok: bool = a < b e nao (t == "z") ou b >= 1;
                   se (ok) { escreva(t); } enquanto (a < 3) { a = a + 1; } escreva(a % 2);"""
        self.assertEqual(erros(texto), [])

    def test_S1_declaracao_duplicada(self):
        self.assertEqual(self.regra("var a: int; var a: real;"), ["S1"])
        self.assertEqual(self.regra("var a: int; { var a: int = 2; escreva(a); } escreva(a);"), [])

    def test_S2_nao_declarada(self):
        self.assertEqual(self.regra("x = 1;"), ["S2"])
        self.assertEqual(self.regra("escreva(y + 1);"), ["S2"])
        self.assertEqual(self.regra("var a: int = a + 1;"), ["S2"])     # ainda não existe
        self.assertEqual(self.regra("{ var a: int = 1; } escreva(a);"), ["S2"])   # fora do escopo
        self.assertEqual(self.regra("se (verdadeiro) { var a: int = 1; } senao { escreva(a); }"), ["S2"])

    def test_S3_tipos_na_atribuicao(self):
        self.assertEqual(self.regra("var r: real = 1;"), [])                # int vira real
        self.assertEqual(self.regra("var i: int = 1.5;"), ["S3"])
        self.assertEqual(self.regra('var i: int; i = "a";'), ["S3"])
        self.assertEqual(self.regra("var b: bool = 1;"), ["S3"])
        self.assertEqual(self.regra("var t: texto = verdadeiro;"), ["S3"])

    def test_S4_aritmeticos(self):
        self.assertEqual(self.regra('escreva(1 + "a");'), ["S4"])
        self.assertEqual(self.regra('escreva("a" - "b");'), ["S4"])
        self.assertEqual(self.regra("escreva(1.5 % 2);"), ["S4"])
        self.assertEqual(self.regra("escreva(verdadeiro * 2);"), ["S4"])
        self.assertEqual(self.regra('escreva("a" + "b");'), [])

    def test_S4_tipo_do_resultado(self):
        raiz = analisador.analisar("escreva(1 + 2); escreva(1 + 2.0); escreva(7 / 2); escreva(5 % 2);").arvore
        self.assertEqual([c.filhos[0].tipo_dado for c in raiz.filhos], ["int", "real", "int", "int"])

    def test_S5_relacionais(self):
        self.assertEqual(self.regra('escreva("a" < "b");'), ["S5"])
        self.assertEqual(self.regra('escreva(1 == "1");'), ["S5"])
        self.assertEqual(self.regra("escreva(verdadeiro < falso);"), ["S5"])
        self.assertEqual(self.regra('escreva(1 == 1.0); escreva("a" != "b"); escreva(falso == falso);'), [])

    def test_S6_logicos(self):
        self.assertEqual(self.regra("escreva(1 e verdadeiro);"), ["S6"])
        self.assertEqual(self.regra("escreva(nao 1);"), ["S6"])
        self.assertEqual(self.regra('escreva(falso ou "x");'), ["S6"])

    def test_S7_condicoes(self):
        self.assertEqual(self.regra("se (1) { }"), ["S7"])
        self.assertEqual(self.regra('enquanto ("sim") { }'), ["S7"])
        self.assertEqual(self.regra("se (verdadeiro) { } senao se (2.5) { }"), ["S7"])

    def test_S8_menos_unario(self):
        self.assertEqual(self.regra("escreva(-verdadeiro);"), ["S8"])
        self.assertEqual(self.regra("escreva(-2.5);"), [])

    def test_sem_erros_em_cascata(self):
        # um único erro na origem, mesmo com a expressão inválida usada em volta
        self.assertEqual(self.regra("var a: int = (fantasma + 1) * 2 - 3;"), ["S2"])
        self.assertEqual(self.regra('se (("a" + 1) > 2 e verdadeiro) { }'), ["S4"])
        self.assertEqual(self.regra('var t: texto = fantasma + "x";'), ["S2"])
        self.assertEqual(self.regra("se (fantasma) { }"), ["S2"])

    def test_varios_erros_no_mesmo_programa(self):
        texto = 'var a: int; var a: int; b = 1; se (a) { } escreva("x" * 2);'
        self.assertEqual(self.regra(texto), ["S1", "S2", "S7", "S4"])

    def test_erros_tem_linha_e_coluna(self):
        e = erros("var a: int = 1;\nse (a) {\n  escreva(a + verdadeiro);\n}", SEMANTICO)
        self.assertEqual([(d.linha, d.coluna) for d in e], [(2, 5), (3, 13)])

    def test_avisos(self):
        a = avisos("var a: int; escreva(a);")
        self.assertIn("(A1)", a[0].mensagem)
        a = avisos("var a: int = 1;")
        self.assertIn("(A2)", a[0].mensagem)
        a = avisos("var a: int = 1; { var a: int = 2; escreva(a); } escreva(a);")
        self.assertEqual([x.mensagem[-3:-1] for x in a], ["A3"])
        self.assertEqual(erros("var a: int; escreva(a);"), [])          # aviso não é erro

    def test_tabela_de_simbolos(self):
        texto = """var a: int = 1;
                   var b: real;
                   enquanto (a < 3) { var c: int = a; se (c > 1) { b = 2.0; escreva(b); } a = a + c; }
                   { var d: texto = "fim"; escreva(d); }"""
        self.assertEqual(simbolos(texto), [
            ("a", "int", "global", 0, True, 3),
            ("b", "real", "global", 0, True, 1),
            ("c", "int", "enquanto:3", 1, True, 2),
            ("d", "texto", "bloco:4", 1, True, 1),
        ])

    def test_arvore_anotada_com_tipos(self):
        raiz = analisador.analisar("var a: real = 1 + 2.5;").arvore
        texto = desenhar(raiz)
        self.assertIn("Binaria '+' : real", texto)
        self.assertIn("Literal 1 : int", texto)


# ====================================================================== programas aleatórios
class GeradorDeProgramas:
    """Gera programas Jangada corretos (bem tipados, variáveis declaradas antes do uso)."""

    TIPOS = ["int", "real", "bool", "texto"]

    def __init__(self, semente):
        self.rng = random.Random(semente)
        self.contador = 0

    def nome(self):
        self.contador += 1
        return f"v{self.contador}"

    def visiveis(self, escopos, tipo):
        vistos = {}
        for escopo in escopos:
            vistos.update(escopo)
        return [n for n, t in vistos.items() if t == tipo]

    def expr(self, tipo, escopos, prof=0):
        r = self.rng
        variaveis = self.visiveis(escopos, tipo)
        folha = prof >= 3 or r.random() < 0.3
        if folha:
            if variaveis and r.random() < 0.5:
                return r.choice(variaveis)
            return {"int": str(r.randint(0, 99)), "real": f"{r.randint(0, 9)}.{r.randint(0, 9)}",
                    "bool": r.choice(["verdadeiro", "falso"]), "texto": '"t"'}[tipo]
        p = prof + 1
        if tipo == "int":
            op = r.choice(["+", "-", "*", "/", "%"])
            if r.random() < 0.15:
                return f"-({self.expr('int', escopos, p)})"
            return f"({self.expr('int', escopos, p)} {op} {self.expr('int', escopos, p)})"
        if tipo == "real":
            a, b = r.choice([("real", "real"), ("real", "int"), ("int", "real")])
            return f"({self.expr(a, escopos, p)} {r.choice('+-*/')} {self.expr(b, escopos, p)})"
        if tipo == "texto":
            return f"({self.expr('texto', escopos, p)} + {self.expr('texto', escopos, p)})"
        escolha = r.random()                 # bool
        if escolha < 0.3:
            n = r.choice(["int", "real"])
            return f"({self.expr(n, escopos, p)} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {self.expr('real', escopos, p)})"
        if escolha < 0.5:
            t = r.choice(self.TIPOS)
            return f"({self.expr(t, escopos, p)} {r.choice(['==', '!='])} {self.expr(t, escopos, p)})"
        if escolha < 0.65:
            return f"nao {self.expr('bool', escopos, p)}"
        return f"({self.expr('bool', escopos, p)} {r.choice(['e', 'ou'])} {self.expr('bool', escopos, p)})"

    def comandos(self, escopos, prof, quantos):
        linhas = []
        for _ in range(quantos):
            linhas.append(self.comando(escopos, prof))
        return linhas

    def comando(self, escopos, prof):
        r = self.rng
        escolha = r.random()
        if escolha < 0.35 or not any(escopos[-1]) and escolha < 0.6:
            tipo = r.choice(self.TIPOS)
            nome = self.nome()
            valor = self.expr(tipo, escopos)
            escopos[-1][nome] = tipo                 # declarado depois de analisar o valor
            return f"var {nome}: {tipo} = {valor};"
        if escolha < 0.55:
            todos = [(n, t) for escopo in escopos for n, t in escopo.items()]
            if todos:
                nome, tipo = r.choice(todos)
                return f"{nome} = {self.expr(tipo, escopos)};"
        if escolha < 0.65:
            return f"escreva({self.expr(r.choice(self.TIPOS), escopos)});"
        if prof >= 2:
            return f"escreva({self.expr('int', escopos)});"
        corpo = lambda: " ".join(self.comandos(escopos + [{}], prof + 1, r.randint(0, 3)))
        if escolha < 0.8:
            texto = f"se ({self.expr('bool', escopos)}) {{ {corpo()} }}"
            if r.random() < 0.5:
                texto += f" senao {{ {corpo()} }}"
            return texto
        if escolha < 0.92:
            return f"enquanto ({self.expr('bool', escopos)}) {{ {corpo()} }}"
        return f"{{ {corpo()} }}"

    def programa(self):
        self.contador = 0
        return "\n".join(self.comandos([{}], 0, self.rng.randint(3, 12)))


class TestProgramasAleatorios(unittest.TestCase):
    def setUp(self):
        self.gerador = GeradorDeProgramas(2026)
        self.programas = [self.gerador.programa() for _ in range(300)]

    def test_programas_corretos_nao_tem_erros(self):
        for texto in self.programas:
            self.assertEqual(erros(texto), [], texto)

    def test_tirar_um_ponto_e_virgula_gera_erro_sintatico(self):
        rng = random.Random(7)
        for texto in self.programas:
            posicoes = [i for i, c in enumerate(texto) if c == ";"]
            i = rng.choice(posicoes)
            mutado = texto[:i] + " " + texto[i + 1:]
            self.assertTrue(erros(mutado, SINTATICO), mutado)

    def test_usar_variavel_inexistente_gera_um_erro_S2(self):
        rng = random.Random(9)
        for texto in self.programas:
            linhas = texto.split("\n")
            linhas.insert(rng.randrange(len(linhas) + 1), "escreva(fantasma);")
            e = erros("\n".join(linhas))
            self.assertEqual([d.mensagem for d in e], ["variável 'fantasma' não declarada (S2)"])


# ====================================================================== linha de comando
class TestInterface(unittest.TestCase):
    def rodar(self, argv):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(io.StringIO()):
            codigo = analisador.main(argv)
        return codigo, saida.getvalue()

    def caminho(self, nome):
        return os.path.join(AQUI, "exemplos", nome)

    def test_exemplos_validos_e_invalidos(self):
        validos = glob.glob(self.caminho("valido_*.jg"))
        invalidos = glob.glob(self.caminho("invalido_*.jg"))
        self.assertGreaterEqual(len(validos), 3)
        self.assertGreaterEqual(len(invalidos), 3)
        for c in validos:
            self.assertEqual(self.rodar([c])[0], 0, c)
        for c in invalidos:
            self.assertEqual(self.rodar([c])[0], 1, c)

    def test_cada_exemplo_invalido_falha_na_fase_certa(self):
        for fase, nome in [(LEXICO, "invalido_lexico.jg"), (SINTATICO, "invalido_sintatico.jg"),
                           (SEMANTICO, "invalido_semantico.jg")]:
            with open(self.caminho(nome), encoding="utf-8") as f:
                r = analisador.analisar(f.read())
            self.assertTrue(r.erros)
            self.assertEqual({d.fase for d in r.erros}, {fase}, nome)

    def test_saida_tem_todas_as_secoes(self):
        _, txt = self.rodar([self.caminho("valido_media.jg")])
        for secao in ("ANÁLISE LÉXICA", "ÁRVORE SINTÁTICA", "TABELA DE SÍMBOLOS",
                      "ERROS E AVISOS", "RESULTADO"):
            self.assertIn(f"=== {secao}", txt)
        self.assertIn("SEM ERROS", txt)
        self.assertIn("├── ", txt)

    def test_tokens_resumo_gramatica_e_uso(self):
        self.assertIn("NUM_REAL", self.rodar(["--tokens", self.caminho("valido_media.jg")])[1])
        codigo, txt = self.rodar(["--resumo", self.caminho("*.jg")])
        self.assertEqual(codigo, 1)
        self.assertIn("=== RESUMO ===", txt)
        self.assertIn("0 conflito", self.rodar(["--gramatica"])[1])
        self.assertEqual(self.rodar([])[0], 2)
        self.assertEqual(self.rodar([self.caminho("nao_existe.jg")])[0], 2)

    def test_lalr_grava_parser_out(self):
        import tempfile
        anterior = os.getcwd()
        with tempfile.TemporaryDirectory() as pasta:
            os.chdir(pasta)
            try:
                self.assertEqual(self.rodar(["--lalr"])[0], 0)
                with open("parser.out", encoding="utf-8") as f:
                    conteudo = f.read()
            finally:
                os.chdir(anterior)
        self.assertEqual(conteudo.count("\nstate "), 89)
        self.assertNotIn("conflict", conteudo.lower())

    def test_arquivo_com_bom(self):
        caminho = os.path.join(AQUI, "_bom_temporario.jg")
        try:
            with open(caminho, "w", encoding="utf-8-sig") as f:
                f.write("var a: int = 1; escreva(a);")
            self.assertEqual(self.rodar([caminho])[0], 0)
        finally:
            os.remove(caminho)


if __name__ == "__main__":
    unittest.main(verbosity=1)
