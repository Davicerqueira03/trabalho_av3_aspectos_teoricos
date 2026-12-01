"""Análise semântica: tabela de símbolos com escopos e verificação de tipos.

A análise percorre a árvore sintática uma vez, de cima para baixo e da esquerda para a
direita. Cada bloco `{ ... }` abre um escopo novo, empilhado sobre o anterior; ao sair
do bloco, o escopo é desempilhado. A busca de um nome começa no escopo do topo e desce
até o global, de modo que um bloco interno enxerga as variáveis dos blocos externos.

Regras (os códigos aparecem no relatório e nos testes):
  S1  uma variável não pode ser declarada duas vezes no mesmo escopo
  S2  toda variável usada ou atribuída precisa ter sido declarada antes, num escopo visível
  S3  o valor atribuído (ou o valor inicial) precisa ter o tipo da variável;
      a única conversão automática é de int para real
  S4  + - * / exigem operandos numéricos (resultado real se algum for real, senão int);
      + também concatena texto com texto; % exige dois int
  S5  < <= > >= exigem números; == e != exigem tipos compatíveis; o resultado é bool
  S6  e, ou e nao exigem bool
  S7  a condição de se e de enquanto precisa ser bool
  S8  o menos unário exige número
Avisos (não impedem a aceitação):
  A1  variável lida antes de receber valor
  A2  variável declarada e nunca lida
  A3  declaração que esconde uma variável de mesmo nome de um escopo externo
"""

from __future__ import annotations

from dataclasses import dataclass, field

from diagnosticos import SEMANTICO, Diagnostico

NUMERICOS = {"int", "real"}
ERRO = "erro"            # tipo de uma expressão que já gerou erro: evita erros em cascata


@dataclass(eq=False)
class Simbolo:
    nome: str
    tipo: str
    escopo: str
    nivel: int
    linha: int
    coluna: int
    inicializada: bool = False
    usos: int = 0
    _ja_avisou: bool = field(default=False, repr=False)

    @property
    def declarada_em(self) -> str:
        return f"{self.linha}:{self.coluna}"


class TabelaDeSimbolos:
    """Pilha de escopos. Cada escopo é um dicionário nome → Símbolo."""

    def __init__(self):
        self.pilha: list[tuple[str, dict]] = []
        self.simbolos: list[Simbolo] = []          # todos, na ordem de declaração
        self.abrir("global")

    @property
    def nivel(self) -> int:
        return len(self.pilha) - 1

    def abrir(self, nome: str) -> None:
        self.pilha.append((nome, {}))

    def fechar(self) -> list[Simbolo]:
        return list(self.pilha.pop()[1].values())

    def buscar_no_escopo_atual(self, nome: str):
        return self.pilha[-1][1].get(nome)

    def buscar(self, nome: str, a_partir_de: int = 0):
        """Procura do escopo mais interno para o mais externo."""
        for _, simbolos in reversed(self.pilha[: len(self.pilha) - a_partir_de]):
            if nome in simbolos:
                return simbolos[nome]
        return None

    def declarar(self, nome, tipo, linha, coluna, inicializada) -> Simbolo:
        s = Simbolo(nome, tipo, self.pilha[-1][0], self.nivel, linha, coluna, inicializada)
        self.pilha[-1][1][nome] = s
        self.simbolos.append(s)
        return s


class AnalisadorSemantico:
    def __init__(self):
        self.tabela = TabelaDeSimbolos()
        self.diagnosticos: list[Diagnostico] = []

    # -------------------------------------------------------------- utilidades
    def _erro(self, no, mensagem):
        self.diagnosticos.append(Diagnostico(SEMANTICO, no.linha, no.coluna, mensagem))

    def _aviso(self, linha, coluna, mensagem):
        self.diagnosticos.append(Diagnostico(SEMANTICO, linha, coluna, mensagem, aviso=True))

    @staticmethod
    def compativel(destino: str, origem: str) -> bool:
        return origem == ERRO or destino == origem or (destino == "real" and origem == "int")

    # -------------------------------------------------------------- comandos
    def analisar(self, programa) -> None:
        for comando in programa.filhos:
            self.comando(comando)
        self._avisar_nao_usadas(self.tabela.fechar())

    def _bloco(self, bloco, nome_do_escopo: str) -> None:
        self.tabela.abrir(nome_do_escopo)
        for comando in bloco.filhos:
            self.comando(comando)
        self._avisar_nao_usadas(self.tabela.fechar())

    def _avisar_nao_usadas(self, simbolos) -> None:
        for s in simbolos:
            if s.usos == 0:
                self._aviso(s.linha, s.coluna, f"variável '{s.nome}' declarada e nunca lida (A2)")

    def comando(self, no) -> None:
        metodo = getattr(self, "_cmd_" + no.tipo)
        metodo(no)

    def _cmd_Declaracao(self, no) -> None:
        nome, tipo = no.valor, no.tipo_declarado
        if no.filhos:                       # o valor inicial é analisado antes de declarar
            origem = self.expressao(no.filhos[0])
            if not self.compativel(tipo, origem):
                self._erro(no.filhos[0], f"valor inicial de '{nome}' deveria ser {tipo}, "
                                         f"mas é {origem} (S3)")
        anterior = self.tabela.buscar_no_escopo_atual(nome)
        if anterior is not None:
            self._erro(no, f"variável '{nome}' já declarada neste escopo em "
                           f"{anterior.declarada_em} (S1)")
            return
        externa = self.tabela.buscar(nome)
        if externa is not None:
            self._aviso(no.linha, no.coluna, f"'{nome}' esconde a variável declarada em "
                                             f"{externa.declarada_em} no escopo {externa.escopo} (A3)")
        self.tabela.declarar(nome, tipo, no.linha, no.coluna, inicializada=bool(no.filhos))

    def _cmd_Atribuicao(self, no) -> None:
        origem = self.expressao(no.filhos[0])
        simbolo = self.tabela.buscar(no.valor)
        if simbolo is None:
            self._erro(no, f"variável '{no.valor}' não declarada (S2)")
            return
        if not self.compativel(simbolo.tipo, origem):
            self._erro(no.filhos[0], f"não é possível atribuir {origem} à variável "
                                     f"'{no.valor}' do tipo {simbolo.tipo} (S3)")
        simbolo.inicializada = True

    def _condicao(self, no, comando: str) -> None:
        tipo = self.expressao(no)
        if tipo not in ("bool", ERRO):
            self._erro(no, f"a condição do '{comando}' deve ser bool, mas é {tipo} (S7)")

    def _cmd_Se(self, no) -> None:
        self._condicao(no.filhos[0], "se")
        self._bloco(no.filhos[1], f"se:{no.linha}")
        if len(no.filhos) == 3:
            senao = no.filhos[2]
            if senao.tipo == "Bloco":
                self._bloco(senao, f"senão:{senao.linha}")
            else:                           # senao se (...)
                self._cmd_Se(senao)

    def _cmd_Enquanto(self, no) -> None:
        self._condicao(no.filhos[0], "enquanto")
        self._bloco(no.filhos[1], f"enquanto:{no.linha}")

    def _cmd_Escreva(self, no) -> None:
        self.expressao(no.filhos[0])        # aceita qualquer tipo

    def _cmd_Bloco(self, no) -> None:
        self._bloco(no, f"bloco:{no.linha}")

    # -------------------------------------------------------------- expressões
    def expressao(self, no) -> str:
        tipo = getattr(self, "_exp_" + no.tipo)(no)
        no.tipo_dado = tipo
        return tipo

    def _exp_Literal(self, no) -> str:
        return no.tipo_dado

    def _exp_Variavel(self, no) -> str:
        simbolo = self.tabela.buscar(no.valor)
        if simbolo is None:
            self._erro(no, f"variável '{no.valor}' não declarada (S2)")
            return ERRO
        simbolo.usos += 1
        if not simbolo.inicializada and not simbolo._ja_avisou:
            simbolo._ja_avisou = True
            self._aviso(no.linha, no.coluna, f"variável '{no.valor}' lida antes de receber valor (A1)")
        return simbolo.tipo

    def _exp_Unaria(self, no) -> str:
        tipo = self.expressao(no.filhos[0])
        if tipo == ERRO:
            return ERRO
        if no.valor == "-":
            if tipo in NUMERICOS:
                return tipo
            self._erro(no, f"o operador '-' exige número, mas recebeu {tipo} (S8)")
            return ERRO
        if tipo == "bool":                  # nao / não
            return "bool"
        self._erro(no, f"o operador '{no.valor}' exige bool, mas recebeu {tipo} (S6)")
        return ERRO

    def _exp_Binaria(self, no) -> str:
        a = self.expressao(no.filhos[0])
        b = self.expressao(no.filhos[1])
        if ERRO in (a, b):
            return ERRO
        op = no.valor
        if op in ("+", "-", "*", "/"):
            if a in NUMERICOS and b in NUMERICOS:
                return "real" if "real" in (a, b) else "int"
            if op == "+" and a == b == "texto":
                return "texto"
            regra = "S4"
        elif op == "%":
            if a == b == "int":
                return "int"
            regra = "S4"
        elif op in ("<", "<=", ">", ">="):
            if a in NUMERICOS and b in NUMERICOS:
                return "bool"
            regra = "S5"
        elif op in ("==", "!="):
            if a == b or (a in NUMERICOS and b in NUMERICOS):
                return "bool"
            regra = "S5"
        else:                               # e / ou
            if a == b == "bool":
                return "bool"
            regra = "S6"
        self._erro(no, f"o operador '{op}' não se aplica a {a} e {b} ({regra})")
        return ERRO
