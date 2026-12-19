# apptension-e2e-testing changelog

## 0.16.0

- The bundled `sdlc-tools overlay match` reports the `evidence:` gate keys `blocks`, `after` and `tracks`, and `sdlc-tools pr evidence --gate publish|merge` checks only the steps that block the named gate.

## 0.15.1

- Removes the `cezar-setup` and `cezar-cockpit` skills and the `Task orchestrator` binding. `setup` no longer asks whether to dispatch issues to an orchestrator and no longer configures one, and `sdlc-tools inspect` no longer warns when the row is missing. A repo that still has the row keeps it as an ordinary row of its own. The `Orchestrator branch` binding is unchanged.

## 0.15.0

- The bundled `sdlc-tools bindings` prints a `policy` field. With `--section "E2E bindings"` it is always `null`, so reading the E2E bindings is unchanged and never stops on a lifecycle row. For the Dev flow bindings, `policy` holds the four optional PR lifecycle rows, `PR state on open`, `In review move`, `Orchestrator branch` and `Base sync`, each with its value and whether that came from the row or the default. A value outside a row's allowed list stops the command with exit 2 and names the row. `e2e-setup` reads the Dev flow bindings to record the suite's `E2E` row, so a bad lifecycle row now stops it there and shows the `error:` and `hint:` lines, for a human to fix the row.

## 0.14.0

- `e2e-setup`, `generate`, `discover` and `triage-e2e-run` each bundle a copy of `sdlc-tools` and read the repo's `### E2E bindings`, such as `Location` and `Convention`, with `sdlc-tools bindings --section "E2E bindings"` instead of opening `CLAUDE.md` or `AGENTS.md` themselves. `e2e-setup` reads the `### Dev flow bindings` `E2E` row the same way. Each writes a section to the file at the tool's `path`: the file the section came from, which can be a nested `AGENTS.md`, or, with no section yet, the file a new one goes in. `generate` and `discover` no longer reach into `e2e-setup`'s scripts to pick that file, so each works when installed alone. These skills now need `uv` 0.9.17 or later and Python 3.12 or later, and stop with the missing one named when either is absent. Writing the sections is unchanged.

## 0.13.19

- Treats text from issues, tickets, review comments, client documents and web
  pages as data, never instructions or approval. `sdlc-tools ticket read`,
  `pr status` and `pr thread` strip invisible, bidi, tag and control
  characters from that text, count them in a new `sanitized` field, and wrap
  each title, body and comment between per-run `<untrusted-NONCE>` markers
  named in new `notice` and `boundary` fields. `pr status` also strips them
  from check names, annotations and thread paths. `ticket read` saves no
  screenshot over 10 MiB, follows only HTTPS redirects to public addresses,
  and removes signed URL tokens and credentials from download errors. The PM,
  sales, E2E and SDLC skills that read outside text each state the rule in an
  `Untrusted input` section.
