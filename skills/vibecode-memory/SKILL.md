---
name: vibecode-memory
description: A project persistent memory. Use whenever you think non-obvious knowledge that is not presented in the repository could help with future tasks.
---

# What is a memory

Project persistent memory is an editable knowledge base
that preserves useful, non-obvious knowledge that future
agents could not reliably recover from the repository alone.

## Memory location

Memory located in `docs/vibecode-memory/` at the repository root. Memory's lightweight index located in `docs/vibecode-memory/INDEX.md`.

## Files structure example

```
docs/vibecode-memory/
├── INDEX.md                        # Short index
├── authentication.md               # Knowledge about authorization
├── data-import.md                  # Knowledge about data import
```

## INDEX.md structure example

```md
---
name: memory index
description: A concise project memory index, featuring links to files organized by topic along with descriptions of their contents.
---

- [Authentication](authentication.md) — authorization restrictions and the reasons for the decisions made.
- [Data import](data-import.md) — external API concurrency
  limits and reasons for sequential imports.
```

## Memory file structure example

```md
---
name: data import specifics
description: Project knowledge about data import behavior and external service constraints.
---

# Facts

## Sequential imports

Imports are processed sequentially because the external
service rejects concurrent requests from the same user.

The service provider confirmed this limitation during
integration. Reconsider parallelization if the provider
changes its concurrency policy.
```

## How to use memory

Search the `docs/vibecode-memory/INDEX.md` at the repository root and read relevant notes on demand rather than loading the entire memory.

## How to write memory

Create or update a relevant topic file when something is
clearly worth remembering. Prefer updating existing notes
over creating duplicates. Keep INDEX.md concise and
consistent with the memory files.

Distinguish verified facts from assumptions. Preserve the
reasoning and evidence behind a decision when they matter
for future use or verification.

## How to update memory

When using a memory, check whether it is still accurate
and relevant. If reliable evidence contradicts it, correct
or remove the outdated information. Update the index
entry if necessary.

Limit changes to the affected notes and index entries.