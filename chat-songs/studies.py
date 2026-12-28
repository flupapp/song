#!/usr/bin/env python3
"""Build the data for the studies and catalog pages from their JSON files.

    python songs/studies.py

studies/*.json: title, summary, sections (heading, paragraphs, bullets, table), links, open_questions.
catalog/*.json: title, sites (name, url, why), columns, items. Add to a file or drop in a new one, then rebuild.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> None:
    for folder, name in ((ROOT / "studies", "STUDIES"), (ROOT / "catalog", "CATALOGS")):
        if not folder.exists():
            continue
        notes = [{"id": p.stem} | json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]
        data = json.dumps(notes, ensure_ascii=False, separators=(",", ":"))
        (folder / "data.js").write_text(f"window.{name}={data};\n", encoding="utf-8")
        print(f"wrote {len(notes)} {folder.name}; open {folder / 'index.html'}")


if __name__ == "__main__":
    main()
