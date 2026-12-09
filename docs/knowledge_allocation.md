# Knowledge allocation — which formalism holds which knowledge, and why

*(Answers report question 1 and scope item B1.)*

A warehouse AMR needs four very different kinds of knowledge. Each formalism below is chosen
because it matches the *shape* of that knowledge; forcing everything into one formalism loses
something essential.

| Knowledge | Example | Formalism | Why this one |
|---|---|---|---|
| **Terminology and structure** — what kinds of things exist and how they relate | "A NarrowAisle is an Aisle narrower than 1.5 m"; "Every LidarFault is recovered by a Stop or SlowDown"; "A Robot has sensors and actuators" | **Description logic / OWL ontology** (Protégé, HermiT) | Concepts are defined by necessary-and-sufficient conditions, so the reasoner *classifies* individuals automatically (zone A2 becomes a NarrowAisle without anyone saying so). Open-world semantics is right for a model of the world that is always incomplete. Consistency checking catches modelling errors (a thing cannot be both Person and Robot). |
| **Facts about this warehouse and its history** | "Zone X1 connects to C_EAST"; "Observation 17 saw a person in A2 at t=3"; "Mission M4 ended with recharge" | **RDF knowledge graph + SPARQL** | Graph-shaped, frequently changing instance data that must be queried flexibly (paths, aggregation, filters). SPARQL answers competency questions over the same vocabulary the ontology defines. |
| **Operational safety policy** — what to *do* | "Travel at nominal speed *unless* a person is near, the floor is wet or the aisle is narrow"; "A forklift at an intersection has right-of-way" | **Prolog rules** (SWI-Prolog) | Policies are defaults with exceptions and need non-monotonic reasoning: adding a fact ("person nearby") must be able to *retract* a conclusion ("nominal speed"). Negation as failure expresses this directly. Rules are readable by the supervisor and every conclusion has a proof tree for why/how explanations. |
| **Uncertain situation and fault diagnosis** | "Camera says person, LiDAR says clear — is a person really there, or is the LiDAR faulty?" | **Bayesian network** (pgmpy) | Sensors are noisy and evidence is partial or contradictory. A BN combines evidence by Bayes' rule, handles *missing* sensors naturally (unobserved nodes are summed out), and its CPTs make every assumption explicit and learnable from data. |
| **Continuous control with vague boundaries** | "If the obstacle is fairly close and the floor is somewhat slippery, go fairly slowly" | **Fuzzy inference** (scikit-fuzzy) | Safe speed is a continuous function of continuous quantities whose categories ("close", "heavy") have no sharp edge. Fuzzy rules give a smooth output instead of the jumps of crisp thresholds, and each output is traceable to the rules that fired. |
| **Sequencing actions under resource limits** | "Pick tote, deliver to packing, but charge first because the battery cannot cover the route" | **PDDL planning** (pyperplan) | Goals, actions with preconditions/effects and limited resources (one charger, one cargo slot, finite battery) form a search problem; a planner finds a valid sequence or proves there is none. |

## Why no single formalism is sufficient

- **OWL alone** cannot express defaults with exceptions (OWL is monotonic: adding knowledge
  never removes a conclusion) and makes no closed-world decisions, so it cannot say "no person
  is known to be near, therefore proceed". It also has no probabilities or numeric control.
- **Prolog alone** works under the *closed-world assumption*: anything not provable is false.
  This is dangerous for perception — "no obstacle detected" would become "no obstacle
  present" (see [cwa_vs_owa.md](cwa_vs_owa.md)). It also has no principled way to weigh
  conflicting noisy sensors.
- **A Bayesian network alone** gives probabilities but not actions, policies, or explanations
  a supervisor can audit rule-by-rule; it also needs a fixed variable set, unlike an ontology.
- **Fuzzy logic alone** has no notion of identity, class hierarchy, or uncertainty about
  whether a fact is true at all (fuzziness ≠ probability: "the floor is 0.6 wet" is a degree,
  "P(floor wet) = 0.6" is a belief).
- **A planner alone** assumes a fully known deterministic world and cannot decide how fast to go
  or whether the sensor it relies on is broken.

RoboMind therefore chains them: **ontology → knowledge graph → Bayesian network → fuzzy
controller → Prolog policy → planner → arbiter**, and each layer's contribution is named in
the final explanation.
