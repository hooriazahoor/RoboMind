/*  Explanation facility for the RoboMind rule base (why / how / why-not) and decision procedure.

    prove(Goal, Proof)   meta-interpreter returning a proof tree:
        by(Goal, RuleId, BodyProof)  - Goal derived by rule RuleId
        fact(Goal)                   - Goal is a (situation or domain) fact
        naf(Goal)                    - \+ Goal succeeded: Goal is NOT provable (negation as failure)
        builtin(Goal)                - comparison / library call
        and(P1, P2)                  - conjunction

    how(Goal)          print the proof tree: HOW was Goal concluded?
    why(Fact)          print the chain of conclusions in the decision that USED Fact: WHY was it needed?
    why_not(Goal)      for a failed default, show the exception that blocked it.

    Tracing: with trace_on/0 the meta-interpreter records Byrd-box events
    (call / exit / redo / fail) in trace_event/3, showing search and backtracking.
*/

:- dynamic tracing/0, trace_event/3, trace_counter/1.

% ---------------------------------------------------------------- meta-interpreter
prove(G, P) :- prove(G, P, 0).

prove(true, true, _) :- !.
prove((A, B), and(PA, PB), D) :- !, prove(A, PA, D), prove(B, PB, D).
prove((A ; B), P, D) :- !, ( prove(A, P, D) ; prove(B, P, D) ).
prove(\+ A, naf(A), D) :- !, \+ prove(A, _, D).
prove(rid(_), true, _) :- !.
prove(G, builtin(G), _) :- builtin_goal(G), !, call(G).
prove(G, Proof, D) :-
    D1 is D + 1,
    traced(G, D, user_clause(G, Proof, D1)).

user_clause(G, fact(G), _) :- clause(G, true).
user_clause(G, by(G, Id, BP), D) :- clause(G, Body), Body = (rid(Id), Rest), prove(Rest, BP, D).

builtin_goal(G) :-
    predicate_property(G, built_in) ; predicate_property(G, imported_from(_)).

% Byrd box: call -> (exit -> redo on backtracking) | fail
traced(G, D, Goal) :-
    (   tracing
    ->  log_event(call, D, G),
        (   call(Goal), ( log_event(exit, D, G) ; log_event(redo, D, G), fail )
        ;   log_event(fail, D, G), fail
        )
    ;   call(Goal)
    ).

log_event(Port, D, G) :-
    retract(trace_counter(N)), N1 is N + 1, assertz(trace_counter(N1)),
    copy_term(G, GC), numbervars(GC, 0, _),
    assertz(trace_event(N1, Port, D-GC)).

trace_on  :- retractall(trace_event(_, _, _)), retractall(trace_counter(_)),
             assertz(trace_counter(0)), assertz(tracing).
trace_off :- retractall(tracing).

% ---------------------------------------------------------------- decision procedure
% All derivable actions are collected by backtracking through every action/2 clause
% (findall), then the highest-priority one is chosen. The same is done for speed modes.

decide(R, Result) :-
    findall(A-P, prove(action(R, A), P), Cands0),
    first_per_key(Cands0, Cands),                        % one (the first) proof per action
    findall(M-P, prove(speed_mode(R, M), P), Modes0),
    first_per_key(Modes0, Modes),
    most_restrictive(Modes, Mode-ModeProof),
    (   prove(accepted_override(OA), OP)
    ->  Action = OA, ActionProof = OP, Overridden = true
    ;   highest_priority(Cands, Action-ActionProof), Overridden = false
    ),
    findall(I, prove(info_needed(I), _), Is0), sort(Is0, Info),
    findall(C, prove(conflict(C), _), Cs0), sort(Cs0, Conflicts),
    findall(O-P2, (supervisor_override(O), \+ prove(accepted_override(O), _),
                   prove(unsafe_override(O), P2)), Rejected0),
    first_per_key(Rejected0, Rejected),                  % one proof per rejected override
    why_not_nominal(R, Blockers),
    Result = _{action: Action, action_proof: ActionProof, speed_mode: Mode,
               speed_proof: ModeProof, candidates: Cands, modes: Modes,
               info_needed: Info, conflicts: Conflicts, override_accepted: Overridden,
               rejected_overrides: Rejected, nominal_blocked_by: Blockers}.

highest_priority(Cands, Best) :-
    findall(Pr-(A-P), (member(A-P, Cands), action_priority(A, Pr)), L),
    max_member(_-Best, L).

most_restrictive([], nominal-none) :- !.
most_restrictive(Modes, Best) :-
    findall(S-(M-P), (member(M-P, Modes), speed_severity(M, S)), L),
    max_member(_-Best, L).

% ---------------------------------------------------------------- why not nominal speed?
% The default r21 fails exactly when some abnormal(R, speed) exception is provable.
why_not_nominal(R, Blockers) :-
    (   prove(speed_mode(R, nominal), _)
    ->  Blockers = []
    ;   findall(Id-P, (prove(abnormal(R, speed), P), P = by(_, Id, _)), B0),
        first_per_key(B0, Blockers)
    ).

% first_per_key(+Pairs, -Unique): keep the first Value for each Key, preserving order.
first_per_key(Pairs, Unique) :- first_per_key(Pairs, [], Unique).
first_per_key([], _, []).
first_per_key([K-V | T], Seen, Out) :-
    (   memberchk(K, Seen) -> Out = Out1
    ;   Out = [K-V | Out1]
    ),
    first_per_key(T, [K | Seen], Out1).

% ---------------------------------------------------------------- printing (how / why / why_not)
how(Goal) :-
    (   prove(Goal, P) -> print_proof(P, 0)
    ;   format("~q is NOT provable.~n", [Goal])
    ).

print_proof(true, _) :- !.
print_proof(and(A, B), D) :- !, print_proof(A, D), print_proof(B, D).
print_proof(by(G, Id, BP), D) :- !,
    rule_text(Id, T), tab(D * 2),
    format("~q  <= rule ~w: ~w~n", [G, Id, T]), D1 is D + 1, print_proof(BP, D1).
print_proof(fact(G), D) :- !, tab(D * 2), format("~q  (fact)~n", [G]).
print_proof(naf(G), D) :- !, tab(D * 2), format("not ~q  (negation as failure: not provable)~n", [G]).
print_proof(builtin(G), D) :- tab(D * 2), format("~q  (test)~n", [G]).

why(Fact) :-
    robot(R), decide(R, Res),
    (   path_to(Fact, Res.action_proof, Chain)
    ->  format("~q is needed because:~n", [Fact]),
        forall(member(G-Id, Chain), (rule_text(Id, T), format("  it supports ~q (rule ~w: ~w)~n", [G, Id, T])))
    ;   format("~q was not used in the current decision.~n", [Fact])
    ).

path_to(F, fact(F), []).
path_to(F, and(A, B), C) :- ( path_to(F, A, C) ; path_to(F, B, C) ).
path_to(F, by(G, Id, BP), [G-Id | C]) :- path_to(F, BP, C).

why_not(Goal) :-
    (   prove(Goal, _) -> format("~q is provable.~n", [Goal])
    ;   format("~q is not provable.~n", [Goal]),
        findall(Id-(Ex-P), ( clause(Goal, (rid(Id), Body)), blocking_exception(Body, Ex, P) ), L),
        findall(EId-(Id-(Ex-P)), ( member(Id-(Ex-P), L), P = by(_, EId, _) ), L2),
        first_per_key(L2, Unique),            % one proof per blocking exception rule
        forall(member(_-(Id-(Ex-P)), Unique),
               ( rule_text(Id, T), format("  rule ~w (~w) is blocked because ~q holds:~n", [Id, T, Ex]),
                 print_proof(P, 2) ))
    ).

blocking_exception((A, B), Ex, P) :- !, ( blocking_exception(A, Ex, P) ; blocking_exception(B, Ex, P) ).
blocking_exception(\+ Ex, Ex, P) :- prove(Ex, P).
