---
name: rule-ledger
description: Keep standing rules for AI agents in append-only volumes with a short generated summary. Use when the user says "read the rules", "add this as a rule", "change that rule", or when starting work in a project that has a rules/SUMMARY.md file.
---

# Rule ledger

Rules live in `rules/volume-NN.md`. `rules/SUMMARY.md` is generated from them. The script is `scripts/rule_ledger.py` in this skill's folder. Run it from the project root with Python 3.

## Read the rules

1. Read `rules/SUMMARY.md`.
2. If the work matches a topic listed there, read those rules in the volume.
3. Read the project's own notes too. The summary does not replace them.
4. Read every volume when the user asks for it, or before a change that is hard to undo.

## Add or change a rule

Only add a rule when the user states one or agrees to it. Never edit `SUMMARY.md` or an old rule by hand.

```
python3 <skill folder>/scripts/rule_ledger.py add "Short title" --summary "One line, in the user's meaning." --body "Why, and any detail." --by "<your name>"
```

- For a rule that matters only in some work, add `--topic "deploy"`.
- To change a rule, add `--replaces R-0003`. The old rule stays in its volume and leaves the summary.
- If the script says the rule is too close to another one, show the user both and ask which they want.
- If it says `SUMMARY.md` was edited by hand, show the user the listed lines. Do not use `--force` until they decide.

No `rules` folder yet? Offer to run `init`, then add the first rules with the user.

## Check

`python3 <skill folder>/scripts/rule_ledger.py check` exits with 1 if something is wrong.
