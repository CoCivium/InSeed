#!/usr/bin/env python3
"""InSeed candidate R2 checks (standard library only, read-only).

Adds to test_inseed_first_use_r0.py:
  * machine-readable data is valid schema.org JSON-LD and states the SAME facts
    as the human-visible page (title, description, language, canonical URL);
  * no unverified payment destination anywhere in the published tree;
  * no unverified inbox is offered;
  * redaction tool is idempotent.
Passing proves source properties only, never live deployment.
"""
import json
import re
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "index.html").read_text(encoding="utf-8-sig")
WALLET_PATTERNS = [
    re.compile(r"\bbc1[a-z0-9]{8,87}\b", re.I),      # any bech32-looking BTC string
    re.compile(r"\b0x[0-9a-f]{40}\b", re.I),          # any EVM address
    re.compile(r"\b[13][a-km-zA-HJ-NP-Z1-9]{25,34}\b"),  # legacy BTC
]
ALLOWED_WALLET_FILES = {"tools/redact_unverified_wallets.py", "tests/test_inseed_candidate_r2.py"}


class Head(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.in_title, self.in_ld = "", False, False
        self.meta, self.links, self.ld, self.html_lang = {}, [], [], None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.html_lang = a.get("lang")
        if tag == "title":
            self.in_title = True
        if tag == "meta" and "name" in a:
            self.meta[a["name"]] = a.get("content", "")
        if tag == "link":
            self.links.append(a)
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_ld = True
            self.ld.append("")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.in_ld = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_ld:
            self.ld[-1] += data


def parsed():
    h = Head()
    h.feed(HTML)
    return h


def graph(h):
    data = json.loads(h.ld[0])
    return {n["@id"]: n for n in data["@graph"]}, data


class MachineReadableSameFacts(unittest.TestCase):
    def test_exactly_one_inline_jsonld_block_with_schema_context(self):
        h = parsed()
        self.assertEqual(len(h.ld), 1)
        _, data = graph(h)
        self.assertEqual(data["@context"], "https://schema.org")
        self.assertNotIn("src=", re.search(r"<script[^>]*ld\+json[^>]*>", HTML).group(0))

    def test_jsonld_matches_visible_facts(self):
        h = parsed()
        g, _ = graph(h)
        page = g["https://inseed.com/#home"]
        self.assertEqual(page["name"], h.title.strip())
        self.assertEqual(page["description"], h.meta["description"])
        self.assertEqual(page["inLanguage"], h.html_lang)
        self.assertEqual(page["creativeWorkStatus"], "Draft")
        canon = [l["href"] for l in h.links if l.get("rel") == "canonical"]
        self.assertEqual(canon, [page["url"]])

    def test_jsonld_has_no_offers_payments_or_people(self):
        blob = parsed().ld[0]
        for word in ("Offer", "price", "PaymentMethod", "Person", "aggregateRating",
                     "review", "email", "telephone", "ritual", "CoVIA"):
            self.assertNotIn(word, blob, word)

    def test_every_hreflang_target_is_canonical_until_translations_exist(self):
        h = parsed()
        alts = [l for l in h.links if l.get("rel") == "alternate" and "hreflang" in l]
        self.assertEqual({l["hreflang"] for l in alts}, {"en", "x-default"})
        self.assertTrue(all(l["href"] == "https://inseed.com/" for l in alts))


class PublishedTreeSafety(unittest.TestCase):
    def tracked_files(self):
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"],
                             capture_output=True, check=True).stdout.split(b"\0")
        return [f.decode() for f in out if f]

    def test_no_cryptocurrency_destination_anywhere_in_published_tree(self):
        hits = []
        for rel in self.tracked_files():
            if rel in ALLOWED_WALLET_FILES:
                continue
            raw = (ROOT / rel).read_bytes()
            for enc in ("utf-8", "utf-16"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    text = ""
            for pat in WALLET_PATTERNS:
                for m in pat.finditer(text):
                    hits.append(f"{rel}: {m.group(0)}")
        self.assertEqual(hits, [], "HOLD_UNVERIFIED_PAYMENT_DESTINATION")

    def test_no_mailto_on_homepage(self):
        self.assertNotIn("mailto:", HTML)

    def test_redaction_tool_is_idempotent(self):
        # Run against a temporary copy so the test never mutates the checkout.
        import shutil, tempfile
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "tree"
            shutil.copytree(ROOT, dst, ignore=shutil.ignore_patterns(".git"))
            r = subprocess.run([sys.executable, "-I", str(dst / "tools" / "redact_unverified_wallets.py"), str(dst)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("changed_files=0", r.stderr)


if __name__ == "__main__":
    unittest.main()
