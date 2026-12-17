"""BountySeeker command-line interface."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (PROGRAM_TYPES, RULES, SAFE_HARBOR, SCOPE_TYPES, STATUSES,
                   Program, Store, filter_programs, ranked, scope_checklist,
                   score_program, shortlist_markdown)

DEFAULT_DB = "~/.bountyseeker/programs.json"


def _fmt(p: Program) -> str:
    score, fired = score_program(p)
    payout = f" min ${p.min_payout_usd:g}" if p.min_payout_usd else ""
    resp = f" resp {p.response_days}d" if p.response_days is not None else ""
    return (f"{p.id:<28} {p.name:<28} {p.platform:<14} {p.program_type:<4} "
            f"{p.scope_type:<8} harbor:{p.safe_harbor:<7} score {score:>3}/100 "
            f"[{','.join(fired)}] {p.status}{payout}{resp}")


def _add_filters(parser):
    parser.add_argument("--platform")
    parser.add_argument("--type", dest="program_type", choices=PROGRAM_TYPES)
    parser.add_argument("--scope", dest="scope_type", choices=SCOPE_TYPES)
    parser.add_argument("--safe-harbor", choices=SAFE_HARBOR)
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--country")
    parser.add_argument("--max-response-days", type=int)
    parser.add_argument("--min-payout", type=float)
    return parser


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="bountyseeker",
        description="Beginner-friendly VDP / bug-bounty program finder and tracker. "
                    "Authorized use only: test only in-scope targets with permission.")
    ap.add_argument("--version", action="version", version=f"BountySeeker {__version__}")
    ap.add_argument("--db", default=DEFAULT_DB, help=f"program store JSON (default {DEFAULT_DB})")
    sub = ap.add_subparsers(dest="cmd", required=True)

    _add_filters(sub.add_parser("list", help="list programs"))
    s = _add_filters(sub.add_parser("search", help="search programs by text"))
    s.add_argument("query")
    r = _add_filters(sub.add_parser("rank", help="rank programs by beginner-fit score"))
    r.add_argument("--limit", type=int, default=10)

    a = sub.add_parser("add", help="add a program you found (from its official policy page)")
    a.add_argument("--name", required=True)
    a.add_argument("--platform", default="self-hosted")
    a.add_argument("--type", dest="program_type", choices=PROGRAM_TYPES, default="vdp")
    a.add_argument("--scope", dest="scope_type", choices=SCOPE_TYPES, default="web")
    a.add_argument("--scope-notes", default="")
    a.add_argument("--safe-harbor", choices=SAFE_HARBOR, default="unknown")
    a.add_argument("--response-days", type=int)
    a.add_argument("--min-payout", type=float)
    a.add_argument("--url", default="")
    a.add_argument("--country", default="")
    a.add_argument("--status", choices=STATUSES, default="watching")
    a.add_argument("--policy-read", action="store_true")
    a.add_argument("--notes", default="")

    u = sub.add_parser("update", help="update status / notes / policy-read for a program")
    u.add_argument("id")
    u.add_argument("--status", choices=STATUSES)
    u.add_argument("--notes")
    u.add_argument("--policy-read", action="store_true")

    im = sub.add_parser("import", help="import programs from your own JSON or CSV file")
    im.add_argument("file")

    ex = sub.add_parser("export", help="export a ranked shortlist report")
    ex.add_argument("--format", choices=("md", "json"), default="md")
    ex.add_argument("--limit", type=int, default=10)
    ex.add_argument("--out", help="write to this file instead of stdout")

    sub.add_parser("stats", help="counts by type / platform / status")
    sub.add_parser("rules", help="show the numbered beginner-fit scoring rules")
    c = sub.add_parser("checklist", help="print the scope-check checklist for a program")
    c.add_argument("id")

    args = ap.parse_args(argv)
    store = Store(args.db)

    def filtered():
        return filter_programs(
            store.programs, platform=getattr(args, "platform", None),
            program_type=getattr(args, "program_type", None),
            scope_type=getattr(args, "scope_type", None),
            safe_harbor=getattr(args, "safe_harbor", None),
            status=getattr(args, "status", None),
            country=getattr(args, "country", None),
            query=getattr(args, "query", None),
            max_response_days=getattr(args, "max_response_days", None),
            min_payout=getattr(args, "min_payout", None))

    try:
        if args.cmd == "list":
            rows = filtered()
            print(f"{len(rows)} program(s)")
            for p in rows:
                print(_fmt(p))
        elif args.cmd == "search":
            rows = filtered()
            print(f"{len(rows)} match(es) for {args.query!r}")
            for p in rows:
                print(_fmt(p))
        elif args.cmd == "rank":
            rows = ranked(filtered())[: args.limit]
            print("Beginner-fit ranking (authorized use only — read the live policy first):")
            for i, p in enumerate(rows, 1):
                print(f"{i:>2}. {_fmt(p)}")
        elif args.cmd == "add":
            prog = store.add(Program(
                name=args.name, platform=args.platform, program_type=args.program_type,
                scope_type=args.scope_type, scope_notes=args.scope_notes,
                safe_harbor=args.safe_harbor, response_days=args.response_days,
                min_payout_usd=args.min_payout, url=args.url, country=args.country,
                status=args.status, policy_read=args.policy_read, notes=args.notes))
            store.save()
            print(f"added {prog.id} to {store.path}")
        elif args.cmd == "update":
            prog = store.get(args.id)
            if args.status:
                prog.status = args.status
            if args.notes is not None:
                prog.notes = args.notes
            if args.policy_read:
                prog.policy_read = True
                if prog.status == "watching":
                    prog.status = "policy-read"
            store.save()
            print(_fmt(prog))
        elif args.cmd == "import":
            added = store.import_file(args.file)
            store.save()
            print(f"imported {added} new program(s); store now has {len(store.programs)}")
        elif args.cmd == "export":
            if args.format == "json":
                rows = ranked(store.programs)[: args.limit]
                text = json.dumps(
                    [{**p.to_dict(), "beginner_score": score_program(p)[0]} for p in rows],
                    indent=2) + "\n"
            else:
                text = shortlist_markdown(store.programs, args.limit)
            if args.out:
                Path(args.out).expanduser().write_text(text, encoding="utf-8")
                print(f"wrote {args.out}")
            else:
                print(text, end="")
        elif args.cmd == "stats":
            from collections import Counter
            print(f"total programs: {len(store.programs)}")
            for label, key in (("by type", "program_type"), ("by platform", "platform"),
                               ("by status", "status")):
                counts = Counter(getattr(p, key) for p in store.programs)
                print(label + ": " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
        elif args.cmd == "rules":
            for rid, desc, pts in RULES:
                print(f"{rid}  +{pts:<3} {desc}")
        elif args.cmd == "checklist":
            print(scope_checklist(store.get(args.id)))
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
