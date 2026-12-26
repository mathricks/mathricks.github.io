#!/usr/bin/env python3
"""Validate localization data and published HTML using only the standard library."""

import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = {"en", "de"}
PATH = re.compile(r"/(?:[a-z0-9-]+/)*(?:[a-z0-9-]+\.html)?\Z")
ID = re.compile(r"[a-z0-9-]+\Z")
REQUIRED_KEYS = {
    "navigation.primary", "navigation.home", "theme.toggle",
    "footer.contact", "footer.privacy", "footer.legal", "footer.rights", "footer.home",
    "language.label", "language.en", "language.de", "language.english_only",
    "theme.dark", "theme.light", "theme.bw_dark", "theme.bw_light",
    "theme.bw_toggle", "theme.bw_on", "theme.bw_off", "theme.bw_title",
    "consent.label", "consent.message", "consent.privacy", "consent.reject", "consent.accept",
}


class ValidationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise ValidationError(message)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, json.JSONDecodeError) as error:
        raise ValidationError(f"Cannot read {path}: {error}") from error


def flatten_strings(value, prefix=""):
    require(isinstance(value, dict) and value, f"Expected nonempty dictionary at {prefix or 'root'}")
    keys = set()
    for key, child in value.items():
        require(isinstance(key, str) and key and "." not in key, f"Invalid dictionary key: {key}")
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(child, dict):
            keys.update(flatten_strings(child, name))
        else:
            require(isinstance(child, str) and child.strip(), f"Missing or non-string translation: {name}")
            require(not re.search(r"{{|{%|<[^>]+>", child), f"Translation must be plain text: {name}")
            keys.add(name)
    return keys


def page_file(root, path):
    require(isinstance(path, str) and PATH.fullmatch(path), f"Unsafe page path: {path}")
    return root / (path.lstrip("/") + "index.html" if path.endswith("/") else path.lstrip("/"))


def pilot_source(path):
    text = path.read_text(encoding="utf-8")
    match = re.fullmatch(r"---\n(.*?)\n---\n(.*)", text, re.DOTALL)
    require(match, f"Missing pilot front matter: {path}")
    fields = {}
    for key in ["lang", "localization_id", "current", "title", "description"]:
        value = re.search(rf"^{key}: (.+)$", match[1], re.MULTILINE)
        require(value, f"Missing pilot metadata {key}: {path}")
        fields[key] = json.loads(value[1]) if key in ["title", "description"] else value[1]
        require(isinstance(fields[key], str) and fields[key].strip(), f"Invalid pilot metadata {key}: {path}")
    data_key = re.search(r"^page_data: (.+)$", match[1], re.MULTILINE)
    if data_key:
        require(ID.fullmatch(data_key[1]), f"Unsafe page data key: {path}")
        fields["page_data"] = data_key[1]
    return fields, match[2]


def page_data(root, fields, language):
    key = fields.get("page_data")
    require(isinstance(key, str) and ID.fullmatch(key), "Unsafe page data key")
    data = read_json(root / "_data/pages" / key / f"{language}.json")
    require(isinstance(data, dict) and set(data) == {"runtime", "structured_data"}, "Invalid page data")
    flatten_strings(data["runtime"])
    require(isinstance(data["structured_data"], dict) and data["structured_data"], "Invalid structured data")
    return data


def source_hash(root, group):
    fields, body = pilot_source(page_file(root, group["locales"][group["default"]]))
    content = {"title": fields["title"], "description": fields["description"],
               "body": re.sub(r"\s+", " ", body).strip()}
    if fields.get("page_data"):
        content["page_data"] = page_data(root, fields, group["default"])
    return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def validate_switch_modes(pages, paths, root):
    """Selectors are exact, registry-owned actions, never arbitrary return URLs."""
    for group in pages:
        mode = group.get("switch_mode", "direct")
        require(mode in ["direct", "static", "selector"], f"Unknown switch mode: {group['id']}")
        require(mode == "direct" or group["redirect"] == "manual",
                f"Automatic groups require direct switches: {group['id']}")
        selections = group.get("selection_paths")
        require(mode != "selector" or selections is not None,
                f"Missing selection paths: {group['id']}")
        if selections is None:
            require("selection_paths" not in group, f"Invalid selection paths: {group['id']}")
            continue
        require(mode != "direct" and isinstance(selections, dict) and set(selections) == LANGUAGES,
                f"Invalid selection paths: {group['id']}")
        for language, path in selections.items():
            require(isinstance(path, str) and path not in paths,
                    f"Duplicate or invalid selection path: {path}")
            require(path == f"/language/{group['id']}/{language}/",
                    f"Selection path must match page ID and language: {path}")
            paths.add(path)
            fallback = page_file(root, path)
            require(fallback.is_file(), f"Missing selection fallback: {path}")
            text = fallback.read_text(encoding="utf-8")
            match = re.fullmatch(r"---\n(.*?)\n---\n\s*", text, re.DOTALL)
            require(match, f"Invalid selection fallback source: {path}")
            fields = match[1].splitlines()
            require(len(fields) == 3 and set(fields) == {
                "layout: language-selection", f"lang: {language}", f"localization_id: {group['id']}"
            }, f"Incorrect selection fallback identity: {path}")


def validate_data(root):
    registry = read_json(root / "_data/localized-pages.json")
    require(isinstance(registry, dict) and registry.get("version") == 1, "Unsupported registry version")
    languages = registry.get("languages")
    require(isinstance(languages, list) and all(isinstance(x, str) for x in languages)
            and len(languages) == 2 and set(languages) == LANGUAGES, "Expected exactly en/de languages")
    origin = registry.get("origin", "")
    require(isinstance(origin, str), "Invalid site origin")
    try:
        parsed = urlsplit(origin)
    except ValueError as error:
        raise ValidationError("Invalid HTTPS site origin") from error
    require(parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password
            and not parsed.path and not parsed.query and not parsed.fragment, "Invalid HTTPS site origin")
    pages = registry.get("pages")
    require(isinstance(pages, list) and pages, "No published page groups")
    ids, paths = set(), set()
    for page in pages:
        require(isinstance(page, dict), "Invalid page record")
        identity = page.get("id")
        require(isinstance(identity, str) and ID.fullmatch(identity) and identity not in ids,
                f"Invalid or duplicate page ID: {identity}")
        ids.add(identity)
        require(page.get("redirect") in ["automatic", "manual"], f"Unsupported redirect policy: {identity}")
        locales = page.get("locales")
        require(isinstance(locales, dict) and set(locales) == LANGUAGES,
                f"Unknown or missing languages: {identity}")
        require(page.get("default") in locales, f"Missing default locale: {identity}")
        aliases = page.get("aliases")
        require(isinstance(aliases, dict), f"Invalid alias map: {identity}")
        for path in [*locales.values(), *aliases]:
            source = page_file(root, path)
            require(path not in paths, f"Duplicate page path: {path}")
            paths.add(path)
            require(source.is_file(), f"Unpublished page: {path}")
        for alias, target in aliases.items():
            require(target in locales.values(), f"Alias target is not a canonical locale: {alias}")
        if page["redirect"] == "manual":
            for language, path in locales.items():
                fields, _ = pilot_source(page_file(root, path))
                require(fields["lang"] == language and fields["localization_id"] == identity,
                        f"Incorrect pilot identity: {path}")
            keys = []
            for language, path in locales.items():
                fields, _ = pilot_source(page_file(root, path))
                keys.append(fields.get("page_data"))
                if fields.get("page_data"):
                    require(fields["page_data"] == identity, f"Incorrect page data identity: {path}")
                    data = page_data(root, fields, language)
                    required = {"game_unavailable", "game_over", "restart", "high_score", "qr_fallback", "qr_image", "slides",
                                "slide_bpq", "slide_summit", "slide_rocket", "game_title", "game_canvas",
                                "game_controls", "move_up", "move_down", "scan", "qr_code", "app_store_badge"}
                    require(identity != "home" or required <= flatten_strings(data["runtime"]), "Missing home runtime strings")
            require(len(set(keys)) == 1, f"Page data key mismatch: {identity}")
            if keys[0]:
                payloads = [page_data(root, {"page_data": keys[0]}, lang) for lang in locales]
                require(flatten_strings(payloads[0]["runtime"]) == flatten_strings(payloads[1]["runtime"]),
                        f"Page runtime dictionary key mismatch: {identity}")
            reviews = page.get("reviewed_source", {})
            require(set(reviews) == set(locales) - {page["default"]}, f"Missing translation source review: {identity}")
            for review in reviews.values():
                require(review.get("language") == page["default"] and review.get("sha256") == source_hash(root, page),
                        f"Stale translation source review: {identity}")

    validate_switch_modes(pages, paths, root)

    dictionaries = {}
    expected_keys = None
    files = root / "_data/i18n"
    require({p.stem for p in files.glob("*.json")} == LANGUAGES, "Unknown or missing dictionary language")
    for language in languages:
        dictionary = read_json(files / f"{language}.json")
        keys = flatten_strings(dictionary)
        require(REQUIRED_KEYS <= keys, f"Missing required UI keys: {language}")
        if expected_keys is not None:
            require(keys == expected_keys, f"Dictionary key mismatch: {language}")
        expected_keys = keys
        dictionaries[language] = dictionary

    navigation = read_json(root / "_data/navigation.json")
    require(isinstance(navigation, list) and navigation, "Missing navigation items")
    nav_ids = set()
    for item in navigation:
        require(isinstance(item, dict), "Invalid navigation item")
        identity = item.get("id")
        require(isinstance(identity, str) and ID.fullmatch(identity) and identity not in nav_ids,
                f"Invalid or duplicate navigation ID: {identity}")
        nav_ids.add(identity)
        require(item.get("source_lang") == "en", f"Navigation destination must be explicitly English: {identity}")
        require(page_file(root, item.get("path")).is_file(), f"Missing navigation destination: {identity}")
        if "page_id" in item:
            require(item["page_id"] in ids, f"Unknown navigation page ID: {identity}")
            group = next(group for group in pages if group["id"] == item["page_id"])
            require(item["path"] == group["locales"][item["source_lang"]],
                    f"Navigation source path does not match page ID: {identity}")
    for language, dictionary in dictionaries.items():
        require(set(dictionary["navigation"].get("items", {})) == nav_ids,
                f"Navigation label mismatch: {language}")
    return registry, dictionaries, navigation


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.identity, self.title, self.ui_json = None, "", ""
        self.meta = {}
        self.meta_counts = {}
        self.references = []
        self.links = []
        self.scripts = 0
        self.page_json, self.page_payloads, self.structured_json = "", 0, []
        self._page_json = self._structured = False
        self._title = self._ui = False
        self.ui_payloads = 0
        self.canonicals, self.alternates, self.switches, self.refreshes = [], [], [], []
        self.primary_navs, self.nav_links, self.theme_controls = 0, [], 0
        self._nav = False
        self._link = None
        source = path.read_text(encoding="utf-8")
        require(not re.search(r"{%|{{", source), f"Unexpanded Liquid in {path}")
        self.feed(source)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "script":
            self.scripts += 1
        if tag in ["script", "img", "video", "source"]:
            for key in ["src", "poster", "data-src"]:
                if attrs.get(key):
                    self.references.append(attrs[key])
        if tag == "link" and "stylesheet" in attrs.get("rel", "").split():
            self.references.append(attrs.get("href", ""))
        if tag == "html":
            self.lang = attrs.get("lang")
            self.identity = attrs.get("data-localization-id")
        if tag == "title":
            self._title = True
        if tag == "meta" and (attrs.get("name") or attrs.get("property")):
            key = attrs.get("name") or attrs.get("property")
            self.meta[key] = attrs.get("content")
            self.meta_counts[key] = self.meta_counts.get(key, 0) + 1
        if tag == "script" and attrs.get("id") == "mathricks-ui-strings":
            self._ui = True
            self.ui_payloads += 1
        if tag == "script" and attrs.get("id") == "mathricks-page-strings":
            self._page_json = True
            self.page_payloads += 1
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._structured = True
            self.structured_json.append("")
        if tag == "link":
            rel = attrs.get("rel", "").split()
            if "canonical" in rel:
                self.canonicals.append(attrs.get("href"))
            if "alternate" in rel and "hreflang" in attrs:
                self.alternates.append((attrs["hreflang"], attrs.get("href")))
        if tag == "meta" and attrs.get("http-equiv", "").lower() == "refresh":
            self.refreshes.append(attrs.get("content", ""))
        if tag == "nav":
            self._nav = "nav-actions" in attrs.get("class", "").split() and "aria-label" in attrs
            if self._nav:
                self.primary_navs += 1
        if tag == "a":
            self._link = {**attrs, "text": ""}
            self.links.append(self._link)
            if "language-option" in attrs.get("class", "").split():
                self.switches.append(attrs)
            if self._nav and "language-option" not in attrs.get("class", "").split():
                self.nav_links.append(self._link)
        if attrs.get("id") == "themeToggle":
            self.theme_controls += 1

    def handle_data(self, data):
        if self._title:
            self.title += data
        if self._ui:
            self.ui_json += data
        if self._page_json:
            self.page_json += data
        if self._structured:
            self.structured_json[-1] += data
        if self._link is not None:
            self._link["text"] += data

    def handle_endtag(self, tag):
        if tag == "title":
            self._title = False
        if tag == "script":
            self._ui = self._page_json = self._structured = False
        if tag == "a":
            self._link = None
        if tag == "nav":
            self._nav = False


def parse_page(root, path):
    source = page_file(root, path)
    require(source.is_file(), f"Missing HTML output: {path}")
    return Page(source)


def validate_published_pairs(root, registry, source=False):
    origin = registry["origin"]
    try:
        sitemap = ET.parse(root / "sitemap.xml")
    except (OSError, ET.ParseError) as error:
        raise ValidationError(f"Invalid sitemap: {error}") from error
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9", "x": "http://www.w3.org/1999/xhtml"}
    entries = {}
    for entry in sitemap.getroot().findall("s:url", ns):
        location = entry.findtext("s:loc", namespaces=ns)
        require(location and location not in entries, f"Missing or duplicate sitemap URL: {location}")
        entries[location] = entry
    for group in registry["pages"]:
        for language, selection in group.get("selection_paths", {}).items():
            url = origin + selection
            require(url not in entries and all(
                link.get("href") != url for entry in entries.values() for link in entry.findall("x:link", ns)
            ), f"Selection paths must not appear in sitemap: {selection}")
            if source:
                continue
            fallback = parse_page(root, selection)
            target = origin + group["locales"][language]
            require(fallback.lang == language and fallback.identity == group["id"],
                    f"Incorrect selection fallback identity: {selection}")
            require(fallback.canonicals == [target] and not fallback.alternates,
                    f"Incorrect selection fallback canonical: {selection}")
            require(fallback.meta.get("robots") == "noindex" and fallback.meta_counts.get("robots") == 1,
                    f"Selection fallback must be noindex: {selection}")
            require(len(fallback.refreshes) == 1 and re.fullmatch(
                r"0; url=" + re.escape(target), fallback.refreshes[0]),
                    f"Incorrect selection fallback redirect: {selection}")
            require(fallback.scripts == 0, f"Selection fallback must be script-free: {selection}")
            require(any(link.get("href") == target and link["text"].strip() for link in fallback.links),
                    f"Missing selection continuation link: {selection}")
        expected = {language: origin + path for language, path in group["locales"].items()}
        expected["x-default"] = expected[group["default"]]
        for language, path in group["locales"].items():
            url = expected[language]
            require(url in entries, f"Missing sitemap URL: {path}")
            alternates = [(link.get("hreflang"), link.get("href"))
                          for link in entries[url].findall("x:link", ns)]
            require(len(alternates) == len(expected) and dict(alternates) == expected,
                    f"Incorrect sitemap alternates: {path}")
            if source and page_file(root, path).read_text(encoding="utf-8").startswith("---\n"):
                continue  # Generated metadata is validated after the real Jekyll build.
            page = parse_page(root, path)
            require(not page.refreshes, f"Localized page must not redirect: {path}")
            require(page.lang == language, f"Incorrect html lang: {path}")
            require(page.canonicals == [url], f"Incorrect or duplicate canonical: {path}")
            require(len(page.alternates) == len(expected) and dict(page.alternates) == expected,
                    f"Incorrect reciprocal alternates: {path}")
            require(all(count == 1 for key, count in page.meta_counts.items()
                        if key in ['description', 'og:title', 'og:description', 'og:url', 'twitter:title', 'twitter:description']),
                    f"Duplicate localized metadata: {path}")
            if not source:
                for reference in page.references:
                    target = urlsplit(urljoin(url, reference))
                    if target.scheme + "://" + target.netloc == origin:
                        require((root / target.path.lstrip('/')).is_file(),
                                f"Missing localized asset {reference}: {path}")
            require(len(page.switches) == len(group["locales"]), f"Missing language switches: {path}")
            choices = set()
            for switch in page.switches:
                choice = switch.get("lang")
                require(choice in group["locales"] and choice not in choices, f"Invalid switch language: {path}")
                choices.add(choice)
                target = urlsplit(urljoin(url, switch.get("href", "")))
                mode = group.get("switch_mode", "direct")
                destination = (group["selection_paths"][choice] if mode == "selector"
                               else group["locales"][choice])
                query = {"lang": [choice]} if mode == "direct" else {}
                require(target.scheme + "://" + target.netloc == origin
                        and target.path == destination
                        and parse_qs(target.query, keep_blank_values=True) == query and not target.fragment
                        and switch.get("hreflang") == choice, f"Incorrect language switch target: {path}")
                require(switch.get("aria-current") == ("page" if choice == language else None),
                        f"Incorrect active language: {path}")
        for alias, target in group["aliases"].items():
            page = parse_page(root, alias)
            require(page.canonicals == [origin + target], f"Incorrect alias canonical: {alias}")
            require(len(page.refreshes) == 1, f"Missing alias redirect: {alias}")
            refresh = re.fullmatch(r"\s*0\s*;\s*url=(.+)\s*", page.refreshes[0], re.IGNORECASE)
            require(refresh and urljoin(origin + alias, refresh.group(1).strip()) == origin + target,
                    f"Incorrect alias redirect: {alias}")


def validate_header(page, current, dictionaries, navigation, registry, path):
    require(page.lang in dictionaries, f"Unknown shared-header page language: {path}")
    require(page.primary_navs == 1 and page.theme_controls == 1, f"Duplicate or missing header controls: {path}")
    require(len(page.nav_links) == len(navigation), f"Missing primary navigation links: {path}")
    groups = {group["id"]: group for group in registry["pages"]}
    for item, link in zip(navigation, page.nav_links):
        group = groups.get(item.get("page_id"))
        target = group["locales"].get(page.lang) if group else None
        label = dictionaries[page.lang]["navigation"]["items"][item["id"]]
        if target is None and item["source_lang"] != page.lang:
            label += " (" + dictionaries[page.lang]["language"]["english_only"] + ")"
            require(link.get("hreflang") == item["source_lang"], f"Missing destination language: {path}")
        require(link.get("href") == (target or item["path"]) and link["text"].strip() == label
                and link.get("aria-current") == ("page" if current == item["id"] else None),
                f"Incorrect primary navigation item {item['id']}: {path}")


def validate_shared_headers(source, site, dictionaries, navigation, registry):
    for path in source.rglob("*.html"):
        if any(part.startswith(("_", ".")) for part in path.relative_to(source).parts):
            continue
        text = path.read_text(encoding="utf-8")
        match = re.search(r'{%\s*include site-header\.html(?: current="([a-z-]+)")?\s*%}', text)
        if not match:
            continue
        current = match.group(1)
        require(current is None or any(item["id"] == current for item in navigation),
                f"Unknown current navigation item: {path}")
        output = site / path.relative_to(source)
        require(output.is_file(), f"Missing shared-header output: {path.relative_to(source)}")
        page = Page(output)
        validate_header(page, current, dictionaries, navigation, registry, path)
    for group in registry["pages"]:
        if group["redirect"] != "manual":
            continue
        for language, path in group["locales"].items():
            page = parse_page(site, path)
            fields, _ = pilot_source(page_file(source, path))
            require(page.identity == group["id"], f"Missing pilot page identity: {path}")
            require(page.title == fields["title"] and all(page.meta.get(key) == value for key, value in {
                "description": fields["description"], "og:title": fields["title"],
                "og:description": fields["description"], "og:url": registry["origin"] + path,
                "twitter:title": fields["title"], "twitter:description": fields["description"],
            }.items()), f"Incorrect localized metadata: {path}")
            require(page.ui_payloads == 1 and json.loads(page.ui_json) == dictionaries[language],
                    f"Incorrect localized runtime strings: {path}")
            if fields.get("page_data"):
                data = page_data(source, fields, language)
                require(page.page_payloads == 1 and json.loads(page.page_json) == data["runtime"],
                        f"Incorrect page runtime strings: {path}")
                require(len(page.structured_json) == 1 and json.loads(page.structured_json[0]) == data["structured_data"],
                        f"Incorrect page structured data: {path}")
            validate_header(page, fields["current"], dictionaries, navigation, registry, path)


def validate(root, site=None):
    registry, dictionaries, navigation = validate_data(root)
    validate_published_pairs(root, registry, source=True)
    if site is not None:
        require(site.is_dir(), f"Missing built site: {site}")
        internal = {"_data", "_scripts", "_planning", "_includes", "_layouts", "edge",
                    ".git", ".github", ".wrangler", ".local-release", "node_modules"}
        for path in site.rglob('*'):
            relative = path.relative_to(site)
            require(not internal.intersection(relative.parts)
                    and not path.name.startswith(('.env', '.dev.vars')),
                    f"Internal files were published: {relative}")
        validate_published_pairs(site, registry)
        validate_shared_headers(root, site, dictionaries, navigation, registry)
    return len(registry["pages"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--site", type=Path, help="Also validate a built Jekyll site")
    parser.add_argument("--source-hash", help="Print a pilot's English source hash after reviewing its translation")
    args = parser.parse_args()
    try:
        if args.source_hash:
            registry = read_json(args.root / "_data/localized-pages.json")
            group = next((p for p in registry["pages"] if p["id"] == args.source_hash), None)
            require(group and group["redirect"] == "manual", "Unknown pilot page ID")
            print(source_hash(args.root, group))
            return 0
        count = validate(args.root.resolve(), args.site.resolve() if args.site else None)
    except (ValidationError, KeyError, TypeError, OSError, json.JSONDecodeError) as error:
        print(f"Localization validation failed: {error}", file=sys.stderr)
        return 1
    print(f"Validated en/de dictionaries, navigation, {count} page pairs, aliases, and sitemap"
          + (" plus built HTML." if args.site else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
