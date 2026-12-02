# Guardiões do Acervo

Motor de inferência para pedidos de acesso em um museu. O sistema recebe uma política em JSON, avalia o pedido e explica a decisão com regras, substituições e análise SAT.

## Execução

Use Python 3.10 ou superior. O motor padrão roda com a biblioteca padrão do Python.

```bash
python main.py --entrada casos/base.json --pergunta davi aprovar p8 10
```

O resultado é `PERMITIDO`. Davi recebeu de Bia uma delegação das 9h às 12h, e Bia tem permissão para aprovar empréstimos. Troque `p8` por `p7` para ver por que a autoaprovação é negada.

### Comparar com SWI-Prolog e exportar FNC

Instale o [SWI-Prolog](https://www.swi-prolog.org/download/stable) e deixe `swipl` no PATH. Se o executável estiver em outro lugar, passe o caminho pela variável de ambiente `SWIPL`.

```bash
python main.py --entrada casos/base.json --pergunta davi aprovar p8 10 --motor ambos --dimacs consulta.cnf
```

`--motor prolog` mostra só a prova do SWI-Prolog. `--motor ambos` compara os dois motores. `--dimacs` grava a FNC com comentários que mapeiam o número de cada variável para o átomo que ela representa.

### Testar

Com Python e SWI-Prolog disponíveis, instale a dependência de testes em um ambiente virtual e rode a suíte.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

No PowerShell, ative com `.venv\Scripts\Activate.ps1`. Os testes comparam `pode/4`, `nega/4` e `direito/4` nos dois motores, verificam SAT e executam a CLI com entradas novas.

## Formato da política

O arquivo [casos/base.json](casos/base.json) reproduz a política de exemplo da disciplina. A linha de comando recebe a pergunta concreta na ordem **pessoa, ação, recurso, hora**.

| Campo | Formato |
| --- | --- |
| `papeis` | Objeto `{"pessoa": "papel"}`. Use uma lista de textos para atribuir vários papéis. |
| `herda` | Lista de `[papel_superior, papel_inferior]`. |
| `permissoes` | Lista de `[papel, acao, tipo_recurso]`. |
| `delegacoes` | Lista de `[origem, destino, acao, tipo_recurso, inicio, fim]`. |
| `pedidos` | Objeto `{"id_do_pedido": "autor"}`. Pedidos cadastrados têm tipo `emprestimo`. Outro identificador usa seu próprio nome como tipo. |
| `horarios` | Objeto `{"recurso": [inicio, fim]}`. Se omitido, vale `{"reserva_tecnica": [8, 18]}`. |
| `excecoes_de_horario` | Lista de papéis com exceção. Se omitida, vale `["seguranca"]`. |
| `papeis_possiveis` | Lista de `[pessoa, papel]` cuja presença é desconhecida. |
| `papeis_negados` | Lista de `[pessoa, papel]` explicitamente ausentes. |

Horários são inteiros de 0 a 23, com as duas pontas inclusas. As janelas ficam no mesmo dia. O JSON pode fornecer sua própria configuração de horários e exceções. Uma exceção impede a proibição por horário, enquanto a decisão ainda exige um direito. A delegação exige direito pelo papel efetivo de quem delega e não se reencadeia. A herança segue a direção superior → inferior, inclusive nos papéis de exceção.

Um papel omitido em todos os três conjuntos de atribuições fica ausente. Um par marcado simultaneamente como confirmado e negado torna a entrada inconsistente. Cada conjunto de valores dos papéis possíveis forma uma complementação candidata, com os demais predicados determinados.

## Respostas e exemplos

| Resposta | Interpretação | Exemplo |
| --- | --- | --- |
| `PERMITIDO` | Há modelos e todos satisfazem `pode`. | Davi aprova `p8` às 10h em `base.json`. |
| `NEGADO` | Há modelos e todos satisfazem `¬pode`. | Davi tenta aprovar `p7` às 10h em `base.json`. |
| `INDETERMINADO` | Existem modelos com decisões diferentes. | Lia lê `catalogo` às 10h em `extra_08_ambiguo.json`. |
| `INCONSISTENTE` | A FNC não tem modelo. | Lia lê `catalogo` às 10h em `extra_07_inconsistente.json`. |

Para a resposta indeterminada, a CLI mostra uma configuração de papéis para cada decisão. Em caso de ciclo de herança, mostra um caminho fechado e usa o controle de laços para explorar caminhos úteis.

## Código e defesa

| Arquivo | Responsabilidade |
| --- | --- |
| `contexto.py` | Validação do JSON, geração de fatos, tipo do recurso e detecção de ciclo. |
| `regras.py` | Cláusulas da política em Python, com rótulos usados na explicação. |
| `motor.py` | Termos, composição, unificação com verificação de ocorrência, SLD e negação por falha. |
| `base.pl` / `prolog.py` | Base em SWI-Prolog, meta-interpretador `prova/2` e ponte JSON. |
| `sat.py` | Grounding, FNC, DIMACS, DPLL, refutação e contagem. |
| `main.py` | Consulta, testemunhas SAT, comparação e impressão das provas. |
| `casos/` / `tests/` | Política de aceitação, oito políticas próprias e testes automatizados. |

A [modelagem formal e os resultados](Materiais/Modelagem_e_Resultados.pdf) trazem os predicados, as cláusulas, a derivação por resolução e as decisões dos dezoito casos. O [mapa do código](Materiais/Mapa_Mental_do_Codigo.pdf) acompanha o fluxo de uma consulta. O [roteiro](Materiais/Roteiro_de_Apresentacao.pdf) inclui os comandos da demonstração e o preparo para um JSON novo.

O grounding é especializado para a consulta e usa os fatos fixos para simplificar as regras proposicionais. O motor SLD procura uma primeira prova e limita a profundidade a 256 níveis. Se uma busca necessária atingir esse limite sem conclusão, a CLI informa o erro. Trata-se de uma política lógica em arquivo para fins de estudo, com uma decisão por consulta.

[Enunciado da disciplina](https://wilcilene.github.io/estudos/disciplinas/logica-para-computacao/2027/trabalho-final.html)
