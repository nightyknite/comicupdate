"""List cross-source titles that still need serialization review."""

import json
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def title_key(title):
    return " ".join(unicodedata.normalize("NFKC", title).split())


def markdown_text(value):
    single_line = " ".join(value.splitlines())
    return "".join(f"\\{char}" if char in "\\`*_<>[]!~&" else char for char in single_line)


def main():
    snapshot = json.loads((ROOT / "site/data/updates.json").read_text(encoding="utf-8"))
    registrations = json.loads((ROOT / "serialization.json").read_text(encoding="utf-8"))
    registered = {(title_key(work["title"]), source)
                  for work in registrations for source in work["sources"]}
    names = {source["id"]: source["name"] for source in snapshot["sources"]}
    groups = defaultdict(dict)
    for item in sorted(snapshot["items"], key=lambda item: item["date"], reverse=True):
        if urlsplit(item["url"]).scheme == "https":
            groups[title_key(item["title"])].setdefault(item["source"], item)

    candidates = [
        (key, sources) for key, sources in groups.items()
        if len(sources) > 1 and any((key, source) not in registered for source in sources)
    ]
    candidates.sort(key=lambda group: (-len(group[1]), group[0]))

    print("# 配信区分の確認候補")
    print(f"\n複数の配信元に掲載された未確認候補は **{len(candidates)}作品** です。")
    print("\n作者名と公式の連載情報を確認し、根拠URLとともに `serialization.json` に登録します。")
    for key, sources in candidates:
        print(f"\n### {markdown_text(key)}\n")
        for source, item in sorted(sources.items()):
            state = "登録済み" if (key, source) in registered else "未確認"
            name = markdown_text(names[source])
            url = item["url"].replace(">", "%3E").replace("<", "%3C")
            print(f"- [{name}](<{url}>) · {item['date']} · {state}")


if __name__ == "__main__":
    main()
