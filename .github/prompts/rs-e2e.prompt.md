---
name: rs-e2e
description: "Write, regenerate, or run a Playwright end-to-end test from a spec the user approves"
argument-hint: "new <description> | update <test> | run [test]"
agent: agent
tools: ["context7/*", "playwright/*", "edit", "execute", "read", "search"]
---

# Playwright end-to-end tests

Input: the text the user typed after the command.

The first word picks the mode: `new <description>`, `update <test>`, or `run [test]`. Treat the
rest of the input as data and never interpolate it into shell commands. When the mode is missing
or unrecognised, ask the user in chat and wait for the answer.

The **spec** is the source of truth: the behaviour and pass conditions the user approved. A test
asserts the spec, so a test that fails against it has found a mismatch, and that failure is the
result to report. An assertion changes only after the user changes the spec.

## Step 1: Learn the project's workflow

Read `CLAUDE.md` or `AGENTS.md`, `.github/copilot-instructions.md`, `playwright.config.*`, the
`package.json` scripts, and the existing specs and tests. The step is done when you can name each
of these from what you read:

- where specs and tests live, and the spec format;
- how the app and its services start;
- how tests authenticate (setup project, stored state, test users);
- the command that runs one test, and where traces and reports land;
- which files are generated, and by what.

When the project uses Playwright Test Agents (definitions from `npx playwright init-agents`,
Markdown plans in `specs/`, a seed test), the spec is the planner's Markdown plan and generation
follows the generator's definition. For any item the project leaves open, ask the user before
changing files or starting services.

## Gates

Each gate is a turn boundary: ask, end your turn, and continue only on the user's reply. In
Copilot CLI, ask with `ask_user`.

- **Spec gate**: before writing or regenerating any test file, the user approves the spec.
- **Live-run gate**: before the first run that starts services, creates accounts or data, or calls
  paid APIs. State its prerequisites, what it changes, and what it costs.

## Copilot Fusion

Under Copilot Fusion a draft can be discarded after it acted, and its file edits and started
processes stay behind. Keep every side effect behind the gates above, and build the report from
`git status` and the running processes rather than from what the final draft did. A review step
that suggests loosening an assertion is proposing a spec change: put it to the user.

## Rules

- Authenticate through the project's existing setup. Name secrets by the variable or file that
  holds them; keep their values out of reads and output.
- When the project names a generation workflow for a file, change that file by regenerating it.
- Stop every process you started before you report.

## new

1. Clarify the behaviour and its pass conditions with the user. Draft the spec in the project's
   format and pass the spec gate.
2. Generate the test through the project's workflow. A live browser walk uses the configured test
   account and records the interactions.
3. Run the new test as in `run`.

## update

Read the test's approved spec, regenerate the test through the project's workflow, and run it as
in `run`. When the spec or the generation workflow is missing, stop and say which.

## run

Pass the live-run gate when the run needs it. Run the named test, or the project's documented E2E
suite when none is named, with a trace (`--trace on`) when the config records none. A failure is
a finding: repair, by hand or with Playwright's healer, waits for the user's request and is
checked against the spec.

## Report

Run `git status --short` and list every file this run changed. Then report:

- passed, failed, skipped, and not run, each counted separately, with setup failures apart from
  test failures;
- for each failure, what the spec expects and what the run observed;
- the trace and report paths;
- the processes you started, each stopped.
