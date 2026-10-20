"""Guard against broken icon names rendered as literal text.

Every ``:material/...`` name used anywhere in the UI source must be a real
icon in Streamlit's generated catalog; invalid names render as literal text
in the browser, which is exactly the defect this test prevents.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from streamlit.material_icon_names import ALL_MATERIAL_ICONS  # noqa: E402

MATERIAL_RE = re.compile(r":material/([a-z0-9_]+):")

UI_SOURCES = (
    [ROOT / "app.py", ROOT / "utils" / "helpers.py", ROOT / "utils" / "theme.py"]
    + sorted((ROOT / "pages").glob("*.py"))
    + sorted((ROOT / "static").rglob("*.html"))
)


def test_ui_uses_material_icons():
    names = set()
    for path in UI_SOURCES:
        names.update(MATERIAL_RE.findall(path.read_text()))
    assert names, "expected the UI source to reference :material/ icons"


def test_every_material_icon_name_is_valid():
    invalid: dict[str, list[str]] = {}
    for path in UI_SOURCES:
        source = path.read_text()
        for name in MATERIAL_RE.findall(source):
            if name not in ALL_MATERIAL_ICONS:
                invalid.setdefault(name, []).append(path.name)
    assert not invalid, (
        "Invalid Material icon name(s) would render as literal text: "
        f"{invalid}"
    )
