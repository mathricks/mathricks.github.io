#!/usr/bin/env python3
"""Regenerate localized sitemap alternates without changing unrelated URLs."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = "http://www.sitemaps.org/schemas/sitemap/0.9"
X = "http://www.w3.org/1999/xhtml"


def generated_sitemap(root):
    registry = json.loads((root / "_data/localized-pages.json").read_text())
    tree = ET.parse(root / "sitemap.xml")
    entries = {entry.findtext("{" + S + "}loc"): entry for entry in tree.getroot()}
    for group in registry["pages"]:
        urls = {language: registry["origin"] + path for language, path in group["locales"].items()}
        alternates = {**urls, "x-default": urls[group["default"]]}
        for url in urls.values():
            if url not in entries:
                entry = ET.SubElement(tree.getroot(), "{" + S + "}url")
                ET.SubElement(entry, "{" + S + "}loc").text = url
                ET.SubElement(entry, "{" + S + "}priority").text = "0.5"
                entries[url] = entry
            entry = entries[url]
            for link in list(entry.findall("{" + X + "}link")):
                entry.remove(link)
            for language, target in alternates.items():
                ET.SubElement(entry, "{" + X + "}link", {"rel": "alternate", "hreflang": language, "href": target})
    ET.register_namespace("", S)
    ET.register_namespace("xhtml", X)
    ET.indent(tree, space="  ")
    return ET.tostring(tree.getroot(), encoding="utf-8", xml_declaration=True) + b"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = generated_sitemap(ROOT)
    if args.check:
        if output != (ROOT / "sitemap.xml").read_bytes():
            sys.exit("Localized sitemap is stale. Run python3 _scripts/update-localized-sitemap.py")
        print("Localized sitemap matches the page registry.")
    else:
        (ROOT / "sitemap.xml").write_bytes(output)
        print("Updated localized sitemap alternates.")
