"""Build a ZIP for Krita's Python Plugin Importer."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
archive = root / "dist" / "Fuzzy-Wand-0.1.0-beta.1.zip"
archive.parent.mkdir(exist_ok=True)
with ZipFile(archive, "w", ZIP_DEFLATED) as z:
    z.writestr("modal_wand/", b"")
    for name in ("modal_wand.desktop", "modal_wand.action", "modal_wand/__init__.py",
                 "modal_wand/engine.py", "modal_wand/settings.py",
                 "modal_wand/masks.py", "modal_wand/Manual.html"):
        z.write(root / name, name)
print(archive)
