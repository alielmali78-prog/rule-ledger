# rule-ledger

Keep the standing rules you give your AI agents in one append-only record, with a short summary they can read every time.

A small skill for Claude Code, plus one Python script with no dependencies. Other agents that can run a command can use the script too.

## Why

I work with more than one AI assistant and kept my rules in numbered notes. After months there were 14 of them. Reading them all in every session was slow, so we made a summary. It went wrong: an assistant began writing new rules into the summary instead of the notes, and soon nobody knew which text was current.

This tool keeps the two apart:

- **Volumes** (`rules/volume-01.md`, …) are the record. Rules are added with an id and a timestamp. They are not edited later.
- **The summary** (`rules/SUMMARY.md`) is generated. Each line is copied word for word from a rule, so no model rewrites it.

## What it does

- Refuses a new rule that is nearly the same as an existing one, and names the one it matched.
- Lets a rule replace an older one. The old text stays in its volume and leaves the summary.
- Lists topic rules (deploy, writing, …) as pointers, so the always-read part stays short.
- Notices when someone edits the summary by hand, shows the extra list items, and overwrites nothing.
- Opens a new volume when the current one gets long.

## Install in Claude Code

```
/plugin marketplace add alielmali78-prog/rule-ledger
/plugin install rule-ledger@rule-ledger
```

Then say "read the rules" or "add this as a rule".

## Use the script directly

You need Python 3.9 or later. Copy `skills/rule-ledger/scripts/rule_ledger.py` into your project.

```
python3 rule_ledger.py init
python3 rule_ledger.py add "Email approval" --summary "Never send email without approval; leave a draft."
python3 rule_ledger.py add "Smoke test" --summary "Run the smoke test before every deploy." --topic deploy
python3 rule_ledger.py add "Email, team list" --summary "Email needs approval, except to the team list." --replaces R-0001
python3 rule_ledger.py check
```

`check` exits with 1 when something is wrong, so it can run in CI. See [examples/rules](examples/rules) for the result.

For agents without skills, add this to `AGENTS.md` or your own instructions file:

```
Before you start, read rules/SUMMARY.md. Never edit it.
Add or change rules only with rule_ledger.py.
```

### Stop a bad edit before it is committed

Save this as `.git/hooks/pre-commit` in your project, then run `chmod +x .git/hooks/pre-commit`:

```
#!/bin/sh
exec python3 rule_ledger.py check
```

If somebody edited the summary by hand, the commit stops and the check says why. Git does not share hooks when a repo is cloned, so run `check` in CI too. Thanks to Brandon Jewell for the idea.

## Limits

- It stores rules. It cannot make a model follow them.
- The duplicate check compares spelling, not meaning. Two rules that say the same thing in different words can both get in.
- It does not detect rules that contradict each other.
- It works on local files. There is no Notion or cloud sync.
- Version 0.1.0. The volumes idea has been in daily use in my own notes; this script is new.

## Tests

```
python3 tests/test_rule_ledger.py
```

## License

MIT
