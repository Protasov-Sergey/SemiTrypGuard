# Stage 6.0C — visual candidate

This iteration changes presentation only. The previous Stage 6.0B remains installed and untouched. Scientific transformations, data stores, protocol settings and export schemas are unchanged. Stage 6.0B's accepted recovery is required on the validation host.

- Compact workspace header and scope captions; scientific limitations remain in the sidebar and the relevant analytical sections.
- Study summary includes a downloadable SVG of recorded analytical event counts (not site counts or replicates).
- Advanced motif analysis includes a downloadable SVG of O/E by committed scenario and orientation. Undefined ratios are shown as undefined, not zero. The chart is a view of the existing summary table, not a new inference model.
- MEROPS coverage and mapping diagnostics are collapsed so filters and site evidence appear earlier. Complete source fields and exports are retained.
- Demo home introduces a three-step route through existing features.

`run_stage60c.py --root ...` checks the accepted prior audit, the scientific baseline, the exact Python environment, synthetic browser imports and two independent demo sessions. It additionally exercises four computed views and validates the browser-downloaded DXXD result and SVG against the accepted baseline. Screenshots are diagnostic material, not proof of publication-quality design. No Windows installer or public deployment is included in this stage. No additional dependencies are required on the validation host.
