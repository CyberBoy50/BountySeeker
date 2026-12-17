# BountySeeker

**Beginner-friendly VDP / bug-bounty program finder and tracker — find programs that fit a beginner, track what you have read, and check scope before you test anything.**

BountySeeker keeps your own local directory of vulnerability disclosure programs (VDPs) and bug-bounty programs in one JSON file. You add programs you found on their official policy pages (or import your own JSON/CSV list), and BountySeeker filters them, ranks them with a transparent beginner-fit score, tracks your status per program, exports a shortlist, and prints a scope-check checklist before any testing.

> **AUTHORIZED USE ONLY.** BountySeeker never tests anything — it is a directory and tracker. Being listed here grants no permission. Always read a program's live official policy first, and test only targets explicitly in scope, with that program's permission.

- **6 numbered scoring rules (BS-001 … BS-006)**, each explaining why a program scored the way it did
- **Filters** by platform, paid vs VDP-only, scope type, safe harbor, status, country, response time and minimum payout
- **Status tracking**: watching → policy-read → testing → reported (or paused), with notes
- **Import/export**: bring your own JSON/CSV program list; export a ranked Markdown or JSON shortlist
- **Scope-check checklist** per program, so "did I read the policy?" is never a guess
- **Zero dependencies**: Python 3.10+ standard library only — nothing to `pip install`, fully offline

## Upstream

BountySeeker is an independent upgrade inspired by the public concept of **[alfa-reza/vdp-atlas](https://github.com/alfa-reza/vdp-atlas)** (CC-BY-SA-4.0) — an open dataset of VDPs, bug bounties and security reporting channels. That dataset is valuable, but it is a dataset, not a personal tracker: it does not score programs for a beginner, track which policies *you* have read, or check scope before testing. BountySeeker keeps the "one directory of programs" idea, is written from scratch in dependency-free Python, and works only on program data **you** save yourself. **No upstream code or data is copied or bundled** — the included example entries are generic placeholders written from general knowledge, clearly marked as examples.

## Quick start (step by step)

You need: Python 3.10 or newer. Nothing else — no `pip install`, no API key, fully offline.

**Step 1 — Download the tool**

```bash
git clone https://github.com/CyberBoy50/BountySeeker.git
cd BountySeeker
```

**Step 2 — Check it runs**

```bash
python3 -m bountyseeker --version
```

You should see:

```
BountySeeker 1.0.0
```

**Step 3 — Rank the included example programs**

```bash
python3 -m bountyseeker --db examples/programs.json rank
```

You should see (first lines):

```
Beginner-fit ranking (authorized use only — read the live policy first):
 1. example-wide-scope-paid-program Example Wide-Scope Paid Program HackerOne      paid wildcard harbor:yes     score  75/100 [BS-001,BS-002,BS-003,BS-004] watching min $50 resp 3d
 2. example-vdp-practice-program Example VDP Practice Program self-hosted    vdp  web      harbor:yes     score  60/100 [BS-002,BS-003,BS-005,BS-006] policy-read resp 5d
```

**Step 4 — Add a real program you found**

Read the program's official policy page first, then save what it says:

```bash
python3 -m bountyseeker add --name "Acme VDP" --platform self-hosted --type vdp --scope wildcard --safe-harbor yes --response-days 5 --url "https://example.com/security"
```

You should see:

```
added acme-vdp to /home/you/.bountyseeker/programs.json
```

**Step 5 — Mark the policy as read and print the scope checklist**

```bash
python3 -m bountyseeker update acme-vdp --policy-read
python3 -m bountyseeker checklist acme-vdp
```

You should see the checklist with boxes for: policy read today, target explicitly in scope, bug class not excluded, rate limits respected, no real user data. If any box is unchecked, do not test.

**Step 6 — Export your shortlist**

```bash
python3 -m bountyseeker export --out shortlist.md
```

You should see `wrote shortlist.md` — a ranked Markdown table of your best beginner-fit programs.

## Usage

```
python3 -m bountyseeker [--db PATH] <command>

list      [--platform X] [--type paid|vdp] [--scope web|api|mobile|wildcard|hardware|other]
          [--safe-harbor yes|no|unknown] [--status STATUS] [--country X]
          [--max-response-days N] [--min-payout N]
search    <query> [same filters as list]
rank      [--limit N] [same filters as list]
add       --name NAME [--platform X] [--type paid|vdp] [--scope TYPE]
          [--safe-harbor yes|no|unknown] [--response-days N] [--min-payout N]
          [--url URL] [--country X] [--status STATUS] [--policy-read] [--notes TEXT]
update    <id> [--status watching|policy-read|testing|reported|paused]
          [--notes TEXT] [--policy-read]
import    <file.json|file.csv>
export    [--format md|json] [--limit N] [--out FILE]
stats
rules
checklist <id>
```

The default store is `~/.bountyseeker/programs.json`; use `--db` for any other file (for example the included `examples/programs.json`).

## Scoring rules

Run `python3 -m bountyseeker rules` to see them live:

| Rule | Points | Meaning |
|------|--------|---------|
| BS-001 | +25 | Wide scope (wildcard / many assets) |
| BS-002 | +20 | Safe harbor stated |
| BS-003 | +15 | Fast first response (<= 7 days) |
| BS-004 | +15 | Paid program with a stated minimum payout |
| BS-005 | +10 | VDP-only program (practice-friendly) |
| BS-006 | +15 | Policy already read by you |

## Tests

```bash
python3 -m unittest discover -s tests -v
```

11 tests cover scoring, ranking, store round-trip, JSON/CSV import with dedupe, filters, shortlist/checklist output and the full CLI flow.

## Honest limits

- BountySeeker ships **no program database** and never scrapes platforms — entries are only as good as the policy pages you read and save. Program terms change; re-read the live policy before every test session.
- The beginner-fit score is a transparent heuristic, not a promise of acceptance, payout or safety. A high score never overrides a program's actual rules.
- Response times and payouts are whatever you recorded; BountySeeker cannot verify them.
- Example entries are placeholders, not real programs.

## License

MIT — see [LICENSE](LICENSE). Built by [CyberBoy50](https://github.com/CyberBoy50).
