---
name: csharp-coding-rules
description: Baseline rules for writing, refactoring, and reviewing C# in any project. Covers blank lines, control flow, ownership, state changes, and tests.
---

# C# coding rules

Follow repository instructions, `.editorconfig`, the formatter, and the C# version. Use these defaults to fill gaps. Format only code in scope.

## Blank lines

- Use one blank line between methods and between distinct steps (setup, validation, main work, result after a loop or substantial block).
- Keep related declarations, each expression or LINQ chain, and each guard with its `return`, `continue`, or `throw` together. Group short guards for one precondition where helpful. Separate the guard group from the main path with a blank line.
- Keep `else`, `catch`, and `finally` adjacent to the preceding block. Omit blank lines just inside method or branch braces. Empty lines have no spaces or tabs.
- In tests, separate setup, action, and assertions with one blank line where present.

## Control flow and names

- Prefer early returns for invalid input and expected skips when they flatten the main path. Brace multiline conditions or bodies. Follow local style for short guards.
- Break long calls between arguments and long conditions at logical operators. Match nearby multiline LINQ formatting.
- Name methods and values by role or result. Comment on constraints and reasons the code cannot express.

## Responsibility and correctness

- Trace the normal entry point and preserve caller contracts. Enforce invariants in the layer that owns the data or operation. Reuse helpers or platform APIs that express the same rule.
- Use clear return types for expected outcomes callers handle differently. Keep technical failures diagnosable and express user-facing errors at the application boundary.
- Validate input before side effects. If concurrent callers can act on the same state, recheck preconditions in the guarded or atomic update.
- If a remote write may have succeeded despite a lost response, verify its outcome by stable identity before considering replay. Make cleanup independently repeatable if it can fail after success.
- Scope owned resources with `using` or `await using` as appropriate. Pass cancellation through cancellable work. Bound recovery that must outlive caller cancellation.

## Verification

- Verify changed behavior through its normal entry point. For risky changes, exercise relevant failure or concurrency paths and assert resulting state and external effects.
- Check the diff for unrelated edits, misplaced blank lines, and trailing whitespace.
