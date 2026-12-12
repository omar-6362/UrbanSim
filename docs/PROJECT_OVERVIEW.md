
# UrbanSim — Project Overview

## 1. Project Identity

**Full Title:** An Adaptive Geospatial Agent-Based Economic
Simulation and Intelligence Platform

**Project Name:** UrbanSim

**Domain:** Agent-Based Computational Economics,
Geospatial Modelling and Machine Learning

**Initial Case Study:** Bengaluru, India

**Economic Structure:** Semi-open urban economy

## 2. Project Vision

UrbanSim aims to develop a computational representation
of an urban economy in which heterogeneous economic agents
interact within a geographically defined environment.

Rather than representing the economy exclusively through
aggregate variables, the platform models individual
computational entities and their interactions.

The simulation will examine how individual decisions,
market interactions, geographical constraints and
institutional mechanisms produce aggregate economic
outcomes.

An integrated machine-learning layer will analyse
individual agent states and economic patterns, then
influence selected behavioural parameters through
a controlled adaptive mechanism.

## 3. Economic Agents

The initial model will include:

### 3.1 Households
Represent economic households with attributes such as:
- Income
- Employment
- Skills
- Savings
- Consumption preferences
- Location

### 3.2 Businesses
Represent productive economic entities with attributes such as:
- Capital
- Production capacity
- Inventory
- Labour demand
- Revenue
- Costs
- Investment
- Profitability

### 3.3 Financial Institutions
Represent financial intermediaries involved in:
- Deposits
- Lending
- Interest
- Credit allocation
- Loan defaults

### 3.4 Government
Represent public institutions responsible for:
- Taxation
- Public expenditure
- Welfare
- Infrastructure
- Public services

### 3.5 External Sector
Represent the external economic environment through:
- Import prices
- Export demand
- External resource availability
- External economic shocks

The precise granularity of each agent type remains
subject to economic model specification.


### 3.6 Agent Heterogeneity and Individualisation

UrbanSim will not model agents as identical entities.
Each agent will possess an individual set of characteristics,
behavioural parameters and economic attributes.

#### Initial Heterogeneity
- Agent parameters will be initialised through appropriate
  probability distributions.
- Parameter distributions may be conditional on agent
  characteristics, socioeconomic attributes and initial
  economic circumstances.
- Correlations between parameters should be considered
  where economically justified.
- Random initialisation must be reproducible through
  controlled random seeds.

#### ML-Driven Individualisation
- Machine learning will contribute to individualising
  and adapting agent-specific behavioural parameters.
- ML models will analyse individual characteristics,
  historical behaviour and changing economic conditions.
- Parameter adjustments will be specific to individual
  agents rather than uniformly applied to entire populations.
- Adaptation must preserve defined parameter constraints
  and documented economic relationships.

#### Dynamic Heterogeneity
- Agent parameters may evolve throughout simulation.
- Economic interactions and changing circumstances
  may produce divergence in agent behaviour.
- Stochastic variation will allow behavioural outcomes
  to differ even among agents with similar parameters.
- The system must preserve and record individual
  parameter histories.

The objective is to produce a heterogeneous and
dynamically adaptive agent population rather than
a collection of identical entities.


## 4. Economic Environment

UrbanSim will initially represent a semi-open economy.

Internal economic activity will be simulated through
agent interactions, while external economic conditions
will be represented through configurable parameters
and external shocks.

The model will progressively incorporate:
- Production and consumption
- Labour markets
- Goods and services markets
- Monetary transactions
- Credit and investment
- Government taxation and expenditure
- Imports and exports
- Price formation

Economic accounting consistency is a core requirement.

## 5. Geospatial Environment

Bengaluru will serve as the initial geographical
case study.

The geographic environment is intended to incorporate
real-world spatial data, including:
- Administrative boundaries
- Road networks
- Buildings and land use
- Commercial and residential locations
- Points of interest
- Accessibility and connectivity

Geography will influence economic interactions,
including commuting, employment accessibility,
business location and distribution costs.

OpenStreetMap and other suitable public datasets
will be evaluated as data sources.

## 6. Machine Learning and Adaptive Behaviour

Machine learning is a core component of UrbanSim.

The analytics engine will analyse agent-level states,
historical behaviour and economic conditions.

Potential capabilities include:
- Predictive modelling
- Agent and district clustering
- Economic anomaly detection
- Risk estimation
- Pattern discovery


### ML-Driven Anomaly Detection and Adaptive Intervention

The ML intelligence layer has global access to the
simulated economy's information.

Its primary purpose is to identify, analyse and
contextualise anomalous economic behaviour and patterns,
which may be positive, negative, neutral or uncertain.

An anomaly is a behaviour, event, or pattern that is inconsistent with the expected range of outcomes under the simulation's economic rules and stochastic variation, after accounting for relevant contextual factors.

ML is not intended to optimise every individual agent
or enforce behavioural uniformity.

Its responsibilities include:

- Detecting unusual agent-level and aggregate behaviour.
- Identifying emerging economic patterns and disruptions.
- Distinguishing potentially beneficial developments
  from potentially harmful deviations.
- Evaluating relationships between agents and
  broader economic conditions.
- Applying bounded, agent-specific parameter adjustments
  where justified by the model's adaptation rules.

Observe globally
Access agent histories, transactions, markets, institutional activity and geographical conditions.



Establish expected behaviour
Estimate plausible outcomes using economic rules, contextual variables and stochastic distributions.

Evaluate the discrepancy
Determine whether the observed behaviour falls outside what the model can reasonably explain.

Contextual judgement
Assess whether the discrepancy is harmful, beneficial, neutral, or unexplained.

Selective response
Investigate, leave alone, or apply a bounded intervention according to the anomaly's classification and the model's rules.

The system must preserve beneficial heterogeneity,
innovation and decentralised decision-making.

Anomaly detection must not automatically trigger
intervention. Statistical deviation alone is insufficient
to establish that behaviour should be corrected.

The ML layer does not directly dictate agent decisions,
allocate resources or centrally optimise the economy.


### Adaptive Parameter Mechanism

ML models will directly influence selected behavioural
parameters of individual agents.

The adaptation process will:

1. Analyse individual agent states and relevant history.
2. Estimate suitable parameter adjustments.
3. Apply adjustments through a bounded adaptation mechanism.
4. Feed updated parameters into subsequent agent decisions.
5. Record changes and resulting economic outcomes.

Agent decisions will continue to follow explicit
behavioural rules and mathematical mechanisms.

The platform will support comparisons between adaptive
and non-adaptive simulation runs.

## 7. System Architecture

The planned architecture consists of:

1. Simulation Engine
   - Agent lifecycle
   - Time progression
   - Event scheduling
   - Agent interactions

2. Economic Engine
   - Markets
   - Production
   - Consumption
   - Employment
   - Financial interactions

3. Geospatial Engine
   - Geographic data
   - Spatial relationships
   - Accessibility
   - Location-dependent behaviour

4. Data Management Layer
   - Agent state
   - Transactions
   - Simulation history
   - Geographic datasets

5. ML and Analytics Engine
   - Prediction
   - Clustering
   - Anomaly detection
   - Parameter estimation

6. Adaptive Behaviour Module
   - Agent-specific parameter updates
   - Adaptation constraints
   - Feedback into simulation

7. Experimentation and Interface
   - Scenario configuration
   - Simulation comparison
   - Visualisation
   - Policy experimentation

## 8. Development Principles

- Mathematical and economic transparency
- Reproducibility
- Modular software architecture
- Explicit behavioural assumptions
- Controlled stochastic behaviour
- Testable economic mechanisms
- Scalable implementation
- Explainable ML-driven adaptation

## 9. Development Scope

The intended platform targets at least 10,000 computational
agents, subject to performance benchmarking.

Development will proceed incrementally, beginning with
a small economic prototype before introducing full-scale
geospatial integration and machine learning.

## 10. Expected Outcome

A working geospatial agent-based simulation platform
capable of modelling urban economic interactions,
analysing emergent economic patterns and studying
the effects of ML-driven adaptive behaviour.

## Roadmap and current milestone

M0-M6 are complete; M5's adaptive comparison and M6's four paired experiments are synthetic verification exercises, not empirical validation. M7 is in progress. M7.1 provides the PySide6 shell, M7.2 the offline map over M4's provisional South pilot, M7.3 source-backed geographic inspection/search, and M7.4 simulation configuration/execution, metric dashboards and saved M6 comparisons. Spatial display does not imply economic activity, building occupancy or height; economic outcomes remain citywide without agent-to-location assignments. See the [project roadmap](ROADMAP.md), [M7.4 dashboard notes](M7.4_SIMULATION_DASHBOARD.md), [M7.3 interaction notes](M7.3_GEOGRAPHIC_INTERACTION.md), [M7.2 geography notes](M7.2_GEOGRAPHY.md), [desktop setup](M7.1_SETUP.md), [M6 plan](M6_PLAN.md), and [M6 evaluation](M6_EVALUATION.md). M4 completion refers to the provisional South study-area pilot documented in [M4 acceptance](M4_ACCEPTANCE.md).
