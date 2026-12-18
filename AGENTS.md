# Must Follow

If `docs/vibecode-memory/INDEX.md` exists, read it at the
start of a project task. Load relevant notes on demand.

Never compile Visual Basic source. Before running a build or test command,
make sure it cannot compile a Visual Basic project (`.vbproj`), including
through a solution or project reference.

# SKILLS

Use the `vibecode-memory` skill when you discover
non-obvious project knowledge that could benefit future
agents and cannot be reliably recovered from the
repository alone.

Use relevant project skills before independently
rediscovering existing workflows.

Use the `vibecode-skills` skill when you discover a
verified, reusable workflow that could significantly
reduce future exploration, execution time, or errors.

# Documentation

Do not create or modify files directly inside the repository's `docs/`
directory unless the user explicitly requests it.

For persistent project knowledge, use the `vibecode-memory` skill.
Store that knowledge under `docs/vibecode-memory/`, following the skill.

For reusable project workflows, use the `vibecode-skills` skill.
Do not create standalone documentation for those workflows in `docs/`.

# Subagents

- Delegate independent work when it materially improves quality and tools and higher-priority instructions permit it. When delegating, use one to three concurrently active subagents.
- Select the subagent model based on task complexity. Do not use Astra as subagent.
