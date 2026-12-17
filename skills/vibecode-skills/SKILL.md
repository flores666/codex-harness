---
name: vibecode-skills
description: Create or improve project skills after verifying a reusable workflow or correcting an existing procedure.
---

# Project skills

Help future agents complete recurring tasks with less exploration
and fewer mistakes.

## When to capture a workflow

Save a procedure only when it worked, is likely to recur, and
would save substantial investigation or prevent a meaningful error.

A workflow can be worth saving even if every step is discoverable
in the repository.

Keep standalone facts and decision rationale in `vibecode-memory`.
Skip one-off fixes, generic advice, and unverified assumptions.

## Create or update

Check for an existing skill that covers the task. Improve it when
a verified correction or shortcut changes how the task should be done.
If the current guidance is sufficient, leave it unchanged.

For a new skill, write `.agents/skills/<name>/SKILL.md` at the
repository root. Choose a specific, action-oriented name such as
`add-import-provider`. Set the YAML `name` to the directory name
and use `description` to explain when the skill applies.

## What to preserve

- The task, required inputs, and expected result.
- Where to start, using repository-relative paths, symbols,
  or a working example.
- Proven commands, non-obvious constraints, and known pitfalls.
- How to verify success and when to investigate further.

Link to maintained sources and reuse existing scripts. Omit
session history, secrets, and machine-specific values.
Preserve existing permission boundaries.

Check paths and commands against the working solution.
Test new or changed scripts safely. Briefly report any skill
created or updated.
