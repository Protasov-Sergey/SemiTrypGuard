# SemiTrypGuard — product usability contract (2026-11-09)

## Product goal

An experimental biologist or proteomics researcher without programming
experience must be able to open the application, select or upload a study,
find a protein/cleavage site, understand the evidence and export a report
using clear buttons and contextual guidance. SSH, terminals, SQL, internal IDs
and Python environments are **not** part of the intended user workflow.

## Non-negotiable acceptance criteria

1. **No CLI for ordinary users.** Provide an installation/launch flow that
   opens a browser automatically, or a hosted HTTPS service with authentication.
   SSH tunnelling remains an administrator/developer tool only.
2. **Primary task first.** Show protein accession, sequence and bond before
   hashes and provenance. Keep raw identifiers available under Advanced.
3. **Progressive disclosure.** Present a small number of actions per screen;
   surface evidence details only after selecting a site and an event.
4. **Responsiveness.** Paginate large tables, avoid unnecessary whole-DB scans,
   cache immutable verification, and provide explicit progress feedback.
5. **Transparent evidence.** Distinguish physical sites, analytical events,
   evidence rows, unique PSM IDs, biological replicates and calibrated
   inference. Never imply protease activity from peptide boundaries alone.
6. **Reproducibility.** Exports retain source hashes, revision, filtering and
   scope. The scientific native store is read-only and must not be modified.
7. **Accessibility.** Clear labels, useful empty states, keyboard navigation,
   legible tables, and no knowledge of SQL/UniProt internals required.
8. **Safe deployment.** Public upload/processing requires isolated jobs,
   authentication, resource quotas, retention policies and HTTPS. A local
   prototype is not evidence that Internet exposure is safe.

## Delivery routes (decision deferred)

* **Local one-click app:** a signed/packaged launcher starts a local browser
  interface without Python/SSH knowledge. Suitable for private data and a
  first non-programmer beta, but requires platform-specific packaging.
* **Hosted web service:** a centrally managed HTTPS site with upload, job
  tracking and downloadable results. Easier for visitors, but needs hosting,
  account security, compute allocation and data governance.

Stage 3.3 improves the research UI while retaining the controlled local
development launch. Neither distribution route is implemented by this stage.
