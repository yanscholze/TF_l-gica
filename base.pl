:- use_module(library(http/json)).
:- dynamic fato_entrada/1.

% regra(Rotulo, Cabeca, Corpo, VariaveisDaRegra).
regra(papel_direto, papel_efetivo(Pessoa, Papel),
      [papel(Pessoa, Papel)], ['Pessoa'=Pessoa, 'Papel'=Papel]).

regra(papel_herdado, papel_efetivo(Pessoa, Papel),
      [papel(Pessoa, Superior), heranca(Superior, Papel)],
      ['Pessoa'=Pessoa, 'Papel'=Papel, 'Superior'=Superior]).

regra(heranca_direta, heranca(Superior, Inferior),
      [herda(Superior, Inferior)], ['Superior'=Superior, 'Inferior'=Inferior]).

regra(heranca_transitiva, heranca(Superior, Inferior),
      [herda(Superior, Intermediario), heranca(Intermediario, Inferior)],
      ['Superior'=Superior, 'Inferior'=Inferior, 'Intermediario'=Intermediario]).

regra(permissao_por_papel, direito_papel(Pessoa, Acao, Tipo),
      [papel_efetivo(Pessoa, Papel), permissao(Papel, Acao, Tipo)],
      ['Pessoa'=Pessoa, 'Acao'=Acao, 'Tipo'=Tipo, 'Papel'=Papel]).

regra(direito_por_papel, direito(Pessoa, Acao, Recurso, Hora),
      [tipo_recurso(Recurso, Tipo), direito_papel(Pessoa, Acao, Tipo)],
      ['Pessoa'=Pessoa, 'Acao'=Acao, 'Recurso'=Recurso, 'Hora'=Hora, 'Tipo'=Tipo]).

regra(direito_por_delegacao, direito(Pessoa, Acao, Recurso, Hora),
      [tipo_recurso(Recurso, Tipo), delega(Origem, Pessoa, Acao, Tipo, Inicio, Fim),
       dentro(Hora, Inicio, Fim), direito_papel(Origem, Acao, Tipo)],
      ['Pessoa'=Pessoa, 'Acao'=Acao, 'Recurso'=Recurso, 'Hora'=Hora, 'Tipo'=Tipo,
       'Origem'=Origem, 'Inicio'=Inicio, 'Fim'=Fim]).

regra(excecao_por_papel, pessoa_excecao(Pessoa),
      [papel_efetivo(Pessoa, Papel), excecao_horario(Papel)],
      ['Pessoa'=Pessoa, 'Papel'=Papel]).

regra(negar_autoaprovacao, nega(Pessoa, aprovar, Recurso, Hora),
      [solicitante(Recurso, Pessoa)],
      ['Pessoa'=Pessoa, 'Recurso'=Recurso, 'Hora'=Hora]).

regra(negar_fora_do_horario, nega(Pessoa, Acao, Recurso, Hora),
      [horario(Recurso, Inicio, Fim), fora(Hora, Inicio, Fim), nao(pessoa_excecao(Pessoa))],
      ['Pessoa'=Pessoa, 'Acao'=Acao, 'Recurso'=Recurso, 'Hora'=Hora,
       'Inicio'=Inicio, 'Fim'=Fim]).

regra(permitir_sem_proibicao, pode(Pessoa, Acao, Recurso, Hora),
      [direito(Pessoa, Acao, Recurso, Hora), nao(nega(Pessoa, Acao, Recurso, Hora))],
      ['Pessoa'=Pessoa, 'Acao'=Acao, 'Recurso'=Recurso, 'Hora'=Hora]).

clausula(Rotulo, Cabeca, Corpo, Nomes) :-
    regra(Rotulo, Cabeca, Corpo, Nomes).
clausula(Rotulo, Cabeca, [], []) :-
    fato_entrada(Cabeca),
    functor(Cabeca, Nome, _),
    atom_concat(fato_, Nome, Rotulo).

prova(Objetivo, Arvore) :-
    prova_limitada(Objetivo, 256, Arvore).

prova_limitada(Objetivo, Limite, Arvore) :-
    Estado = estado(false),
    ( resolver(Objetivo, [], Limite, Estado, Arvore)
    ; arg(1, Estado, true),
      throw(error(resource_error(limite_de_profundidade), prova/2))
    ).

variante(Objetivo, [Ancestral|_]) :-
    Objetivo =@= Ancestral.
variante(Objetivo, [_|Resto]) :-
    variante(Objetivo, Resto).

resolver(nao(Objetivo), Ancestrais, Limite, Estado,
         arvore(nao(Objetivo), negacao_por_falha, [], [])) :- !,
    ( ground(Objetivo) -> true
    ; throw(error(instantiation_error, negacao_por_falha))
    ),
    EstadoInterno = estado(false),
    \+ resolver(Objetivo, Ancestrais, Limite, EstadoInterno, _),
    ( arg(1, EstadoInterno, true) -> nb_setarg(1, Estado, true), fail
    ; true
    ).
resolver(Objetivo, Ancestrais, Limite, Estado, arvore(Objetivo, Rotulo, Nomes, Filhos)) :-
    \+ variante(Objetivo, Ancestrais),
    copy_term(Objetivo, Ancestral),
    clausula(Rotulo, Cabeca, Corpo, Nomes),
    unify_with_occurs_check(Objetivo, Cabeca),
    ( Limite > 0
    -> Menor is Limite - 1,
       resolver_lista(Corpo, [Ancestral|Ancestrais], Menor, Estado, Filhos)
    ; nb_setarg(1, Estado, true), !, fail
    ).

resolver_lista([], _, _, _, []).
resolver_lista([Objetivo|Resto], Ancestrais, Limite, Estado, [Filho|Filhos]) :-
    resolver(Objetivo, Ancestrais, Limite, Estado, Filho),
    resolver_lista(Resto, Ancestrais, Limite, Estado, Filhos).

% Adaptador JSON. Os termos recebidos são dados, avaliados pelo meta-interpretador.
escalar_json(Texto, Atomo) :-
    string(Texto), !,
    atom_string(Atomo, Texto).
escalar_json(Numero, Numero) :-
    integer(Numero).

termo_json([Nome|Args], Termo) :-
    atom_string(Predicado, Nome),
    maplist(escalar_json, Args, Argumentos),
    Termo =.. [Predicado|Argumentos].

registrar(Linha) :-
    termo_json(Linha, Fato),
    assertz(fato_entrada(Fato)).

valor_json(Atomo, Texto) :-
    atom(Atomo), !,
    atom_string(Atomo, Texto).
valor_json(Numero, Numero) :-
    integer(Numero).

atomo_json(Objetivo, Nome, Args) :-
    Objetivo =.. [Predicado|Argumentos],
    atom_string(Predicado, Nome),
    maplist(valor_json, Argumentos, Args).

objetivo_json(nao(Objetivo), _{nome:Nome, argumentos:Args, negado:true}) :- !,
    atomo_json(Objetivo, Nome, Args).
objetivo_json(Objetivo, _{nome:Nome, argumentos:Args, negado:false}) :-
    atomo_json(Objetivo, Nome, Args).

arvore_json(arvore(Objetivo, Rotulo, Nomes, Filhos), JSON) :-
    objetivo_json(Objetivo, Meta),
    findall([Nome, Valor], (member(Nome=Termo, Nomes), valor_json(Termo, Valor)), Substituicoes),
    maplist(arvore_json, Filhos, Provas),
    JSON = _{objetivo:Meta, regra:Rotulo, substituicoes:Substituicoes, filhos:Provas}.

executar_json :-
    json_read_dict(current_input, Dados),
    maplist(registrar, Dados.fatos),
    termo_json(Dados.objetivo, Atomo),
    ( Dados.negado == true -> Objetivo = nao(Atomo)
    ; Objetivo = Atomo
    ),
    ( once(prova_limitada(Objetivo, Dados.limite, Prova)) -> arvore_json(Prova, Resultado)
    ; Resultado = null
    ),
    json_write_dict(current_output, Resultado, [width(0)]),
    nl.
