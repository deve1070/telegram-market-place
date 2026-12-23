"""Add texts in all four languages to the bot (app/locales/*.json), the storefront (index.html) and the dashboard
(seller.js), so a feature's texts land in every language at once.

Usage: python tools/add_texts.py texts.json
texts.json: {"bot": {key: {"en": .., "am": .., "om": .., "ti": ..}}, "app": {...}, "seller": {...}}
Keys must be new (existing texts are edited by hand). Every text needs all four languages and the same
{placeholders}."""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "am", "om", "ti")
PH = re.compile(r"\{\w+\}")
# where each language's table starts, in each Mini App file (the first match is the one that gets new keys)
ANCHORS = {
    "app": ("app/webapp/static/index.html", {"en": "const TXT = {\n          en: {", "am": "\n          am: {",
                                              "om": "TXT.om = {", "ti": "TXT.ti = {"}),
    "seller": ("app/webapp/static/seller.js", {"en": "Object.assign(TXT.en, {", "am": "Object.assign(TXT.am, {",
                                                "om": "Object.assign(TXT.om, {", "ti": "Object.assign(TXT.ti, {"}),
}


def check(texts: dict) -> None:
    for key, tr in texts.items():
        assert set(tr) == set(LANGS), f"{key}: needs {LANGS}, has {sorted(tr)}"
        for lang in LANGS[1:]:
            assert sorted(PH.findall(tr["en"])) == sorted(PH.findall(tr[lang])), f"{key}/{lang}: placeholders differ"


def object_end(src: str, start: int) -> int:
    """Index of the '}' closing the object whose '{' is at `start`, skipping strings and comments."""
    depth, i, n = 0, start, len(src)
    while i < n:
        c = src[i]
        if c in "\"'`":
            i += 1
            while src[i] != c:
                i += 2 if src[i] == "\\" else 1
        elif src.startswith("//", i):
            i = src.index("\n", i)
        elif src.startswith("/*", i):
            i = src.index("*/", i) + 1
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("unbalanced object")


def add_js(part: str, texts: dict) -> None:
    path, anchors = ANCHORS[part]
    p = ROOT / path
    src = p.read_text("utf-8")
    for lang in LANGS:
        a = src.index(anchors[lang])
        brace = src.index("{", a + len(anchors[lang]) - 1)
        end = object_end(src, brace)
        body = src[brace + 1:end]
        for key in texts:
            assert not re.search(rf'(?<![\w$])"?{re.escape(key)}"?\s*:', body), f"{part}/{lang}: {key} exists"
        indent = re.search(r"\n([ \t]+)\S", body).group(1) if re.search(r"\n([ \t]+)\S", body) else "  "
        body = body.rstrip()
        if body and not body.endswith(","):
            body += ","
        body += "".join(f"\n{indent}{json.dumps(k)}: {json.dumps(v[lang], ensure_ascii=False)}," for k, v in texts.items())
        closing_indent = src[src.rfind("\n", 0, end) + 1:end]
        src = src[:brace + 1] + body + "\n" + (closing_indent if not closing_indent.strip() else "") + src[end:]
    p.write_text(src, "utf-8")


def add_bot(texts: dict) -> None:
    for lang in LANGS:
        p = ROOT / "app" / "locales" / f"{lang}.json"
        raw = p.read_text("utf-8")
        d = json.loads(raw)
        indent = len(re.match(r"\{\n( *)", raw).group(1)) or 1
        for key, tr in texts.items():
            assert key not in d, f"bot/{lang}: {key} exists"
            d[key] = tr[lang]
        p.write_text(json.dumps(d, ensure_ascii=False, indent=indent) + "\n", "utf-8")


def main() -> None:
    spec = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    for part in ("bot", "app", "seller"):
        check(spec.get(part, {}))
    if spec.get("bot"):
        add_bot(spec["bot"])
    for part in ("app", "seller"):
        if spec.get(part):
            add_js(part, spec[part])
    print({k: len(v) for k, v in spec.items()})


if __name__ == "__main__":
    main()
