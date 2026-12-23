#!/usr/bin/env python3
"""Validate localization data and published HTML using only the standard library."""

import argparse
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
    "footer.contact", "footer.privacy", "footer.legal", "footer.rights",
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
        require(page.get("redirect") == "automatic", f"Unsupported Worker redirect policy: {identity}")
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
    for language, dictionary in dictionaries.items():
        require(set(dictionary["navigation"].get("items", {})) == nav_ids,
                f"Navigation label mismatch: {language}")
    return registry, dictionaries, navigation


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.lang = None
        self.canonicals, self.alternates, self.switches, self.refreshes = [], [], [], []
        self.primary_navs, self.nav_links, self.theme_controls = 0, [], 0
        self._nav = False
        self._link = None
        source = path.read_text(encoding="utf-8")
        require(not re.search(r"{%|{{", source), f"Unexpanded Liquid in {path}")
        self.feed(source)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "html":
            self.lang = attrs.get("lang")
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
            if "language-option" in attrs.get("class", "").split():
                self.switches.append(attrs)
            if self._nav:
                self._link = {**attrs, "text": ""}
                self.nav_links.append(self._link)
        if attrs.get("id") == "themeToggle":
            self.theme_controls += 1

    def handle_data(self, data):
        if self._link is not None:
            self._link["text"] += data

    def handle_endtag(self, tag):
        if tag == "a":
            self._link = None
        if tag == "nav":
            self._nav = False


def parse_page(root, path):
    source = page_file(root, path)
    require(source.is_file(), f"Missing HTML output: {path}")
    return Page(source)


def validate_published_pairs(root, registry):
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
        expected = {language: origin + path for language, path in group["locales"].items()}
        expected["x-default"] = expected[group["default"]]
        for language, path in group["locales"].items():
            page = parse_page(root, path)
            url = expected[language]
            require(page.lang == language, f"Incorrect html lang: {path}")
            require(page.canonicals == [url], f"Incorrect or duplicate canonical: {path}")
            require(len(page.alternates) == len(expected) and dict(page.alternates) == expected,
                    f"Incorrect reciprocal alternates: {path}")
            require(len(page.switches) == len(group["locales"]), f"Missing language switches: {path}")
            choices = set()
            for switch in page.switches:
                choice = switch.get("lang")
                require(choice in group["locales"] and choice not in choices, f"Invalid switch language: {path}")
                choices.add(choice)
                target = urlsplit(urljoin(url, switch.get("href", "")))
                require(target.scheme + "://" + target.netloc == origin
                        and target.path == group["locales"][choice]
                        and parse_qs(target.query, keep_blank_values=True) == {"lang": [choice]} and not target.fragment
                        and switch.get("hreflang") == choice, f"Incorrect language switch target: {path}")
                require(switch.get("aria-current") == ("page" if choice == language else None),
                        f"Incorrect active language: {path}")
            require(url in entries, f"Missing sitemap URL: {path}")
            alternates = [(link.get("hreflang"), link.get("href"))
                          for link in entries[url].findall("x:link", ns)]
            require(len(alternates) == len(expected) and dict(alternates) == expected,
                    f"Incorrect sitemap alternates: {path}")
        for alias, target in group["aliases"].items():
            page = parse_page(root, alias)
            require(page.canonicals == [origin + target], f"Incorrect alias canonical: {alias}")
            require(len(page.refreshes) == 1, f"Missing alias redirect: {alias}")
            refresh = re.fullmatch(r"\s*0\s*;\s*url=(.+)\s*", page.refreshes[0], re.IGNORECASE)
            require(refresh and urljoin(origin + alias, refresh.group(1).strip()) == origin + target,
                    f"Incorrect alias redirect: {alias}")


def validate_shared_headers(source, site, dictionaries, navigation):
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
        require(page.lang in dictionaries, f"Unknown shared-header page language: {path}")
        require(page.primary_navs == 1 and page.theme_controls == 1, f"Duplicate or missing header controls: {path}")
        require(len(page.nav_links) == len(navigation), f"Missing primary navigation links: {path}")
        for item, link in zip(navigation, page.nav_links):
            require(link.get("href") == item["path"]
                    and link["text"] == dictionaries[page.lang]["navigation"]["items"][item["id"]]
                    and link.get("aria-current") == ("page" if current == item["id"] else None),
                    f"Incorrect primary navigation item {item['id']}: {path}")


def validate(root, site=None):
    registry, dictionaries, navigation = validate_data(root)
    validate_published_pairs(root, registry)
    if site is not None:
        require(site.is_dir(), f"Missing built site: {site}")
        for directory in ["_data", "_scripts", "_planning", "_includes", "edge"]:
            require(not (site / directory).exists(), f"Internal files were published: {directory}")
        validate_published_pairs(site, registry)
        validate_shared_headers(root, site, dictionaries, navigation)
    return len(registry["pages"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--site", type=Path, help="Also validate a built Jekyll site")
    args = parser.parse_args()
    try:
        count = validate(args.root.resolve(), args.site.resolve() if args.site else None)
    except (ValidationError, KeyError, TypeError, OSError) as error:
        print(f"Localization validation failed: {error}", file=sys.stderr)
        return 1
    print(f"Validated en/de dictionaries, navigation, {count} page pairs, aliases, and sitemap"
          + (" plus built HTML." if args.site else "."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
