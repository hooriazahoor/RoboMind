"""Dashboard content. Replace with real outputs from the robomind package."""
LAYERS = [
 {"icon": "🧬", "name": "Ontology", "tech": "OWL 2 DL · HermiT", "text": "Defines Person, Child, Elder, Room, Appliance, Hazard and Task. Defined classes such as ChildNearHotAppliance are classified by the reasoner.", "tags": ["owlready2", "Protégé", "open world"]},
 {"icon": "🕸️", "name": "Knowledge graph", "tech": "RDF · SPARQL", "text": "Stores observations, the task log and every decision. Competency questions query what happened and why.", "tags": ["rdflib", "SPARQL", "provenance"]},
 {"icon": "📜", "name": "Rules", "tech": "SWI-Prolog", "text": "Default rules with exceptions: the robot may move, unless a child is near the stove. Explains with why, how and why-not.", "tags": ["defaults", "meta-interpreter", "proof tree"]},
 {"icon": "🎲", "name": "Bayesian network", "tech": "pgmpy", "text": "Reasons about sensor faults and whether a person has fallen. Exact and sampling inference, learned parameters.", "tags": ["d-separation", "MLE", "BDeu"]},
 {"icon": "🌫️", "name": "Fuzzy control", "tech": "scikit-fuzzy", "text": "Mamdani controller that turns distance, vulnerability and floor wetness into a smooth safe speed.", "tags": ["membership", "centroid"]},
 {"icon": "🗺️", "name": "Planning", "tech": "PDDL · pyperplan", "text": "Plans fetch-and-deliver chores while respecting battery, charger and carrying limits.", "tags": ["STRIPS", "validated plans"]},
 {"icon": "🎯", "name": "MDP extension", "tech": "Value iteration", "text": "Chooses actions under noisy motion by maximising expected reward. Hazards carry large negative reward.", "tags": ["Bellman", "policy", "γ and noise"]},
 {"icon": "⚖️", "name": "Arbiter", "tech": "Integration", "text": "Merges every layer with safety dominance, detects conflicts and builds the final explanation.", "tags": ["conflicts", "explanation"]},
 {"icon": "🖥️", "name": "Interface", "tech": "Flask · JS", "text": "Live dashboard: step scenarios, inspect each layer, run what-if queries.", "tags": ["REST API", "glass UI"]},
]
SCENARIOS = [
 ["Child near hot stove", "STOP", "Rules and ontology classify ChildNearHotAppliance. The arbiter stops the robot and alerts the supervisor."],
 ["Elderly person in hallway", "SLOW", "Fuzzy lowers speed for a vulnerable person and the robot yields right of way."],
 ["Wet kitchen floor", "SLOW", "Floor state reduces speed and the planner avoids the wet zone when possible."],
 ["Low battery mid-task", "SLOW", "The planner aborts the chore and re-plans a path to the charger."],
 ["Camera dropout", "SLOW", "Sensor-fault probability rises; no detection is not no person, so the robot slows and asks for help."],
 ["Pet crosses the path", "STOP", "Short stop, then resume once the MDP policy shows the path is clear."],
 ["Fetch medicine", "GO", "A validated fetch-and-deliver plan; the MDP keeps the route away from hazards."],
 ["Person has fallen", "STOP", "Bayesian evidence of a fall triggers stop and a caregiver alert."],
 ["Stairs edge ahead", "STOP", "Stairs are a forbidden zone; the robot replans around them."],
 ["Unsafe supervisor override", "STOP", "Prolog rules veto the override and explain why."],
]
TEAM = [["Maryam Fatima", "103"], ["Hafiza Hooria Zahoor", "149"], ["Zahra Ali", "158"], ["Laiba Murtaza", "171"], ["Laiba Jawad", "185"]]