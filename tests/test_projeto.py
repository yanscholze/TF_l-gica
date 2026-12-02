import json
import subprocess
import sys
from pathlib import Path

import pytest

import prolog
import regras
from contexto import Consulta, carregar, ciclo_heranca, fatos, interpretar
from main import avaliar_modelo
from motor import Atom
from sat import grounding


PROJETO = Path(__file__).resolve().parents[1]
CASOS = PROJETO / "casos"
ACEITACAO = [
    (("edu", "ler", "catalogo", 10), True, "direito_por_papel"),
    (("edu", "editar", "catalogo", 10), False, None),
    (("bia", "editar", "catalogo", 10), True, "papel_herdado"),
    (("davi", "aprovar", "p8", 10), True, "direito_por_delegacao"),
    (("davi", "aprovar", "p8", 14), False, None),
    (("davi", "aprovar", "p7", 10), False, "negar_autoaprovacao"),
    (("bia", "aprovar", "p7", 10), True, "direito_por_papel"),
    (("bia", "ler", "reserva_tecnica", 20), False, "negar_fora_do_horario"),
    (("gil", "ler", "reserva_tecnica", 20), True, "direito_por_papel"),
    (("edu", "ler", "reserva_tecnica", 10), False, None),
]

EXTRAS = [
    ("extra_01_ciclo", ("nina", "ler", "catalogo", 10), {True}, 1, "heranca_transitiva"),
    ("extra_02_limites", ("alice", "aprovar", "q1", 12), {True}, 1, "direito_por_delegacao"),
    ("extra_03_sem_permissao", ("joao", "aprovar", "q2", 10), {False}, 1, None),
    ("extra_04_excecao_herdada", ("ison", "ler", "reserva_tecnica", 20), {True}, 1, "direito_por_papel"),
    ("extra_05_multiplos_papeis", ("lu", "editar", "catalogo", 10), {True}, 1, "direito_por_papel"),
    ("extra_06_heranca_longa", ("mara", "inventariar", "catalogo", 10), {True}, 1, "heranca_transitiva"),
    ("extra_07_inconsistente", ("lia", "ler", "catalogo", 10), set(), 0, None),
    ("extra_08_ambiguo", ("lia", "ler", "catalogo", 10), {True, False}, 2, "direito_por_papel"),
]


@pytest.fixture(scope="module")
def swipl():
    if not prolog.disponivel():
        pytest.fail("Instale SWI-Prolog ou defina SWIPL para conferir os dois motores.")


def rotulos(arvore):
    if arvore:
        yield arvore.regra
        for filho in arvore.filhos:
            yield from rotulos(filho)


def avaliar(arquivo, args, resultados, modelos, regra):
    caso = carregar(CASOS / f"{arquivo}.json")
    consulta = Consulta(*args)
    base = grounding(caso, consulta)
    assert base.consistente() == bool(resultados)
    assert base.total_modelos() == modelos
    if not resultados:
        assert base.contradicoes == (("lia", "leitora"),)

    provas = []
    for decisao in (True, False):
        assert base.consequencia(decisao) == (resultados == {decisao})
        testemunha = base.testemunha(decisao)
        assert (testemunha is not None) == (decisao in resultados)
        if testemunha is None:
            continue
        dados = fatos(caso, consulta, testemunha)
        motor = regras.motor(dados)
        for predicado in ("pode", "nega", "direito"):
            objetivo = Atom(predicado, consulta.argumentos())
            prova_python = motor.primeira_prova(objetivo)
            prova_swipl = prolog.prova(dados, objetivo)
            assert bool(prova_python) == bool(prova_swipl)
            if predicado == "pode":
                assert bool(prova_python) == decisao
        explicacao = avaliar_modelo(caso, consulta, decisao, testemunha)
        provas.extend(rotulos(explicacao.prova))
        if arquivo == "base" and args == ("davi", "aprovar", "p8", 14):
            assert "fora do horário" in explicacao.motivo
    if regra:
        assert regra in provas


@pytest.mark.parametrize("pedido,decisao,regra", ACEITACAO)
def test_aceitacao(swipl, pedido, decisao, regra):
    avaliar("base", pedido, {decisao}, 1, regra)


@pytest.mark.parametrize("arquivo,pedido,resultados,modelos,regra", EXTRAS)
def test_caso_proprio(swipl, arquivo, pedido, resultados, modelos, regra):
    avaliar(arquivo, pedido, resultados, modelos, regra)


@pytest.mark.parametrize("hora,esperado", [(8, False), (9, True), (12, True), (13, False)])
def test_limites_da_delegacao(swipl, hora, esperado):
    avaliar("extra_02_limites", ("alice", "aprovar", "q1", hora), {esperado}, 1, None)


def test_ciclo_e_negativa_sem_direito(swipl):
    caso = carregar(CASOS / "extra_01_ciclo.json")
    assert ciclo_heranca(caso) == ("curadoria", "pesquisa", "curadoria")
    avaliar("extra_01_ciclo", ("nina", "editar", "catalogo", 10), {False}, 1, None)


def test_excecao_so_desativa_restricao_de_horario(swipl):
    avaliar("extra_04_excecao_herdada", ("iva", "ler", "reserva_tecnica", 20), {False}, 1, None)


@pytest.mark.parametrize("hora,esperado", [(7, False), (8, True), (18, True), (19, False)])
def test_limites_da_reserva(swipl, hora, esperado):
    avaliar("base", ("bia", "ler", "reserva_tecnica", hora), {esperado}, 1, None)


def cli(arquivo, *args):
    return subprocess.run(
        [sys.executable, str(PROJETO / "main.py"), "--entrada", str(arquivo), *args],
        cwd=PROJETO, capture_output=True, text=True, check=False,
    )


def test_cli_entrada_nova_unicode_e_dimacs(swipl, tmp_path):
    arquivo = tmp_path / "nova.json"
    arquivo.write_text(json.dumps({
        "papeis": {"d'Ávila": "curadoria"},
        "permissoes": [["curadoria", "ler", "Sala 4"]],
    }, ensure_ascii=False), encoding="utf-8")
    cnf = tmp_path / "consulta.cnf"
    processo = cli(
        arquivo, "--pergunta", "d'Ávila", "ler", "Sala 4", "10",
        "--motor", "ambos", "--dimacs", str(cnf),
    )
    assert processo.returncode == 0, processo.stderr
    assert "PERMITIDO" in processo.stdout
    assert "Árvore de prova (Python)" in processo.stdout
    assert "Árvore de prova (SWI-Prolog)" in processo.stdout
    assert "direito_por_papel" in processo.stdout
    assert "Pessoa = " in processo.stdout
    assert "p cnf " in cnf.read_text(encoding="ascii")


@pytest.mark.parametrize(("arquivo", "resposta", "explicacoes"), [
    ("extra_07_inconsistente", "INCONSISTENTE", ("Modelos da política: 0", "tem e não tem")),
    ("extra_08_ambiguo", "INDETERMINADO", ("Modelos da política: 2", "lia/leitora", "nenhum")),
])
def test_cli_respostas_sem_decisao_unica(arquivo, resposta, explicacoes):
    processo = cli(CASOS / f"{arquivo}.json", "--pergunta", "lia", "ler", "catalogo", "10")
    assert processo.returncode == 0, processo.stderr
    assert f"Resposta: {resposta}" in processo.stdout
    assert all(texto in processo.stdout for texto in explicacoes)


def test_cli_exibe_negacao_por_falha_nos_dois_motores(swipl):
    processo = cli(
        CASOS / "base.json", "--pergunta", "davi", "aprovar", "p8", "14", "--motor", "ambos"
    )
    assert processo.returncode == 0, processo.stderr
    assert "Resposta: NEGADO" in processo.stdout
    assert "fora do horário" in processo.stdout
    assert processo.stdout.count("não direito(davi, aprovar, p8, 14) [negacao_por_falha]") == 2


@pytest.mark.parametrize("dados", [
    {"horarios": {"l": [20, 8]}},
    {"horarios": {"l": [True, 18]}},
    {"herda": [["a"]]},
    {"papeis": {"": "papel"}},
    {"papeis_possiveis": {"lia": "leitora"}},
    {"papeis_negados": None},
    [],
])
def test_validacao(dados):
    with pytest.raises(ValueError):
        interpretar(dados)


def test_cli_nao_sobrescreve_entrada(tmp_path):
    arquivo = tmp_path / "caso.json"
    arquivo.write_text("{}", encoding="utf-8")
    processo = cli(arquivo, "--pergunta", "lia", "ler", "catalogo", "10", "--dimacs", str(arquivo))
    assert processo.returncode == 2
    assert "diferente do JSON" in processo.stderr
    assert arquivo.read_text(encoding="utf-8") == "{}"
