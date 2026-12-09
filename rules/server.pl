/*  JSON-lines server used by the Python pipeline (robomind/rules/prolog_bridge.py).

    Each request is ONE line of JSON:
      {"facts": [["in_zone", "dsr1", "HALL_W"], ["obstacle_ahead", 3.2], ...],
       "trace": false}
    Strings become atoms, numbers stay numbers, true/false become atoms.
    The server clears all situation facts, asserts the new ones, runs decide/2 and replies
    with ONE line of JSON (proof trees included). Facts are passed as data, never parsed as
    code, so a malformed fact cannot execute anything.
*/

:- use_module(library(http/json)).
:- initialization(main, main).

:- prolog_load_context(directory, Dir), asserta(user:file_search_path(rm, Dir)).
:- consult(rm(robomind)).
:- consult(rm(explain)).

main :-
    set_stream(user_input, encoding(utf8)),
    set_stream(user_output, encoding(utf8)),
    format("~w~n", ['{"ready": true}']), flush_output,
    serve.

serve :-
    read_line_to_string(user_input, Line),
    (   Line == end_of_file -> true
    ;   catch(handle(Line, Reply), E, (message_to_codes(E, Reply0), Reply = _{error: Reply0})),
        json_write_dict(current_output, Reply, [width(0)]), nl, flush_output,
        serve
    ).

message_to_codes(E, S) :- format(string(S), "~q", [E]).

handle(Line, Reply) :-
    atom_json_dict(Line, Req, []),
    clear_situation,
    forall(member(F, Req.facts), assert_fact(F)),
    (   get_dict(trace, Req, true) -> trace_on ; trace_off ),
    robot(R),
    decide(R, Res),
    trace_off,
    findall(_{n: N, port: Port, depth: D, goal: GS},
            ( trace_event(N, Port, D-G), format(string(GS), "~p", [G]) ), Trace),
    retractall(trace_event(_, _, _)),
    proof_json(Res.action_proof, AP),
    proof_json(Res.speed_proof, SP),
    findall(_{action: A, rules: Ids}, (member(A-P, Res.candidates), rules_in(P, Ids)), Cands),
    findall(_{mode: M, rules: Ids}, (member(M-P, Res.modes), rules_in(P, Ids)), Modes),
    findall(_{rule: Id, text: T}, (member(Id-_, Res.nominal_blocked_by), rule_text(Id, T)), Blk),
    findall(_{override: O, rules: Ids}, (member(O-P, Res.rejected_overrides), rules_in(P, Ids)), Rej),
    rules_in(Res.action_proof, ARules), rules_in(Res.speed_proof, SRules),
    Reply = _{action: Res.action, speed_mode: Res.speed_mode,
              action_proof: AP, speed_proof: SP,
              action_rules: ARules, speed_rules: SRules,
              candidates: Cands, modes: Modes,
              info_needed: Res.info_needed, conflicts: Res.conflicts,
              override_accepted: Res.override_accepted, rejected_overrides: Rej,
              nominal_blocked_by: Blk, trace: Trace}.

clear_situation :-
    forall(situation_predicate(Name/Arity), (functor(H, Name, Arity), retractall(H))).

assert_fact([Name | Args]) :-
    atom_string(N, Name),
    maplist(json_arg, Args, PArgs),
    T =.. [N | PArgs],
    functor(T, N, A),
    (   situation_predicate(N/A) -> assertz(T)
    ;   throw(error(domain_error(situation_fact, N/A), _))
    ).

json_arg(X, X) :- number(X), !.
json_arg(true, true) :- !.
json_arg(false, false) :- !.
json_arg(S, A) :- string(S), !, atom_string(A, S).
json_arg(X, X).

% ---------------------------------------------------------------- proof -> JSON
proof_json(none, _{goal: "no rule applies", kind: "none"}) :- !.
proof_json(P, J) :- proof_nodes(P, [J]), !.
proof_json(_, _{goal: "true", kind: "true"}).

proof_nodes(true, []) :- !.
proof_nodes(and(A, B), L) :- !, proof_nodes(A, LA), proof_nodes(B, LB), append(LA, LB, L).
proof_nodes(by(G, Id, BP), [_{goal: GS, kind: "rule", rule: Id, text: T, children: C}]) :- !,
    fmt(G, GS), ( rule_text(Id, T) -> true ; T = "" ), proof_nodes(BP, C).
proof_nodes(fact(G), [_{goal: GS, kind: "fact"}]) :- !, fmt(G, GS).
proof_nodes(naf(G), [_{goal: GS, kind: "naf"}]) :- !, fmt(G, G0), string_concat("not ", G0, GS).
proof_nodes(builtin(G), [_{goal: GS, kind: "test"}]) :- fmt(G, GS).

fmt(G, S) :- format(string(S), "~q", [G]).

rules_in(P, Ids) :- findall(Id, sub_rule(P, Id), L), list_to_set(L, Ids).
sub_rule(by(_, Id, _), Id).
sub_rule(by(_, _, BP), Id) :- sub_rule(BP, Id).
sub_rule(and(A, B), Id) :- ( sub_rule(A, Id) ; sub_rule(B, Id) ).
