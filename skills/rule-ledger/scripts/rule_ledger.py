#!/usr/bin/env python3
"""rule-ledger: append-only rules for AI agents, with a generated summary.

Rules live in rules/volume-NN.md. rules/SUMMARY.md is built from them.
Standard library only. Python 3.9+.
"""
import argparse
import difflib
import hashlib
import os
import re
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SIMILAR = 0.85          # refuse a new rule this close to an existing one
MAX_GENERAL = 20        # warn when the always-read list grows past this
MAX_VOLUME = 40_000     # bytes; a new volume opens after this
HEAD = re.compile(r"^## (R-\d{4,}) — (.+)$", re.M)
STAMP = re.compile(r"<!-- rule-ledger:([0-9a-f]{64}) -->\n?\Z")


class LedgerError(Exception):
    pass


def volumes(root):
    found = [p for p in root.glob("volume-*.md") if re.fullmatch(r"volume-\d+\.md", p.name)]
    return sorted(found, key=lambda p: int(p.stem.split("-")[1]))


def field(block, name):
    values = re.findall(rf"^{name}: *(.*)$", block, re.M)
    return values[0].strip() if values else ""


def load(root):
    """Return (rules, problems), oldest rule first."""
    rules, problems, seen = [], [], set()
    paths = volumes(root)
    if not paths:
        raise LedgerError(f"no volumes in {root}; run 'init' first")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for line in re.findall(r"^## .*$", text, re.M):
            if not HEAD.match(line):
                problems.append(f"{path.name}: heading is not a rule: {line}")
        heads = list(HEAD.finditer(text))
        for i, m in enumerate(heads):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            # Fields are the lines directly under the heading, up to a blank line.
            block = text[m.end():end].strip().split("\n\n", 1)[0]
            rule = dict(id=m[1], title=m[2].strip(), volume=path.name,
                        summary=field(block, "Summary"), topic=field(block, "Topic"),
                        date=field(block, "Date"),
                        replaces=re.findall(r"R-\d{4,}", field(block, "Replaces")))
            if rule["id"] in seen:
                problems.append(f"{path.name}: duplicate id {rule['id']}")
            for old in rule["replaces"]:
                if old not in seen:
                    problems.append(f"{rule['id']}: replaces unknown rule {old}")
            if not rule["summary"]:
                problems.append(f"{rule['id']}: no Summary line")
            if not rule["date"]:
                problems.append(f"{rule['id']}: no Date line")
            seen.add(rule["id"])
            rules.append(rule)
    return rules, problems


def active(rules):
    gone = {old for r in rules for old in r["replaces"]}
    return [r for r in rules if r["id"] not in gone]


def normal(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.casefold())).strip()


def similar(text, rules):
    for r in rules:
        if difflib.SequenceMatcher(None, normal(text), normal(r["summary"])).ratio() >= SIMILAR:
            return r
    return None


def build(rules, current_volume):
    live = active(rules)
    out = ["# Rule summary", "",
           f"**Do not write here.** This file is generated. New rules go to `{current_volume}` "
           "with `rule_ledger.py add`.",
           "If this file and a volume disagree, the volume wins.", "", "## Always", ""]
    general = [r for r in live if not r["topic"]]
    out += [f"- {r['summary']} ({r['id']}, {r['volume']})" for r in general] or ["No rules yet."]
    topics = {}
    for r in live:
        if r["topic"]:
            topics.setdefault(r["topic"], []).append(r)
    if topics:
        out += ["", "## Read before working on a topic", ""]
        for name in sorted(topics, key=str.casefold):
            refs = ", ".join(f"{r['id']} in {r['volume']}" for r in topics[name])
            out.append(f"- **{name}**: {refs}")
    body = "\n".join(out) + "\n\n"
    return body + f"<!-- rule-ledger:{hashlib.sha256(body.encode()).hexdigest()} -->\n"


def edited_by_hand(text):
    m = STAMP.search(text)
    return not m or hashlib.sha256(text[:m.start()].encode()).hexdigest() != m[1]


def write(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


@contextmanager
def locked(root):
    """One writer at a time, so two agents cannot take the same rule id."""
    lock = root / ".lock"
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        raise LedgerError(f"another session is writing; if not, delete {lock}") from None
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def do_sync(root, force=False):
    rules, problems = load(root)
    if problems:
        raise LedgerError("fix the volumes first:\n  " + "\n  ".join(problems))
    path, new = root / "SUMMARY.md", build(rules, volumes(root)[-1].name)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    if old == new:
        return "summary already up to date"
    if old and edited_by_hand(old) and not force:
        extra = [x for x in old.splitlines() if x.startswith("- ") and x not in new.splitlines()]
        raise LedgerError("SUMMARY.md was edited by hand; nothing was overwritten.\n"
                          "Move these lines into the volume with 'add', then run 'sync --force':\n  "
                          + ("\n  ".join(extra) or "(no extra list items found)"))
    write(path, new)
    return "summary updated"


def cmd_init(root, args):
    if volumes(root):
        raise LedgerError(f"{root} already has volumes")
    root.mkdir(parents=True, exist_ok=True)
    write(root / "volume-01.md", "# Rules, volume 01\n")
    print(do_sync(root))


def cmd_add(root, args):
    title, line, topic, by = (" ".join((x or "").split()) for x in
                              (args.title, args.summary, args.topic, args.by))
    if not title or not line:
        raise LedgerError("title and --summary cannot be empty")
    body = (args.body or "").strip()
    if re.search(r"^## ", body, re.M):
        raise LedgerError("--body cannot contain '## ' headings")
    replaces = re.findall(r"R-\d{4,}", args.replaces or "")
    if args.replaces and not replaces:
        raise LedgerError("--replaces needs a rule id such as R-0003")
    with locked(root):
        do_sync(root)      # stops here if the ledger or the summary is not clean
        rules, _ = load(root)
        for old in replaces:
            if old not in {r["id"] for r in rules}:
                raise LedgerError(f"unknown rule {old}")
        twin = similar(line, [r for r in active(rules) if r["id"] not in replaces])
        if twin and not args.allow_similar:
            raise LedgerError(f"too close to {twin['id']} ({twin['volume']}): {twin['summary']}\n"
                              f"Use --replaces {twin['id']} to change it, or --allow-similar.")
        path = volumes(root)[-1]
        text = path.read_text(encoding="utf-8")
        if len(text.encode()) >= MAX_VOLUME:
            n = int(path.stem.split("-")[1]) + 1
            path, text = root / f"volume-{n:02d}.md", f"# Rules, volume {n:02d}\n"
        rid = f"R-{max((int(r['id'][2:]) for r in rules), default=0) + 1:04d}"
        now = datetime.now().astimezone().isoformat(sep=" ", timespec="minutes")
        entry = [f"## {rid} — {title}", f"Date: {now}" + (f" by {by}" if by else "")]
        if topic:
            entry.append(f"Topic: {topic}")
        if replaces:
            entry.append("Replaces: " + ", ".join(replaces))
        entry.append(f"Summary: {line}")
        write(path, text.rstrip() + "\n\n" + "\n".join(entry) + "\n" + (f"\n{body}\n" if body else ""))
        do_sync(root)
    print(f"added {rid} to {path.name}")


def cmd_sync(root, args):
    with locked(root):
        print(do_sync(root, args.force))


def cmd_check(root, args):
    rules, problems = load(root)
    path = root / "SUMMARY.md"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if not text:
        problems.append("SUMMARY.md is missing; run 'sync'")
    elif edited_by_hand(text):
        problems.append("SUMMARY.md was edited by hand")
    elif text != build(rules, volumes(root)[-1].name):
        problems.append("SUMMARY.md is out of date; run 'sync'")
    live = active(rules)
    for i, r in enumerate(live):
        twin = similar(r["summary"], live[:i]) if r["summary"] else None
        if twin:
            print(f"warning: {r['id']} is close to {twin['id']}")
    general = sum(not r["topic"] for r in live)
    if general > MAX_GENERAL:
        print(f"warning: {general} always-read rules; merge some or give them a topic")
    if problems:
        raise LedgerError("\n".join(problems))
    print(f"ok: {len(live)} active rules, {len(rules) - len(live)} replaced")


def main(argv=None):
    p = argparse.ArgumentParser(description="Append-only rules for AI agents.")
    p.add_argument("--dir", default="rules", help="rules folder (default: rules)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create the first volume")
    a = sub.add_parser("add", help="append a rule and refresh the summary")
    a.add_argument("title")
    a.add_argument("--summary", required=True, help="one line, copied word for word")
    a.add_argument("--body", help="reason and details")
    a.add_argument("--topic", help="keep the rule out of the always-read list")
    a.add_argument("--replaces", help="rule id(s) this one changes")
    a.add_argument("--by", help="who added it")
    a.add_argument("--allow-similar", action="store_true")
    s = sub.add_parser("sync", help="rebuild the summary")
    s.add_argument("--force", action="store_true", help="overwrite hand edits")
    sub.add_parser("check", help="exit 1 if something is wrong")
    args = p.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        globals()["cmd_" + args.cmd](Path(args.dir), args)
    except (LedgerError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
