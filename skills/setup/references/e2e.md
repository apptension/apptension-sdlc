# Set up E2E

Read at approval item 7, when the E2E question was answered yes.

`e2e-setup` and `discover` are skills of `apptension-e2e-testing`, which
holds their procedures. Step 2's `Check availability` answer for that
plugin picks the first row. With the plugin `present`, invoke `e2e-setup`,
and its result picks among the rest:

| Situation | Setup does | `E2E` row | `Verification` |
|---|---|---|---|
| The plugin is `absent` | Print `check-sdlc-plugins`'s `Install path for this harness` line for `apptension-e2e-testing` | `unknown` | Unchanged |
| `e2e-setup` returns status `ok`, or `conform` with an empty `missing` | Offer `discover` | The spec dir, which `e2e-setup` writes | The E2E command rule, after `discover` |
| `conform` with items in `missing`, or a failure | Report the gap | `unknown` | Unchanged |
| The human backs out at `e2e-setup`'s own gate | Nothing more | `not adopted`, which setup writes | Unchanged |

`e2e-setup`'s result is the `status` its step 6 `setup.mjs` call returns.
A login it keeps as a stub at step 7, because credentials in `.env` are
still blank, leaves that status as it was, and the summary's `Set up` line
names the keys to fill.

## The discover offer

```
Scaffold is in place at `<spec dir>`. Run `discover` to propose smoke
tests for this app's user paths? It reads the app's code and boots the
app, roughly ten minutes. (yes / no, enter accepts no)
```

Enter accepts `no`. The gate releases writes the human has just read in
full; this releases a ten-minute run whose output nobody can see yet, so
not deciding spends nothing. A decline keeps the scaffold, and `discover`
reads the app fresh whenever it is next asked.

## Declining e2e-setup

`e2e-setup` shows its proposed location and layout before it installs
anything. Backing out there is a repo saying it does not do E2E: write
`not adopted` to the `E2E` row. The next run asks the E2E question again,
with no as its default.

## The rows after e2e-setup

`e2e-setup` writes the `E2E` row itself on a usable result, and setup
keeps the value it wrote. A `conform` with anything in `missing`, or a
failure, leaves the row `unknown`, as the gate composed it: a row naming a
scaffold that does not run is worse than `unknown`.

Write `Verification` last, once `discover` was offered and run or
declined. Apply the E2E command rule in
[detect.md](detect.md#verification-and-e2e) in full: the smoke-spec guard,
the `cd`, and the `test:e2e` fallback only a status-`ok` scaffold earns.
`discover`'s specs can be the repo's first `*.smoke.spec.*` files, so the
check runs after it.

Add the paths `e2e-setup` and `discover` report to the run's file list.
The summary's E2E line carries the spec dir and how many smoke specs
`discover` added.

The scaffold is a repo artifact, and `### E2E bindings` names its
location, so a re-run finds it the same way any clone does.
