import importlib.util
from html import escape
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
            for lang, selection in group.get("selection_paths", {}).items():
                target = localization.page_file(self.root, selection)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(localization.page_file(ROOT, selection), target)
        for item in json.loads((self.root / "_data/navigation.json").read_text()):
            target = localization.page_file(self.root, item["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_text('<html lang="en"><body>Fixture</body></html>')
        shutil.copyfile(ROOT / "sitemap.xml", self.root / "sitemap.xml")
        shutil.copytree(self.root, self.site, ignore=shutil.ignore_patterns("_data"))
        # Existing static app pages reference real local assets. Copy the build's
        # relevant source assets, so missing-asset tests exercise file existence.
        for folder in ['css', 'js', 'img', 'zweitwohnung', 'ferienwohnung']:
            shutil.copytree(ROOT / folder, self.site / folder, dirs_exist_ok=True)
        for name in ['favicon.svg', 'favicon.ico']:
            shutil.copyfile(ROOT / name, self.site / name)
        dictionaries = {lang: json.loads((self.root / f"_data/i18n/{lang}.json").read_text()) for lang in ["en", "de"]}
        navigation = json.loads((self.root / "_data/navigation.json").read_text())
        groups = {g["id"]: g for g in registry["pages"]}
        for group in registry["pages"]:
            for lang, selection in group.get("selection_paths", {}).items():
                self.render_fallback(group["id"], lang, selection, group["locales"][lang])
            if group["redirect"] != "manual":
                continue
            for language, path in group["locales"].items():
                fields, _ = localization.pilot_source(localization.page_file(self.root, path))
                url = registry["origin"] + path
                expected = {**group["locales"], "x-default": group["locales"][group["default"]]}
                alternates = ''.join(f'<link rel="alternate" hreflang="{lang}" href="{registry["origin"] + target}">' for lang, target in expected.items())
                meta = {"description": fields["description"], "og:title": fields["title"], "og:description": fields["description"], "og:url": url, "twitter:title": fields["title"], "twitter:description": fields["description"]}
                metadata = ''.join(f'<meta name="{key}" content="{escape(value, quote=True)}">' for key, value in meta.items())
                links = ''
                for item in navigation:
                    dest = groups.get(item.get("page_id"), {}).get("locales", {}).get(language)
                    label = dictionaries[language]["navigation"]["items"][item["id"]]
                    attrs = ''
                    if dest is None and language != item["source_lang"]:
                        attrs += ' hreflang="en"'
                        label += ' (' + dictionaries[language]["language"]["english_only"] + ')'
                    if item["id"] == fields["current"]:
                        attrs += ' aria-current="page"'
                    links += f'<a href="{dest or item["path"]}"{attrs}>{label}</a>'
                mode = group.get("switch_mode", "direct")
                actions = {lang: group["selection_paths"][lang] if mode == "selector"
                           else target + ("?lang=" + lang if mode == "direct" else "")
                           for lang, target in group["locales"].items()}
                switches = ''.join(f'<a class="language-option" href="{actions[lang]}" lang="{lang}" hreflang="{lang}"' + (' aria-current="page"' if lang == language else '') + f'>{lang.upper()}</a>' for lang in group["locales"])
                page = f'<html lang="{language}" data-localization-id="{group["id"]}"><head><title>{escape(fields["title"])}</title><link rel="canonical" href="{url}">{alternates}{metadata}<script id="mathricks-ui-strings" type="application/json">{json.dumps(dictionaries[language])}</script></head><body><nav class="nav-actions" aria-label="Primary">{links}{switches}<button id="themeToggle"></button></nav></body></html>'
                if fields.get("page_data"):
                    data = localization.page_data(self.root, fields, language)
                    page = page.replace('</head>', '<script id="mathricks-page-strings" type="application/json">' +
                                        json.dumps(data["runtime"]) + '</script><script type="application/ld+json">' +
                                        json.dumps(data["structured_data"]) + '</script></head>')
                localization.page_file(self.site, path).write_text(page)

    def render_fallback(self, identity, lang, selection, target):
        """Stand-in for the Jekyll output of the language-selection layout."""
        output = localization.page_file(self.site, selection)
        output.parent.mkdir(parents=True, exist_ok=True)
        url = "https://mathricks.com" + target
        output.write_text(f'<html lang="{lang}" data-localization-id="{identity}"><head>'
                         f'<meta name="robots" content="noindex"><link rel="canonical" href="{url}">'
                         f'<meta http-equiv="refresh" content="0; url={url}"></head><body>'
                         f'<a href="{url}">Continue</a></body></html>')

    def change_json(self, path, mutate):
        target = self.root / path
        data = json.loads(target.read_text())
        mutate(data)
        target.write_text(json.dumps(data))

    def assert_invalid(self, message):
        with self.assertRaisesRegex(localization.ValidationError, message):
            localization.validate(self.root, self.site)

    def test_existing_pages_and_built_site_are_valid(self):
        self.assertEqual(localization.validate(self.root, self.site), 11)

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
        source = self.root / "fixture-header.html"
        source.write_text('{% include site-header.html current="apps" %}')
        items = json.loads((self.root / "_data/navigation.json").read_text())
        labels = json.loads((self.root / "_data/i18n/en.json").read_text())["navigation"]["items"]
        links = ''.join(f'<a href="{item["path"]}"' +
                        (' aria-current="page"' if item["id"] == "apps" else '') +
                        f'>{labels[item["id"]]}</a>' for item in items)
        page = self.site / "fixture-header.html"
        html = '<html lang="en"><nav class="nav-actions" aria-label="Primary">' + links + \
               '</nav><button id="themeToggle"></button></html>'
        page.write_text(html)
        self.assertEqual(localization.validate(self.root, self.site), 11)
        page.write_text(html.replace(' aria-current="page"', ''))
        self.assert_invalid("Incorrect primary navigation item apps")

    def test_stale_translation_source_hash(self):
        source = self.root / "company/index.html"
        source.write_text(source.read_text() + "<p>New source copy.</p>")
        self.assert_invalid("Stale translation source review")

    def test_missing_translation_source_review(self):
        self.change_json("_data/localized-pages.json", lambda d: d["pages"][-1].update({"reviewed_source": {}}))
        self.assert_invalid("Missing translation source review")

    def test_pilot_switch_requires_explicit_preference(self):
        page = self.site / "company/index.html"
        page.write_text(page.read_text().replace('href="/de/company/?lang=de" lang="de"', 'href="/de/company/" lang="de"'))
        self.assert_invalid("language switch target")

    def test_pilot_switch_cannot_save_the_wrong_language(self):
        page = self.site / "company/index.html"
        page.write_text(page.read_text().replace('href="/de/company/?lang=de"', 'href="/de/company/?lang=en"'))
        self.assert_invalid("language switch target")

    def test_wrong_localized_title(self):
        page = self.site / "de/company/index.html"
        page.write_text(page.read_text().replace('<title>Studio | Mathricks</title>', '<title>Wrong title</title>'))
        self.assert_invalid("Incorrect localized metadata")

    def test_runtime_dictionary_cannot_drift(self):
        page = self.site / "de/company/index.html"
        page.write_text(page.read_text().replace('"toggle": "Hell- oder Dunkelmodus wechseln"', '"toggle": "Wrong label"'))
        self.assert_invalid("Incorrect localized runtime strings")

    def test_internal_layouts_are_not_published(self):
        (self.site / "_layouts").mkdir()
        self.assert_invalid("Internal files were published")

    def test_missing_pilot_asset(self):
        page = self.site / "de/company/index.html"
        page.write_text(page.read_text() + '<script src="/missing.js"></script>')
        self.assert_invalid("Missing localized asset")

    def test_existing_app_assets_are_checked(self):
        page = self.site / 'zweitwohnung/index.html'
        page.write_text(page.read_text() + '<img src="/missing-app-icon.png">')
        self.assert_invalid('Missing localized asset')

    def test_localized_pages_cannot_refresh_to_another_page(self):
        page = self.site / 'de/company/index.html'
        page.write_text(page.read_text() + '<meta http-equiv="refresh" content="0;url=/">')
        self.assert_invalid('must not redirect')

    def test_duplicate_localized_metadata(self):
        page = self.site / 'de/company/index.html'
        page.write_text(page.read_text() + '<meta name="description" content="duplicate">')
        self.assert_invalid('Duplicate localized metadata')

    def test_navigation_page_id_must_match_source_url(self):
        self.change_json('_data/navigation.json', lambda d: d[-1].update({'page_id': 'studio'}))
        self.assert_invalid('Navigation source path')

    def test_required_footer_key_cannot_be_removed_from_both_dictionaries(self):
        for language in ['en', 'de']:
            self.change_json(f'_data/i18n/{language}.json', lambda d: d['footer'].pop('home'))
        self.assert_invalid('Missing required UI keys')

    def test_nested_internal_files_are_not_published(self):
        folder = self.site / 'support/node_modules'
        folder.mkdir(parents=True)
        (folder / 'internal.js').write_text('private build tooling')
        self.assert_invalid('Internal files were published')

    def test_environment_files_are_not_published(self):
        for name in ['.env.production', '.dev.vars.local']:
            with self.subTest(name=name):
                target = self.site / 'support' / name
                target.write_text('TEST_ONLY=value')
                self.assert_invalid('Internal files were published')
                target.unlink()

    def stage_switches(self, mode="selector", fallbacks=True):
        def stage(data):
            group = next(g for g in data["pages"] if g["id"] == "studio")
            group["switch_mode"] = mode
            if fallbacks:
                group["selection_paths"] = {lang: f"/language/studio/{lang}/" for lang in ["en", "de"]}
        self.change_json("_data/localized-pages.json", stage)
        for lang, target in {"en": "/company/", "de": "/de/company/"}.items():
            if fallbacks:
                selection = f"/language/studio/{lang}/"
                source = localization.page_file(self.root, selection)
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_text(f"---\nlayout: language-selection\nlang: {lang}\nlocalization_id: studio\n---\n")
                self.render_fallback("studio", lang, selection, target)
            for path in ["/company/", "/de/company/"]:
                output = localization.page_file(self.site, path)
                action = f"/language/studio/{lang}/" if mode == "selector" else target
                output.write_text(output.read_text().replace(f'href="{target}?lang={lang}"', f'href="{action}"'))

    def test_templates_avoid_nested_liquid_lookups(self):
        # GitHub Pages' Liquid silently renders `map[item[0]]` as empty.
        templates = [*(ROOT / "_includes").glob("**/*.html"), *(ROOT / "_layouts").glob("**/*.html")]
        self.assertTrue(templates)
        for template in templates:
            with self.subTest(template=template.name):
                self.assertNotRegex(template.read_text(), r"\{[{%][^}]*\w\[[^\]\"']*\[")

    def test_static_switches_are_query_free(self):
        self.stage_switches("static", fallbacks=False)
        self.assertEqual(localization.validate(self.root, self.site), 11)
        page = self.site / "company/index.html"
        page.write_text(page.read_text().replace('href="/de/company/" lang="de"',
                                                'href="/de/company/?lang=de" lang="de"'))
        self.assert_invalid("language switch target")

    def test_static_mode_can_stage_fallbacks_before_activation(self):
        self.stage_switches("static")
        self.assertEqual(localization.validate(self.root, self.site), 11)

    def test_discovery_switches_are_active_with_published_fallbacks(self):
        registry = json.loads((self.root / "_data/localized-pages.json").read_text())
        for identity in ["home", "apps", "games"]:
            group = next(g for g in registry["pages"] if g["id"] == identity)
            self.assertEqual(group["switch_mode"], "selector")
            self.assertEqual(group["selection_paths"],
                             {lang: f"/language/{identity}/{lang}/" for lang in ["en", "de"]})
            for selection in group["selection_paths"].values():
                with self.subTest(selection=selection):
                    page = localization.page_file(self.site, selection)
                    original = page.read_text()
                    page.unlink()
                    self.assert_invalid("Missing HTML output")
                    page.write_text(original)

    def test_selector_switches_resolve_only_to_registered_actions(self):
        self.stage_switches()
        self.assertEqual(localization.validate(self.root, self.site), 11)
        page = self.site / "company/index.html"
        page.write_text(page.read_text().replace('href="/language/studio/de/"', 'href="/de/company/"'))
        self.assert_invalid("language switch target")

    def test_invalid_switch_schema(self):
        registry = json.loads((self.root / "_data/localized-pages.json").read_text())
        group = next(g for g in registry["pages"] if g["id"] == "studio")
        for values, error in [
            ({"switch_mode": "unknown"}, "Unknown switch mode"),
            ({"switch_mode": None}, "Unknown switch mode"),
            ({"switch_mode": "static", "redirect": "automatic"}, "Automatic groups"),
            ({"switch_mode": "selector"}, "Missing selection paths"),
            ({"switch_mode": "static", "selection_paths": None}, "Invalid selection paths"),
            ({"switch_mode": "selector", "selection_paths": {}}, "Invalid selection paths"),
            ({"selection_paths": {"en": "/language/studio/en/", "de": "/language/studio/de/"}}, "Invalid selection paths"),
        ]:
            with self.subTest(values=values), self.assertRaisesRegex(localization.ValidationError, error):
                localization.validate_switch_modes([{**group, **values}], set(), self.root)

    def test_invalid_selector_paths(self):
        self.stage_switches()
        registry = json.loads((self.root / "_data/localized-pages.json").read_text())
        group = next(g for g in registry["pages"] if g["id"] == "studio")
        for path in ["https://other.example/", "/language/support/de/", "/language/studio/en/",
                     "/language/studio/de/?return=/", "/../outside/", "/de/company/"]:
            with self.subTest(path=path), self.assertRaises(localization.ValidationError):
                altered = {**group, "selection_paths": {"en": "/language/studio/en/", "de": path}}
                localization.validate_switch_modes([altered], {"/de/company/"}, self.root)

    def test_missing_selector_fallback(self):
        self.stage_switches()
        (self.root / "language/studio/de/index.html").unlink()
        self.assert_invalid("Missing selection fallback")

    def test_wrong_selector_source_identity(self):
        self.stage_switches()
        page = self.root / "language/studio/de/index.html"
        page.write_text(page.read_text().replace('lang: de', 'lang: en'))
        self.assert_invalid("Incorrect selection fallback identity")

    def test_selector_fallback_cannot_override_its_destination(self):
        self.stage_switches()
        page = self.root / "language/studio/de/index.html"
        page.write_text(page.read_text().replace('layout: language-selection', 'layout: language-selection\nredirect_to: /'))
        self.assert_invalid("Incorrect selection fallback identity")

    def test_invalid_built_selector_fallback(self):
        self.stage_switches()
        page = self.site / "language/studio/de/index.html"
        original = page.read_text()
        for old, new, error in [
            ('lang="de"', 'lang="en"', "fallback identity"),
            ('name="robots" content="noindex"', 'name="robots" content="index"', "must be noindex"),
            ('rel="canonical"', 'rel="alternate" hreflang="de"', "fallback canonical"),
            ('0; url=https://mathricks.com/de/company/', '0; url=https://mathricks.com/company/', "fallback redirect"),
            ('>Continue</a>', '></a>', "continuation link"),
            ('</body>', '<script>alert(1)</script></body>', "script-free"),
        ]:
            with self.subTest(error=error):
                page.write_text(original.replace(old, new))
                self.assert_invalid(error)
        page.write_text(original)

    def test_selection_paths_are_excluded_from_sitemap(self):
        self.stage_switches()
        page = self.site / "sitemap.xml"
        page.write_text(page.read_text().replace('</urlset>',
            '<url><loc>https://mathricks.com/language/studio/de/</loc></url></urlset>'))
        self.assert_invalid("Selection paths must not appear in sitemap")

    def test_stale_home_runtime_source_review(self):
        self.change_json('_data/pages/home/en.json', lambda d: d['runtime'].update({'restart': 'New restart copy'}))
        self.assert_invalid('Stale translation source review')

    def test_stale_structured_source_review(self):
        self.change_json('_data/pages/home/en.json', lambda d: d['structured_data'].update({'description': 'Changed source facts'}))
        self.assert_invalid('Stale translation source review')

    def test_runtime_payload_is_separate_and_localized(self):
        page = self.site / 'de/index.html'
        page.write_text(page.read_text().replace('SPIEL VORBEI', 'GAME OVER'))
        self.assert_invalid('Incorrect page runtime strings')

    def test_structured_data_cannot_drift(self):
        page = self.site / 'de/index.html'
        page.write_text(page.read_text().replace('Kundenservice', 'customer support'))
        self.assert_invalid('Incorrect page structured data')

    def test_required_runtime_key_cannot_be_removed_from_both_locales(self):
        for lang in ['en', 'de']:
            self.change_json(f'_data/pages/home/{lang}.json', lambda d: d['runtime'].pop('restart'))
        self.assert_invalid('Missing home runtime strings')

    def test_page_strings_reject_markup(self):
        self.change_json('_data/pages/home/de.json', lambda d: d['runtime'].update({'restart': '<b>Neustart</b>'}))
        self.assert_invalid('plain text')

    def test_page_specific_dictionary_keys_match(self):
        self.change_json('_data/pages/home/de.json', lambda d: d['runtime'].update({'extra': 'Zusatz'}))
        self.assert_invalid('Page runtime dictionary key mismatch')

    def test_home_video_assets_are_checked(self):
        page = self.site / 'de/index.html'
        page.write_text(page.read_text() + '<video poster="/missing-poster.jpg" data-src="/missing-preview.mp4"></video>')
        self.assert_invalid('Missing localized asset')

    def test_discovery_switches_must_use_their_selection_path(self):
        page = self.site / 'de/apps/index.html'
        original = page.read_text()
        for wrong in ['/apps.html', '/apps.html?lang=en', '/language/games/en/', '/language/apps/de/']:
            with self.subTest(wrong=wrong):
                changed = original.replace('href="/language/apps/en/" lang="en"', f'href="{wrong}" lang="en"')
                self.assertNotEqual(changed, original)
                page.write_text(changed)
                self.assert_invalid('language switch target')


if __name__ == "__main__":
    unittest.main()
