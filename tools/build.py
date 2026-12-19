#!/usr/bin/env python3
"""
Zip the add-on into dist/AnkiPop.ankiaddon.

    python tools/build.py

An .ankiaddon is a plain zip whose *contents* sit at the root -- no
wrapping folder -- with manifest.json beside __init__.py. Drag the result
onto Anki, or upload it to AnkiWeb.

    python tools/build.py --install

copies the add-on straight into your Anki add-ons folder instead, which is
what you want while working on it: no zip, no upload, just restart Anki.
"""

import argparse
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "src", "ankipop_addon")
DIST = os.path.join(ROOT, "dist")

SKIP_DIRS = {"__pycache__", ".git"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".orig", ".rej")


def files():
    for folder, dirnames, filenames in os.walk(SOURCE):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in sorted(filenames):
            if name.endswith(SKIP_SUFFIXES):
                continue
            full = os.path.join(folder, name)
            yield full, os.path.relpath(full, SOURCE).replace(os.sep, "/")


def addons_folder():
    """%APPDATA%\\Anki2\\addons21 on Windows, the usual places elsewhere."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")
        if base:
            return os.path.join(base, "Anki2", "addons21")
    if sys.platform == "darwin":
        return os.path.expanduser(
            "~/Library/Application Support/Anki2/addons21")
    return os.path.expanduser("~/.local/share/Anki2/addons21")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true",
                        help="copy into Anki's add-ons folder instead of "
                             "building a zip")
    parser.add_argument("--ankiweb", action="store_true",
                        help="build the variant for uploading to AnkiWeb, "
                             "without manifest.json")
    args = parser.parse_args()

    package = json.load(open(os.path.join(SOURCE, "manifest.json"),
                             encoding="utf-8"))["package"]
    listing = list(files())
    if not any(rel == "__init__.py" for _f, rel in listing):
        raise SystemExit("no __init__.py in " + SOURCE)
    if not any(rel == "manifest.json" for _f, rel in listing):
        raise SystemExit("no manifest.json in " + SOURCE)

    # AnkiWeb assigns its own package name -- the numeric add-on id -- and
    # takes the displayed name from the listing title, so the manifest is
    # only needed when handing the file to someone directly. Anki's own
    # documentation asks for one under "Sharing outside AnkiWeb" and never
    # for an upload.
    if args.ankiweb:
        listing = [(f, rel) for f, rel in listing if rel != "manifest.json"]

    if args.install:
        target = os.path.join(addons_folder(), package)
        if not os.path.isdir(os.path.dirname(target)):
            raise SystemExit("Anki add-ons folder not found: %s"
                             % os.path.dirname(target))
        # Keep meta.json: it holds the user's own config and the enabled flag.
        meta = os.path.join(target, "meta.json")
        saved = open(meta, "rb").read() if os.path.exists(meta) else None
        if os.path.isdir(target):
            shutil.rmtree(target)
        os.makedirs(target)
        for full, rel in listing:
            dest = os.path.join(target, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(full, dest)
        if saved is not None:
            open(meta, "wb").write(saved)
        print("Installed %d files into %s" % (len(listing), target))
        print("Restart Anki to pick it up.")
        return 0

    os.makedirs(DIST, exist_ok=True)
    out = os.path.join(DIST, "AnkiPop-ankiweb.ankiaddon"
                       if args.ankiweb else "AnkiPop.ankiaddon")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for full, rel in listing:
            zf.write(full, rel)
    print("Wrote %s (%d files, %d bytes)"
          % (out, len(listing), os.path.getsize(out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
