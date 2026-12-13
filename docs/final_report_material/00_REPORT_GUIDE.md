# UrbanSim final report preparation guide

Stages 1–6 map existing evidence; this guide is not a draft report. The 54-page sample `docs/Major project phase 2 report.pdf` was supplied during Stage 6. Its contents pages confirm this guide's eight top-level chapters, followed by references, and show acknowledgement, abstract, contents, lists of figures and tables, numbered subsections and chapter title pages. Use its **structure only**: its face-recognition methods, claims, figures, references and page counts do not describe UrbanSim. Confirm any current institutional style rules separately. Keep configured assumptions, code capabilities, tested behavior, observed synthetic results and future proposals distinct.

## Proposed structure

Front matter: title page required by the institution, abstract, acknowledgement, table of contents, list of figures and tables. Write these only after evidence extraction.

1. **Introduction:** urban economic simulation motivation, Bengaluru as a geographic case study, problem statement, objectives, scope and the M0–M7 plus v1.1 development sequence. State that economic inputs are synthetic.
2. **Literature Survey:** agent-based urban/economic models, double-entry simulation accounting, GIS and reproducibility, bounded adaptation and desktop visualization. Obtain and verify academic sources before writing; project notes are not a literature review.
3. **Methodology:** architecture and separation of engine, geography and UI; configured economy and entity data models; deterministic initialization and monthly scheduler; labor, production, market, government, banking and external trade mechanisms; atomic Ledger; optional rule-based adaptation; eight-ward GIS pipeline and source/CRS limits; synthetic paired-experiment design. Explain equations from M1 and implemented code, including the single synthetic final good and limits of nominal GDP estimates.
4. **System Requirements:** Python/Windows and dependency constraints, data inputs, hardware actually used where documented, installation, source run, testing, offline map and portable build. Separate requirements from verified environments.
5. **Implementation and Results:** M2–M7 implementation by subsystem; M4 technical acceptance; M5 rule-based comparison and ML NO-GO; M6 five-seed synthetic experiments; M7/v1.1 desktop verification and measured performance. Separate implementation evidence, automated tests, generated results and native observations. Give exact conditions with each number.
6. **Source Code / Important Implementation Excerpts:** a small selection of annotated functions showing initialization, scheduler/event boundary, Ledger, spatial references, experiment runner and desktop worker. Reference repository paths rather than printing entire modules.
7. **Advantages and Limitations:** reproducibility, interpretability and modularity alongside synthetic calibration, provisional geography, absent agent positions, unresolved third-party reuse terms, no ML model, deployment and target-horizon gaps.
8. **Conclusion and Future Work:** conclusions supported by recorded tests and results; future empirical calibration, spatial assignments, optional ML evidence, full-horizon and fresh-Windows validation as proposals only.

References follow Chapter 8. Appendices may hold configurations, source/data provenance, test commands, extended tables and selected code/figure metadata. This structure keeps academic survey separate from project documentation and separates Chapter 5 evaluation from Chapter 6 code explanation; the repository has a large codebase and a synthetic experiment archive that should be summarized rather than reproduced wholesale.

## Preparation sequence and evidence rules

1. Verify proposed literature and attribution, then capture bibliographic details; do not invent citations.
2. Extract M1 contracts and M2–M5 mechanism/validation evidence against source and tests.
3. Extract M4 provenance, transformation, coverage and unresolved legal/redistribution issues.
4. Recompute or cross-check M6 tables from the original `data/processed/m6/default_scale_five_seed/` outputs; never use compact test outputs in their place.
5. Consolidate M7/v1.1 desktop evidence, then capture real screenshots with environment, configuration, date and commit.
6. Produce updated diagrams with current module labels, then draft chapters and front matter in a later stage.

Use `REPORT_READINESS_AUDIT.md` for section gaps, `EVIDENCE_REGISTER.md` for claim boundaries and `FIGURE_PLAN.md` for visuals. Historical test counts in documentation are recorded results, not new test runs in this preparation stage.

## Final consolidation pointers

`FINAL_REPORT_READINESS.md` states the drafting verdict; `CHAPTER_EVIDENCE_MAP.md` maps each planned chapter to source and figure evidence; `OUTSTANDING_EVIDENCE.md` separates submission gates from desirable visuals and unavailable project validation. Consult these before drafting. Stage 6 reviewed the sample report as a structural reference without incorporating its unrelated subject matter.
