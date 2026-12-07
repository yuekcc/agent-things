---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec. If the spec is ambiguous, ask.

Call "tdd" skill and "ponytail" skill where possible, at pre-agreed seams.

Run typechecking regularly, single test files regularly, and the full test suite once at the end.

Once done, call the Skill tool with "ponytail-review" to review the work and fix issues in the review result.

Commit your work to the current branch.
