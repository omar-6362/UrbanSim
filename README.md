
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

The current economic model uses synthetic agents and configured parameters. Bengaluru provides an independent, provisional eight-ward offline GIS pilot. The runtime has no production agent-location assignments or location-driven economic mechanisms.

## Adaptive Behaviour

M5 implements a bounded deterministic rule that adjusts individual demand preferences using past outcomes. Matched control and adaptive runs support comparison. Trained ML remains deferred under the M5.3 decision.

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

M0–M6 are complete. M7 delivers a PySide6 desktop dashboard with offline MapLibre geography, source-backed map inspection, simulation controls, saved M6 comparisons, CSV and JSON exports, and a portable Windows build. Deployment passed host-isolated testing. Fresh-Windows acceptance remains open. See the [roadmap](docs/ROADMAP.md), [desktop guide](docs/M7.5_DESKTOP_GUIDE.md), and [deployment acceptance report](docs/M7.5_DEPLOYMENT_ACCEPTANCE.md).

v1.2 extends configuration, inspection, finance, experiments and diagnostics. v1.2.1 adds read-only published-history navigation and report provenance. Current Ledger balances are boundary-only. See the [v1.2.1 record](docs/v1.2/V1_2_1_CHANGE_RECORD.md).

Use the [reproducible setup guide](docs/REPRODUCIBILITY.md) to install dependencies, obtain the original data, and verify the desktop app from a checkout.
