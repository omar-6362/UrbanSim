# Literature synthesis notes — Stage 4

Preparation notes for Chapter 2, not final prose. Reference IDs point to `VERIFIED_REFERENCES.md`. The distinction throughout is between **research context** and **implemented project behaviour**.

| Theme | Research problem and methodological development | Difference/limitation in the literature | UrbanSim implementation and report boundary |
|---|---|---|---|
| Agent-based computational economics | How individual interaction generates aggregate patterns; generative ABM and ACE (R01–R02). | Results depend on behavioural rules, initialization and interaction topology; generation alone is not empirical validation. | Explicit seeded agents, scheduler and economy; document exact rules and synthetic outputs, not a new ABM method. |
| Urban simulation | Linking urban land use, transport and environment in policy models (R03). | Data, calibration and planning scope vary greatly. | Bengaluru eight-ward GIS pilot plus synthetic economy. Waddell's same-named UrbanSim is a distinct, much broader planning model. |
| Heterogeneous households and firms | Representing distinct economic actors and demand/supply feedback (R02, R04). | Complex macro ABMs can include innovation and endogenous growth absent here. | Autonomous individuals, associated households and firms; no pooled household ownership by default and no Dosi-style innovation mechanism. |
| Labour and market interaction | Dynamic matching between firms and workers and downstream economic outcomes (R02, R04; R05 is only a lead). | Detailed labour institutions and empirical matching parameters require evidence. | Current `labour.py`, `production.py` and `market.py` implement rule-governed employment and a single final good. Do not equate this to a calibrated urban labour market. |
| Monetary/accounting systems | Internal consistency of stocks, flows, assets and liabilities (R06). | A balanced journal is necessary for reliable accounting but does not constitute full macro stock-flow consistency. | Integer-paise double-entry Ledger with atomic posts and reconciliation tests. Describe its actual accounts and boundaries, not a comprehensive SFC model. |
| GIS integration | Coupling geographic context and agents while assessing volunteered-map quality (R07–R08). | Coverage and positional quality vary by place/source; mapped polygons do not establish household locations. | Offline ward, roads, land use and building layers with source/repair caveats. Production agents currently have no valid spatial assignment; no density or location claim. |
| Bounded behavioural adaptation | Decisions under limited information and bounded rules (R09). | A general bounded-rationality motivation does not specify a particular fitted or optimal rule. | Deterministic bounded M5 parameter update in a small pilot; ML fitting was explicitly deferred. No trained policy or Simon-specific decision algorithm. |
| Experimental design and validation | Transparent model description, verification versus validation, reproducible computation (R10–R12). | Reproducibility and internal correctness do not imply real-world predictive validity. | Matched-seed M6 synthetic pairs, original archived outputs/checkpoints, manifest, tests and versioned setup; no Bengaluru economic calibration or full 10,000-person horizon claim. |

## Positioning for the eventual chapter

The project is an educational, auditable integration of a small agent-based economy, a provisional offline GIS pilot, bounded rule-based adaptation and a desktop experiment interface. Its research relationship is **application and careful integration of established methods**. A defensible synthesis can connect micro rules, accounting safeguards, geography and controlled experiments while separating code verification from empirical validation. It must not claim a novel algorithm, a trained ML runtime, a geographic population model or equivalence to the published planning system named UrbanSim.

## Source and drafting gaps

- A labour-market paper with complete author and DOI verification remains to be selected if the final chapter needs a dedicated matching citation; R05 is not yet eligible.
- Google Open Buildings and OSM are data sources. Their licence/attribution should cite the actual data notices, not infer rights from academic papers.
- Any exact page-cited quotation requires reviewing the final publisher text or an authorized full copy. These notes paraphrase abstracts and accessible article sections.
