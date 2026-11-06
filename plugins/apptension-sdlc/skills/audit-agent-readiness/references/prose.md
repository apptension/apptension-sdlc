# Prose that masks a code defect

Read at step 4. Agent instructions grow by one incident at a time. Much of
that text exists because the code has a defect nobody fixed: the prose
works around it, every agent pays to read it, and nothing fails when an
agent misses it. A hit here is a defect in the code, named through the text
that hides it.

## Size

Report the byte size of every instruction file an agent loads on every
turn: the root `AGENTS.md` or `CLAUDE.md`, and any file it includes. Size
alone is no finding. Cite it in the cost of each prose finding in that file,
because every line in an always-loaded file costs every turn.

## The patterns

Read every instruction file and repo skill step 1 listed. Each line that
matches a pattern is a hit:

| Pattern | Sounds like | The defect behind it |
|---|---|---|
| Manual tool sequence | "build before you typecheck", "run X before Y", "after changing A, run B" | A tool that does not run its own prerequisite. Fix: make the command run it, or chain them in one script |
| Order-dependent test | "run this test alone", "reset the scroll position first", "use the shared test account" | A test that depends on state it did not create. Fix: make the test create and clean up its own state |
| Prose duplicating a guard | A rule that a lint rule, hook, type or CI check already enforces | None: the guard works. Fix: delete the text. Find the guard and cite it |
| Closed-bug citation | "until #123 is fixed", "because of the bug in X" | The bug may be fixed. Check each cited issue's state on the tracker that holds it: `manage-github-issue`'s `Read the state`, or `manage-jira-ticket`'s `Read the ticket`. Closed: fix by deleting the text |
| Known flaky | "known flaky, re-run", "if it fails, try again" | A flaky test. Fix: make it deterministic, or quarantine it with an expiry |
| Fixed wait | "wait 30 seconds", "give it a moment" | A missing readiness signal. Fix: wait on the condition |
| Never pass X to Y | "never pass `--force` to", "do not call X with" | An interface that accepts a value it should reject. Fix: reject it in code, or in a lint rule that names the alternative |
| Keep A in step with B | "remember to update A when B changes" | A hand-synced list. Fix: generate one from the other, or a check that fails when they drift |
| Incident in a rule | A rule that tells the story of the incident that prompted it | Usually one of the defects above. Classify by the rule, and cut the story whichever way it goes |
| Test reads skill wording | A CI test that asserts on the text of a skill or instruction file | Behaviour pinned through prose. Fix: test the behaviour the text describes |
| Rule list growing by incident | A list of "also never" rules, each added after one failure | Each rule is a separate hit. Check each against the patterns above |
| No enforcer | A rule with nothing that fails when an agent breaks it | Fix: name the check that would enforce it: a lint rule, a hook, a type, a test. A rule that is a judgment call stays prose, and is no finding |
| No expiry | Workaround text with no condition for its removal | Fix: the defect behind it. Until then, an expiry marker such as `<!-- until: <owner>/<repo>#<n> -->` that a check can read |

## Each hit

For each hit, record:

- the text, by `path:line`, quoted short;
- the pattern;
- the defect behind it, in the code, tests or scripts;
- the fix that would let the text be deleted, with its layer.

A hit's finding takes the fix's layer, not the prose layer: the fix for a
manual tool sequence is a script, so the finding sits under environment.
Deleting text a guard already enforces is a prose finding.

Done when every listed file is read against every pattern, and every hit has
its defect and fix.
