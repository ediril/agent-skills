# Post-Change Review (`REVIEW.md`)

Last sync: 2027-01-02 01:45 -0500

**Workflow scope:** Post-implementation review and live debugging — used **after
writing code and tests, before reporting a non-trivial fix, mechanism change,
or milestone as done**.
**What belongs here:** Generic, project-agnostic checks for catching code that
passes tests yet fails to work as intended (end-to-end execution traces, live
activation, raw artifacts/cost, cross-scenario ripple effects, code quality,
and finding handling). Keep pre-proposal design checks in `PLANNING.md`,
ongoing coding/testing rules in `AGENTS.md`, and project-specific rules in
`decisions/`.

Unit tests verify what we already anticipated; they do **not** necessarily catch
code that doesn't work as intended. Scale depth to the risk of the change — use
engineering judgment, not checkbox theater. Use the `code-interrogate` skill
for thorough adversarial reviews.

## Lenses

1. **Walk the real path end-to-end.** Build checks through production components
   (inspection tools never form a separate processing path) and trace a concrete
   realistic input step-by-step through the production execution path (not just
   the diff). Look for mismatched encodings/contracts/units at boundaries,
   divergence between paired paths or state lifecycles (e.g., write vs. read,
   learn/train vs. evaluate, save/reload, merge/resume, concurrency), and silent
   early returns or fallbacks masking the intended logic.
2. **Verify it actually fires and matters.** On realistic inputs, confirm every
   new, modified, or downstream mechanism actually executes, measurably
   influences outputs (not bypassed, overwritten, or drowned out), and holds up
   on harder, deeper, or larger cases — not just easy ones.
3. **Inspect raw reality, not just pass/fail.** When behavior or calculations
   change, run realistic data covering both positive cases and negative
   controls, print raw diagnostic numbers, and verify what outputs actually
   represent — not just execution. Look directly at actual outputs,
   state/distributions, data sanity (balance, edge cases, and whether the check
   itself leaks or hides the answer), and live runtime/memory cost rather than
   relying on aggregate scores or assuming prior performance still holds.
4. **Check ripple effects and boundaries.** Verify neighboring/cross-cutting
   scenarios against strong baselines didn't regress, and audit the diff against
   the project's architectural boundaries (no shortcuts, leaked
   responsibilities, unexplained constants, or isolated dev/test-only helpers
   bleeding into runtime).
5. **Check surrounding code quality.** Inspect the change and surrounding code
   for omissions, side effects, duplicated decisions, unnecessary complexity,
   and unclear names or control flow. Avoid abstractions that merely move
   complexity or shorten files. Evaluate files or classes over 1,000 lines,
   letting them grow if free of major code smells or technical debt.

## Handling Findings

- Make fixes that preserve behavior and architecture; record questionable
  mechanisms for discussion.
- For newly discovered issues, inspect history and report the likely origin
  (new regression, exposed older defect, or inconclusive history).
- Track and address every audit or review finding with an action and status
  (`fix`, `test`, `document`, or `accept` with reason, accepting only agreed
  decisions or guidance). Extend scope to affected components — never exclude
  modules or close issues as out of scope — and report counts fixed, tested,
  and accepted.
