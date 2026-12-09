# Closed-world (Prolog) vs open-world (OWL) assumption

*(Assignment constraint C4; report questions 4 and 12.)*

## The two assumptions

| | OWL / description logic (HermiT) | Prolog (SWI-Prolog) |
|---|---|---|
| Assumption | **Open world**: what is not stated is *unknown*. | **Closed world**: what cannot be proved is *false* (negation as failure, `\+`). |
| Example | The ABox says nothing about a person in X1. HermiT concludes **nothing** about people in X1. | No `camera_person/2` fact exists. `\+ camera_person(_, true)` **succeeds**: "there is no person". |
| Monotonic? | Yes: adding facts never removes conclusions. | No: adding `camera_person(4.0, true)` removes the conclusion `speed_mode(amr1, nominal)` (plunit test `exception_retracts_conclusion_nonmonotonic`). |
| Good for | Classification of zones, items, faults from definitions that hold regardless of missing data. | Policies with defaults and exceptions, and decisions that must be made *now* despite incomplete data. |

## The danger: "no obstacle detected" ≠ "no obstacle present"

Under the closed-world assumption, a naive rule

```prolog
path_clear :- \+ obstacle_ahead(_).          % UNSAFE
```

succeeds whenever the LiDAR publishes **nothing**: when the path really is empty, but also when the
LiDAR cable is unplugged (scenario S06) or the LiDAR cannot see a dark-clothed worker (S08).
Prolog cannot tell "no reading" from "reading says empty"; both leave no fact to prove.

## How RoboMind avoids it

1. **Missing is explicit, not absent.** The simulator and the pipeline send
   `sensor_status(lidar, missing)` instead of silently omitting LiDAR facts (rule r2).
2. **Negation is guarded by sensor health** (rule r6):

   ```prolog
   path_verified_clear :- rid(r6), sensor_ok(lidar), sensor_ok(camera),
       \+ obstacle_ahead(_), \+ camera_person(_, true), \+ person_possible.
   ```

   `\+ obstacle_ahead(_)` is only consulted after both detectors are proved to be *working*.
3. **Missing detectors lower the speed instead of raising it.** `perception_degraded` (r8, r9)
   is an *exception* to the nominal-speed default (r27) and forces creep speed (r30). An absent
   reading therefore makes the robot more cautious, never less.
4. **Missing information is reported.** `info_needed/1` (r50, r51) lists the readings needed
   for a confident decision; the explanation shows them to the supervisor.
5. **Probabilistic evidence fills the gap.** When LiDAR is missing, the Bayesian network sums out
   the unobserved node and still gives `P(person_in_path)` from the camera and zone prior;
   rule r7 (`person_possible`) acts on that posterior.
6. **OWL keeps the open world where it is safe.** Zone and fault classification (NarrowAisle,
   SafetyCriticalFault, ...) never depends on the *absence* of a fact, so the ontology layer
   never draws conclusions from missing perception.

Evidence: scenario S06 (`scenarios/s06_lidar_dropout.yaml`) and the plunit tests
`missing_lidar_is_not_clear` and `clear_requires_working_sensors` in `rules/tests.pl`.
