"""Leitura do JSON e preparação dos fatos compartilhados pelos motores."""

import json
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass(frozen=True)
class Consulta:
    pessoa: str
    acao: str
    recurso: str
    hora: int

    def __post_init__(self):
        for campo in ("pessoa", "acao", "recurso"):
            _identificador(getattr(self, campo), campo)
        _hora(self.hora, "hora da consulta")

    def argumentos(self):
        return self.pessoa, self.acao, self.recurso, self.hora


@dataclass(frozen=True)
class Caso:
    papeis: tuple[tuple[str, str], ...] = ()
    herda: tuple[tuple[str, str], ...] = ()
    permissoes: tuple[tuple[str, str, str], ...] = ()
    delegacoes: tuple[tuple[str, str, str, str, int, int], ...] = ()
    pedidos: tuple[tuple[str, str], ...] = ()
    horarios: tuple[tuple[str, int, int], ...] = (("reserva_tecnica", 8, 18),)
    excecoes_de_horario: tuple[str, ...] = ("seguranca",)
    papeis_possiveis: tuple[tuple[str, str], ...] = ()
    papeis_negados: tuple[tuple[str, str], ...] = ()


def _identificador(valor, campo):
    if not isinstance(valor, str) or not valor or valor.strip() != valor:
        raise ValueError(f"{campo} deve ser um texto não vazio, sem espaços nas pontas.")
    if any(ord(letra) < 32 or 0xD800 <= ord(letra) <= 0xDFFF for letra in valor):
        raise ValueError(f"{campo} contém um caractere inválido.")
    return valor


def _hora(valor, campo):
    if type(valor) is not int or not 0 <= valor <= 23:
        raise ValueError(f"{campo} deve ser um inteiro de 0 a 23.")
    return valor


def _intervalo(inicio, fim, campo):
    _hora(inicio, f"início em {campo}")
    _hora(fim, f"fim em {campo}")
    if fim < inicio:
        raise ValueError(f"{campo} deve ter início menor ou igual ao fim.")
    return inicio, fim


def _lista(valor, campo):
    if not isinstance(valor, list):
        raise ValueError(f"{campo} deve ser uma lista.")
    return valor


def _objeto(valor, campo):
    if not isinstance(valor, dict):
        raise ValueError(f"{campo} deve ser um objeto JSON.")
    return valor


def _linha(valor, tamanho, campo):
    if not isinstance(valor, list) or len(valor) != tamanho:
        raise ValueError(f"Cada item de {campo} precisa ter {tamanho} valores.")
    return valor


def _linhas(valor, tamanho, campo):
    return tuple(
        tuple(_identificador(item, campo) for item in _linha(linha, tamanho, campo))
        for linha in _lista(valor, campo)
    )


def interpretar(dados):
    """Valida o esquema e normaliza os mapas e as listas para tuplas de fatos."""
    dados = _objeto(dados, "entrada")
    desconhecidos = dados.keys() - {campo.name for campo in fields(Caso)}
    if desconhecidos:
        raise ValueError(f"Campos desconhecidos: {', '.join(sorted(desconhecidos))}.")
    papeis = []
    for pessoa, papeis_da_pessoa in _objeto(dados.get("papeis", {}), "papeis").items():
        pessoa = _identificador(pessoa, "pessoa")
        if isinstance(papeis_da_pessoa, str):
            papeis_da_pessoa = [papeis_da_pessoa]
        papeis.extend(
            (pessoa, _identificador(papel, "papel"))
            for papel in _lista(papeis_da_pessoa, "papéis da pessoa")
        )
    delegacoes = []
    for registro in _lista(dados.get("delegacoes", []), "delegacoes"):
        de, para, acao, tipo, inicio, fim = _linha(registro, 6, "delegacoes")
        termos = tuple(_identificador(item, "delegação") for item in (de, para, acao, tipo))
        delegacoes.append((*termos, *_intervalo(inicio, fim, "delegação")))
    horarios = []
    for recurso, janela in _objeto(
        dados.get("horarios", {"reserva_tecnica": [8, 18]}), "horarios"
    ).items():
        recurso = _identificador(recurso, "recurso")
        inicio, fim = _linha(janela, 2, "horarios")
        horarios.append((recurso, *_intervalo(inicio, fim, recurso)))
    pedidos = tuple(
        (_identificador(recurso, "pedido"), _identificador(pessoa, "solicitante"))
        for recurso, pessoa in _objeto(dados.get("pedidos", {}), "pedidos").items()
    )
    excecoes = _lista(dados.get("excecoes_de_horario", ["seguranca"]), "excecoes_de_horario")
    return Caso(
        papeis=tuple(dict.fromkeys(papeis)),
        herda=_linhas(dados.get("herda", []), 2, "herda"),
        permissoes=_linhas(dados.get("permissoes", []), 3, "permissoes"),
        delegacoes=tuple(delegacoes),
        pedidos=pedidos,
        horarios=tuple(horarios),
        excecoes_de_horario=tuple(_identificador(papel, "papel de exceção") for papel in excecoes),
        papeis_possiveis=_linhas(dados.get("papeis_possiveis", []), 2, "papeis_possiveis"),
        papeis_negados=_linhas(dados.get("papeis_negados", []), 2, "papeis_negados"),
    )


def _chaves_unicas(pares):
    resultado = {}
    for chave, valor in pares:
        if chave in resultado:
            raise ValueError(f"Chave JSON repetida: {chave}.")
        resultado[chave] = valor
    return resultado


def carregar(caminho):
    with Path(caminho).open(encoding="utf-8-sig") as arquivo:
        return interpretar(json.load(arquivo, object_pairs_hook=_chaves_unicas))


def tipo_recurso(caso, recurso):
    return "emprestimo" if recurso in dict(caso.pedidos) else recurso


def fatos(caso, consulta, papeis_adicionais=()):
    """Emite fatos positivos de uma configuração completa para a consulta."""
    papeis = dict.fromkeys((*caso.papeis, *papeis_adicionais))
    dados = (
        ("papel", papeis),
        ("herda", caso.herda),
        ("permissao", caso.permissoes),
        ("delega", caso.delegacoes),
        ("solicitante", caso.pedidos),
        ("horario", caso.horarios),
        ("excecao_horario", ((papel,) for papel in caso.excecoes_de_horario)),
    )
    linhas = [(nome, *argumentos) for nome, grupo in dados for argumentos in grupo]
    recurso = consulta.recurso
    linhas.append(("tipo_recurso", recurso, tipo_recurso(caso, recurso)))
    intervalos = dict.fromkeys(
        [(inicio, fim) for _, inicio, fim in caso.horarios]
        + [(inicio, fim) for *_, inicio, fim in caso.delegacoes]
    )
    for inicio, fim in intervalos:
        nome = "dentro" if inicio <= consulta.hora <= fim else "fora"
        linhas.append((nome, consulta.hora, inicio, fim))
    return tuple(dict.fromkeys(linhas))


def ciclo_heranca(caso):
    """Localiza e devolve um ciclo, mesmo se a consulta não atingir suas arestas."""
    vizinhos = {}
    for superior, inferior in caso.herda:
        vizinhos.setdefault(superior, []).append(inferior)
    visitados = set()
    for inicio in vizinhos:
        if inicio in visitados:
            continue
        caminho = [inicio]
        posicoes = {inicio: 0}
        pilha = [iter(vizinhos[inicio])]
        while pilha:
            proximo = next(pilha[-1], None)
            if proximo is None:
                pronto = caminho.pop()
                del posicoes[pronto]
                visitados.add(pronto)
                pilha.pop()
            elif proximo in posicoes:
                return (*caminho[posicoes[proximo]:], proximo)
            elif proximo not in visitados:
                posicoes[proximo] = len(caminho)
                caminho.append(proximo)
                pilha.append(iter(vizinhos.get(proximo, ())))
    return ()
