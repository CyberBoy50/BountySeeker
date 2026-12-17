"""Core logic for BountySeeker: store, scoring, filtering, import/export.

Authorized use only: BountySeeker is a directory and tracker. It never tests
anything. Only test targets that are explicitly in scope in a program's live
official policy, with that program's permission.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

STATUSES = ("watching", "policy-read", "testing", "reported", "paused")
PROGRAM_TYPES = ("paid", "vdp")
SCOPE_TYPES = ("web", "api", "mobile", "wildcard", "hardware", "other")
SAFE_HARBOR = ("yes", "no", "unknown")

# Numbered beginner-fit rules. Each rule that fires adds points and explains why.
RULES = [
    ("BS-001", "Wide scope (wildcard / many assets) — more surface for a beginner", 25),
    ("BS-002", "Safe harbor stated — good-faith research is protected", 20),
    ("BS-003", "Fast first response (<= 7 days) — feedback while you learn", 15),
    ("BS-004", "Paid program with a stated minimum payout", 15),
    ("BS-005", "VDP-only program — practice-friendly, lower competition", 10),
    ("BS-006", "Policy already read by you — ready to test in scope", 15),
]


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "program"


@dataclass
class Program:
    name: str
    platform: str = "self-hosted"
    program_type: str = "vdp"          # paid | vdp
    scope_type: str = "web"            # web | api | mobile | wildcard | hardware | other
    scope_notes: str = ""
    safe_harbor: str = "unknown"       # yes | no | unknown
    response_days: int | None = None   # typical first-response time, if known
    min_payout_usd: float | None = None
    url: str = ""
    country: str = ""
    status: str = "watching"
    policy_read: bool = False
    notes: str = ""
    id: str = field(default="")

    def __post_init__(self):
        if not self.id:
            self.id = slugify(self.name)
        if self.program_type not in PROGRAM_TYPES:
            raise ValueError(f"program_type must be one of {PROGRAM_TYPES}")
        if self.scope_type not in SCOPE_TYPES:
            raise ValueError(f"scope_type must be one of {SCOPE_TYPES}")
        if self.safe_harbor not in SAFE_HARBOR:
            raise ValueError(f"safe_harbor must be one of {SAFE_HARBOR}")
        if self.status not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Program":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        clean = {k: v for k, v in data.items() if k in known}
        # Tolerate CSV-style strings.
        for key in ("response_days",):
            if clean.get(key) in ("", None):
                clean[key] = None
            elif isinstance(clean.get(key), str):
                clean[key] = int(float(clean[key]))
        if clean.get("min_payout_usd") in ("", None):
            clean["min_payout_usd"] = None
        elif isinstance(clean.get("min_payout_usd"), str):
            clean["min_payout_usd"] = float(clean["min_payout_usd"].replace("$", "").replace(",", ""))
        if isinstance(clean.get("policy_read"), str):
            clean["policy_read"] = clean["policy_read"].strip().lower() in ("1", "true", "yes", "y")
        for key in ("program_type", "scope_type", "safe_harbor", "status"):
            if isinstance(clean.get(key), str):
                clean[key] = clean[key].strip().lower() or cls.__dataclass_fields__[key].default  # type: ignore[index]
        return cls(**clean)


def score_program(p: Program) -> tuple[int, list[str]]:
    """Beginner-fit score 0-100 with the numbered rules that fired."""
    fired: list[str] = []
    points = {rid: pts for rid, _desc, pts in RULES}
    total = 0
    if p.scope_type == "wildcard":
        total += points["BS-001"]; fired.append("BS-001")
    if p.safe_harbor == "yes":
        total += points["BS-002"]; fired.append("BS-002")
    if p.response_days is not None and p.response_days <= 7:
        total += points["BS-003"]; fired.append("BS-003")
    if p.program_type == "paid" and p.min_payout_usd:
        total += points["BS-004"]; fired.append("BS-004")
    if p.program_type == "vdp":
        total += points["BS-005"]; fired.append("BS-005")
    if p.policy_read:
        total += points["BS-006"]; fired.append("BS-006")
    return min(total, 100), fired


class Store:
    """JSON file store: {"programs": [ {...}, ... ]} (a bare list also loads)."""

    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser()
        self.programs: list[Program] = []
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("programs", []) if isinstance(raw, dict) else raw
            self.programs = [Program.from_dict(i) for i in items]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {"programs": [p.to_dict() for p in self.programs]}
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def add(self, program: Program) -> Program:
        if any(p.id == program.id for p in self.programs):
            raise ValueError(f"program id already exists: {program.id} (use update)")
        self.programs.append(program)
        return program

    def get(self, program_id: str) -> Program:
        for p in self.programs:
            if p.id == program_id:
                return p
        raise KeyError(f"no program with id: {program_id}")

    def import_file(self, path: str | Path) -> int:
        path = Path(path).expanduser()
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".csv":
            rows = list(csv.DictReader(io.StringIO(text)))
        else:
            raw = json.loads(text)
            rows = raw.get("programs", []) if isinstance(raw, dict) else raw
        added = 0
        for row in rows:
            prog = Program.from_dict(row)
            if any(p.id == prog.id for p in self.programs):
                continue
            self.programs.append(prog)
            added += 1
        return added


def filter_programs(programs, platform=None, program_type=None, scope_type=None,
                    safe_harbor=None, status=None, country=None, query=None,
                    max_response_days=None, min_payout=None):
    out = []
    for p in programs:
        if platform and p.platform.lower() != platform.lower():
            continue
        if program_type and p.program_type != program_type:
            continue
        if scope_type and p.scope_type != scope_type:
            continue
        if safe_harbor and p.safe_harbor != safe_harbor:
            continue
        if status and p.status != status:
            continue
        if country and p.country.lower() != country.lower():
            continue
        if max_response_days is not None and (p.response_days is None or p.response_days > max_response_days):
            continue
        if min_payout is not None and (p.min_payout_usd is None or p.min_payout_usd < min_payout):
            continue
        if query:
            hay = " ".join([p.name, p.platform, p.scope_notes, p.notes, p.country]).lower()
            if query.lower() not in hay:
                continue
        out.append(p)
    return out


def ranked(programs):
    return sorted(programs, key=lambda p: score_program(p)[0], reverse=True)


def shortlist_markdown(programs, limit=10) -> str:
    lines = [
        "# BountySeeker shortlist",
        "",
        "Authorized use only: read each program's live official policy first and",
        "test only targets explicitly in scope, with permission.",
        "",
        "| # | Program | Platform | Type | Scope | Safe harbor | Score | Status |",
        "|---|---------|----------|------|-------|-------------|-------|--------|",
    ]
    for i, p in enumerate(ranked(programs)[:limit], 1):
        score, _ = score_program(p)
        lines.append(
            f"| {i} | {p.name} | {p.platform} | {p.program_type} | {p.scope_type} "
            f"| {p.safe_harbor} | {score}/100 | {p.status} |"
        )
    lines.append("")
    return "\n".join(lines)


def scope_checklist(p: Program) -> str:
    return "\n".join([
        f"Scope check before testing: {p.name} ({p.id})",
        f"  Policy URL: {p.url or '(add the official policy URL first)'}",
        "  [ ] I read the live official policy today (not a cached copy)",
        "  [ ] My target is explicitly listed as in scope",
        "  [ ] The bug class I will test is not excluded",
        "  [ ] Rate limits / testing windows in the policy are respected",
        "  [ ] No real user data will be accessed, changed or downloaded",
        "  [ ] Safe-harbor terms understood: " + p.safe_harbor,
        "  If any box is unchecked: do not test. Ask the program first.",
    ])
