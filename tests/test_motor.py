import pytest

import prolog
from motor import (
    Atom, Clausula, Func, LimiteProfundidade, Motor, Nao, NegacaoAberta, Var,
    aplicar, compor, unificar,
)
from regras import motor


def atomo(nome, *args):
    return Atom(nome, args)


def test_unificacao_preserva_repeticoes_e_compoe_vinculos():
    x, y = Var("X"), Var("Y")
    esquerda = atomo("par", x, Func("papel", (y,)))
    direita = atomo("par", y, Func("papel", ("leitor",)))
    resultado = unificar(esquerda, direita)
    assert resultado == {x: "leitor", y: "leitor"}
    assert aplicar(esquerda, resultado) == aplicar(direita, resultado)
    assert unificar(atomo("par", x, x), atomo("par", "a", "b")) is None
    assert unificar(atomo("par", x, y), atomo("par", "a")) is None


def test_verificacao_de_ocorrencia_direta_e_indireta():
    x, y = Var("X"), Var("Y")
    assert unificar(x, Func("f", (x,))) is None
    assert unificar(atomo("par", x, y), atomo("par", y, Func("f", (x,)))) is None


def test_composicao_aplica_a_substituicao_anterior_primeiro():
    x, y = Var("X"), Var("Y")
    termo = atomo("par", x, y)
    anterior = {x: y}
    nova = {y: "editor"}
    composta = compor(nova, anterior)
    assert composta == {x: "editor", y: "editor"}
    assert aplicar(termo, composta) == aplicar(aplicar(termo, anterior), nova)

    # Uma variável livre introduzida pela segunda aplicação permanece livre.
    anterior = {y: "leitor"}
    nova = {x: y}
    assert aplicar(termo, compor(nova, anterior)) == atomo("par", y, "leitor")


def test_variaveis_frescas_e_retrocesso_em_consulta_com_dois_objetivos():
    pessoa, primeiro, segundo = map(Var, ("Pessoa", "Primeiro", "Segundo"))
    leitor = Var("Leitor")
    regras = [
        Clausula(
            "dupla", atomo("dupla", pessoa, primeiro, segundo),
            (atomo("indicacao", pessoa, primeiro), atomo("indicacao", pessoa, segundo)),
        ),
        Clausula("indicacao", atomo("indicacao", pessoa, leitor), (atomo("relacao", pessoa, leitor),)),
        Clausula("relacao", atomo("relacao", "bia", "edu")),
        Clausula("relacao", atomo("relacao", "bia", "gil")),
    ]
    busca = Motor(regras)
    prova = busca.primeira_prova(atomo("dupla", "bia", "edu", "gil"))
    assert prova is not None
    assert [filho.substituicoes["Leitor"] for filho in prova.filhos] == ["edu", "gil"]
    assert len(list(busca.provas(atomo("dupla", "bia", primeiro, segundo)))) == 4


def test_hierarquia_ciclica_termina_e_percorre_um_ramo_alternativo():
    fatos = [
        ("papel", "bia", "r1"),
        ("herda", "r1", "r2"),
        ("herda", "r2", "r1"),
        ("herda", "r2", "r3"),
        ("permissao", "r3", "ler", "reserva"),
        ("tipo_recurso", "reserva", "reserva"),
    ]
    sld = motor(fatos)
    assert sld.primeira_prova(atomo("pode", "bia", "ler", "reserva", 10)) is not None
    assert sld.primeira_prova(atomo("pode", "bia", "editar", "reserva", 10)) is None


def test_negacao_por_falha_so_aceita_objetivo_fechado():
    x = Var("X")
    sld = Motor([Clausula("fato", atomo("proibido", "bia"))])
    assert sld.primeira_prova(Nao(atomo("proibido", "bia"))) is None
    assert sld.primeira_prova(Nao(atomo("proibido", "davi"))).regra == "negacao_por_falha"
    with pytest.raises(NegacaoAberta):
        sld.primeira_prova(Nao(atomo("proibido", x)))


def test_limite_de_busca_nao_vira_falha_logica_dentro_da_negacao():
    permitido, proibido, restricao = map(Atom, ("permitido", "proibido", "restricao"))
    clausulas = [
        Clausula("decisao", permitido, (Nao(proibido),)),
        Clausula("proibicao", proibido, (restricao,)),
        Clausula("fato", restricao),
    ]
    limite_curto = Motor(clausulas, limite=2)
    with pytest.raises(LimiteProfundidade):
        limite_curto.primeira_prova(permitido)
    assert Motor(clausulas, limite=3).primeira_prova(permitido) is None
    assert Motor(clausulas[:1], limite=1).primeira_prova(permitido) is not None


@pytest.mark.skipif(not prolog.disponivel(), reason="SWI-Prolog indisponível")
def test_prova_prolog_preserva_constantes_que_o_json_reserva():
    fatos = [
        ("papel", "null", "true"),
        ("permissao", "true", "ler", "false"),
        ("tipo_recurso", "catálogo", "false"),
    ]
    objetivo = atomo("pode", "null", "ler", "catálogo", 10)
    assert prolog.prova(fatos, objetivo) == motor(fatos).primeira_prova(objetivo)
    negado = Nao(atomo("direito", "null", "editar", "catálogo", 10))
    assert prolog.prova(fatos, negado) == motor(fatos).primeira_prova(negado)
    with pytest.raises(LimiteProfundidade):
        prolog.prova(fatos, objetivo, limite=2)
