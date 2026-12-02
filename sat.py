"""Grounding da política, conversão para FNC e resolução por DPLL."""

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from contexto import Caso, Consulta, tipo_recurso


Clausulas = tuple[tuple[int, ...], ...]
Modelo = dict[int, bool]


def _normalizar(clausulas: Iterable[Iterable[int]]) -> Clausulas:
    """Remove literais repetidos e descarta cláusulas tautológicas."""
    resultado = []
    for clausula in clausulas:
        literais = dict.fromkeys(clausula)
        if 0 in literais:
            raise ValueError("Zero é terminador DIMACS. Use literais diferentes de zero.")
        if not any(-literal in literais for literal in literais):
            resultado.append(tuple(literais))
    return tuple(resultado)


def _propagar_unidades(clausulas: Clausulas) -> tuple[Clausulas | None, Modelo]:
    """Força unidades até surgir um conflito ou até o ponto fixo."""
    atribuicoes: Modelo = {}
    while True:
        if () in clausulas:
            return None, atribuicoes
        unidades = {clausula[0] for clausula in clausulas if len(clausula) == 1}
        if not unidades:
            return clausulas, atribuicoes
        falsos = {-literal for literal in unidades}
        if unidades & falsos:
            return None, atribuicoes
        atribuicoes.update({abs(literal): literal > 0 for literal in unidades})
        restantes = []
        for clausula in clausulas:
            if not unidades.isdisjoint(clausula):
                continue
            if not falsos.isdisjoint(clausula):
                clausula = tuple(literal for literal in clausula if literal not in falsos)
            restantes.append(clausula)
        clausulas = tuple(restantes)


def _resolver(clausulas: Clausulas) -> Modelo | None:
    ramos: list[tuple[Clausulas, Modelo]] = [(clausulas, {})]
    while ramos:
        clausulas, prefixo = ramos.pop()
        reduzidas, unidades = _propagar_unidades(clausulas)
        if reduzidas is None:
            continue
        atribuicoes = prefixo | unidades
        if not reduzidas:
            return atribuicoes

        literal = min(reduzidas, key=len)[0]
        # O valor oposto fica pendente até que o primeiro ramo seja esgotado.
        ramos.append((reduzidas + ((-literal,),), atribuicoes))
        ramos.append((reduzidas + ((literal,),), atribuicoes))
    return None


def dpll(
    clausulas: Iterable[Iterable[int]], pressupostos: Iterable[int] = ()
) -> Modelo | None:
    """Retorna uma atribuição que satisfaz a FNC, ou None para UNSAT.

    A atribuição pode omitir variáveis livres. Pressupostos entram como novas
    cláusulas unitárias e não alteram a FNC recebida.
    """
    base = tuple(tuple(clausula) for clausula in clausulas)
    unidades = tuple((literal,) for literal in pressupostos)
    return _resolver(_normalizar(base + unidades))


def _contar(clausulas: Clausulas, projetadas: frozenset[int]) -> int:
    reduzidas, unidades = _propagar_unidades(clausulas)
    if reduzidas is None:
        return 0

    livres = projetadas.difference(unidades)
    presentes = {abs(literal) for clausula in reduzidas for literal in clausula}
    relevantes = livres & presentes
    fator = 2 ** len(livres - relevantes)
    if not relevantes:
        return fator if _resolver(reduzidas) is not None else 0

    # Particiona as soluções pelo valor de uma variável da projeção.
    # Demais variáveis são existenciais: várias extensões não contam duas vezes.
    variavel = min(relevantes)
    return fator * (
        _contar(reduzidas + ((variavel,),), relevantes)
        + _contar(reduzidas + ((-variavel,),), relevantes)
    )


def contar_modelos(
    clausulas: Iterable[Iterable[int]], variaveis: Iterable[int] | None = None
) -> int:
    """Conta atribuições distintas às variáveis indicadas, com extensão SAT.

    Sem projeção explícita, conta sobre todas as variáveis da fórmula original.
    Variáveis livres na projeção podem valer verdadeiro ou falso.
    """
    base = tuple(tuple(clausula) for clausula in clausulas)
    if variaveis is None:
        variaveis = (abs(literal) for clausula in base for literal in clausula)
    projetadas = frozenset(variaveis)
    if any(variavel <= 0 for variavel in projetadas):
        raise ValueError("A projeção exige identificadores positivos.")
    return _contar(_normalizar(base), projetadas)


@dataclass
class FNC:
    """FNC com numeração DIMACS e nomes dos átomos que foram instanciados."""

    variaveis: dict[tuple[str | int, ...], int] = field(default_factory=dict)
    clausulas: list[tuple[int, ...]] = field(default_factory=list)

    def atomo(self, predicado: str, *args: str | int) -> int:
        chave = (predicado, *args)
        if chave not in self.variaveis:
            self.variaveis[chave] = len(self.variaveis) + 1
        return self.variaveis[chave]

    def conjuncao(self, saida: int, literais: Iterable[int]) -> None:
        """Codifica saida ↔ (l₁ ∧ ⋯ ∧ lₙ). A conjunção vazia é verdadeira."""
        entradas = tuple(dict.fromkeys(literais))
        self.clausulas.extend((-saida, literal) for literal in entradas)
        self.clausulas.append((saida, *(-literal for literal in entradas)))

    def disjuncao(self, saida: int, literais: Iterable[int]) -> None:
        """Codifica saida ↔ (l₁ ∨ ⋯ ∨ lₙ). A disjunção vazia é falsa."""
        entradas = tuple(dict.fromkeys(literais))
        self.clausulas.extend((saida, -literal) for literal in entradas)
        self.clausulas.append((-saida, *entradas))

    def para_dimacs(self) -> str:
        linhas = [
            f"c {numero} {json.dumps(chave, ensure_ascii=True)}"
            for chave, numero in self.variaveis.items()
        ]
        linhas.append(f"p cnf {len(self.variaveis)} {len(self.clausulas)}")
        linhas.extend(
            " ".join(str(literal) for literal in (*clausula, 0))
            for clausula in self.clausulas
        )
        return "\n".join(linhas) + "\n"


@dataclass(frozen=True)
class Grounding:
    fnc: FNC
    pode: int
    direito: int
    nega: int
    papeis_possiveis: dict[tuple[str, str], int]
    contradicoes: tuple[tuple[str, str], ...]
    unidades_papeis: Clausulas

    def consistente(self) -> bool:
        return dpll(self.fnc.clausulas) is not None

    def total_modelos(self) -> int:
        # Na FNC sem pressupostos sobre a decisão, as definições acíclicas
        # determinam uma única extensão para cada atribuição dos papéis.
        # Basta contar as atribuições dos fatos antes de anexar as definições.
        return contar_modelos(self.unidades_papeis, self.papeis_possiveis.values())

    def consequencia(self, conclusao: bool = True) -> bool:
        """Refuta a negação da conclusão quando existe um modelo para a base."""
        negacao = -self.pode if conclusao else self.pode
        return self.consistente() and dpll(self.fnc.clausulas, (negacao,)) is None

    def testemunha(self, conclusao: bool) -> tuple[tuple[str, str], ...] | None:
        """Retorna os papéis possíveis ativos em um modelo da decisão indicada."""
        literal = self.pode if conclusao else -self.pode
        modelo = dpll(self.fnc.clausulas, (literal,))
        if modelo is None:
            return None
        return tuple(
            par for par, variavel in self.papeis_possiveis.items()
            if modelo.get(variavel, False)
        )


def _fecho_hierarquia(
    arestas: Iterable[tuple[str, str]]
) -> dict[str, set[str]]:
    """Instancia a herança reflexiva e transitiva usando pares alcançáveis."""
    inferiores: dict[str, list[str]] = defaultdict(list)
    for superior, inferior in arestas:
        inferiores[superior].append(inferior)

    fecho = {}
    for papel in inferiores:
        alcancados = {papel}
        fila = [papel]
        while fila:
            for inferior in inferiores.get(fila.pop(), ()):
                if inferior not in alcancados:
                    alcancados.add(inferior)
                    fila.append(inferior)
        fecho[papel] = alcancados
    return fecho


def grounding(caso: Caso, consulta: Consulta) -> Grounding:
    """Instancia os fatos e as regras que podem afetar a consulta concreta."""
    fnc = FNC()
    conhecidos = set(caso.papeis)
    possiveis = set(caso.papeis_possiveis)
    negados = set(caso.papeis_negados)
    papeis = {
        par: fnc.atomo("papel", *par)
        for par in sorted(conhecidos | possiveis | negados)
    }
    unidades_papeis = (
        tuple((papeis[par],) for par in sorted(conhecidos))
        + tuple((-papeis[par],) for par in sorted(negados))
    )
    fnc.clausulas.extend(unidades_papeis)

    pessoa, acao, recurso, hora = (
        consulta.pessoa, consulta.acao, consulta.recurso, consulta.hora
    )
    tipo = tipo_recurso(caso, recurso)
    fecho = _fecho_hierarquia(caso.herda)
    papeis_com_permissao = {
        papel for papel, operacao, classe in caso.permissoes
        if (operacao, classe) == (acao, tipo)
    }

    def papeis_que_alcancam(titular: str, alvos: set[str]) -> list[int]:
        return [
            variavel for (dono, papel), variavel in papeis.items()
            if dono == titular and not fecho.get(papel, {papel}).isdisjoint(alvos)
        ]

    direitos_papel = {}

    def direito_por_papel(titular: str) -> int:
        if titular not in direitos_papel:
            variavel = fnc.atomo("direito_papel", titular, acao, tipo)
            fnc.disjuncao(variavel, papeis_que_alcancam(titular, papeis_com_permissao))
            direitos_papel[titular] = variavel
        return direitos_papel[titular]

    autorizacoes = [direito_por_papel(pessoa)]
    for de, para, operacao, classe, inicio, fim in caso.delegacoes:
        if (para, operacao, classe) == (pessoa, acao, tipo) and inicio <= hora <= fim:
            delegada = fnc.atomo(
                "delegacao_valida", de, para, acao, tipo, inicio, fim, hora
            )
            fnc.conjuncao(delegada, [direito_por_papel(de)])
            autorizacoes.append(delegada)

    direito = fnc.atomo("direito", pessoa, acao, recurso, hora)
    fnc.disjuncao(direito, autorizacoes)

    autoaprovacao = fnc.atomo("autoaprovacao", pessoa, acao, recurso)
    proibido_por_autoria = acao == "aprovar" and (recurso, pessoa) in caso.pedidos
    fnc.clausulas.append((autoaprovacao if proibido_por_autoria else -autoaprovacao,))

    excecao = fnc.atomo("pessoa_excecao", pessoa)
    fnc.disjuncao(excecao, papeis_que_alcancam(pessoa, set(caso.excecoes_de_horario)))

    restricao = fnc.atomo("restricao_horario", pessoa, recurso, hora)
    fora_do_horario = any(
        local == recurso and not inicio <= hora <= fim
        for local, inicio, fim in caso.horarios
    )
    if fora_do_horario:
        fnc.conjuncao(restricao, [-excecao])
    else:
        fnc.clausulas.append((-restricao,))

    nega = fnc.atomo("nega", pessoa, acao, recurso, hora)
    fnc.disjuncao(nega, [autoaprovacao, restricao])
    pode = fnc.atomo("pode", pessoa, acao, recurso, hora)
    fnc.conjuncao(pode, [direito, -nega])

    return Grounding(
        fnc=fnc,
        pode=pode,
        direito=direito,
        nega=nega,
        papeis_possiveis={par: papeis[par] for par in sorted(possiveis)},
        contradicoes=tuple(sorted(conhecidos & negados)),
        unidades_papeis=unidades_papeis,
    )
