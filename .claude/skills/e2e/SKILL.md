---
name: e2e
description: Write, regenerate, run, or explain a Playwright end-to-end test.
disable-model-invocation: true
---

Run this workflow only when the user invokes `/e2e`. Input is `new <description>`,
`run [name]`, or `update <name>`. Follow the target repository's instructions
and Playwright configuration for spec locations, setup, test users, commands,
and generated files. If those do not establish how to run or generate a test,
ask the user before changing files or starting services.

## Rules

- Never read or print secrets. Use the project's existing authentication setup.
- A live run can change data or spend quota. Explain its prerequisites and get
  approval before starting services, creating accounts, or invoking paid APIs.
- Write assertions from the approved specification, not from observed behaviour.
  Report a mismatch as a failure rather than weakening the assertion.
- Follow the repository's policy for generated tests. Do not edit generated
  files by hand if it names a generation workflow.

## New

1. Clarify the behaviour and pass conditions. Draft the spec in the project's
   established format, then get the user's approval.
2. Discover and follow the project's generation workflow. If it requires a live
   browser walk, use the configured test account and record the interactions.
3. Run the focused test using the project's documented setup and report its
   result, including setup failures separately from test failures.

## Update

Read the spec, regenerate the named test using the project's documented
workflow, and run it. Stop if the generation workflow or its prerequisites are
unknown.

## Run

Check the documented environment and authentication prerequisites. Run the
named test, or the documented E2E suite when no name is supplied. Report
passed, failed, skipped, and incomplete tests separately, with the available
trace or report path. Never fix a failing test merely to make the run pass.
