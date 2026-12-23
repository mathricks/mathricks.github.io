import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("localization", ROOT / "_scripts/validate-localization.py")
localization = importlib.util.module_from_spec(spec)
spec.loader.exec_module(localization)


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="mathricks-localization-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / "source"
        self.site = Path(temporary.name) / "site"
        shutil.copytree(ROOT / "_data", self.root / "_data")
        registry = json.loads((self.root / "_data/localized-pages.json").read_text())
        for group in registry["pages"]:
            for path in [*group["locales"].values(), *group["aliases"]]:
                target = localization.page_file(self.root, path)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(localization.page_file(ROOT, path), target)
        for item in json.loads((self.root / "_data/navigation.json").read_text()):
            target = localization.page_file(self.root, item["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text('<html lang="en"><body>Fixture</body></html>')
        shutil.copyfile(ROOT / "sitemap.xml", self.root / "sitemap.xml")
        shutil.copytree(self.root, self.site, ignore=shutil.ignore_patterns("_data"))

    def change_json(self, path, mutate):
        target = self.root / path
        data = json.loads(target.read_text())
        mutate(data)
        target.write_text(json.dumps(data))

    def assert_invalid(self, message):
        with self.assertRaisesRegex(localization.ValidationError, message):
            localization.validate(self.root, self.site)

    def test_existing_pages_and_built_site_are_valid(self):
        self.assertEqual(localization.validate(self.root, self.site), 6)

    def test_unknown_language(self):
        self.change_json("_data/localized-pages.json", lambda d: d["languages"].append("fr"))
        self.assert_invalid("en/de")

    def test_duplicate_canonical_path(self):
        def duplicate(data):
            data["pages"][1]["locales"]["en"] = data["pages"][0]["locales"]["en"]
        self.change_json("_data/localized-pages.json", duplicate)
        self.assert_invalid("Duplicate page path")

    def test_alias_cannot_shadow_a_canonical(self):
        self.change_json("_data/localized-pages.json", lambda d: d["pages"][0]["aliases"].update(
            {"/zweitwohnung/": "/zweitwohnung/en/"}))
        self.assert_invalid("Duplicate page path")

    def test_unpublished_translation(self):
        self.change_json("_data/localized-pages.json", lambda d: d["pages"][0]["locales"].update(
            {"en": "/unpublished/"}))
        self.assert_invalid("Unpublished page")

    def test_unsafe_path(self):
        self.change_json("_data/localized-pages.json", lambda d: d["pages"][0]["locales"].update(
            {"en": "/../outside/"}))
        self.assert_invalid("Unsafe page path")

    def test_missing_string(self):
        self.change_json("_data/i18n/de.json", lambda d: d["theme"].update({"toggle": ""}))
        self.assert_invalid("Missing or non-string translation")

    def test_dictionary_keys_must_match(self):
        self.change_json("_data/i18n/de.json", lambda d: d["footer"].update({"extra": "Zusatz"}))
        self.assert_invalid("Dictionary key mismatch")

    def test_duplicate_json_key(self):
        target = self.root / "_data/i18n/de.json"
        target.write_text('{"navigation": {}, "navigation": {}}')
        self.assert_invalid("Duplicate JSON key")

    def test_missing_navigation_translation(self):
        self.change_json("_data/i18n/de.json", lambda d: d["navigation"]["items"].pop("studio"))
        self.assert_invalid("Dictionary key mismatch")

    def test_wrong_built_language(self):
        page = self.site / "zweitwohnung/index.html"
        page.write_text(page.read_text().replace('<html lang="de">', '<html lang="en">'))
        self.assert_invalid("Incorrect html lang")

    def test_wrong_built_canonical(self):
        page = self.site / "zweitwohnung/index.html"
        page.write_text(page.read_text().replace('rel="canonical"', 'rel="not-canonical"'))
        self.assert_invalid("canonical")

    def test_wrong_language_switch(self):
        page = self.site / "zweitwohnung/index.html"
        page.write_text(page.read_text().replace('href="en/?lang=en"', 'href="/?lang=en"'))
        self.assert_invalid("language switch target")

    def test_wrong_sitemap_alternate(self):
        sitemap = self.site / "sitemap.xml"
        sitemap.write_text(sitemap.read_text().replace('hreflang="en"', 'hreflang="fr"', 1))
        self.assert_invalid("sitemap alternates")

    def test_broken_legacy_redirect(self):
        page = self.site / "zweitwohnung/changelog/en/index.html"
        page.write_text(page.read_text().replace('0; url=/zweitwohnung/en/changelog/', '0; url=/'))
        self.assert_invalid("alias redirect")

    def test_unexpanded_liquid(self):
        page = self.site / "zweitwohnung/index.html"
        page.write_text(page.read_text() + "{% include missing.html %}")
        self.assert_invalid("Unexpanded Liquid")

    def test_build_must_not_publish_internal_files(self):
        (self.site / "_scripts").mkdir()
        self.assert_invalid("Internal files were published")

    def test_shared_header_active_item(self):
        source = self.root / "support/index.html"
        source.write_text('{% include site-header.html current="support" %}')
        items = json.loads((self.root / "_data/navigation.json").read_text())
        labels = json.loads((self.root / "_data/i18n/en.json").read_text())["navigation"]["items"]
        links = ''.join(f'<a href="{item["path"]}"' +
                        (' aria-current="page"' if item["id"] == "support" else '') +
                        f'>{labels[item["id"]]}</a>' for item in items)
        page = self.site / "support/index.html"
        html = '<html lang="en"><nav class="nav-actions" aria-label="Primary">' + links + \
               '</nav><button id="themeToggle"></button></html>'
        page.write_text(html)
        self.assertEqual(localization.validate(self.root, self.site), 6)
        page.write_text(html.replace(' aria-current="page"', ''))
        self.assert_invalid("Incorrect primary navigation item support")


if __name__ == "__main__":
    unittest.main()
