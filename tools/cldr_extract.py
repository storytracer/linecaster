#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Writes ``src/linecaster/text/data/cldr.json``, the part of Unicode's CLDR that ``linecaster.text.cldr`` reads: each
locale's exemplar characters (``characters.json``: the main set and the auxiliary one) and each language's scripts
(``supplemental/languageData.json``), from a pinned CLDR JSON release, with the release's licence beside it
(``cldr.LICENSE``).

    uv run tools/cldr_extract.py                 # downloads the pinned release
    uv run tools/cldr_extract.py --zip FILE      # from a copy of it (its hash is checked)

Locales with a region (``en-GB``) are left out: their sets are their language's. A set is written as its elements
(each NFC), sorted, joined by spaces; a range (``a-z``) is written out.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import unicodedata
import urllib.request
import zipfile
from pathlib import Path

VERSION = "49.0.0"
URL = f"https://github.com/unicode-org/cldr-json/releases/download/{VERSION}/cldr-{VERSION}-json-full.zip"
SHA256 = "3b1f5d684d29c541d3acf91fe834b3fe36ae0f34775e3ee50e93558bf14ca174"
OUT = Path(__file__).resolve().parent.parent / "src" / "linecaster" / "text" / "data"
_REGION = re.compile(r"-(?:[A-Z]{2}|\d{3})(?:-|$)")
_ESCAPE = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|U([0-9A-Fa-f]{8})|x([0-9A-Fa-f]{2})|(.))", re.S)


def elements(pattern: str) -> list[str]:
    """The elements of a UnicodeSet as CLDR's exemplar sets write one: characters, ``{strings}``, ``a-z`` ranges
    and backslash escapes between one pair of brackets. Anything else (a nested set, a property) is an error."""
    s = pattern.strip()
    if not (s.startswith("[") and s.endswith("]")):
        raise ValueError(f"not a set: {pattern[:40]!r}")
    s, out, i = s[1:-1], [], 0
    pending_range = False

    def one(i: int) -> tuple[str, int]:
        if s[i] == "\\":
            m = _ESCAPE.match(s, i)
            if not m:
                raise ValueError(f"escape at {i} in {pattern[:40]!r}")
            code = m.group(1) or m.group(2) or m.group(3)
            return (chr(int(code, 16)) if code else m.group(4)), m.end()
        return s[i], i + 1

    while i < len(s):
        ch = s[i]
        if ch.isspace():
            i += 1
        elif ch == "{":
            text = ""
            i += 1
            while s[i] != "}":
                c, i = one(i)
                text += c
            i += 1
            out.append(text)
        elif ch == "-" and out and i + 1 < len(s):
            pending_range = True
            i += 1
        elif ch in "[]&^" or s.startswith("[:", i):
            raise ValueError(f"unsupported syntax {ch!r} in {pattern[:40]!r}")
        else:
            c, i = one(i)
            if pending_range:
                first = out.pop()
                out.extend(chr(x) for x in range(ord(first), ord(c) + 1))
                pending_range = False
            else:
                out.append(c)
    return sorted({unicodedata.normalize("NFC", e) for e in out})


def extract(archive: zipfile.ZipFile) -> dict:
    exemplars: dict[str, dict[str, str]] = {}
    for name in sorted(archive.namelist()):
        m = re.fullmatch(r"cldr-misc-full/main/([^/]+)/characters\.json", name)
        if not m or m.group(1) == "und" or _REGION.search(m.group(1)):
            continue
        sets = next(iter(json.loads(archive.read(name))["main"].values()))["characters"]
        main = elements(sets.get("exemplarCharacters") or "[]")
        if not main:
            continue
        exemplars[m.group(1)] = {"main": " ".join(main), "auxiliary": " ".join(elements(sets.get("auxiliary") or "[]"))}
    supplemental = json.loads(archive.read("cldr-core/supplemental/languageData.json"))["supplemental"]
    scripts = {lang: data["_scripts"] for lang, data in sorted(supplemental["languageData"].items())
               if "-alt-" not in lang and data.get("_scripts")}
    return {"cldr": VERSION, "unicode": supplemental["version"]["_unicodeVersion"], "source": URL,
            "license": "Unicode-3.0 (cldr.LICENSE)", "exemplars": exemplars, "scripts": scripts}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--zip", help="a copy of the release's cldr-<version>-json-full.zip")
    a = p.parse_args()
    if a.zip:
        data = Path(a.zip).read_bytes()
    else:
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "linecaster-tools"})) as r:
            data = r.read()
    found = hashlib.sha256(data).hexdigest()
    if found != SHA256:
        raise SystemExit(f"the release's hash is {found}, not {SHA256}")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        out = extract(archive)
        licence = archive.read("cldr-core/LICENSE").decode("utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cldr.json").write_text(json.dumps(out, ensure_ascii=False, indent=0, sort_keys=True) + "\n",
                                   encoding="utf-8")
    (OUT / "cldr.LICENSE").write_text(licence, encoding="utf-8")
    print(f"CLDR {VERSION}: {len(out['exemplars'])} locales with exemplar characters, {len(out['scripts'])} "
          f"languages with scripts -> {OUT / 'cldr.json'}")


if __name__ == "__main__":
    main()
