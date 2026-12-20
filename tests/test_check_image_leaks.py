"""The image leak gate, checked in both directions.

A text gate cannot read a screenshot, so this one OCRs it. What the tests establish:

* each rule fires on a value of its shape and stays silent on the documented placeholder;
* the OCR path fails on an image that shows such values and passes on one that shows only
  placeholders (committed fixtures: invented values, rendered once, never real ones);
* the gate fails -- exit 2, not 0 -- when a tool it needs is missing;
* the changed-file selection includes a file that is not yet `git add`ed.

The OCR tests do not skip when tesseract is absent. A skipped test reads as a pass, which is the
failure this gate exists to avoid, and CI installs the tools.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import check_image_leaks as gate
import pytest
from conftest import REAL_LOOKING_ACCOUNT, REAL_LOOKING_FSX_ID

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "image_leak"


def rules(text: str) -> set[str]:
    return {m.rule for m in gate.match_text(text)}


# --- patterns ------------------------------------------------------------------------------------


def test_a_twelve_digit_number_is_an_account_id() -> None:
    assert gate.RULE_ACCOUNT in rules(f"Account {REAL_LOOKING_ACCOUNT}")
    dashed = "-".join(REAL_LOOKING_ACCOUNT[i : i + 4] for i in (0, 4, 8))
    assert gate.RULE_ACCOUNT in rules(f"Account {dashed}")


def test_the_documented_account_and_all_zero_runs_are_allowed() -> None:
    assert not rules("Account 123456789012")
    assert not rules("Account 000000000000")


def test_a_longer_digit_run_is_not_an_account_id() -> None:
    assert not rules(f"epoch {REAL_LOOKING_ACCOUNT}1")


def test_an_aws_style_id_is_found_for_every_prefix() -> None:
    hex_part = REAL_LOOKING_FSX_ID.split("-", 1)[1]
    for prefix in gate.RESOURCE_PREFIXES:
        assert gate.RULE_RESOURCE in rules(f"{prefix}-{hex_part}"), prefix


def test_a_placeholder_shaped_id_is_allowed() -> None:
    assert not rules("fs-0123456789abcdef0")
    assert not rules("vpc-0123456789abcdefO")  # OCR reads the trailing zero as a letter
    assert not rules("sg-" + "a" * 4 + "1" * 4)  # three distinct characters or fewer


def test_a_hex_word_without_a_digit_is_not_an_id() -> None:
    assert not rules("i-accedeed")


def test_ocr_spacing_and_dash_variants_still_match() -> None:
    hex_part = REAL_LOOKING_FSX_ID.split("-", 1)[1]
    assert gate.RULE_RESOURCE in rules(f"fs - {hex_part}")
    assert gate.RULE_RESOURCE in rules(f"fs\u2013{hex_part}")


def test_a_uuid_is_found_unless_placeholder_shaped() -> None:
    uuid = "-".join(
        [REAL_LOOKING_FSX_ID[3:11], "1b2c", "3d4e", "5f6a", REAL_LOOKING_FSX_ID[3:15]]
    )
    assert gate.RULE_UUID in rules(uuid)
    assert not rules("00000000-0000-0000-0000-000000000000")


def test_ipv4_outside_documentation_ranges_is_found() -> None:
    assert gate.RULE_IP in rules("IP 10.20.30.40")
    assert gate.RULE_IP in rules("IP 172.16.0.9 ")
    for ok in ("192.0.2.10", "198.51.100.7", "203.0.113.200", "0.0.0.0", "127.0.0.1"):
        assert not rules(f"IP {ok}"), ok


def test_a_version_string_with_four_parts_over_255_is_not_an_ip() -> None:
    assert not rules("version 9.300.1.2")


def test_email_is_found_unless_it_is_an_example_domain() -> None:
    assert gate.RULE_EMAIL in rules(
        "ops" + "@" + "corp-mail.co"
    )  # built: a literal trips the scanner
    assert not rules("user@example.com")


def test_a_cloud_shell_prompt_is_found() -> None:
    assert gate.RULE_CLOUDSHELL in rules("analyst@cloudshell:~ $")


def test_an_arn_with_an_account_is_found() -> None:
    arn = f"arn:aws:iam::{REAL_LOOKING_ACCOUNT}:role/x"
    assert gate.RULE_ARN in rules(arn)
    assert gate.RULE_ARN not in rules("arn:aws:iam::123456789012:role/x")


def test_deny_list_terms_match_on_boundaries_and_are_reported_by_position() -> None:
    hit = gate.match_terms("see the Planted name", ["planted"])
    assert [m.rule for m in hit] == [gate.RULE_TERM]
    assert "planted" not in hit[0].shown.lower()
    assert not gate.match_terms("implanted", ["planted"])
    assert gate.match_terms("検 証 用 名", ["検証用名"]), (
        "OCR splits CJK text at random"
    )


def test_a_finding_never_shows_the_whole_value() -> None:
    for m in gate.match_text(f"Account {REAL_LOOKING_ACCOUNT} {REAL_LOOKING_FSX_ID}"):
        assert REAL_LOOKING_ACCOUNT not in m.shown
        assert REAL_LOOKING_FSX_ID not in m.shown


def test_terms_file_ignores_comments_and_blank_lines(tmp_path: Path) -> None:
    f = tmp_path / "t.local"
    f.write_text("# note\n\nalpha\n  beta  \n", encoding="utf-8")
    assert gate.load_terms(f) == ["alpha", "beta"]
    assert gate.load_terms(tmp_path / "absent") == []


def test_svg_reads_text_nodes_not_attribute_ids(tmp_path: Path) -> None:
    svg = tmp_path / "a.svg"
    svg.write_text(
        f'<svg><g id="{REAL_LOOKING_FSX_ID}"><text>Gateway 10.20.30.40</text></g></svg>',
        encoding="utf-8",
    )
    text = gate.svg_text(svg)
    assert "10.20.30.40" in text
    assert REAL_LOOKING_FSX_ID not in text


# --- allowlist -----------------------------------------------------------------------------------


def _finding(path: str = "docs/a.png", rule: str = gate.RULE_IP) -> gate.Finding:
    return gate.Finding(path, rule, "x", "native")


def test_allowlist_is_narrow_by_file_and_rule(tmp_path: Path) -> None:
    allow = [
        {
            "path": "docs/a.png",
            "rule": gate.RULE_IP,
            "reason": "a documented example address",
        }
    ]
    kept, stale = gate.apply_allowlist(
        [_finding(), _finding(rule=gate.RULE_ACCOUNT), _finding(path="docs/b.png")],
        allow,
    )
    assert {(f.path, f.rule) for f in kept} == {
        ("docs/a.png", gate.RULE_ACCOUNT),
        ("docs/b.png", gate.RULE_IP),
    }
    assert not stale


def test_a_stale_allowlist_entry_is_reported() -> None:
    allow = [
        {
            "path": "docs/gone.png",
            "rule": gate.RULE_IP,
            "reason": "a documented example address",
        }
    ]
    _, stale = gate.apply_allowlist([], allow)
    assert stale == allow


@pytest.mark.parametrize(
    "entry",
    [
        {"path": "p", "rule": gate.RULE_IP, "reason": "too short"},
        {"path": "p", "rule": "no-such-rule", "reason": "a reason that is long enough"},
        {"path": "p", "rule": gate.RULE_IP},
    ],
)
def test_a_malformed_allowlist_entry_is_refused(tmp_path: Path, entry: dict) -> None:
    f = tmp_path / "allow.json"
    f.write_text(json.dumps([entry]), encoding="utf-8")
    with pytest.raises(gate.ToolError):
        gate.load_allowlist(f)


def test_the_committed_allowlist_parses() -> None:
    gate.load_allowlist(gate.ALLOWLIST_PATH)


# --- missing tools fail, they do not skip --------------------------------------------------------


def test_missing_tesseract_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate.shutil, "which", lambda name: None)
    with pytest.raises(gate.ToolError, match="tesseract is not installed"):
        gate.check_environment()
    assert gate.main(["--all"]) == gate.EXIT_ERROR


def test_missing_language_data_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    real_run = subprocess.run

    def fake(cmd, *a, **kw):
        if cmd[:2] == ["tesseract", "--list-langs"]:
            return subprocess.CompletedProcess(
                cmd, 0, "List of available languages:\neng\n", ""
            )
        return real_run(cmd, *a, **kw)

    monkeypatch.setattr(gate.subprocess, "run", fake)
    with pytest.raises(gate.ToolError, match="jpn"):
        gate.check_environment()


def test_no_upscaler_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "_pillow", lambda: None)
    monkeypatch.setattr(gate.shutil, "which", lambda name: None)
    with pytest.raises(gate.ToolError, match="2x copy"):
        gate.upscaler()


# --- selection of files --------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.com",
            *args,
        ],
        check=True,
        capture_output=True,
    )


def test_selection_covers_committed_staged_and_untracked_changes(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "r"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "old.png").write_bytes(b"x")
    (repo / "docs" / "note.md").write_text("n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "switch", "-q", "-c", "topic")
    (repo / "docs" / "new.PNG").write_bytes(b"x")
    _git(repo, "add", "docs/new.PNG")
    _git(repo, "commit", "-q", "-m", "add")
    (repo / "docs" / "staged.jpg").write_bytes(b"x")
    _git(repo, "add", "docs/staged.jpg")
    (repo / "docs" / "untracked.webp").write_bytes(b"x")
    (repo / "docs" / "d.svg").write_text("<svg/>", encoding="utf-8")
    (repo / "outside.png").write_bytes(b"x")

    assert gate.select(repo, False, "main") == [
        "docs/d.svg",
        "docs/new.PNG",
        "docs/staged.jpg",
        "docs/untracked.webp",
    ]
    assert "docs/old.png" in gate.select(repo, True, None)


def test_selection_without_a_merge_base_is_an_error(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "other")
    (repo / "f").write_text("x", encoding="utf-8")
    _git(repo, "add", "f")
    _git(repo, "commit", "-q", "-m", "c")
    with pytest.raises(gate.ToolError, match="no merge base"):
        gate.select(repo, False, None)


def _pr_repo(tmp_path: Path) -> Path:
    """A repository shaped like a pull request checkout: `main` is the base, `topic` the head."""
    repo = tmp_path / "pr"
    (repo / "docs" / "_assets" / "images").mkdir(parents=True)
    for name in ("keep.png", "modify.png", "rename-me.png", "delete-me.png"):
        (repo / "docs" / "_assets" / "images" / name).write_bytes(b"old")
    (repo / "docs" / "note.md").write_text("n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "switch", "-q", "-c", "topic")
    return repo


def test_base_selection_is_added_modified_and_renamed_images_only(
    tmp_path: Path,
) -> None:
    repo = _pr_repo(tmp_path)
    img = repo / "docs" / "_assets" / "images"
    (img / "added.png").write_bytes(b"new")
    (img / "modify.png").write_bytes(b"changed")
    _git(
        repo,
        "mv",
        "docs/_assets/images/rename-me.png",
        "docs/_assets/images/renamed.png",
    )
    _git(repo, "rm", "-q", "docs/_assets/images/delete-me.png")
    (repo / "docs" / "note.md").write_text("changed", encoding="utf-8")
    (repo / "docs" / "doc.pdf").write_bytes(b"x")
    (repo / "elsewhere.png").write_bytes(b"x")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pr")
    assert gate.select(repo, False, "main") == [
        "docs/_assets/images/added.png",
        "docs/_assets/images/modify.png",
        "docs/_assets/images/renamed.png",
    ]
    # The full scan is unchanged by the diff: it still lists the untouched image and not the deleted.
    everything = gate.select(repo, True, None)
    assert "docs/_assets/images/keep.png" in everything
    assert "docs/_assets/images/delete-me.png" not in everything


def test_base_selection_ignores_a_change_that_is_not_an_image(tmp_path: Path) -> None:
    repo = _pr_repo(tmp_path)
    (repo / "docs" / "note.md").write_text("changed", encoding="utf-8")
    _git(repo, "rm", "-q", "docs/_assets/images/delete-me.png")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pr")
    assert gate.select(repo, False, "main") == []


def test_base_selection_with_an_unknown_base_is_an_error(tmp_path: Path) -> None:
    repo = _pr_repo(tmp_path)
    with pytest.raises(gate.ToolError, match="no merge base"):
        gate.select(repo, False, "origin/does-not-exist")


def test_no_changed_images_passes_quickly_and_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    repo = _pr_repo(tmp_path)
    (repo / "docs" / "note.md").write_text("changed", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pr")
    monkeypatch.setattr(gate, "check_environment", lambda: "pillow")
    monkeypatch.setattr(
        gate, "scan", lambda *a, **k: (_ for _ in ()).throw(AssertionError("scanned"))
    )
    assert gate.main(["--base", "main", "--root", str(repo)]) == gate.EXIT_OK
    out = capsys.readouterr().out
    assert "no changed images" in out
    assert "base=main" in out


def test_no_changed_images_still_fails_when_the_tools_are_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _pr_repo(tmp_path)
    monkeypatch.setattr(gate.shutil, "which", lambda name: None)
    assert gate.main(["--base", "main", "--root", str(repo)]) == gate.EXIT_ERROR


def test_a_pull_request_that_adds_a_leaking_image_fails_and_a_clean_one_passes(
    tmp_path: Path, backend: str
) -> None:
    repo = _pr_repo(tmp_path)
    added = repo / "docs" / "_assets" / "images" / "shot.png"
    added.write_bytes((FIXTURES / "leaky.png").read_bytes())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pr adds a leaking screenshot")
    script = str(ROOT / "scripts" / "check_image_leaks.py")
    cmd = ["python3", script, "--base", "main", "--root", str(repo)]
    out = subprocess.run(cmd, capture_output=True, text=True)
    assert out.returncode == gate.EXIT_FINDINGS, out.stdout + out.stderr
    assert "FINDING docs/_assets/images/shot.png" in out.stdout
    assert "1 file(s) scanned" in out.stdout
    # The leak is in the diff only: the same command without the PR's commit reads nothing.
    added.write_bytes((FIXTURES / "clean.png").read_bytes())
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "replace it with a masked one")
    out = subprocess.run(cmd, capture_output=True, text=True)
    assert out.returncode == gate.EXIT_OK, out.stdout + out.stderr


# --- the OCR path, on real pixels ----------------------------------------------------------------


@pytest.fixture(scope="module")
def backend() -> str:
    return gate.check_environment()  # raises, so a missing tool fails the test


def test_the_planted_image_fails_and_the_placeholder_image_passes(backend: str) -> None:
    bad, _ = gate.scan_file(FIXTURES / "leaky.png", "leaky.png", backend, [], 0)
    good, _ = gate.scan_file(FIXTURES / "clean.png", "clean.png", backend, [], 0)
    assert gate.SELFTEST_EXPECT <= {f.rule for f in bad}
    assert not good


def test_a_deny_list_term_in_the_pixels_is_found(backend: str) -> None:
    found, _ = gate.scan_file(
        FIXTURES / "clean.png", "clean.png", backend, ["capacity"], 0
    )
    assert [f.rule for f in found] == [gate.RULE_TERM]


def test_low_ocr_yield_is_a_warning_not_a_failure(backend: str, tmp_path: Path) -> None:
    found, low = gate.scan_file(
        FIXTURES / "clean.png", "clean.png", backend, [], 10_000
    )
    assert low == "clean.png"
    assert not found


def test_the_command_line_exits_one_on_a_finding_and_zero_when_clean(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "r"
    (repo / "docs").mkdir(parents=True)
    leaky = repo / "docs" / "leaky.png"
    leaky.write_bytes((FIXTURES / "leaky.png").read_bytes())
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    out = subprocess.run(
        [
            "python3",
            str(ROOT / "scripts" / "check_image_leaks.py"),
            "--all",
            "--root",
            str(repo),
        ],
        capture_output=True,
        text=True,
    )
    assert out.returncode == gate.EXIT_FINDINGS, out.stdout + out.stderr
    assert re.search(r"FINDING docs/leaky\.png: aws-resource-id", out.stdout)
    assert REAL_LOOKING_ACCOUNT not in out.stdout

    leaky.write_bytes((FIXTURES / "clean.png").read_bytes())
    out = subprocess.run(
        [
            "python3",
            str(ROOT / "scripts" / "check_image_leaks.py"),
            "--all",
            "--root",
            str(repo),
        ],
        capture_output=True,
        text=True,
    )
    assert out.returncode == gate.EXIT_OK, out.stdout + out.stderr


def test_selftest_passes_on_the_committed_fixtures() -> None:
    out = subprocess.run(
        ["python3", str(ROOT / "scripts" / "check_image_leaks.py"), "--selftest"],
        capture_output=True,
        text=True,
    )
    assert out.returncode == gate.EXIT_OK, out.stdout + out.stderr


# --- wiring --------------------------------------------------------------------------------------


def test_ci_installs_the_ocr_tools_before_it_runs_the_gate() -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for needed in ("tesseract-ocr-jpn", "imagemagick"):
        assert needed in ci, needed
    install = ci.index("tesseract-ocr-jpn")
    assert install < ci.index("check_image_leaks.py --selftest")
    assert install < ci.index("scripts/run_tests.py"), "the tests need tesseract too"


def test_ci_scans_only_the_diff_on_pull_requests_and_everything_otherwise() -> None:
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "fetch-depth: 0" in ci, "a shallow checkout has no merge base"
    assert '--base "origin/$BASE_REF"' in ci
    assert "--all" in ci
    assert "github.event.pull_request.base.ref }}" in ci


def test_the_weekly_full_scan_reads_everything() -> None:
    wf = (ROOT / ".github" / "workflows" / "image-leak-full-scan.yml").read_text(
        encoding="utf-8"
    )
    assert "schedule:" in wf and "workflow_dispatch:" in wf
    assert "check_image_leaks.py --selftest" in wf
    assert "check_image_leaks.py --all" in wf


def test_the_local_terms_file_is_gitignored() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "scripts/image-leak-terms.local" in ignored
