/*  RoboMind rule base - safety and behaviour policy for a domestic service robot.

    ADVISORY ONLY. Conclusions are recommendations for a human supervisor (a resident or a
    remote caregiver).

    Conventions
    -----------
    * Every rule's body starts with rid(Id). rid/1 is a no-op for normal execution; the
      meta-interpreter in explain.pl reads it to name the rule in why/how explanations.
      rule_text(Id, Text) gives the supervisor-readable wording of each rule.
    * Situation facts (prefixed "SITUATION" below) are asserted fresh for every decision by the
      Python pipeline from the simulator, the knowledge graph (ontology inferences), the
      Bayesian network, the fuzzy controller, the MDP extension and the planner.
    * Closed-world safety: Prolog's negation as failure treats "not provable" as false. A
      missing sensor therefore never yields "no obstacle": path_verified_clear/0 (r6) demands
      that both detectors are *working* before it may use \+ obstacle_ahead(_).
*/

:- style_check(-discontiguous).   % rule_text/2 facts are interleaved with the rules they describe

% ---------------------------------------------------------------- SITUATION facts (dynamic)
:- dynamic robot/1, in_zone/2, next_zone/2, zone_class/2, zone_hazard/2, robot_class/2,
           sensor_status/2, obstacle_ahead/1, camera_person/2, pet_detected/3,
           battery/1, payload/1, prob/2, fuzzy_speed/1, plan_status/1, plan_reason/1,
           supervisor_override/1, threshold/2, recent_person/2, recent_slips/1, mdp_policy/1,
           recent_pet/4, previous_stop/1.

situation_predicate(robot/1).          situation_predicate(in_zone/2).
situation_predicate(next_zone/2).      situation_predicate(zone_class/2).
situation_predicate(zone_hazard/2).    situation_predicate(robot_class/2).
situation_predicate(sensor_status/2).  situation_predicate(obstacle_ahead/1).
situation_predicate(camera_person/2).  situation_predicate(pet_detected/3).
situation_predicate(battery/1).        situation_predicate(payload/1).
situation_predicate(prob/2).           situation_predicate(fuzzy_speed/1).
situation_predicate(plan_status/1).    situation_predicate(plan_reason/1).
situation_predicate(supervisor_override/1). situation_predicate(threshold/2).
situation_predicate(recent_person/2). situation_predicate(recent_slips/1).
situation_predicate(mdp_policy/1).    situation_predicate(recent_pet/4).
situation_predicate(previous_stop/1).

rid(_).

% ---------------------------------------------------------------- static domain facts
safety_detector(lidar).
safety_detector(camera).
heavy_threshold_kg(5).               % assumption A6
low_battery_pct(20).                 % assumption A7
stop_distance_person_m(1.5).         % guideline G1 (stopping distance 0.93 m + margin)
stop_distance_obstacle_m(1.0).
stop_release_margin_m(0.5).          % assumption A12: 2.5 x the camera's 0.2 m distance noise (hysteresis, r63)
caution_distance_m(3.0).             % guideline G2
narrow_lookahead_m(4.0).
pet_yield_distance_m(6.0).           % assumption A2
pet_in_junction_m(3.0).

% severity orders: higher = more restrictive / more urgent
speed_severity(nominal, 0).  speed_severity(reduced, 1).
speed_severity(creep, 2).    speed_severity(stop, 3).
action_priority(abandon, 100). action_priority(stop, 90).
action_priority(wait, 80).     action_priority(recharge, 60).
action_priority(reroute, 50).  action_priority(slow, 40).
action_priority(proceed, 10).

% ================================================================ 1. Perception (CWA-safe)
rule_text(r1, 'A sensor reading can be used only when the sensor reports status ok.').
sensor_ok(S) :- rid(r1), sensor_status(S, ok).

rule_text(r2, 'A sensor whose reading is missing is treated as unknown, never as clear.').
sensor_missing(S) :- rid(r2), sensor_status(S, missing).

rule_text(r3, 'The camera reports a person in the travel path at distance D.').
person_in_path(D) :- rid(r3), camera_person(D, true).

rule_text(r4, 'The LiDAR return D on the path is treated as a possible person when the Bayesian network believes a person is in the path.').
person_in_path(D) :- rid(r4), obstacle_ahead(D), person_believed.

rule_text(r56, 'PERSISTENCE: a person seen on the path in the last 1.5 s (3 ticks) is assumed still there at the estimated distance D, even if no sensor sees them now.').
person_in_path(D) :- rid(r56), recent_person(D, Age), Age =< 3.

rule_text(r5, 'The Bayesian network believes a person is in the path (posterior above threshold).').
person_believed :- rid(r5), prob(person_in_path, P), threshold(person_in_path, T), P >= T.

rule_text(r6, 'The path counts as verified clear only if LiDAR and camera both work and neither detects anything (guarded negation as failure).').
path_verified_clear :- rid(r6), sensor_ok(lidar), sensor_ok(camera),
    \+ obstacle_ahead(_), \+ camera_person(_, true), \+ person_possible.

rule_text(r7, 'A person is possible when the Bayesian posterior exceeds the precaution threshold.').
person_possible :- rid(r7), prob(person_in_path, P), threshold(person_possible, T), P >= T.

rule_text(r8, 'Perception is degraded when a safety-critical detector has no reading.').
perception_degraded :- rid(r8), safety_detector(S), sensor_missing(S).

rule_text(r9, 'Perception is degraded when the Bayesian network diagnoses a LiDAR fault.').
perception_degraded :- rid(r9), prob(lidar_fault, P), threshold(lidar_fault, T), P >= T.

rule_text(r10, 'An obstacle lies on the path within distance Max.').
obstacle_within(Max) :- rid(r10), obstacle_ahead(D), D =< Max.

rule_text(r11, 'A person lies on the path within distance Max.').
person_within(Max) :- rid(r11), person_in_path(D), D =< Max.

% ================================================================ 2. Environment (from ontology)
rule_text(r12, 'The robot is inside a zone the ontology classifies as NarrowPassage (narrower than 1.2 m).').
narrow_passage(R) :- rid(r12), in_zone(R, Z), zone_class(Z, 'NarrowPassage').

rule_text(r13, 'The robot is in, or about to enter, a NarrowPassage.').
narrow_route(R) :- rid(r13), narrow_passage(R).
narrow_route(R) :- rid(r14), next_zone(R, Z), zone_class(Z, 'NarrowPassage').
rule_text(r14, 'The next zone on the route is classified as NarrowPassage.').

rule_text(r15, 'The robot is in a zone the ontology classifies as ResidentActivityZone (residents usually spend time there).').
activity_zone(R) :- rid(r15), in_zone(R, Z), zone_class(Z, 'ResidentActivityZone').

rule_text(r16, 'The knowledge graph records a WetFloor hazard in the current zone.').
wet_floor(R) :- rid(r16), in_zone(R, Z), zone_hazard(Z, 'WetFloor').

rule_text(r17, 'The Bayesian network believes the floor is wet (e.g. from wheel slip).').
wet_floor(R) :- rid(r17), robot(R), prob(floor_wet, P), threshold(floor_wet, T), P >= T.

rule_text(r18, 'The payload is at least the heavy-load threshold (5 kg).').
heavy_load(R) :- rid(r18), robot(R), payload(Kg), heavy_threshold_kg(H), Kg >= H.

rule_text(r19, 'A person is near: on the path within the caution distance (3 m), or possible per the Bayesian network.').
person_nearby(R) :- rid(r19), robot(R), caution_distance_m(C), person_within(C).
person_nearby(R) :- rid(r20), robot(R), person_possible.
rule_text(r20, 'A person is possible according to the Bayesian network.').

% ================================================================ 3. Speed: default + exceptions
rule_text(r21, 'DEFAULT: travel at nominal speed unless an exception (abnormality) applies.').
speed_mode(R, nominal) :- rid(r21), robot(R), \+ abnormal(R, speed).

rule_text(r22, 'EXCEPTION: a person nearby overrides nominal speed.').
abnormal(R, speed) :- rid(r22), person_nearby(R).
rule_text(r23, 'EXCEPTION: a wet floor overrides nominal speed.').
abnormal(R, speed) :- rid(r23), wet_floor(R).
rule_text(r24, 'EXCEPTION: a narrow passage overrides nominal speed.').
abnormal(R, speed) :- rid(r24), narrow_passage(R).
rule_text(r25, 'EXCEPTION: a resident activity zone (kitchen, living room, bedroom, bathroom) overrides nominal speed.').
abnormal(R, speed) :- rid(r25), activity_zone(R).
rule_text(r26, 'EXCEPTION: a heavy payload overrides nominal speed.').
abnormal(R, speed) :- rid(r26), heavy_load(R).
rule_text(r27, 'EXCEPTION: degraded perception overrides nominal speed.').
abnormal(R, speed) :- rid(r27), robot(R), perception_degraded.
rule_text(r28, 'EXCEPTION: an obstacle within the caution distance overrides nominal speed.').
abnormal(R, speed) :- rid(r28), robot(R), caution_distance_m(C), obstacle_within(C).

rule_text(r60, 'EXCEPTION: repeated wheel slip (2 of the last 3 ticks) means traction is degraded, whatever the cause - braking distance grows, so nominal speed is overridden.').
abnormal(R, speed) :- rid(r60), robot(R), recent_slips(N), N >= 2.

rule_text(r29, 'Any exception lowers the speed mode to at least reduced.').
speed_mode(R, reduced) :- rid(r29), abnormal(R, speed).

rule_text(r30, 'Degraded perception limits speed to creep: the robot cannot see what it would hit.').
speed_mode(R, creep) :- rid(r30), robot(R), perception_degraded.

rule_text(r31, 'A heavy payload in a narrow passage limits speed to creep.').
speed_mode(R, creep) :- rid(r31), narrow_passage(R), heavy_load(R).

rule_text(r32, 'A person on the path within the stopping distance (1.5 m) requires a stop.').
speed_mode(R, stop) :- rid(r32), robot(R), stop_distance_person_m(S), person_within(S).

rule_text(r63, 'HYSTERESIS: a robot that stopped for a person on the last tick holds the stop while a person is still on the path within 1.5 m plus the 0.5 m release margin, so a noisy reading just above 1.5 m does not restart it.').
speed_mode(R, stop) :- rid(r63), robot(R), previous_stop(person), stop_distance_person_m(S),
    stop_release_margin_m(M), Max is S + M, person_within(Max).

rule_text(r33, 'Any obstacle on the path within 1.0 m requires a stop.').
speed_mode(R, stop) :- rid(r33), robot(R), stop_distance_obstacle_m(S), obstacle_within(S).

% ================================================================ 4. Pets, passages, battery, plan
rule_text(r34, 'A pet heading into the hallway junction the robot is about to enter has right-of-way (assumption A2).').
pet_has_right_of_way(R) :- rid(r34), next_zone(R, Z), zone_class(Z, 'Junction'),
    pet_detected(D, PZone, PNext), pet_yield_distance_m(Y), D =< Y,
    ( PNext == Z ; PZone == Z ).

rule_text(r62, 'PERSISTENCE: a pet seen heading into the junction the robot is about to enter in the last 1.5 s (3 ticks) keeps its right-of-way at the estimated distance D, even if the collar tag misses it now.').
pet_has_right_of_way(R) :- rid(r62), next_zone(R, Z), zone_class(Z, 'Junction'),
    recent_pet(D, PZone, PNext, Age), Age =< 3, pet_yield_distance_m(Y), D =< Y,
    ( PNext == Z ; PZone == Z ).

rule_text(r35, 'A pet inside the junction the robot occupies has right-of-way.').
pet_has_right_of_way(R) :- rid(r35), in_zone(R, Z), zone_class(Z, 'Junction'),
    pet_detected(D, Z, _), pet_in_junction_m(M), D =< M.

rule_text(r36, 'Something occupies the narrow passage on the route: it cannot be passed, so wait.').
narrow_passage_occupied(R) :- rid(r36), narrow_route(R), narrow_lookahead_m(L), obstacle_within(L).
narrow_passage_occupied(R) :- rid(r37), narrow_route(R), narrow_lookahead_m(L), person_within(L).
rule_text(r37, 'A person is in or just behind the narrow passage on the route: it cannot be passed, so wait.').

rule_text(r38, 'The measured battery level is below the reserve threshold (20 %).').
battery_low(R) :- rid(r38), robot(R), battery(P), low_battery_pct(T), P < T.

rule_text(r39, 'The ontology classifies the robot as LowBatteryRobot.').
battery_low(R) :- rid(r39), robot_class(R, 'LowBatteryRobot').

rule_text(r59, 'EXTENSION (MDP): the probability of completing the mission without charging, under the MDP\'s stochastic move model, is below the risk threshold.').
battery_risk(R) :- rid(r59), robot(R), prob(mission_success, P), threshold(mission_success, T), P < T.

% ================================================================ 5. Actions
rule_text(r40, 'No feasible plan exists: abandon the task and request assistance.').
action(R, abandon) :- rid(r40), robot(R), plan_status(impossible).

rule_text(r41, 'The speed policy requires a stop.').
action(R, stop) :- rid(r41), speed_mode(R, stop).

rule_text(r42, 'Yield right-of-way to a pet: wait.').
action(R, wait) :- rid(r42), pet_has_right_of_way(R).

rule_text(r43, 'The narrow passage ahead is occupied: wait until it is clear.').
action(R, wait) :- rid(r43), narrow_passage_occupied(R).

rule_text(r44, 'Battery below reserve and a charging plan exists: go and recharge.').
action(R, recharge) :- rid(r44), battery_low(R), \+ plan_status(impossible).

rule_text(r55, 'The mission plan cannot be completed without charging: recharge first.').
action(R, recharge) :- rid(r55), robot(R), plan_status(needs_charge).

rule_text(r61, 'EXTENSION (MDP): the mission is too risky without charging and the optimal MDP policy charges first: recharge first.').
action(R, recharge) :- rid(r61), battery_risk(R), mdp_policy(charge_first), \+ plan_status(impossible).

rule_text(r45, 'The planner re-routed around a blocked passage: follow the new route.').
action(R, reroute) :- rid(r45), robot(R), plan_status(rerouted).

rule_text(r46, 'An exception applies: proceed at reduced or creep speed.').
action(R, slow) :- rid(r46), speed_mode(R, M), memberchk(M, [reduced, creep]).

rule_text(r47, 'No exception applies: proceed at nominal speed.').
action(R, proceed) :- rid(r47), speed_mode(R, nominal).

% ================================================================ 6. Supervisor override (non-monotonic revision)
rule_text(r48, 'A supervisor override is accepted only if it does not contradict a hard safety rule.').
accepted_override(A) :- rid(r48), supervisor_override(A), \+ unsafe_override(A).

rule_text(r49, 'Overriding to proceed is unsafe while a person is within stopping distance or perception is degraded.').
unsafe_override(A) :- rid(r49), memberchk(A, [proceed, slow]),
    ( stop_distance_person_m(S), person_within(S) ; perception_degraded ).

rule_text(r57, 'Overriding to a motion action is unsafe while any rule requires a stop (person or obstacle too close).').
unsafe_override(A) :- rid(r57), memberchk(A, [proceed, slow, reroute, recharge]),
    robot(R), speed_mode(R, stop).

rule_text(r58, 'Overriding to a motion action is unsafe while the robot must yield (pet right-of-way or occupied narrow passage).').
unsafe_override(A) :- rid(r58), memberchk(A, [proceed, slow, reroute, recharge]),
    robot(R), ( pet_has_right_of_way(R) ; narrow_passage_occupied(R) ).

% ================================================================ 7. Incomplete knowledge and conflicts
rule_text(r50, 'A missing sensor reading is reported as information needed.').
info_needed(S) :- rid(r50), sensor_missing(S).

rule_text(r51, 'Without a battery reading the energy budget is unknown and must be measured.').
info_needed(battery_level) :- rid(r51), \+ battery(_).

rule_text(r52, 'CONFLICT: the camera sees a person on the path while a working LiDAR reports no return.').
conflict(camera_vs_lidar) :- rid(r52), camera_person(_, true), sensor_ok(lidar), \+ obstacle_ahead(_).

rule_text(r53, 'CONFLICT: the knowledge graph says the floor is dry but the Bayesian network believes it is wet.').
conflict(kg_vs_bn_floor) :- rid(r53), robot(R), in_zone(R, Z), \+ zone_hazard(Z, 'WetFloor'),
    prob(floor_wet, P), threshold(floor_wet, T), P >= T.

rule_text(r54, 'A conflict between evidence sources is escalated to the supervisor for confirmation.').
info_needed(supervisor_confirmation) :- rid(r54), conflict(_).
