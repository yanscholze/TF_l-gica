"""Testes do DPLL e da tradução de conectivos para FNC."""

from itertools import product
from random import Random

from contexto import Caso, Consulta
from sat import FNC, contar_modelos, dpll, grounding


def satisfaz(clausulas, modelo):
    return all(
        any(modelo[abs(literal)] == (literal > 0) for literal in clausula)
        for clausula in clausulas
    )


def test_dpll_propaga_ate_satisfazer():
    clausulas = [(1,), (-1, 2), (-2, 3)]
    assert dpll(clausulas) == {1: True, 2: True, 3: True}
    assert dpll(clausulas, [-3]) is None


def test_dpll_retrocede_da_primeira_decisao_para_encontrar_modelo():
    clausulas = [(1, 3), (-1, 2), (-1, -2)]
    assert dpll(clausulas) == {1: False, 3: True}
    assert dpll(clausulas, [1]) is None


def test_dpll_resolve_mais_decisoes_que_o_limite_de_recursao_do_python():
    clausulas = [(i, i + 1) for i in range(1, 2200, 2)]
    modelo = dpll(clausulas)
    assert modelo is not None
    assert all(modelo[i] for i, _ in clausulas)


def test_contagem_respeita_clausula_vazia_e_variaveis_livres():
    assert dpll([()]) is None
    assert dpll([]) == {}
    assert contar_modelos([()], {1}) == 0
    assert contar_modelos([], {1, 2, 3}) == 8
    assert contar_modelos([(1, -1)]) == 2
    assert contar_modelos([(1, 1)]) == 1


def test_projecao_nao_duplica_modelos_com_a_mesma_parte_observavel():
    assert contar_modelos([(1, 2)]) == 3
    assert contar_modelos([(1, 2)], {1}) == 2
    assert contar_modelos([(1, 2)], set()) == 1


def test_dpll_e_contagem_conferidos_por_enumeracao():
    gerador = Random(42)
    variaveis = (1, 2, 3, 4)
    projecao = (1, 3)
    literais = (1, 2, 3, 4, -1, -2, -3, -4)
    for _ in range(60):
        clausulas = [
            gerador.sample(literais, gerador.randint(1, 4))
            for _ in range(gerador.randint(2, 9))
        ]
        modelos = [
            dict(zip(variaveis, valores))
            for valores in product((False, True), repeat=len(variaveis))
        ]
        validos = [modelo for modelo in modelos if satisfaz(clausulas, modelo)]

        resultado = dpll(clausulas)
        assert (resultado is not None) == bool(validos)
        if resultado is not None:
            extensao = {variavel: resultado.get(variavel, False) for variavel in variaveis}
            assert satisfaz(clausulas, extensao)
        assert contar_modelos(clausulas, variaveis) == len(validos)
        assert contar_modelos(clausulas, projecao) == len({
            tuple(modelo[variavel] for variavel in projecao)
            for modelo in validos
        })


def test_conectivos_codificados_nas_duas_direcoes_e_dimacs():
    fnc = FNC()
    a = fnc.atomo("a")
    b = fnc.atomo("b")
    conjuncao = fnc.atomo("conjuncao")
    disjuncao = fnc.atomo("disjuncao")
    fnc.conjuncao(conjuncao, (a, -b))
    fnc.disjuncao(disjuncao, (a, b))

    for a_valor, b_valor in product((False, True), repeat=2):
        pressupostos = (a if a_valor else -a, b if b_valor else -b)
        modelo = dpll(fnc.clausulas, pressupostos)
        assert modelo is not None
        assert modelo[conjuncao] == (a_valor and not b_valor)
        assert modelo[disjuncao] == (a_valor or b_valor)
        contradicao = -conjuncao if modelo[conjuncao] else conjuncao
        assert dpll(fnc.clausulas, (*pressupostos, contradicao)) is None

    linhas = fnc.para_dimacs().splitlines()
    assert linhas[4] == "p cnf 4 6"
    assert all(linha.endswith(" 0") for linha in linhas[5:])


def test_grounding_conta_completacoes_sem_ramificar_pelos_auxiliares():
    consulta = Consulta("ana", "ler", "catalogo", 10)

    def com_delegacoes(total):
        papeis = tuple((f"pessoa_{i}", f"papel_{i}") for i in range(total))
        caso = Caso(
            papeis_possiveis=papeis,
            permissoes=tuple((papel, "ler", "catalogo") for _, papel in papeis),
            delegacoes=tuple(
                (pessoa, "ana", "ler", "catalogo", 0, 23) for pessoa, _ in papeis
            ),
        )
        return grounding(caso, consulta)

    pequeno = com_delegacoes(4)
    assert pequeno.total_modelos() == contar_modelos(pequeno.fnc.clausulas) == 16
    assert com_delegacoes(80).total_modelos() == 2 ** 80
