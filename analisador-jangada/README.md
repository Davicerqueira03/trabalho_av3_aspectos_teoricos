# Analisador da linguagem Jangada

Analisador **léxico, sintático e semântico** de uma mini-linguagem própria (Jangada), construído com o **PLY**, o equivalente em Python ao JFlex + JCup. Para cada arquivo, ele mostra a árvore sintática anotada com os tipos, a tabela de símbolos preenchida e os erros e avisos de cada fase, com linha e coluna.

```
código .jg → léxico (ply.lex) → tokens → sintático LALR(1) (ply.yacc) → árvore → semântico → tabela de símbolos + erros
```

## Requisitos

Python 3.10 ou mais novo. Conferir: `python --version` (no Windows pode ser `py --version`).
Não há nada para instalar: o PLY 3.11 está incluído na pasta `ply/` (licença BSD, no cabeçalho de cada arquivo).

## Como rodar

Dentro da pasta do projeto:

```
python testes.py                              # 44 testes; termina com "OK"
python analisador.py exemplos/valido_media.jg
python analisador.py exemplos/*.jg --resumo   # todos os exemplos, só o resultado
python analisador.py --tokens exemplos/valido_fatorial.jg
python analisador.py --gramatica              # produções geradas e tamanho da tabela LALR
python analisador.py --lalr                   # grava parser.out (estados LALR do PLY)
```

### Código de saída

| Código | Significado |
|---|---|
| 0 | nenhum erro (avisos são permitidos) |
| 1 | algum erro léxico, sintático ou semântico |
| 2 | erro de uso (arquivo não encontrado, nenhum arquivo informado) |

## A linguagem em um exemplo

```
var n: int = 5;
var fat: int = 1;
enquanto (n > 1) {
    fat = fat * n;
    n = n - 1;
}
se (fat > 100 e verdadeiro) { escreva("grande"); } senao { escreva(fat); }
```

Tipos `int`, `real`, `bool`, `texto`; comandos `var`, atribuição, `se`/`senao`, `enquanto`, `escreva` e blocos `{ }`; operadores `+ - * / %`, `== != < <= > >=`, `e ou nao`; comentários com `//`.

## Arquivos

| Arquivo | Papel |
|---|---|
| `lexico.py` | **especificação léxica** para o `ply.lex` (o equivalente ao `.flex`) |
| `sintatico.py` | **especificação sintática** para o `ply.yacc` (o equivalente ao `.cup`): gramática, precedência e ações que montam a árvore |
| `arvore.py` | nós da árvore sintática e a impressão em forma de árvore |
| `semantico.py` | tabela de símbolos com escopos e as regras semânticas S1–S8 e avisos A1–A3 |
| `diagnosticos.py` | formato dos erros e avisos |
| `analisador.py` | programa principal: integra as três fases |
| `testes.py` | testes (`unittest`) |
| `exemplos/` | programas válidos (`valido_*`) e inválidos (`invalido_*`) |
| `ply/` | gerador PLY 3.11 (lex e yacc) |
