# Sources

The assignment requires domain knowledge from **at least three credible sources**. The table
below lists each source and exactly what RoboMind takes from it.

> **Honesty note.** The ISO standards are paywalled and were **not** read verbatim while this
> project was built. RoboMind therefore uses them only for *qualitative safety principles* that
> are widely documented, for example "detect persons and slow down or stop before contact".
> **No numeric value in RoboMind is attributed to a standard.** Every number is either derived
> from physics with stated parameters or labelled a *stated expert assumption* in
> [assumptions.md](assumptions.md). Before submission, a team member with access to the
> standards should check the principles below against the standard texts.

## Robotics safety standards

| # | Source | Used for |
|---|---|---|
| S1 | ISO 13482:2014, *Robots and robotic devices — Safety requirements for personal care robots*. ISO, Geneva. | Core safety principles for mobile servant robots that work near people in a home: hazard identification for the operating environment and the persons in it (including children and older people), speed limitation near persons, stopping before contact, protection against falls (stairs and drop-offs), and safe behaviour when a sensing function fails. Used by Prolog rules r10–r33, the stair-landing no-go zone and scenario labels S02, S06, S08 and S10. |
| S2 | ISO 12100:2010, *Safety of machinery — General principles for design — Risk assessment and risk reduction*. ISO, Geneva. | The risk-reduction hierarchy (inherently safe design, then safeguarding, then information for use). It supports the advisory-only design, safety dominance in the arbiter, and the "slow down where persons may be present" defaults. |
| S3 | IEEE Std 1872-2015, *IEEE Standard Ontologies for Robotics and Automation* (CORA). | Upper-level modelling choices in the ontology: the robot as an agent or device, robot parts (sensors, actuators), the robot environment. RoboMind's ontology is **its own model**, inspired by these distinctions. CORA itself is not imported. |

## Textbooks

| # | Source | Used for |
|---|---|---|
| T1 | S. Russell & P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed., Pearson, 2021. | Logic programming, negation as failure, Bayesian networks (d-separation, variable elimination, likelihood weighting), PDDL/STRIPS planning, Markov decision processes and value iteration (chapter 17). |
| T2 | R. Siegwart, I. Nourbakhsh & D. Scaramuzza, *Introduction to Autonomous Mobile Robots*, 2nd ed., MIT Press, 2011. | Mobile-robot perception (range sensors, LiDAR failure modes, sensor noise), localisation and navigation; stopping-distance reasoning for the fuzzy distance sets. |
| T3 | D. Koller & N. Friedman, *Probabilistic Graphical Models: Principles and Techniques*, MIT Press, 2009. | Justifying the BN structure and its independence assumptions; MLE against Bayesian (Dirichlet / BDeu) parameter estimation with little data. |
| T4 | R. Brachman & H. Levesque, *Knowledge Representation and Reasoning*, Morgan Kaufmann, 2004. | Defaults and exceptions; closed- versus open-world assumption. |
| T5 | F. Baader, I. Horrocks, C. Lutz & U. Sattler, *An Introduction to Description Logic*, Cambridge University Press, 2017. | Defined classes, existential and data restrictions, classification and consistency checking. |
| T6 | I. Bratko, *Prolog Programming for Artificial Intelligence*, 4th ed., Addison-Wesley, 2012. | Design of the meta-interpreter for the why/how explanation facility. |
| T7 | M. Ghallab, D. Nau & P. Traverso, *Automated Planning: Theory and Practice*, Morgan Kaufmann, 2004. | STRIPS encoding of resources (discretised battery levels) and plan validity. |
| T8 | M. L. Puterman, *Markov Decision Processes: Discrete Stochastic Dynamic Programming*, Wiley, 1994. | MDP extension: Bellman optimality, value iteration and its convergence, maximal reachability probabilities (`robomind/extension/mdp.py`). |

## Research papers

| # | Source | Used for |
|---|---|---|
| P1 | L. A. Zadeh, "Fuzzy sets", *Information and Control*, 8(3), 338–353, 1965. | Fuzzy set theory. |
| P2 | E. H. Mamdani & S. Assilian, "An experiment in linguistic synthesis with a fuzzy logic controller", *Int. J. Man-Machine Studies*, 7(1), 1–13, 1975. | Mamdani inference and centroid defuzzification in the speed controller. |
| P3 | E. Prestes et al., "Towards a core ontology for robotics and automation", *Robotics and Autonomous Systems*, 61(11), 1193–1204, 2013. | Background to IEEE 1872 (S3). |
| P4 | M. Tenorth & M. Beetz, "KnowRob: A knowledge processing infrastructure for cognition-enabled robots", *Int. J. Robotics Research*, 32(5), 566–590, 2013. | Precedent for combining an OWL ontology with Prolog reasoning in household robotics. KnowRob is cited, not imported. |
| P5 | R. Bellman, "A Markovian decision process", *Journal of Mathematics and Mechanics*, 6(5), 679–684, 1957. | Origin of the MDP formulation and the Bellman equation used by the extension. |

## Software (cited with attribution)

| Tool | Reference |
|---|---|
| pgmpy | A. Ankan & A. Panda, "pgmpy: Probabilistic graphical models using Python", *Proc. 14th Python in Science Conf. (SciPy)*, 2015. |
| scikit-fuzzy | J. Warner et al., scikit-fuzzy, https://github.com/scikit-fuzzy/scikit-fuzzy |
| owlready2 | J.-B. Lamy, "Owlready: Ontology-oriented programming in Python with automatic classification and high level constructs for biomedical ontologies", *Artificial Intelligence in Medicine*, 80, 11–28, 2017. |
| HermiT | B. Glimm, I. Horrocks, B. Motik, G. Stoilos & Z. Wang, "HermiT: An OWL 2 Reasoner", *J. Automated Reasoning*, 53(3), 245–269, 2014. |
| pyperplan | Y. Alkhazraji et al., pyperplan, https://github.com/aibasel/pyperplan |
| SWI-Prolog | J. Wielemaker et al., "SWI-Prolog", *Theory and Practice of Logic Programming*, 12(1-2), 67–96, 2012. |
| rdflib | RDFLib team, https://github.com/RDFLib/rdflib |

## Data

All data in this project is **SYNTHETIC**: the simulator's sensor streams and the Bayesian-network
training logs. The RoboMind simulator generates it with the fixed seed in `config/settings.yaml`.
Every file that contains it is labelled `SYNTHETIC` in its name or header.
