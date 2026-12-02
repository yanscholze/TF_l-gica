"""Consulta de acesso, análise SAT e explicação em linha de comando."""

import argparse
from dataclasses import dataclass
from pathlib import Path

import prolog
import regras
from contexto import Consulta, carregar, ciclo_heranca, fatos, tipo_recurso
from motor import Atom, Nao, Prova, formatar
from sat import grounding


@dataclass(frozen=True)
class Explicacao:
    prova: Prova
    motivo: str
    prova_prolog: Prova | None = None


def avaliar_modelo(caso, consulta, permitido, papeis_adicionais, interpretador="python"):
    """Obtém a prova de uma decisão SAT numa complementação concreta da entrada."""
    dados = fatos(caso, consulta, papeis_adicionais)
    motor_python = regras.motor(dados) if interpretador != "prolog" else None

    def provar(objetivo):
        prova_python = motor_python.primeira_prova(objetivo) if motor_python else None
        prova_prolog = prolog.prova(dados, objetivo) if interpretador != "python" else None
        if interpretador == "ambos" and bool(prova_python) != bool(prova_prolog):
            raise RuntimeError(f"Python e SWI-Prolog divergiram em {formatar(objetivo)}.")
        principal = prova_prolog if interpretador == "prolog" else prova_python
        comparacao = prova_prolog if interpretador == "ambos" else None
        return principal, comparacao

    args = consulta.argumentos()
    prova_pode, outra_pode = provar(Atom("pode", args))
    if bool(prova_pode) != permitido:
        raise RuntimeError("O motor de regras divergiu da decisão obtida por SAT.")
    if prova_pode:
        return Explicacao(prova_pode, "Há direito e nenhuma proibição.", outra_pode)

    prova_nega, outra_nega = provar(Atom("nega", args))
    if prova_nega:
        motivos = {
            "negar_autoaprovacao": "A pessoa é autora do pedido e não pode aprová-lo.",
            "negar_fora_do_horario": "O recurso está fora do horário e a pessoa não tem papel de exceção.",
        }
        return Explicacao(prova_nega, motivos[prova_nega.regra], outra_nega)

    tipo = tipo_recurso(caso, consulta.recurso)
    diagnosticos = []
    for origem, destino, acao, classe, inicio, fim in caso.delegacoes:
        if (destino, acao, classe) != (consulta.pessoa, consulta.acao, tipo):
            continue
        if not inicio <= consulta.hora <= fim:
            diagnosticos.append(f"A delegação de {origem} está fora do horário ({inicio}h a {fim}h).")
        else:
            diagnosticos.append(f"{origem} não tem a permissão por papel exigida para delegar.")
    prova_sem_direito, outra_sem_direito = provar(Nao(Atom("direito", args)))
    if prova_sem_direito is None:
        raise RuntimeError("A negativa não tem proibição nem falha de direito demonstrável.")
    motivo = "Não foi encontrado direito por papel nem por delegação válida."
    return Explicacao(prova_sem_direito, " ".join((motivo, *diagnosticos)), outra_sem_direito)


def exibir_prova(prova, nivel=0):
    """Exibe os objetivos resolvidos, os rótulos de regra e os vínculos locais."""
    recuo = "  " * nivel
    vinculos = ", ".join(f"{var} = {valor}" for var, valor in prova.substituicoes.items())
    sufixo = f" | {{{vinculos}}}" if vinculos else ""
    print(f"{recuo}- {formatar(prova.objetivo)} [{prova.regra}]{sufixo}")
    for filho in prova.filhos:
        exibir_prova(filho, nivel + 1)


def executar(caso, consulta, interpretador="python", dimacs=None):
    if interpretador != "python" and not prolog.disponivel():
        raise RuntimeError("SWI-Prolog não encontrado. Disponibilize swipl no PATH ou defina SWIPL.")
    modelo = grounding(caso, consulta)
    if dimacs:
        Path(dimacs).write_text(modelo.fnc.para_dimacs(), encoding="ascii")

    sim = modelo.testemunha(True)
    nao = modelo.testemunha(False)
    if sim is None and nao is None:
        resposta = "INCONSISTENTE"
    elif sim is None:
        resposta = "NEGADO"
    elif nao is None:
        resposta = "PERMITIDO"
    else:
        resposta = "INDETERMINADO"

    print(f"Consulta: {consulta.pessoa} | {consulta.acao} | {consulta.recurso} | {consulta.hora}h")
    print(f"Resposta: {resposta}")
    print(f"Modelos da política: {modelo.total_modelos()}")
    ciclo = ciclo_heranca(caso)
    if ciclo:
        print("Ciclo de herança detectado: " + " -> ".join(ciclo))

    if resposta == "INCONSISTENTE":
        print("FNC insatisfatível. A combinação de fatos abaixo impede uma decisão.")
        for pessoa, papel in modelo.contradicoes:
            print(f"- {pessoa} tem e não tem o papel {papel}.")
        return

    if resposta == "INDETERMINADO":
        print("Os dados permitem uma decisão de cada tipo. Nenhuma é consequência da política.")
    elif sim is None:
        print("Refutação: política + pode é insatisfatível.")
    else:
        print("Refutação: política + ¬pode é insatisfatível.")

    for permitido, papeis_adicionais in ((True, sim), (False, nao)):
        if papeis_adicionais is None:
            continue
        explicacao = avaliar_modelo(caso, consulta, permitido, papeis_adicionais, interpretador)
        if resposta == "INDETERMINADO":
            rotulo = "permitido" if permitido else "negado"
            opcionais = ", ".join(f"{pessoa}/{papel}" for pessoa, papel in papeis_adicionais)
            print(f"\nCenário {rotulo}. Papéis possíveis ativos: {opcionais or 'nenhum'}.")
        print(explicacao.motivo)
        principal = "SWI-Prolog" if interpretador == "prolog" else "Python"
        print(f"Árvore de prova ({principal})")
        exibir_prova(explicacao.prova)
        if explicacao.prova_prolog:
            print("Árvore de prova (SWI-Prolog)")
            exibir_prova(explicacao.prova_prolog)
    if interpretador == "ambos":
        print("Python e SWI-Prolog concordam nas decisões consultadas.")


def main():
    parser = argparse.ArgumentParser(description="Guardiões do Acervo")
    parser.add_argument("--entrada", required=True, type=Path, help="Arquivo JSON da política.")
    parser.add_argument(
        "--pergunta", required=True, nargs=4, metavar=("PESSOA", "ACAO", "RECURSO", "HORA"),
        help="Pedido a verificar. Informe a hora como inteiro de 0 a 23.",
    )
    parser.add_argument(
        "--motor", choices=("python", "prolog", "ambos"), default="python",
        help="Motor que produz a árvore de prova (padrão: python).",
    )
    parser.add_argument("--dimacs", type=Path, help="Caminho para exportar a FNC da consulta.")
    args = parser.parse_args()
    try:
        pessoa, acao, recurso, hora = args.pergunta
        consulta = Consulta(pessoa, acao, recurso, int(hora))
        caso = carregar(args.entrada)
        if args.dimacs and args.dimacs.resolve() == args.entrada.resolve():
            raise ValueError("A saída DIMACS deve ter um caminho diferente do JSON.")
        executar(caso, consulta, args.motor, args.dimacs)
    except (OSError, ValueError) as erro:
        parser.error(str(erro))
    except RuntimeError as erro:
        parser.exit(1, f"Erro ao avaliar: {erro}\n")


if __name__ == "__main__":
    main()
