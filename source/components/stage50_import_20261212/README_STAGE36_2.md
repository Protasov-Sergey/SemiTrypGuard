# SemiTrypGuard Studio — Stage 3.6.2 Reliable UI state

Date: 2026-11-10. Isolated read-only UX correction following the successful
Stage 3.6.1 real-SQLite and 95-test acceptance on `omics`.

## Observed problem and code-level causes

1. Stage 3.6.1 used plain `st.tabs()` without tracked active state. Widget
   reruns triggered by motif form submissions, background computation, and
   other interactions could restore the first tab, making the result seem to
   disappear.
2. The bond-anchored motif was an **unkeyed** `st.text_input` whose `value`
   was reset from the last committed filter on every rerun. This dynamically
   changed its widget identity when the committed filter changed. Successive
   submissions (`F|X` then `F|S`) could show the previous motif instead of
   reliably applying the new input.
3. The computed background's request key was stored in Session State, but
   untracked tabs made it difficult to return to that result reliably.

The code-level symptoms provide a deterministic explanation. Transport or
browser issues may coexist, but no remote server outage is assumed.

## Isolated changes

- New `studio_app_stage36_2.py` uses one **keyed horizontal radio navigation**
  instead of untracked `st.tabs`. It is compatible with older Streamlit
  versions and preserves the selected workspace across reruns. Only the
  active section is computed and rendered.
- Both the motif and basic site-search forms now use stable widget keys,
  initialized from committed filter values when the section is reopened.
  The dynamic `value=current_filter` pattern is removed.
- `stage36_2_state.py` validates and commits a full motif filter atomically.
  An invalid motif does not corrupt the previous valid profile. The bond
  marker `|` remains **mandatory**: `F|S` works, `FS` is ambiguous and
  intentionally rejected.
- The existing background request signature is retained independently from
  widget keys. Switching sections does not clear it. A changed motif
  requires a fresh computation and cannot silently reuse an outdated result.
- An applied-filter caption makes it clear which motif actually produced the
  displayed records.
- `test_stage36_2_ui_state.py` covers consecutive motif submissions,
  invalid input, navigation persistence, filter invalidation and static UI
  guardrails. `stage36_2_preflight.py` rechecks transitions on a verified
  real SQLite without modifying the dataset.

**No science code was changed.** All 50 files inherited from Stage 3.6.1
remain byte-for-byte unchanged. This release adds only a new app entry
point, state helper, tests, preflight and documentation.

## Install on omics

Upload the release archive to:

`/home/protasovs/my_software/SemiTrypGuard/archives/releases/`

Verify its supplied SHA256 and extract only into the new directory:

`/home/protasovs/my_software/SemiTrypGuard/releases/stage36_2_persistent_ui_20261110/`

Execute all unit tests (102 expected) and:

```bash
"$PY" "$RELEASE/stage36_2_preflight.py" \
  --db "$DB" --sha256 "$DIGEST" --revision "$REVISION"
```

Expected:

`STAGE 3.6.2 READ-ONLY UI STATE PREFLIGHT: PASS`

Stop the old Stage 3.6.1 Streamlit process on port 8506 with `Ctrl+C` in
that process's terminal. Launch the new entry point on the same local port:

```bash
STG_DB="$DB" STG_SQLITE_SHA="$DIGEST" STG_REVISION="$REVISION" \
"$PY" -m streamlit run "$RELEASE/studio_app_stage36_2.py" \
  --server.address 127.0.0.1 --server.port 8506 \
  --server.headless true --server.fileWatcherType none \
  --browser.gatherUsageStats false
```

## Browser acceptance

1. Open `Cleavage motifs`. Search `F|X`, then `F|S`, then `F|`.
   Each submission must apply on the **first click** and show the new motif
   in the `Applied profile` caption and output. You do not need to submit
   the same motif twice.
2. Try `FS` (no `|`): a clear error must appear; the previous valid profile
   and original scientific results remain available.
3. Open `Background comparison`. Compute the opportunity reference, then
   visit `Study summary` and return. The comparison and heatmap must still
   be present without clicking `Compute` again.
4. Return to `Cleavage motifs` and change `F|X` to `F|S`. The background
   must not display the old comparison as though it matched the new filter.
   Instead it asks for one explicit new computation.
5. `Explore cleavage sites` should preserve committed search filters and
   values when visiting another section and returning.

Results are retained within the browser's Streamlit session, not indefinitely
across a browser/server restart. Downloaded ZIP and SVG remain the persistent
research artifacts. The native SQLite stays read-only.
