"""Güvenlik regresyon testleri.

Kaynak siteler bizim denetimimizde değil: onlardan gelen metin yayınladığımız ICS ve HTML çıktısını
bozamamalı. İş akışı da en az yetkiyle ve değiştirilemez (sabitlenmiş) eylemlerle çalışmalı.
"""

import base64
import hashlib
import re
import time
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

import yaml
from helpers import BESIKTAS
from icalendar import Calendar

from club_calendar.club import load_club
from club_calendar.ics import escape_text, render_calendar
from club_calendar.models import FOOTBALL, TURKEY_TZ, Match
from club_calendar.names import display_name
from club_calendar.site import SCRIPT, STALE_AFTER_HOURS, content_security_policy, page_style, render_index

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS_DIR = ROOT / ".github" / "workflows"
WORKFLOW = WORKFLOWS_DIR / "update-calendar.yml"  # takvimleri üretip yayınlayan iş akışı
CI_WORKFLOW = WORKFLOWS_DIR / "ci.yml"  # pull request / dal gönderimi denetimi
GROUP_PREVIEW = WORKFLOWS_DIR / "compare-shared-calendars.yml"
IS_CANONICAL = load_club(ROOT / "club.toml").key == "besiktas"
ALL_WORKFLOWS = (WORKFLOW, CI_WORKFLOW, GROUP_PREVIEW) if IS_CANONICAL else (WORKFLOW, CI_WORKFLOW)
STAMP = datetime(2026, 9, 20, 12, 0, tzinfo=UTC)
NOW = datetime(2026, 9, 20, 15, 0, tzinfo=TURKEY_TZ)
CONTENT_SECURITY_POLICY = content_security_policy(page_style(BESIKTAS))

ICS_PAYLOAD = "Evil\r\nATTENDEE:mailto:evil@example.com\r\nX-INJECT:1\nEND:VEVENT\nBEGIN:VEVENT"
HTML_PAYLOAD = "<img src=x onerror=alert(1)><script>alert(2)</script>"


def match_with(text: str) -> Match:
    return Match(
        source="tff",
        source_id="1",
        sport=FOOTBALL,
        competition=text,
        round_label=text,
        start=datetime(2026, 10, 11, 19, 0, tzinfo=TURKEY_TZ),
        home=text,
        away=text,
        venue=text,
        broadcast=text,
        result=text,
    )


# --- ICS ---------------------------------------------------------------------------------------


def test_source_text_cannot_inject_ics_properties_or_events():
    text = render_calendar([match_with(ICS_PAYLOAD)], "Test", "", BESIKTAS, stamp=STAMP)
    lines = text.replace("\r\n ", "").split("\r\n")  # katlanmış satırları birleştir

    assert sum(line == "BEGIN:VEVENT" for line in lines) == 1
    assert sum(line == "END:VEVENT" for line in lines) == 1
    assert not any(line.startswith(("ATTENDEE", "X-INJECT")) for line in lines)

    calendar = Calendar.from_ical(text.encode("utf-8"))
    (event,) = [c for c in calendar.walk() if c.name == "VEVENT"]
    assert "ATTENDEE" not in event and "X-INJECT" not in event


def test_calendar_level_text_is_escaped_too():
    text = render_calendar([], "Ad\r\nX-INJECT:1", "Açıklama\r\nX-INJECT:2", BESIKTAS, stamp=STAMP)
    assert not any(line.startswith("X-INJECT") for line in text.replace("\r\n ", "").split("\r\n"))


def test_control_characters_are_removed_but_tab_is_kept():
    assert escape_text("a\x00b\x07c\x1bd\x7fe\tf") == "abcde\tf"


def test_output_never_contains_bare_control_characters():
    text = render_calendar([match_with("x\x00y\x07z\x1b")], "Test", "", BESIKTAS, stamp=STAMP)
    assert not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text)


# --- Web sayfası --------------------------------------------------------------------------------


class _TagCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.attributes = []
        self.elements = []  # (etiket, {öznitelik: değer})

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes += [name for name, _ in attrs]
        self.elements.append((tag, dict(attrs)))


def _parse(html: str) -> _TagCollector:
    collector = _TagCollector()
    collector.feed(html)
    return collector


def test_page_escapes_every_dynamic_field():
    page = render_index([match_with(HTML_PAYLOAD)], NOW, BESIKTAS)
    parsed = _parse(page)
    assert parsed.tags.count("img") == 1  # yalnızca bağış QR'ı; kaynak verisinden gelen bir <img> yok
    assert parsed.tags.count("script") == 1  # yalnızca kendi betiğimiz
    assert "&lt;img src=x onerror=alert(1)&gt;" in page


def test_page_has_no_inline_event_handlers_or_external_resources():
    page = render_index([match_with("Rakip")], NOW, BESIKTAS)
    parsed = _parse(page)
    assert not [a for a in parsed.attributes if a.startswith("on")]
    assert not {"iframe", "object", "embed", "form", "input"} & set(parsed.tags)
    (image,) = [attrs for tag, attrs in parsed.elements if tag == "img"]
    assert "://" not in image["src"] and not image["src"].startswith("//")  # yalnızca aynı siteden
    assert "<script src" not in page
    assert 'rel="stylesheet"' not in page


def test_csp_allows_exactly_the_inline_script_and_style_that_the_page_contains():
    page = render_index([match_with("Rakip")], NOW, BESIKTAS)

    def source_hash(tag: str) -> str:
        (content,) = re.findall(rf"<{tag}>(.*?)</{tag}>", page, re.DOTALL)
        digest = hashlib.sha256(content.encode("utf-8")).digest()
        return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"

    assert f'content="{CONTENT_SECURITY_POLICY}"' in page
    assert f"script-src {source_hash('script')}" in CONTENT_SECURITY_POLICY
    assert f"style-src {source_hash('style')}" in CONTENT_SECURITY_POLICY


def test_csp_is_restrictive():
    assert CONTENT_SECURITY_POLICY.startswith("default-src 'none'")
    assert "unsafe-inline" not in CONTENT_SECURITY_POLICY
    assert "unsafe-eval" not in CONTENT_SECURITY_POLICY
    assert "base-uri 'none'" in CONTENT_SECURITY_POLICY
    assert "form-action 'none'" in CONTENT_SECURITY_POLICY
    assert "connect-src 'self'" in CONTENT_SECURITY_POLICY  # yalnızca last_check.txt ve stats
    assert "img-src 'self' data:" in CONTENT_SECURITY_POLICY  # yalnızca aynı siteden görsel (bağış QR'ı)


def test_page_warns_when_the_last_check_is_stale():
    page = render_index([match_with("Rakip")], NOW, BESIKTAS)
    assert 'id="stale"' in page and 'role="alert"' in page
    assert f"hours > {STALE_AFTER_HOURS}" in SCRIPT
    assert "textContent" in SCRIPT and "innerHTML" not in SCRIPT


def test_external_link_cannot_leak_the_opener_or_referrer():
    page = render_index([match_with("Rakip")], NOW, BESIKTAS)
    assert 'rel="noopener noreferrer"' in page
    assert '<meta name="referrer" content="no-referrer">' in page


def test_every_link_that_opens_another_tab_carries_noopener_noreferrer():
    parsed = _parse(render_index([match_with("Rakip")], NOW, BESIKTAS))
    new_tab_links = [attrs for tag, attrs in parsed.elements if tag == "a" and "target" in attrs]
    assert new_tab_links, "Google Takvim düğmeleri yeni sekmede açılmalı"
    assert all(attrs["target"] == "_blank" and attrs["rel"] == "noopener noreferrer" for attrs in new_tab_links)


def test_subscription_links_are_built_only_from_our_own_file_names():
    """Betik `data-feed`/`data-google` değerini adrese ekler; bu değerler yalnızca düz dosya adı olabilir."""
    parsed = _parse(render_index([match_with("Rakip")], NOW, BESIKTAS))
    names = ("data-feed", "data-google", "data-outlook", "data-copy", "data-url")
    values = [attrs[name] for _, attrs in parsed.elements for name in names if name in attrs]
    assert len(values) == 21  # 3 akış x (2 ana düğme, Google, Apple, Outlook, kopyala, adres kutusu)
    assert all(re.fullmatch(r"[a-z0-9]+-[a-z]+\.ics", value) for value in values)


def test_script_only_adds_a_fixed_https_prefix_and_never_evaluates_text():
    assert "'https://calendar.google.com/calendar/r?cid=webcal://' + url.host + url.pathname" in SCRIPT
    assert "'https://outlook.live.com/calendar/0/addfromweb?url=' + encodeURIComponent(url.href)" in SCRIPT
    for forbidden in ("eval(", "Function(", "document.write", "innerHTML", "insertAdjacentHTML", "setAttribute('on"):
        assert forbidden not in SCRIPT


# --- Girdi dayanıklılığı -----------------------------------------------------------------------


def test_name_normalisation_stays_fast_on_pathological_input():
    nasty = [
        "A. " * 60000 + "A.Ş.",
        " " * 200000 + "X",
        "A." * 100000,
        "Ş" * 300000,
        "-" * 100000 + "'" * 100000,
    ]
    started = time.perf_counter()
    for text in nasty:
        display_name(text)
    assert time.perf_counter() - started < 5


# --- İş akışı politikası ------------------------------------------------------------------------
#
# İki iş akışı var: update-calendar.yml takvimleri üretip yayınlar (yazma yetkisi yalnızca orada ve yalnızca
# gereken işte); ci.yml pull request ve dal gönderimlerinde yalnızca okuma yetkisiyle test eder.


def _load(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _workflow():
    return _load(WORKFLOW)


def _ci():
    return _load(CI_WORKFLOW)


def _triggers(workflow) -> dict:
    return workflow.get("on", workflow.get(True))  # YAML 1.1'de `on:` anahtarı True olarak okunur


def _steps(workflow):
    for job in workflow["jobs"].values():
        yield from job.get("steps", [])


def test_the_expected_workflows_and_no_others_exist():
    assert sorted(p.name for p in WORKFLOWS_DIR.iterdir()) == sorted(p.name for p in ALL_WORKFLOWS)


def test_every_action_is_pinned_to_a_full_commit_sha():
    for path in ALL_WORKFLOWS:
        uses = re.findall(r"^\s*(?:-\s*)?uses:\s*(\S+)", path.read_text(encoding="utf-8"), re.MULTILINE)
        assert uses, f"{path.name}: hiç eylem bulunamadı"
        for reference in uses:
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", reference), f"{path.name}: sabitlenmemiş eylem: {reference}"


def test_checkout_does_not_persist_the_token():
    for path in ALL_WORKFLOWS:
        checkouts = [s for s in _steps(_load(path)) if s.get("uses", "").startswith("actions/checkout@")]
        assert checkouts, path.name
        for checkout in checkouts:
            assert checkout["with"]["persist-credentials"] is False, path.name


def test_token_is_given_only_to_the_trusted_gh_and_git_steps():
    """Proje kodunu ve paket kurulumunu çalıştıran adımlar belirteci hiç görmez; CI belirteci hiç kullanmaz."""
    trusted = {
        WORKFLOW.name: {"Fetch repository stats", "Commit changes"},
        GROUP_PREVIEW.name: {"Fetch repository stats", "Publish shared snapshot"},
    }
    for path in ALL_WORKFLOWS:
        for step in _steps(_load(path)):
            has_token = "github.token" in str(step.get("env", {})) or "GITHUB_TOKEN" in str(step.get("with", {}))
            has_token = has_token or "token" in str(step.get("with", {})).lower()
            assert has_token == (step["name"] in trusted.get(path.name, set())), f"{path.name}: {step['name']}"


def test_token_steps_run_no_project_code():
    for step in _steps(_workflow()):
        if "github.token" in str(step.get("env", {})):
            script = step["run"]
            assert not re.search(r"\b(python|pip|pytest|club-calendar)\b", script), step["name"]


def test_permissions_follow_least_privilege():
    workflow = _workflow()
    assert workflow["permissions"] == {"contents": "read"}
    assert workflow["jobs"]["build"]["permissions"] == {"contents": "read"}  # paket ve proje kodu burada çalışır
    assert workflow["jobs"]["publish"]["permissions"] == {"contents": "write"}  # yalnızca commit/push
    assert workflow["jobs"]["deploy"]["permissions"] == {"pages": "write", "id-token": "write"}
    assert set(workflow["jobs"]) == {"build", "publish", "deploy"}


def test_ci_is_read_only():
    for path in ALL_WORKFLOWS:
        if path == WORKFLOW:
            continue
        workflow = _load(path)
        assert workflow["permissions"] == {"contents": "read"}
        for name, job in workflow["jobs"].items():
            if path == GROUP_PREVIEW and name == "publish-snapshot":
                assert job["permissions"] == {"contents": "write"}
                assert job["needs"] == "compare"
                assert job["if"] == "github.event_name != 'pull_request' && github.ref == 'refs/heads/main'"
                assert not re.search(r"\b(python|pip|pytest|club-calendar)\b", job["steps"][-1]["run"])
                continue
            assert job.get("permissions", {"contents": "read"}) == {"contents": "read"}, name
            assert "environment" not in job, name


def test_workflow_avoids_dangerous_triggers_and_secrets():
    assert set(_triggers(_workflow())) == {"push", "schedule", "workflow_dispatch"}
    assert set(_triggers(_ci())) == {"pull_request", "push"}  # pull_request_target / workflow_run yok
    if IS_CANONICAL:
        assert set(_triggers(_load(GROUP_PREVIEW))) == {"pull_request", "schedule", "workflow_dispatch"}
    for path in ALL_WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        assert "secrets." not in text and "secrets: inherit" not in text, path.name


def test_shell_scripts_do_not_interpolate_github_expressions():
    """`run:` içinde ${{ }} kullanmak şablon enjeksiyonuna yol açar; değerler env ile verilir."""
    for path in ALL_WORKFLOWS:
        for step in _steps(_load(path)):
            assert "${{" not in step.get("run", ""), f"{path.name}: {step['name']}"


def test_data_has_a_nightly_refresh_and_a_morning_backup():
    """Gece taraması ve sabah yedek tetiklemesi günde iki çalışmayla sınırlıdır."""
    workflow = _workflow()
    schedule = _triggers(workflow)["schedule"]
    assert len(schedule) == 3
    recent, full, backup = (entry["cron"].split() for entry in schedule)
    minute = recent[0]
    assert minute.isdigit() and 1 <= int(minute) <= 59
    assert recent == [minute, "21", "*", "*", "1-6"]  # Salı–pazar 00:xx TSİ
    assert full == [minute, "21", "*", "*", "0"]  # Pazartesi 00:xx TSİ
    assert backup == [minute, "5", "*", "*", "*"]  # Her gün 08:xx TSİ
    update = next(step for step in workflow["jobs"]["build"]["steps"] if step["name"] == "Update calendars")
    assert update["env"]["WAIT_FOR_CURRENT_SNAPSHOT"] == "${{ github.event_name == 'schedule' && '1' || '' }}"
    assert "refs/heads/calendar-snapshots" in update["run"]
    assert "python -m scripts.use_calendar_snapshot" in update["run"]


def test_runners_are_pinned_to_a_specific_image():
    for path in ALL_WORKFLOWS:
        for job in _load(path)["jobs"].values():
            assert not job["runs-on"].endswith("-latest"), path.name


def test_ci_runs_tests_lint_and_security_scan_on_supported_pythons():
    job = _ci()["jobs"]["test"]
    versions = job["strategy"]["matrix"]["python-version"]
    assert {"3.11", "3.12", "3.13"} <= set(versions)
    scripts = "\n".join(step.get("run", "") for step in job["steps"])
    assert "python -m pytest" in scripts
    assert "ruff check src tests" in scripts
    assert "bandit -r src" in scripts


def test_dependencies_are_installed_only_from_the_hashed_lock():
    """pip bağımlılık çözmez ve sabitlenmemiş bir paket indiremez: her şey requirements-lock.txt'teki özetlerle gelir."""
    for path in ALL_WORKFLOWS:
        for step in _steps(_load(path)):
            for line in step.get("run", "").splitlines():
                if re.search(r"\bpip install\b", line):
                    assert ("--require-hashes -r requirements-lock.txt" in line) or (
                        "--no-deps" in line and "--no-build-isolation" in line and line.rstrip().endswith("-e .")
                    ), f"{path.name}: {line.strip()}"
        uses = [s for s in _steps(_load(path)) if s.get("uses", "").startswith("actions/setup-python@")]
        assert all(s["with"]["cache-dependency-path"] == "requirements-lock.txt" for s in uses), path.name


def test_calendars_are_validated_before_anything_is_published():
    steps = [step["name"] for step in _workflow()["jobs"]["build"]["steps"]]
    assert steps.index("Validate calendars") == steps.index("Update calendars") + 1
    validate = next(step for step in _workflow()["jobs"]["build"]["steps"] if step["name"] == "Validate calendars")
    assert "scripts/validate_calendars.py docs --previous" in validate["run"]
    assert "--require-icalendar" in validate["run"]
    assert 'git show "HEAD:$path"' in validate["run"]


def test_ci_drift_check_compares_with_the_canonical_repository_anonymously():
    job = _ci()["jobs"]["drift"]
    (step,) = [s for s in job["steps"] if "run" in s]
    assert step["env"]["REPOSITORY"] == "${{ github.repository }}"
    assert step["env"]["CANONICAL_REPOSITORY"] == "trkenankement/besiktas-calendar"
    assert 'git clone --quiet --depth 1 "https://github.com/$CANONICAL_REPOSITORY"' in step["run"]
    assert "ls-tree -r HEAD -- src tests scripts" in step["run"]


def test_every_job_has_a_timeout():
    for path in ALL_WORKFLOWS:
        for name, job in _load(path)["jobs"].items():
            assert isinstance(job.get("timeout-minutes"), int), f"{path.name}: {name}"


def test_only_the_trusted_publish_job_can_write_and_it_installs_and_runs_nothing():
    """Yazma yetkili iş paket kurmaz, proje kodu çalıştırmaz; yalnızca yapıtı denetler, commit atar ve yükler."""
    jobs = _workflow()["jobs"]
    publish = jobs["publish"]
    allowed_actions = ("actions/checkout@", "actions/download-artifact@", "actions/upload-pages-artifact@")
    for step in publish["steps"]:
        if "uses" in step:
            assert step["uses"].startswith(allowed_actions), step["uses"]
        script = step.get("run", "")
        assert not re.search(r"\b(python3?|pip3?|pytest|club-calendar|npm|npx|node|make|bash\s+\S+\.sh)\b", script), step["name"]
    names = [step["name"] for step in publish["steps"]]
    assert names == ["Checkout", "Download site files", "Check site files", "Commit changes", "Upload site"]
    for name, job in jobs.items():
        if name != "build":
            assert job["if"] == "github.ref == 'refs/heads/main'", name
    assert (publish["needs"], jobs["deploy"]["needs"]) == ("build", "publish")


def test_site_files_travel_from_build_to_publish_as_an_artifact():
    jobs = _workflow()["jobs"]
    (upload,) = [s for s in jobs["build"]["steps"] if s.get("uses", "").startswith("actions/upload-artifact@")]
    (download,) = [s for s in jobs["publish"]["steps"] if s.get("uses", "").startswith("actions/download-artifact@")]
    assert upload["with"]["name"] == download["with"]["name"] == "site"
    assert upload["with"]["path"] == "docs"
    build_names = [step["name"] for step in jobs["build"]["steps"]]
    assert build_names.index("Validate calendars") < build_names.index("Upload site files") == len(build_names) - 1


def test_publish_checks_the_artifact_before_committing():
    (check,) = [s for s in _workflow()["jobs"]["publish"]["steps"] if s["name"] == "Check site files"]
    script = check["run"]
    for allowed in ("*.ics", "index.html", "stats.json", "og.png"):
        assert allowed in script
    assert 'cmp -s "$file" "docs/$name"' in script  # diğer her dosya değişmemiş olmalı
    assert "src/club_calendar/donate.py" in script and "USDT_ADDRESS" in script
    assert script.rstrip().splitlines()[-2].strip() == 'cp -R "$SITE"/. docs/'


def test_publish_uses_the_system_git_without_repository_hooks():
    (commit,) = [s for s in _workflow()["jobs"]["publish"]["steps"] if s["name"] == "Commit changes"]
    lines = [line.strip() for line in commit["run"].splitlines() if line.strip() and not line.strip().startswith("#")]
    assert lines[:2] == ["set -euo pipefail", 'git() { /usr/bin/git -c core.hooksPath=/dev/null "$@"; }']
    assert "command git" not in commit["run"] and "\\git" not in commit["run"]


def test_checkouts_are_shallow_and_concurrency_is_serialised():
    workflow = _workflow()
    for name, job in workflow["jobs"].items():
        for step in job["steps"]:
            if step.get("uses", "").startswith("actions/checkout@"):
                assert step["with"]["fetch-depth"] == 1, name
    assert workflow["concurrency"] == {"group": "update-calendar", "cancel-in-progress": False}


def test_dependency_updates_wait_out_a_cooldown():
    # Yeni yayımlanan sürümler (ele geçirilmiş paketler çoğunlukla ilk günlerde fark edilir) hemen önerilmez.
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8"))
    updates = config["updates"]
    assert {u["package-ecosystem"] for u in updates} == {"pip", "github-actions"}
    for update in updates:
        assert update["cooldown"]["default-days"] >= 5, update["package-ecosystem"]
