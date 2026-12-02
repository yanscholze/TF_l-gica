"""Regras fixas do acervo, compartilhadas por todas as entradas JSON."""

from collections.abc import Iterable

from motor import Atom, Clausula, LIMITE_PADRAO, Motor, Nao, Var


Pessoa, Papel, Superior, Inferior, Intermediario = map(
    Var, ("Pessoa", "Papel", "Superior", "Inferior", "Intermediario")
)
Acao, Tipo, Recurso, Hora, Inicio, Fim, Origem = map(
    Var, ("Acao", "Tipo", "Recurso", "Hora", "Inicio", "Fim", "Origem")
)


def a(nome, *argumentos):
    return Atom(nome, argumentos)


REGRAS = (
    Clausula(
        "papel_direto",
        a("papel_efetivo", Pessoa, Papel),
        (a("papel", Pessoa, Papel),),
    ),
    Clausula(
        "papel_herdado",
        a("papel_efetivo", Pessoa, Papel),
        (a("papel", Pessoa, Superior), a("heranca", Superior, Papel)),
    ),
    Clausula(
        "heranca_direta",
        a("heranca", Superior, Inferior),
        (a("herda", Superior, Inferior),),
    ),
    Clausula(
        "heranca_transitiva",
        a("heranca", Superior, Inferior),
        (a("herda", Superior, Intermediario), a("heranca", Intermediario, Inferior)),
    ),
    Clausula(
        "permissao_por_papel",
        a("direito_papel", Pessoa, Acao, Tipo),
        (a("papel_efetivo", Pessoa, Papel), a("permissao", Papel, Acao, Tipo)),
    ),
    Clausula(
        "direito_por_papel",
        a("direito", Pessoa, Acao, Recurso, Hora),
        (a("tipo_recurso", Recurso, Tipo), a("direito_papel", Pessoa, Acao, Tipo)),
    ),
    Clausula(
        "direito_por_delegacao",
        a("direito", Pessoa, Acao, Recurso, Hora),
        (
            a("tipo_recurso", Recurso, Tipo),
            a("delega", Origem, Pessoa, Acao, Tipo, Inicio, Fim),
            a("dentro", Hora, Inicio, Fim),
            a("direito_papel", Origem, Acao, Tipo),
        ),
    ),
    Clausula(
        "excecao_por_papel",
        a("pessoa_excecao", Pessoa),
        (a("papel_efetivo", Pessoa, Papel), a("excecao_horario", Papel)),
    ),
    Clausula(
        "negar_autoaprovacao",
        a("nega", Pessoa, "aprovar", Recurso, Hora),
        (a("solicitante", Recurso, Pessoa),),
    ),
    Clausula(
        "negar_fora_do_horario",
        a("nega", Pessoa, Acao, Recurso, Hora),
        (
            a("horario", Recurso, Inicio, Fim),
            a("fora", Hora, Inicio, Fim),
            Nao(a("pessoa_excecao", Pessoa)),
        ),
    ),
    Clausula(
        "permitir_sem_proibicao",
        a("pode", Pessoa, Acao, Recurso, Hora),
        (a("direito", Pessoa, Acao, Recurso, Hora), Nao(a("nega", Pessoa, Acao, Recurso, Hora))),
    ),
)


def motor(fatos: Iterable[tuple], limite: int = LIMITE_PADRAO) -> Motor:
    """Instancia a base completa de um cenário no motor SLD."""
    clausulas_fato = [
        Clausula(f"fato_{nome}", a(nome, *argumentos)) for nome, *argumentos in fatos
    ]
    return Motor((*REGRAS, *clausulas_fato), limite)
