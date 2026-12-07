#!/usr/bin/env python3
"""Export the compiled files both as a static site and as a Canvas artifact."""
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile


FILES = ("canvas.json", "index.html", "index.js", "index.wasm", "index.data")
SOURCE = "source.zip"


def package(source, output):
    for name in (*FILES, SOURCE):
        if not (source / name).is_file() or (source / name).stat().st_size == 0:
            raise ValueError(f"missing compiled file: {name}")
    output.mkdir(parents=True, exist_ok=True)
    site = output / "site"
    site.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=output) as temporary:
        archive = Path(temporary) / "deck.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
            for name in FILES:
                bundle.write(source / name, name)
            bundle.write(source / SOURCE, SOURCE)
        for name in FILES:
            shutil.copy2(source / name, site / name)
        archive.replace(output / "deck.zip")
    print(f"Static deck: {site}\nPortable artifact: {output / 'deck.zip'}")
    print(f"Serve with: python3 -m http.server 8099 --directory {site}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: package_deck.py <compiled-site> <output-directory>")
    try:
        package(*map(Path, sys.argv[1:]))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
