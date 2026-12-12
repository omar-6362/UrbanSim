
# UrbanSim

### An Adaptive Geospatial Agent-Based Economic Simulation and Intelligence Platform

UrbanSim is a computational platform designed to simulate and analyse
the dynamics of an urban economy through interacting heterogeneous
agents within a geospatial environment.

The project uses Bengaluru, India, as its initial geographical
case study.

## Core Concept

UrbanSim models economic interactions between:

- Households
- Businesses
- Financial institutions
- Government institutions
- External economic entities

These agents interact through economic processes such as production,
consumption, employment, investment, taxation, lending and trade.

Geographical characteristics influence economic behaviour through
factors such as accessibility, location and connectivity.

## Machine Learning and Adaptive Behaviour

Machine learning is integrated into the simulation as an active
component rather than merely an analytical reporting tool.

ML models analyse individual agent states, historical behaviour
and economic conditions to produce agent-specific parameter
adjustments.

These adjustments feed back into the simulation, influencing
subsequent agent decisions through their behavioural rules.

The platform will support comparisons between adaptive and
non-adaptive simulation scenarios.

## Technical Direction

- Python-based simulation engine
- Geospatial modelling using real-world geographic data
- Agent-based economic modelling
- Machine learning and statistical analysis
- Adaptive behavioural parameter mechanisms
- Scenario experimentation and visualisation

## Development Philosophy

UrbanSim is being developed incrementally, with emphasis on
mathematical foundations, economic model integrity,
reproducibility, modular architecture and maintainable code.

## Project Status

M0–M6 are complete. M6 closed with four synthetic paired experiments at 100 individuals, 10 firms, and five positions per firm, using five seeds over 12 months. Results are not empirical Bengaluru estimates, welfare measurements, or policy recommendations. M7 — Functional simulation dashboard is next. See the [project roadmap](docs/ROADMAP.md), [M6 plan](docs/M6_PLAN.md), and [M6 evaluation](docs/M6_EVALUATION.md).
