---
name: csharp-coding-rules
description: Apply baseline C# coding and formatting rules when writing, refactoring, or reviewing C# code. Covers blank lines, control flow, responsibility, state changes, and tests across application types.
---

# C# coding rules

Follow the repository's instructions, `.editorconfig`, formatter, and C# language version. Apply these defaults where the repository leaves a choice. Limit formatting changes to the code being worked on.

## Blank lines

- Use one blank line between methods and between distinct steps within a method. Common boundaries are setup to validation, validation to the main operation, and a loop or other substantial block to the final result.
- Keep related declarations, one expression or LINQ chain, and a guard with its `return`, `continue`, or `throw` together. Consecutive short guards that enforce the same precondition can stay together. Use a blank line after the guard group when the main path begins.
- Keep `else`, `catch`, and `finally` adjacent to the preceding block. Put no blank lines immediately inside the braces of a method or branch. Keep empty lines free of spaces and tabs.
- In tests, use a blank line between setup, the operation under test, and assertions when those steps are present.

## Control flow and names

- Prefer early returns for invalid input and expected skips when they keep the main path flat. Use braces for multiline conditions or bodies. Follow the local convention for short guards.
- Wrap long calls at argument boundaries and long conditions at logical operators. Format multiline LINQ chains consistently with the surrounding code.
- Name methods and values for their role or result. Use comments for constraints and reasoning that the code cannot express on its own.

## Responsibility and correctness

- Trace the normal entry point and preserve caller contracts. Put each invariant in the layer that owns the corresponding data or operation. Reuse an existing helper or platform API when it expresses the same rule.
- Represent expected outcomes with a clear return type when callers handle them differently. Keep technical failures diagnosable and express user-facing errors at the application boundary.
- Validate input before side effects. If concurrent callers can act on the same state, recheck the precondition as part of the guarded or atomic update.
- Where a remote write can succeed before its response is lost, check its outcome by stable identity before considering replay. Keep follow-up cleanup independently repeatable when it can fail after success.
- Scope owned resources with `using` or `await using` as appropriate. Pass cancellation through cancellable work, and give recovery that must survive caller cancellation a bounded lifetime.

## Verification

- Check the changed behavior through its normal entry point. For risky changes, verify the relevant failure or concurrency path and assert the resulting state and external effects.
- Review the diff for unrelated edits, misplaced blank lines, and trailing whitespace.
