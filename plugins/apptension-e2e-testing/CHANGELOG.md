# apptension-e2e-testing changelog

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
