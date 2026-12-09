# Knowledge allocation: which formalism holds which knowledge, and why

*(This answers report question 1 and scope item B1.)*

A domestic service robot needs several very different kinds of knowledge. Each formalism below
was chosen because it matches the *shape* of that knowledge. Forcing everything into one
formalism loses something essential.

| Knowledge | Example | Formalism | Why this one |
|---|---|---|---|
| **Terminology and structure:** what kinds of things exist and how they relate | "A NarrowPassage is a zone narrower than 1.2 m"; "every LidarFault is recovered by SlowDown"; "a robot has sensors and actuators" | **Description logic / OWL ontology** (Protégé, HermiT) | Concepts are defined by necessary and sufficient conditions, so the reasoner *classifies* individuals automatically. The bathroom doorway becomes a NarrowPassage without anyone asserting it. Open-world semantics suits a model of the home that is always incomplete. Consistency checking catches modelling errors, such as something being both a Person and a Robot. |
| **Facts about this home and its history** | "The junction J1 connects to the east hallway"; "observation 17 saw a person in the hallway at t = 3"; "mission M4 ended with a recharge" | **RDF knowledge graph + SPARQL** | This is graph-shaped instance data that changes often and must be queried flexibly (paths, aggregation, filters). SPARQL answers the competency questions over the same vocabulary that the ontology defines. |
| **Operational safety policy:** what to *do* | "Travel at nominal speed *unless* a person is near, the floor is wet or the passage is narrow"; "a pet at a junction has right-of-way" | **Prolog rules** (SWI-Prolog) | Policies are defaults with exceptions, and need non-monotonic reasoning: adding a fact ("person nearby") must be able to *retract* a conclusion ("nominal speed"). Negation as failure expresses this directly. Residents and caregivers can read the rules, and every conclusion has a proof tree for why/how explanations. |
| **Uncertain situation and fault diagnosis** | "The camera says person, the LiDAR says clear: is someone really there (a crawling child below the LiDAR's scan plane), or is it a false detection?" | **Bayesian network** (pgmpy) | Sensors are noisy and the evidence is partial or contradictory. A BN combines evidence by Bayes' rule and handles *missing* sensors naturally, by summing out unobserved nodes. Its CPTs make every assumption explicit and learnable from data. |
| **Continuous control with vague boundaries** | "If the obstacle is fairly close and the floor is somewhat slippery, go fairly slowly" | **Fuzzy inference** (scikit-fuzzy) | Safe speed is a continuous function of continuous quantities, and categories such as "close" or "heavy" have no sharp edge. Fuzzy rules give a smooth output instead of the jumps of crisp thresholds, and each output can be traced to the rules that fired. |
| **Sequencing actions under resource limits** | "Fetch the mug from the kitchen and hand it to the resident, but charge first if the battery cannot cover the route" | **PDDL planning** (pyperplan) | Goals, actions with preconditions and effects, and limited resources (one charger, one gripper, a finite battery) form a search problem. A planner finds a valid sequence or proves there is none. |
| **Sequential decisions under uncertain outcomes** (extension) | "A trip through the bathroom doorway and the living room needs a detour 20–25 % of the time; with this battery, is it worth going now or charging first?" | **Markov decision process** (value iteration) | The PDDL planner assumes every move costs exactly one battery level. Real moves in a home sometimes take detours. An MDP models those outcomes probabilistically and finds the policy with the best expected value, together with the probability that the mission succeeds. |

## Why no single formalism is sufficient

- **OWL alone** cannot express defaults with exceptions. OWL is monotonic: adding knowledge
  never removes a conclusion. It also makes no closed-world decisions, so it cannot say "no person
  is known to be near, therefore proceed". It has no probabilities and no numeric control.
- **Prolog alone** works under the *closed-world assumption*: anything that cannot be proved is
  false. This is dangerous for perception, because "no obstacle detected" would become "no
  obstacle present" (see [cwa_vs_owa.md](cwa_vs_owa.md)). Prolog also has no principled way to
  weigh conflicting noisy sensors.
- **A Bayesian network alone** gives probabilities but not actions, policies, or explanations
  that a supervisor can audit rule by rule. It also needs a fixed set of variables, unlike an
  ontology.
- **Fuzzy logic alone** has no notion of identity, of a class hierarchy, or of uncertainty about
  whether a fact is true at all. Fuzziness is not probability: "the floor is 0.6 wet" is a
  degree, while "P(floor wet) = 0.6" is a belief.
- **A planner alone** assumes a fully known, deterministic world. It cannot decide how fast to go,
  whether the sensor it relies on is broken, or how risky a plan is when moves can go wrong. The
  MDP extension covers that last gap.

RoboMind therefore chains the formalisms: **ontology → knowledge graph → Bayesian network → fuzzy
controller → MDP → planner → Prolog policy → arbiter**. The final explanation names the
contribution of each layer.
