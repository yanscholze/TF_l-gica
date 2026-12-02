"""Termos, unificação e resolução SLD sobre cláusulas de Horn."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from itertools import count
from typing import Union


@dataclass(frozen=True)
class Var:
    nome: str
    identificador: int = 0


@dataclass(frozen=True)
class Func:
    nome: str
    argumentos: tuple[Termo, ...] = ()


@dataclass(frozen=True)
class Atom:
    nome: str
    argumentos: tuple[Termo, ...] = ()


@dataclass(frozen=True)
class Nao:
    objetivo: Atom


Termo = Union[Var, Func, str, int]
Literal = Union[Atom, Nao]
Substituicao = dict[Var, Termo]
Expressao = Union[Termo, Literal]

LIMITE_PADRAO = 256


@dataclass(frozen=True)
class Clausula:
    rotulo: str
    cabeca: Atom
    corpo: tuple[Literal, ...] = ()


@dataclass(frozen=True)
class Prova:
    objetivo: Literal
    regra: str
    substituicoes: dict[str, str]
    filhos: tuple[Prova, ...] = ()


class LimiteProfundidade(RuntimeError):
    """A busca ficou inconclusiva por causa do limite configurado."""


class NegacaoAberta(ValueError):
    """A negação por falha recebeu variáveis ainda livres."""


def formatar(expressao: Expressao) -> str:
    if isinstance(expressao, Var):
        return expressao.nome
    if isinstance(expressao, Nao):
        return f"não {formatar(expressao.objetivo)}"
    if isinstance(expressao, (Atom, Func)):
        if not expressao.argumentos:
            return expressao.nome
        argumentos = ", ".join(map(formatar, expressao.argumentos))
        return f"{expressao.nome}({argumentos})"
    if isinstance(expressao, str) and not expressao.isidentifier():
        return repr(expressao)
    return str(expressao)


def aplicar(expressao, substituicao: Substituicao):
    """Aplica simultaneamente os vínculos nos termos internos da expressão."""
    if isinstance(expressao, Var):
        return substituicao.get(expressao, expressao)
    if isinstance(expressao, Nao):
        return Nao(aplicar(expressao.objetivo, substituicao))
    if isinstance(expressao, (Atom, Func)):
        argumentos = tuple(aplicar(termo, substituicao) for termo in expressao.argumentos)
        return type(expressao)(expressao.nome, argumentos)
    return expressao


def variaveis(expressao: Expressao) -> Iterator[Var]:
    if isinstance(expressao, Var):
        yield expressao
    elif isinstance(expressao, Nao):
        yield from variaveis(expressao.objetivo)
    elif isinstance(expressao, (Atom, Func)):
        for termo in expressao.argumentos:
            yield from variaveis(termo)


def ocorre(variavel: Var, expressao: Expressao) -> bool:
    """Reconhece ocorrências, inclusive dentro de termos compostos."""
    return any(termo == variavel for termo in variaveis(expressao))


def compor(nova: Substituicao, anterior: Substituicao) -> Substituicao:
    """Aplica a substituição anterior primeiro e a nova em seu resultado."""
    composta = dict(nova)
    composta.update({var: aplicar(termo, nova) for var, termo in anterior.items()})
    return composta


def unificar(esquerda: Atom | Termo, direita: Atom | Termo) -> Substituicao | None:
    """Retorna o unificador mais geral ou None quando a igualdade é impossível."""
    pendencias = [(esquerda, direita)]
    substituicao: Substituicao = {}
    while pendencias:
        origem, destino = pendencias.pop()
        origem = aplicar(origem, substituicao)
        destino = aplicar(destino, substituicao)
        if type(origem) is type(destino) and origem == destino:
            continue
        if isinstance(destino, Var) and not isinstance(origem, Var):
            origem, destino = destino, origem
        if isinstance(origem, Var):
            if isinstance(destino, Atom) or ocorre(origem, destino):
                return None
            substituicao = compor({origem: destino}, substituicao)
            continue
        if isinstance(origem, (Atom, Func)) and type(origem) is type(destino):
            if origem.nome == destino.nome and len(origem.argumentos) == len(destino.argumentos):
                pares = zip(origem.argumentos, destino.argumentos)
                pendencias.extend(reversed(tuple(pares)))
                continue
        return None
    return substituicao


def _assinatura(objetivo: Atom) -> tuple:
    """Normaliza nomes de variáveis para comparar variantes no ramo atual."""
    indices: dict[Var, int] = {}

    def normalizar(termo: Expressao):
        if isinstance(termo, Var):
            return ("var", indices.setdefault(termo, len(indices)))
        if isinstance(termo, (Atom, Func)):
            argumentos = tuple(map(normalizar, termo.argumentos))
            return (type(termo), termo.nome, argumentos)
        return (type(termo), termo)

    return normalizar(objetivo)


@dataclass
class _Busca:
    novos_ids: Iterator[int]
    limite_atingido: bool = False


@dataclass(frozen=True)
class _No:
    objetivo: Literal
    regra: str
    locais: tuple[Var, ...] = ()
    filhos: tuple[_No, ...] = ()

    def finalizar(self, substituicao: Substituicao) -> Prova:
        valores = {}
        for variavel in self.locais:
            valor = aplicar(variavel, substituicao)
            if not isinstance(valor, Var):
                valores[variavel.nome] = formatar(valor)
        return Prova(
            aplicar(self.objetivo, substituicao),
            self.regra,
            valores,
            tuple(filho.finalizar(substituicao) for filho in self.filhos),
        )


class Motor:
    def __init__(self, clausulas: Iterable[Clausula], limite: int = LIMITE_PADRAO):
        if limite < 1:
            raise ValueError("O limite de profundidade deve ser positivo.")
        self.limite = limite
        self._por_predicado: dict[tuple[str, int], list[Clausula]] = {}
        maior_id = 0
        for clausula in clausulas:
            chave = (clausula.cabeca.nome, len(clausula.cabeca.argumentos))
            self._por_predicado.setdefault(chave, []).append(clausula)
            for literal in (clausula.cabeca, *clausula.corpo):
                for variavel in variaveis(literal):
                    maior_id = max(maior_id, variavel.identificador)
        self._maior_id = maior_id

    def provas(self, objetivo: Literal) -> Iterator[Prova]:
        """Percorre provas em profundidade até acabarem as alternativas."""
        maior_id = max((var.identificador for var in variaveis(objetivo)), default=0)
        busca = _Busca(count(max(self._maior_id, maior_id) + 1))
        for arvore, substituicao in self._resolver(objetivo, {}, (), self.limite, busca):
            yield arvore.finalizar(substituicao)
        if busca.limite_atingido:
            raise LimiteProfundidade(f"A busca excedeu {self.limite} níveis de resolução.")

    def primeira_prova(self, objetivo: Literal) -> Prova | None:
        return next(self.provas(objetivo), None)

    def _renomear(self, clausula: Clausula, busca: _Busca) -> tuple[Clausula, tuple[Var, ...]]:
        originais = dict.fromkeys(
            variavel
            for literal in (clausula.cabeca, *clausula.corpo)
            for variavel in variaveis(literal)
        )
        novos = {var: Var(var.nome, next(busca.novos_ids)) for var in originais}
        return Clausula(
            clausula.rotulo,
            aplicar(clausula.cabeca, novos),
            tuple(aplicar(literal, novos) for literal in clausula.corpo),
        ), tuple(novos.values())

    def _resolver(
        self, objetivo: Literal, substituicao: Substituicao,
        ancestrais: tuple[tuple, ...], profundidade: int, busca: _Busca,
    ) -> Iterator[tuple[_No, Substituicao]]:
        objetivo = aplicar(objetivo, substituicao)
        if isinstance(objetivo, Nao):
            if next(variaveis(objetivo), None) is not None:
                raise NegacaoAberta("A negação por falha exige objetivo fechado.")
            # A tentativa interna não deve vazar substituições para o ramo externo.
            interna = _Busca(busca.novos_ids)
            prova = next(self._resolver(objetivo.objetivo, {}, ancestrais, profundidade, interna), None)
            if prova is None:
                busca.limite_atingido |= interna.limite_atingido
                if not interna.limite_atingido:
                    yield _No(objetivo, "negacao_por_falha"), substituicao
            return

        assinatura = _assinatura(objetivo)
        if assinatura in ancestrais:
            return
        chave = (objetivo.nome, len(objetivo.argumentos))
        for original in self._por_predicado.get(chave, ()):
            clausula, locais = self._renomear(original, busca)
            unificador = unificar(objetivo, clausula.cabeca)
            if unificador is None:
                continue
            if profundidade <= 0:
                busca.limite_atingido = True
                return
            inicio = compor(unificador, substituicao)
            for filhos, atual in self._resolver_corpo(
                clausula.corpo, inicio, (*ancestrais, assinatura), profundidade - 1, busca,
            ):
                yield _No(objetivo, clausula.rotulo, locais, filhos), atual

    def _resolver_corpo(
        self, corpo: tuple[Literal, ...], substituicao: Substituicao,
        ancestrais: tuple[tuple, ...], profundidade: int, busca: _Busca,
    ) -> Iterator[tuple[tuple[_No, ...], Substituicao]]:
        if not corpo:
            yield (), substituicao
            return
        primeiro, *restantes = corpo
        for filho, parcial in self._resolver(primeiro, substituicao, ancestrais, profundidade, busca):
            for provas, atual in self._resolver_corpo(
                tuple(restantes), parcial, ancestrais, profundidade, busca,
            ):
                yield (filho, *provas), atual
