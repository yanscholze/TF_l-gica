"""Executa a base SWI-Prolog em um processo isolado por consulta."""

from collections.abc import Iterable
import json
import os
from pathlib import Path
import shutil
import subprocess

from motor import Atom, LIMITE_PADRAO, LimiteProfundidade, Literal, Nao, Prova, formatar


def _executavel() -> str | None:
    return shutil.which(os.environ.get("SWIPL", "swipl"))


def disponivel() -> bool:
    return _executavel() is not None


def _converter_arvore(dados: dict) -> Prova:
    meta = dados["objetivo"]
    atomo = Atom(meta["nome"], tuple(meta["argumentos"]))
    objetivo = Nao(atomo) if meta["negado"] else atomo
    substituicoes = {
        nome: formatar(valor) for nome, valor in dados["substituicoes"]
    }
    filhos = tuple(_converter_arvore(filho) for filho in dados["filhos"])
    return Prova(objetivo, dados["regra"], substituicoes, filhos)


def prova(
    fatos: Iterable[tuple], objetivo: Literal, limite: int = LIMITE_PADRAO,
) -> Prova | None:
    """Consulta um objetivo fechado no meta-interpretador escrito em Prolog."""
    executavel = _executavel()
    if executavel is None:
        raise RuntimeError("SWI-Prolog indisponível. Instale swipl ou configure SWIPL.")
    atomo = objetivo.objetivo if isinstance(objetivo, Nao) else objetivo
    if not all(type(termo) in (str, int) for termo in atomo.argumentos):
        raise ValueError("A ponte Prolog exige uma consulta fechada com argumentos simples.")
    if limite < 1:
        raise ValueError("O limite de profundidade deve ser positivo.")
    base = Path(__file__).with_name("base.pl")
    dados = {
        "fatos": list(fatos),
        "objetivo": (atomo.nome, *atomo.argumentos),
        "negado": isinstance(objetivo, Nao),
        "limite": limite,
    }
    try:
        processo = subprocess.run(
            [executavel, "-q", "-f", "none", "-s", str(base), "-g", "executar_json", "-t", "halt"],
            input=json.dumps(dados, ensure_ascii=False),
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
    except subprocess.TimeoutExpired as erro:
        raise RuntimeError("A consulta SWI-Prolog excedeu 60 segundos.") from erro
    if processo.returncode:
        detalhe = processo.stderr.strip()
        if "limite_de_profundidade" in detalhe:
            raise LimiteProfundidade(f"A busca Prolog excedeu {limite} níveis de resolução.")
        raise RuntimeError(f"Falha na consulta SWI-Prolog. {detalhe}")
    resultado = json.loads(processo.stdout)
    return _converter_arvore(resultado) if resultado is not None else None
