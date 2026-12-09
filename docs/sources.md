# Sources

The assignment requires domain knowledge from **at least three credible sources**. The table
below lists each source and exactly what RoboMind takes from it.

> **Honesty note.** ISO/ANSI standards are paywalled and were **not** read verbatim while
> building this project. RoboMind therefore uses them only for *qualitative safety principles*
> that are widely documented (e.g. "detect persons and stop or slow before contact"). **No
> numeric value in RoboMind is attributed to a standard.** Every number is either derived from
> physics with stated parameters or labelled a *stated expert assumption* in
> [assumptions.md](assumptions.md). Before submission, a team member with access to the
> standards should check the principles below against the standard text.

## Robotics safety standards

| # | Source | Used for |
|---|---|---|
| S1 | ISO 3691-4:2023, *Industrial trucks — Safety requirements and verification — Part 4: Driverless industrial trucks and their systems*. ISO, Geneva. | Core safety principles for warehouse AMRs: personnel detection in the travel path, speed reduction / stopping before contact, special operating zones where persons may be present, behaviour on detection-system faults (fail-safe stop/slow). Prolog rules R10–R19, scenario labels S02, S06, S08, S10. |
| S2 | ANSI/RIA R15.08-1-2020, *Industrial Mobile Robots — Safety Requirements — Part 1: Requirements for the Industrial Mobile Robot*. Robotic Industries Association. | Classification of industrial mobile robots, need for safety-rated speed monitoring and hazard-zone behaviour; supports the "slow in shared zones" defaults. |
| S3 | IEEE Std 1872-2015, *IEEE Standard Ontologies for Robotics and Automation* (CORA). | Upper-level modelling choices in the ontology: Robot as an agent/device, robot parts (sensors, actuators), robot environment, robot group. RoboMind's ontology is **its own model** inspired by these distinctions; CORA itself is not imported. |

## Textbooks

| # | Source | Used for |
|---|---|---|
| T1 | S. Russell & P. Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed., Pearson, 2021. | Logic programming, negation as failure, Bayesian networks (d-separation, variable elimination, likelihood weighting), PDDL/STRIPS planning. |
| T2 | R. Siegwart, I. Nourbakhsh & D. Scaramuzza, *Introduction to Autonomous Mobile Robots*, 2nd ed., MIT Press, 2011. | Mobile robot perception (range sensors, LiDAR failure modes, sensor noise), localisation, navigation; stopping-distance reasoning for the fuzzy distance sets. |
| T3 | D. Koller & N. Friedman, *Probabilistic Graphical Models: Principles and Techniques*, MIT Press, 2009. | BN structure justification, independence assumptions, MLE vs Bayesian (Dirichlet / BDeu) parameter estimation with small data. |
| T4 | R. Brachman & H. Levesque, *Knowledge Representation and Reasoning*, Morgan Kaufmann, 2004. | Defaults and exceptions, closed- vs open-world assumption. |
| T5 | F. Baader, I. Horrocks, C. Lutz & U. Sattler, *An Introduction to Description Logic*, Cambridge University Press, 2017. | Defined classes, existential/data restrictions, classification and consistency checking. |
| T6 | I. Bratko, *Prolog Programming for Artificial Intelligence*, 4th ed., Addison-Wesley, 2012. | Meta-interpreter design for the why/how explanation facility. |
| T7 | M. Ghallab, D. Nau & P. Traverso, *Automated Planning: Theory and Practice*, Morgan Kaufmann, 2004. | STRIPS encoding of resources (discretised battery levels), plan validity. |

## Research papers

| # | Source | Used for |
|---|---|---|
| P1 | L. A. Zadeh, "Fuzzy sets", *Information and Control*, 8(3), 338–353, 1965. | Fuzzy set theory. |
| P2 | E. H. Mamdani & S. Assilian, "An experiment in linguistic synthesis with a fuzzy logic controller", *Int. J. Man-Machine Studies*, 7(1), 1–13, 1975. | Mamdani inference + centroid defuzzification used in the speed controller. |
| P3 | E. Prestes et al., "Towards a core ontology for robotics and automation", *Robotics and Autonomous Systems*, 61(11), 1193–1204, 2013. | Background to IEEE 1872 (S3). |
| P4 | M. Tenorth & M. Beetz, "KnowRob: A knowledge processing infrastructure for cognition-enabled robots", *Int. J. Robotics Research*, 32(5), 566–590, 2013. | Precedent for combining an OWL ontology with Prolog reasoning in robotics (KnowRob is cited, not imported). |
| P5 | L. R. Rabiner, "A tutorial on hidden Markov models and selected applications in speech recognition", *Proceedings of the IEEE*, 77(2), 257–286, 1989. | HMM extension: forward filtering, forward–backward smoothing, Viterbi decoding and Baum–Welch re-estimation (`robomind/extension/hmm.py`). |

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

All data in this project (simulator sensor streams, the Bayesian-network training logs) is
**SYNTHETIC**, generated by the RoboMind simulator with the fixed seed in
`config/settings.yaml`. Files containing it are labelled `SYNTHETIC` in their name or header.
