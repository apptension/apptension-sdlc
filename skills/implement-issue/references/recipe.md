# Recorded recipe

A recipe is the path step 7 clicked through the running app, saved so the
next session and the E2E spec reuse its selectors instead of finding them
again. Read at step 7 to record it, and at step 8 after the human's `yes` to
deliver it.

## The format

One recipe per behaviour driven, worded as the acceptance criterion words
it:

```markdown
**Recipe: Saving the profile shows a confirmation**

- Route: `/settings/profile`
- Viewport: 1280×800, 360×640
- Auth: logged in through `e2e/web/.auth/user.json`
- Recorded: 2026-11-16, commit `a1b2c3d`

| # | Action | Selector | Expect after |
|---|---|---|---|
| 1 | click | `getByRole('button', { name: 'Edit profile' })` | `getByRole('dialog', { name: 'Edit profile' })` visible |
| 2 | fill `Ada` | `getByLabel('Display name')` | — |
| 3 | click | `getByRole('button', { name: 'Save' })` | text `Profile saved` |
```

- **Route**: the path the drive started on, relative to the app's base URL.
- **Viewport**: every viewport the drive ran at.
- **Auth**: the saved storage-state file or the test account's role the
  drive started as, or `logged out`. A password, token or cookie value is
  never written.
- **Selector**: a Playwright locator that resolved in this run, in
  Playwright's order of preference: role, label, test id, then CSS. A tool
  that resolved it another way gets its selector written as the matching
  locator.
- **Expect after**: the text or element observed after the step, as seen.

## Record

Step 7 records a recipe when step 8's gate holds and step 7 drove the
running app in a browser: the verification skill's drive, a QA note's
check, or any other browser tool. Write it while the drive is still in the
session, and hold it there. Nothing is written to disk at step 7.

Done when every behaviour driven in the browser has one recipe.

## Deliver

Step 8 delivers the recipes after the human answers `yes`:

1. When the `Verification skill` binding names a skill, write each recipe
   into that skill's `features/` directory. The matching feature file is
   the one whose source paths include a file this change touches, or whose
   route is the recipe's route. Put the recipe beside the feature's driving
   recipe; a recipe for the same route and behaviour replaces the older
   one. No feature file matches: add one in the format that skill's
   existing feature files use, with this change's source paths, and link it
   from `features/README.md`. Step 9 commits it.
2. Pass every recipe to `generate`, per [e2e.md](e2e.md).

A `no` at step 8, or a step 8 that skips, discards the recipes: they reach
no file and no pull request.

Done when `generate` received every recipe and, only where the binding
names a skill, every recipe sits in its feature file.
