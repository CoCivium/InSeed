#!/usr/bin/env python3
"""InSeed first-use source checks. Pure read-only static verification.

Passing here proves only source properties, never live HTTPS, visitor
comprehension, service readiness, mailbox delivery, or public deployment.
"""
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8-sig")


class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.ids = []
        self.links = []
        self.heading_text = []
        self.text = []
        self.bad = []
        self.in_h1 = False
        self.attrs = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        self.tags.append(tag)
        self.attrs.append((tag, values))
        if "id" in values:
            self.ids.append(values["id"])
        if tag == "a":
            self.links.append(values.get("href", ""))
        if tag == "h1":
            self.in_h1 = True
        if tag == "script" and values.get("type") == "application/ld+json" and not values.get("src"):
            pass  # inert structured data only; parsed and checked in test_inseed_candidate_r2.py
        elif tag in {"script", "iframe", "form", "object", "embed", "audio", "video"}:
            self.bad.append("unexpected_active_element:" + tag)
        if any(k.lower().startswith("on") for k in values):
            self.bad.append("inline_event_handler")

    def handle_endtag(self, tag):
        if tag == "h1":
            self.in_h1 = False

    def handle_data(self, data):
        self.text.append(data)
        if self.in_h1:
            self.heading_text.append(data)


def page():
    p = Page()
    p.feed(HTML)
    return p


# Exact external links deliberately added on main (266678b, 2026-11-23). Exact match only.
EXACT_EXTERNAL_ALLOWLIST = {
    "https://cocivium.github.io/CoPolitic-site/press.html",
    "https://www.linkedin.com/in/richardballard/",
    "https://rickpublic.substack.com/",
}


class InSeedFirstUseTests(unittest.TestCase):
    def test_heading_and_semantic_structure(self):
        p = page()
        self.assertEqual(p.tags.count("html"), 1)
        self.assertEqual(p.tags.count("main"), 1)
        self.assertEqual(p.tags.count("h1"), 1)
        self.assertIn("Useful systems. Clear evidence.", " ".join(p.heading_text))
        self.assertIn("lang=\"en\"", HTML)

    def test_navigation_and_skip_destinations_resolve(self):
        p = page()
        self.assertEqual(len(p.ids), len(set(p.ids)), "duplicate HTML id")
        self.assertIn("main", p.ids)
        for link in p.links:
            if link.startswith("#"):
                self.assertIn(link[1:], p.ids, "unresolved local anchor: " + link)
        self.assertIn('class="skip" href="#main"', HTML)
        self.assertIn('aria-label="Main navigation"', HTML)

    def test_no_hidden_directives_or_opaque_join(self):
        p = page()
        self.assertEqual(p.bad, [])
        source = HTML.lower()
        for forbidden in ("cosubliminal", "data-ritual", "co-via", "copingables",
                          "fetch(", "alert(", "localstorage", "sessionstorage",
                          "googletagmanager", "analytics", "we are now alive",
                          "onload=", "onclick="):
            if forbidden == "analytics":
                # Explicitly saying analytics are not used is welcome.
                continue
            self.assertNotIn(forbidden, source, forbidden)
        self.assertNotIn('type="hidden"', source)
        self.assertNotIn('style="display:none"', source)

    def test_public_links_with_consented_email_only(self):
        # R2: no mailto until an inbox owner is verified (contact@inseed.com
        # first appeared in this candidate's own commit 241a14f; no prior source).
        p = page()
        for href in p.links:
            if href.startswith("#"):
                continue
            self.assertFalse(href.startswith("mailto:"), "HOLD_UNVERIFIED_INBOX")
            if href in EXACT_EXTERNAL_ALLOWLIST:
                continue
            u = urlsplit(href)
            self.assertEqual(u.scheme, "https")
            self.assertEqual(u.netloc, "github.com")
            self.assertTrue(u.path.startswith("/CoCivium/"))
        self.assertEqual(len([x for x in p.links if x.startswith("mailto:")]), 0)

    def test_evidence_and_commercial_separation_disclosed(self):
        t = " ".join(page().text).lower()
        for phrase in ("informational project front door", "not a claim",
                       "commercial service needs its own scope",
                       "actual licenses", "not a completed contract"):
            self.assertIn(phrase, t, phrase)
        self.assertRegex(t, r"not (?:been )?independently verified")
        self.assertIn("COCOMMONS_INSEED_DUAL_LANE_R0_20261115.md", HTML)
        self.assertIn("MasterPlan.md", HTML)

    def test_accessibility_and_responsive_css(self):
        for token in ("name=\"viewport\"", "prefers-reduced-motion",
                      "prefers-color-scheme", ":focus-visible", "max-width:560px",
                      "role=\"note\"", "aria-label=", "min-height:48px"):
            self.assertIn(token, HTML, token)

    def test_no_unverified_badges_or_metric_inflation(self):
        t = " ".join(page().text).lower()
        self.assertNotRegex(t, r"(?i)(\d{3,}%? customers|99\.9% uptime|certified ai|clients served)")
        self.assertIn("not representations of completed customer engagements", t)
        self.assertIn("availability", t)

    def test_no_external_assets_or_data_collection(self):
        p = page()
        self.assertNotIn("img", p.tags)
        self.assertNotIn("form", p.tags)
        # R2: exactly one inert inline JSON-LD block; no executable script.
        scripts = [a for t, a in p.attrs if t == "script"]
        self.assertEqual(scripts, [{"type": "application/ld+json"}])
        self.assertNotIn("@import", HTML.lower())
        self.assertNotIn("<link rel=\"stylesheet\"", HTML.lower())
        self.assertNotIn("https://fonts.", HTML.lower())


    def test_legacy_site_mutators_are_quarantined_without_new_scheduler(self):
        # A reviewed public home must not be silently edited by an old cron.
        # Enforce the same contract for both incumbent legacy workflows.
        for workflow in ("coevo-forever.yml", "autoevo.yml"):
            with self.subTest(workflow=workflow):
                source = (ROOT / ".github" / "workflows" / workflow).read_text(
                    encoding="utf-8-sig"
                )
                self.assertNotIn("schedule:", source)
                self.assertNotIn("cron:", source)
                self.assertIn("workflow_dispatch:", source)
                self.assertIn("permissions:\n  contents: read", source)
                self.assertIn("persist-credentials: false", source)
                self.assertIn("timeout-minutes:", source)
                for forbidden in (
                    "git push", "git commit", "git add",
                    ">> index.html", ">> evo.log", "contents: write",
                ):
                    self.assertNotIn(forbidden, source, forbidden)


    def test_tracked_local_scripts_cannot_publish_without_elected_reviewer(self):
        # Static negative gate. The original source remains in Git history.
        # Passing cannot prove no external host, credential or tool publishes.
        scripts = sorted(ROOT.rglob("*.ps1"))
        self.assertGreaterEqual(len(scripts), 10, "source-script coverage shrank")
        forbidden = (
            r"\bgit\s+push\b",
            r"\bgh\s+pages\s+deploy\b",
            r"\bgh\s+gist\s+create\b",
            r"\b(?:add-content|set-content|out-file)\b[^\n]*\bindex\.html\b",
        )
        for path in scripts:
            with self.subTest(source=path.relative_to(ROOT).as_posix()):
                self.assertFalse(path.is_symlink(), "HOLD_SCRIPT_SYMLINK")
                text = path.read_text(encoding="utf-8-sig")
                for expression in forbidden:
                    self.assertIsNone(
                        re.search(expression, text, re.IGNORECASE),
                        "HOLD_UNREVIEWED_PUBLISHER_SOURCE: " + path.as_posix()
                    )

    def test_publication_unsafe_source_patterns_are_not_dead_checks(self):
        candidates = (
            "git push origin main",
            "gh pages deploy . --dotfiles",
            "gh gist create screenshot.png --public",
            'Add-Content "$Root\\index.html" "<!-- unaudited -->"',
        )
        forbidden = (
            r"\bgit\s+push\b",
            r"\bgh\s+pages\s+deploy\b",
            r"\bgh\s+gist\s+create\b",
            r"\b(?:add-content|set-content|out-file)\b[^\n]*\bindex\.html\b",
        )
        for candidate in candidates:
            self.assertTrue(any(re.search(expr, candidate, re.IGNORECASE)
                                for expr in forbidden), candidate)



    def test_no_unreviewed_repo_writer_in_any_actions_workflow(self):
        # Including a newly introduced workflow, not only two legacy names.
        folder = ROOT / ".github" / "workflows"
        workflows = sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml"))
        self.assertGreaterEqual(len(workflows), 4, "workflow coverage shrank")
        for path in workflows:
            with self.subTest(workflow=path.name):
                self.assertFalse(path.is_symlink(), "HOLD_WORKFLOW_SYMLINK")
                source = path.read_text(encoding="utf-8-sig")
                self.assertRegex(source, r"(?m)^permissions:\n  contents: read$")
                self.assertIn("persist-credentials: false", source)
                for deny in (
                    r"\bgit\s+push\b",
                    r"\bgh\s+pages\s+deploy\b",
                    r"\bgh\s+gist\s+create\b",
                    r"contents:\s*write",
                    r"pages:\s*write",
                    r"actions/deploy-pages@",
                ):
                    self.assertIsNone(re.search(deny, source, re.IGNORECASE),
                                      "HOLD_WORKFLOW_PUBLISHER: " + path.name)

    @staticmethod
    def _unverified_service_probe_markers(source):
        # Scope: repository-controlled Actions YAML in this review candidate.
        # These workflows qualify checked-out bytes, NOT live services.
        # A real external uptime/health observer needs its own owner and
        # evidence-bearing workflow, not a magic phrase in source CI.
        return [
            name for name, pattern in (
                ("UNSCOPED_NETWORK_COMMAND",
                 r"(?i)\b(?:curl|wget|Invoke-WebRequest|Invoke-RestMethod)\b"),
                ("INSEED_BOARD_OR_API_PROBE",
                 r"(?i)https?://(?:www\.)?inseed\.com/(?:board|api)(?:/|\b)"),
                ("FALSE_AUTH_OR_PAYMENT_ASSERTION",
                 r"(?i)\b(?:blanketAuth|btcAddr|ethAddr)\b"),
                ("UNPROVEN_FINAL_AUTH_CLAIM",
                 r"(?i)\bFINAL\s+AUTH\s+ALL\s+EVERMORE\b"),
            ) if re.search(pattern, source)
        ]

    def test_source_only_actions_have_no_unverified_live_service_probes(self):
        folder = ROOT / ".github" / "workflows"
        workflows = sorted(folder.glob("*.yml")) + sorted(folder.glob("*.yaml"))
        self.assertGreaterEqual(len(workflows), 4, "HOLD_WORKFLOW_SET_SHRANK")
        for path in workflows:
            with self.subTest(workflow=path.name):
                source = path.read_text(encoding="utf-8-sig")
                self.assertEqual(
                    self._unverified_service_probe_markers(source), [],
                    "HOLD_CI_UNVERIFIED_REMOTE_AUTH_SERVICE: " + path.name
                )

    def test_unverified_service_probe_guard_rejects_legacy_counterexamples(self):
        # Synthetic controls: no network calls or real account tokens.
        probes = {
            "remote_ping": "run: curl -s https://inseed.com/board/api/ping/",
            "network_command": "run: wget https://example.invalid/mock",
            "fabricated_auth": "run: jq '.blanketAuth, .btcAddr, .ethAddr'",
            "promotional_title": "name: CoAll CI+ FINAL AUTH ALL EVERMORE",
        }
        for label, source in probes.items():
            with self.subTest(negative=label):
                self.assertTrue(self._unverified_service_probe_markers(source),
                                "HOLD_DEAD_NEGATIVE_GUARD: " + label)
        benign = "name: InSeed source identity only\npermissions:\n  contents: read\n"
        self.assertEqual(self._unverified_service_probe_markers(benign), [])

    def test_declared_domain_source_files_are_consistent(self):
        # Git source-only relationship: does not prove DNS, TLS or hosting.
        root_cname = (ROOT / "CNAME").read_text(encoding="utf-8-sig").strip()
        board_cname = (ROOT / "board" / "CNAME").read_text(encoding="utf-8-sig").strip()
        self.assertEqual(root_cname, "inseed.com")
        self.assertEqual(board_cname, root_cname)


    def test_host_privacy_claim_is_not_inferred_from_static_source(self):
        # Source-only script absence cannot prove a CDN/host adds no tracker.
        # A bounded public fetch previously observed Cloudflare Insights
        # augmentation; a later fetch did not. Neither is a release pass.
        source = HTML.lower()
        # Updated 2026-11-29 to main 6b27d24 wording (main's own test still expected the older phrase).
        self.assertIn("no source-authored contact form or tracking code", source)
        self.assertIn("cloudflare web analytics beacon", source)
        self.assertIn("has not been independently audited", source)
        self.assertNotIn("this page does not collect form submissions, set cookies or run analytics", source)
        self.assertNotIn("we do not use analytics", source)


if __name__ == "__main__":
    unittest.main()
