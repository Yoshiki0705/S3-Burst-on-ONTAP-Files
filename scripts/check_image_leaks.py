#!/usr/bin/env python3
"""OCR the tracked images under docs/ and fail when identifying values are readable in the pixels.

Why this exists
---------------
Console screenshots were once committed with readable resource IDs and IPs. Every text gate here
reads bytes, and a console screenshot's text is pixels: a `grep -a` over the PNG returned nothing
for values that were plainly visible when the file was opened. The only check that can see them is
OCR, so this gate runs tesseract over each image.

What it reads
-------------
* Raster images (png, jpg, jpeg, gif, webp) under docs/. Each is OCRed twice, at native size and at
  2x, with `eng+jpn`. The two sizes are not redundant: a 12-digit number can be read at 2x and
  missed at native size, and the reverse happens on very wide images. A value found in either
  pass is a finding.
* SVG under docs/, as text. Only text nodes are read, not attribute values, so generated element
  IDs are not mistaken for resource IDs.

Scope
-----
By default only the images added, modified or renamed since the merge base with the base branch
(committed, staged, unstaged, and untracked-but-not-ignored, so a file that is not yet `git add`ed
is still checked). Deleted images are skipped and files that are not images are ignored. With
nothing to read the gate says "no changed images" and exits 0. The tools are still probed first,
so a runner without tesseract fails even on a pull request that changes no image: the same job runs
this gate's own tests, which need the tools, and a gate that passes only while it has nothing to do
would hide a broken install until the first image arrived. `--all` scans every tracked image and
also fails on stale allowlist entries.

CI uses `--base origin/<pull request base>` on pull requests and `--all` on pushes to main and on
the weekly run, so an unchanged old image is still read on every merge.

Tools
-----
tesseract with the `eng` and `jpn` language data is required. A 2x copy needs Pillow, `sips`
(macOS), or ImageMagick (`magick` / `convert`). If any of these is missing the gate fails with
exit 2 -- it does not skip, because a check whose tool is absent looks exactly like a pass.

Output never prints a whole matched value: CI logs are public. Deny-list terms are reported by
position only.

Exit status: 0 clean (warnings allowed), 1 findings, 2 the check could not run.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOWLIST_PATH = ROOT / "scripts" / "image-leak-allowlist.json"
TERMS_PATH = ROOT / "scripts" / "image-leak-terms.local"
FIXTURES = ROOT / "tests" / "fixtures" / "image_leak"

EXIT_OK, EXIT_FINDINGS, EXIT_ERROR = 0, 1, 2

RASTER = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp"})
SCAN_ROOT = "docs"
OCR_LANGS = "eng+jpn"
OCR_TIMEOUT = 180
DEFAULT_MIN_CHARS = 40

RULE_ACCOUNT = "account-id"
RULE_RESOURCE = "aws-resource-id"
RULE_UUID = "uuid"
RULE_IP = "ipv4-address"
RULE_EMAIL = "email-address"
RULE_CLOUDSHELL = "cloudshell-prompt"
RULE_ARN = "arn-with-account"
RULE_TERM = "deny-list-term"
RULES = (
    RULE_ACCOUNT,
    RULE_RESOURCE,
    RULE_UUID,
    RULE_IP,
    RULE_EMAIL,
    RULE_CLOUDSHELL,
    RULE_ARN,
    RULE_TERM,
)

PLACEHOLDER_ACCOUNT = "123456789012"
# AWS documentation's own example hex run. A real ID almost never starts with it.
PLACEHOLDER_HEX = "0123456789abcdef"
RESOURCE_PREFIXES = (
    "fs",
    "fsvol",
    "svm",
    "svmpeer",
    "clusterpeer",
    "vpn",
    "cgw",
    "vgw",
    "rtb",
    "vpc",
    "subnet",
    "sg",
    "i",
    "eni",
    "snap",
    "snapshot",
    "snapmirror",
    "agmt",
)
DOC_NETWORKS = ("192.0.2.", "198.51.100.", "203.0.113.")
ALLOWED_IPS = frozenset(
    {"0.0.0.0", "127.0.0.1"}
)  # values to ignore, not a bind address
ALLOWED_EMAIL_DOMAINS = frozenset({"example.com", "example.org", "example.net"})

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−﹣－"), "-")

_ACCOUNT_RE = re.compile(r"(?<![\d-])(\d{12}|\d{4}-\d{4}-\d{4})(?![\d-])")
_RESOURCE_RE = re.compile(
    r"(?<![A-Za-z0-9])(" + "|".join(RESOURCE_PREFIXES) + r")\s?-\s?([0-9a-f]{8,17})",
    re.IGNORECASE,
)
_UUID_RE = re.compile(
    r"(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])",
    re.IGNORECASE,
)
_IP_RE = re.compile(
    r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d]|\.\d)"
)
_EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,})"
)
_CLOUDSHELL_RE = re.compile(r"[A-Za-z0-9._-]+@cloudshell\b", re.IGNORECASE)
_ARN_RE = re.compile(
    r"arn\s?:\s?aws[a-z-]*\s?:\s?[a-z0-9-]+\s?:\s?[a-z0-9-]*\s?:\s?(\d{12})(?!\d)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Match:
    rule: str
    shown: str  # masked; never the whole value


def mask(value: str) -> str:
    """First few characters and the length. Enough to find it by eye, not enough to publish it."""
    keep = max(2, min(4, len(value) // 3))
    return f"{value[:keep]}...({len(value)} chars)"


def normalize(text: str) -> str:
    return text.translate(_DASHES)


def _all_zero(digits: str) -> bool:
    return set(digits.replace("-", "")) <= {"0"}


def _placeholder_hex(hex_part: str) -> bool:
    h = hex_part.lower()
    if len(h) >= 4 and PLACEHOLDER_HEX.startswith(h[:16]):
        return True
    return len(set(h)) <= 3


def _doc_or_allowed_ip(ip: str) -> bool:
    return ip in ALLOWED_IPS or ip.startswith(DOC_NETWORKS)


def match_text(text: str) -> list[Match]:
    """Every identifying value in `text` that is not a documented placeholder."""
    text = normalize(text)
    found: list[Match] = []
    for m in _ACCOUNT_RE.finditer(text):
        digits = m.group(1)
        if digits.replace("-", "") == PLACEHOLDER_ACCOUNT or _all_zero(digits):
            continue
        found.append(Match(RULE_ACCOUNT, mask(digits)))
    for m in _RESOURCE_RE.finditer(text):
        hex_part = m.group(2)
        # A run of letters only is a word that happens to be hex ("i-accede"), not an ID.
        if not any(c.isdigit() for c in hex_part) or _placeholder_hex(hex_part):
            continue
        found.append(Match(RULE_RESOURCE, mask(f"{m.group(1)}-{hex_part}")))
    for m in _UUID_RE.finditer(text):
        if len(set(m.group(0).replace("-", "").lower())) <= 3:
            continue
        found.append(Match(RULE_UUID, mask(m.group(0))))
    for m in _IP_RE.finditer(text):
        octets = [int(g) for g in m.groups()]
        ip = ".".join(str(o) for o in octets)
        if max(octets) > 255 or _doc_or_allowed_ip(ip):
            continue
        found.append(Match(RULE_IP, mask(ip)))
    for m in _CLOUDSHELL_RE.finditer(text):
        found.append(Match(RULE_CLOUDSHELL, mask(m.group(0))))
    for m in _EMAIL_RE.finditer(text):
        if m.group(1).lower() in ALLOWED_EMAIL_DOMAINS or m.group(0).lower().endswith(
            "@cloudshell"
        ):
            continue
        found.append(Match(RULE_EMAIL, mask(m.group(0))))
    for m in _ARN_RE.finditer(text):
        account = m.group(1)
        if account == PLACEHOLDER_ACCOUNT or _all_zero(account):
            continue
        found.append(Match(RULE_ARN, mask(account)))
    return found


def _has_cjk(term: str) -> bool:
    return any(ord(c) > 0x2E7F for c in term)


def match_terms(text: str, terms: Sequence[str]) -> list[Match]:
    """Deny-list terms. Reported by position only: the list itself must not reach a log."""
    found: list[Match] = []
    squeezed = re.sub(r"\s+", "", text).lower()
    lowered = text.lower()
    for index, term in enumerate(terms, start=1):
        t = term.lower()
        if _has_cjk(t):
            hit = re.sub(r"\s+", "", t) in squeezed  # OCR splits CJK text at random
        else:
            hit = (
                re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", lowered)
                is not None
            )
        if hit:
            found.append(Match(RULE_TERM, f"term #{index} of the local deny list"))
    return found


def load_terms(path: Path) -> list[str]:
    if not path.is_file():
        return []
    lines = (ln.strip() for ln in path.read_text(encoding="utf-8").splitlines())
    return [ln for ln in lines if ln and not ln.startswith("#")]


class ToolError(Exception):
    """The check could not run. Never downgraded to a pass."""


# --- tools -------------------------------------------------------------------------------------

INSTALL_HINT = (
    "install: macOS `brew install tesseract tesseract-lang`; Debian/Ubuntu "
    "`sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-jpn imagemagick`"
)


def _pillow():
    try:
        from PIL import Image  # optional dependency, probed on demand
    except ImportError:
        return None
    return Image


def upscaler() -> str:
    if _pillow() is not None:
        return "pillow"
    for name in ("sips", "magick", "convert"):
        if shutil.which(name):
            return name
    raise ToolError(
        "no way to make a 2x copy: need Pillow, `sips`, or ImageMagick (`magick`/`convert`). "
        + INSTALL_HINT
    )


def check_environment() -> str:
    """Raise ToolError unless tesseract (with eng and jpn) and an upscaler are usable."""
    if not shutil.which("tesseract"):
        raise ToolError(
            "tesseract is not installed, so no image can be read. " + INSTALL_HINT
        )
    proc = subprocess.run(
        ["tesseract", "--list-langs"], capture_output=True, text=True, timeout=60
    )
    if proc.returncode != 0:
        raise ToolError(f"`tesseract --list-langs` failed: {proc.stderr.strip()[:200]}")
    have = set(proc.stdout.split())
    missing = [lang for lang in OCR_LANGS.split("+") if lang not in have]
    if missing:
        raise ToolError(
            f"tesseract language data missing: {', '.join(missing)}. " + INSTALL_HINT
        )
    return upscaler()


def make_2x(src: Path, dst: Path, backend: str) -> None:
    if backend == "pillow":
        image_mod = _pillow()
        with image_mod.open(src) as im:
            im = im.convert("RGB")
            im.resize((im.width * 2, im.height * 2), image_mod.LANCZOS).save(dst, "PNG")
        return
    if backend == "sips":
        probe = subprocess.run(
            ["sips", "-g", "pixelWidth", "-g", "pixelHeight", str(src)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        dims = dict(re.findall(r"(pixelWidth|pixelHeight):\s*(\d+)", probe.stdout))
        if probe.returncode != 0 or len(dims) != 2:
            raise ToolError(f"sips could not read the size of {src.name}")
        cmd = [
            "sips",
            "-s",
            "format",
            "png",
            "-z",
            str(int(dims["pixelHeight"]) * 2),
            str(int(dims["pixelWidth"]) * 2),
            str(src),
            "--out",
            str(dst),
        ]
    else:
        # `[0]` takes the first frame of an animated GIF.
        cmd = [backend, f"{src}[0]", "-resize", "200%", str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if proc.returncode != 0 or not dst.is_file():
        raise ToolError(
            f"{backend} could not upscale {src.name}: {proc.stderr.strip()[:200]}"
        )


def ocr(path: Path) -> str:
    # realpath: tesseract returns nothing, silently, for a path that goes through a symlink such
    # as /tmp on macOS.
    proc = subprocess.run(
        ["tesseract", os.path.realpath(path), "stdout", "-l", OCR_LANGS],
        capture_output=True,
        timeout=OCR_TIMEOUT,
    )
    if proc.returncode != 0:
        raise ToolError(
            f"tesseract failed on {path.name}: {proc.stderr.decode('utf-8', 'replace').strip()[:200]}"
        )
    return proc.stdout.decode("utf-8", "replace")


def svg_text(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    return "\n".join(
        html.unescape(t) for t in re.findall(r">([^<>]+)<", raw) if t.strip()
    )


# --- scanning ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Finding:
    path: str
    rule: str
    shown: str
    source: str  # native, 2x, or svg-text


@dataclass
class Report:
    findings: list[Finding]
    low_yield: list[str]
    scanned: int


def scan_file(path: Path, rel: str, backend: str, terms: Sequence[str], min_chars: int):
    """Return (findings, low_yield) for one file."""
    if path.suffix.lower() == ".svg":
        texts = {"svg-text": svg_text(path)}
    else:
        with tempfile.TemporaryDirectory() as tmp:
            big = Path(tmp) / "x2.png"
            make_2x(path, big, backend)
            texts = {"native": ocr(path), "2x": ocr(big)}
    findings: list[Finding] = []
    seen: set[tuple[str, str]] = set()
    for source, text in texts.items():
        for m in match_text(text) + match_terms(text, terms):
            if (m.rule, m.shown) not in seen:
                seen.add((m.rule, m.shown))
                findings.append(Finding(rel, m.rule, m.shown, source))
    low = None
    if path.suffix.lower() != ".svg":
        best = max(len(re.sub(r"\s+", "", t)) for t in texts.values())
        if best < min_chars:
            low = rel
    return findings, low


def scan(
    paths: Iterable[tuple[Path, str]],
    backend: str,
    terms: Sequence[str],
    min_chars: int,
) -> Report:
    report = Report([], [], 0)
    for path, rel in paths:
        found, low = scan_file(path, rel, backend, terms, min_chars)
        report.findings += found
        if low:
            report.low_yield.append(low)
        report.scanned += 1
    return report


# --- allowlist ---------------------------------------------------------------------------------

MIN_REASON = 20


def load_allowlist(path: Path) -> list[dict]:
    """Entries are {path, rule, reason}. Narrow by file and rule; the reason must say why."""
    if not path.is_file():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ToolError(f"{path.name}: the top level must be a list")
    for i, entry in enumerate(raw):
        if not isinstance(entry, dict) or set(entry) != {"path", "rule", "reason"}:
            raise ToolError(f"{path.name}[{i}]: need exactly path, rule, reason")
        if entry["rule"] not in RULES:
            raise ToolError(f"{path.name}[{i}]: unknown rule {entry['rule']!r}")
        if len(str(entry["reason"]).strip()) < MIN_REASON:
            raise ToolError(
                f"{path.name}[{i}]: a reason of at least {MIN_REASON} characters is required"
            )
    return raw


def apply_allowlist(findings: Sequence[Finding], allow: Sequence[dict]):
    keys = {(a["path"], a["rule"]) for a in allow}
    kept = [f for f in findings if (f.path, f.rule) not in keys]
    used = {(f.path, f.rule) for f in findings}
    stale = [a for a in allow if (a["path"], a["rule"]) not in used]
    return kept, stale


# --- which files -------------------------------------------------------------------------------


def git(*args: str, root: Path = ROOT) -> str:
    proc = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise ToolError(f"git {' '.join(args)} failed: {proc.stderr.strip()[:200]}")
    return proc.stdout


def is_scannable(rel: str) -> bool:
    p = Path(rel)
    return p.parts[:1] == (SCAN_ROOT,) and p.suffix.lower() in RASTER | {".svg"}


def merge_base(root: Path, base: str | None) -> str:
    for ref in [base] if base else ["origin/main", "main"]:
        proc = subprocess.run(
            ["git", "-C", str(root), "merge-base", "HEAD", ref],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    raise ToolError(
        "no merge base: neither origin/main nor main is reachable from HEAD (a shallow CI checkout "
        "looks like this). Pass --base <ref>, or --all."
    )


def select(root: Path, everything: bool, base: str | None) -> list[str]:
    if everything:
        names = git("ls-files", "-z", SCAN_ROOT, root=root).split("\0")
    else:
        mb = merge_base(root, base)
        names = git(
            "diff",
            "-z",
            "--name-only",
            "--diff-filter=AMR",
            mb,
            "--",
            SCAN_ROOT,
            root=root,
        ).split("\0")
        names += git(
            "ls-files", "-z", "--others", "--exclude-standard", SCAN_ROOT, root=root
        ).split("\0")
    return sorted({n for n in names if n and is_scannable(n) and (root / n).is_file()})


# --- selftest ----------------------------------------------------------------------------------

# Rules the planted image must trip. `leaky.png` holds invented values in the shapes the gate
# targets; `clean.png` holds only the documented placeholders and must produce nothing.
SELFTEST_EXPECT = {RULE_RESOURCE, RULE_ACCOUNT, RULE_IP, RULE_EMAIL, RULE_CLOUDSHELL}


def selftest(backend: str) -> int:
    leaky, clean = FIXTURES / "leaky.png", FIXTURES / "clean.png"
    for f in (leaky, clean):
        if not f.is_file():
            print(
                f"selftest: fixture {f.relative_to(ROOT)} is missing", file=sys.stderr
            )
            return EXIT_ERROR
    bad, _ = scan_file(leaky, "leaky.png", backend, ["planted"], 0)
    good, _ = scan_file(clean, "clean.png", backend, [], 0)
    got = {f.rule for f in bad}
    problems = []
    if not SELFTEST_EXPECT <= got:
        problems.append(f"planted image did not trip: {sorted(SELFTEST_EXPECT - got)}")
    if good:
        problems.append(
            f"placeholder-only image produced findings: {[f.rule for f in good]}"
        )
    if not match_terms("the Planted name", ["planted"]) or match_terms(
        "implanted", ["planted"]
    ):
        problems.append("deny-list matching is wrong")
    if problems:
        print("selftest FAILED: " + "; ".join(problems), file=sys.stderr)
        return EXIT_ERROR
    print(
        f"selftest OK: planted image tripped {len(got)} rules; placeholder image clean ({backend})"
    )
    return EXIT_OK


# --- main --------------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument(
        "--all", action="store_true", help="every tracked image, not only changed ones"
    )
    ap.add_argument(
        "--base",
        help="ref to take the merge base from (default origin/main, then main)",
    )
    ap.add_argument(
        "--selftest", action="store_true", help="prove the gate fails and passes"
    )
    ap.add_argument(
        "--terms", type=Path, default=TERMS_PATH, help="local deny-list file"
    )
    ap.add_argument("--allowlist", type=Path, default=ALLOWLIST_PATH)
    ap.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CHARS)
    ap.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    try:
        backend = check_environment()
        if args.selftest:
            return selftest(backend)
        names = select(args.root, args.all, args.base)
        if not args.all:
            base_sha = merge_base(args.root, args.base)
            print(
                f"image leak check: base={args.base or 'default'} merge-base={base_sha[:12]}"
            )
            if not names:
                print("image leak check: no changed images; nothing to scan")
                print("OK: no findings")
                return EXIT_OK
        allow = load_allowlist(args.allowlist)
        terms = load_terms(args.terms)
        report = scan(
            ((args.root / n, n) for n in names), backend, terms, args.min_chars
        )
    except (ToolError, subprocess.TimeoutExpired) as exc:
        print(f"check_image_leaks: cannot run: {exc}", file=sys.stderr)
        return EXIT_ERROR
    kept, stale = apply_allowlist(report.findings, allow)
    if not args.all:
        stale = []  # only a full scan can say an entry matched nothing
    scope = "all tracked images" if args.all else "images changed since the merge base"
    print(
        f"image leak check: {report.scanned} file(s) scanned ({scope}); "
        f"upscaler={backend}; deny-list terms={len(terms)}"
    )
    for rel in report.low_yield:
        msg = f"{rel}: OCR read fewer than {args.min_chars} characters - unreadable, check by eye"
        print(
            f"::warning::{msg}"
            if os.environ.get("GITHUB_ACTIONS")
            else f"warning: {msg}"
        )
    for f in kept:
        print(f"FINDING {f.path}: {f.rule} {f.shown} (read in {f.source})")
    for a in stale:
        print(
            f"STALE allowlist entry: {a['path']} / {a['rule']} matches nothing; remove it"
        )
    if kept or stale:
        print(
            f"FAILED: {len(kept)} finding(s), {len(stale)} stale allowlist entr(ies). Mask the "
            "pixels, not the file name. A documented placeholder or false positive may be listed "
            "in scripts/image-leak-allowlist.json by file and rule, with a reason."
        )
        return EXIT_FINDINGS
    print("OK: no findings")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
