"""Stamp validated Nags pages with the completion time in London."""

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


MARKER = '<p class="run-completed" id="run-completed"></p>'
PAGES = ("dildex2.html", "dildex2_mob.html")


def main(output_dir: Path) -> None:
    pages = {}
    for name in PAGES:
        path = output_dir / name
        html = path.read_text()
        if html.count(MARKER) != 1:
            raise ValueError(f"Expected one completion stamp placeholder in {path}")
        pages[path] = html

    completed = datetime.now(ZoneInfo("Europe/London"))
    label = f"Run completed at {completed:%H:%M:%S %d/%m/%y}"
    replacement = MARKER.replace("</p>", f"{label}</p>")
    for path, html in pages.items():
        path.write_text(html.replace(MARKER, replacement))
    print(label)


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
