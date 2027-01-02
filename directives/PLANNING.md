# Plan Review (`PLANNING.md`)

Last sync: 2027-01-02 01:05 -0500

**Workflow scope:** Pre-proposal design review — used **before presenting a plan
or non-trivial design** for user approval (after picking a task and
exploring/baselining, before writing production code).
**What belongs here:** Generic, project-agnostic checks that keep proposals
grounded in history, aligned with project principles/boundaries, backed by
isolated evidence, and explained plainly at a high level. Keep ongoing
coding/testing rules in `AGENTS.md`, post-change verification/debugging in
`REVIEW.md`, and project-specific rules in `decisions/`.

Scale depth to the risk of the change — skip heavy ceremony on routine local
defects, and apply every check on new mechanisms, architecture edits, or scope
changes.

1. **Check origin and history first.** Before suggesting, changing, or removing
   a mechanism, trace its origin in git (including unmerged and abandoned
   branches), session transcripts, `CHANGELOG.md`, `decisions/`, `research/`,
   `TODO.md`, and `BACKLOG.md`. Include the original rationale, what it
   replaced, prior agreements, and discarded attempts so you never repeat
   mistakes or silently reverse prior agreements.
2. **Verify fit with project principles and boundaries.** Confirm the proposal
   follows the project's guiding principles in function and principle (not just
   wording), places every responsibility in its proper owner/layer, avoids
   shortcuts, special cases, or workarounds, and builds for current needs and
   real data (raise speculative future-case additions before building them).
3. **Test hypotheses and disclose approximations.** Label unchecked
   expectations as hypotheses and measure or test risky claims in isolation
   (focused test or small simulation) before changing the system. Disclose
   unsupported approximations, unavoidable engineering constants, their scaling
   limits, and the faithful alternative; plan to record agreed engineering
   choices and their rationales in `decisions/`.
4. **Walk a concrete example end-to-end.** For architecture or representation
   changes, trace one concrete input through the full processing flow
   (including missing, ambiguous, and revised inputs) and define the
   milestone's behavior, representation, owners, affected entry paths, expected
   outcome, and verification checks. Distinguish implemented behavior, planned
   behavior, and what can be tested.
5. **Present plainly for decision.** Explain the high-level logic and
   representation changes plainly enough to judge without reading code. Cover
   assumptions, evidence, unchanged behavior, and drift risks (such as storage
   details or diagnostics becoming logic) — naming a theory or pattern never
   justifies a design. Identify enabling work as such; propose and run an
   agreed check before queuing a new idea in `TODO.md` (keep worthwhile
   unscheduled ideas in `BACKLOG.md` with their origin and findings).
