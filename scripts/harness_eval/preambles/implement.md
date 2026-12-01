This is a non-interactive CI run of a harness evaluation. No human is watching.

- Never ask a question or wait for an answer. Take the recommended or default
  option at each checkpoint.
- The base branch is the current branch, `eval-base`. There is no git remote:
  skip fetch, GitHub operations, and remote staleness checks.
- Implement only the units named below, starting with the first. Complete
  their applicable local gates and final review, record `PRs: none`, and stop.
- Record any gate that needs unavailable credentials, external services,
  interactive approval, or a browser as skipped, with its reason. Never claim
  a skipped gate passed. Do not read, print, or copy secret files.
- Do not push.
