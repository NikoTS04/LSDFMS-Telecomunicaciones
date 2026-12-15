"""Render the PowerPoint and speech PDFs and export visual review assets."""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image


BUILD = Path(__file__).resolve().parent
OUT = BUILD.parent
PREVIEW = BUILD / "preview"
SPEECH = BUILD / "speech-preview"
ASSETS = BUILD / "assets"
SLIDE_WIDTH = 40 / 3
SLIDE_HEIGHT = 7.5
DIAGRAMS = [
    (3, "flujo-del-motor", (.64, 2.49, 12.70, 5.37)),
    (5, "ordenacion-externa", (.64, 2.31, 12.70, 3.45)),
    (6, "hilos-por-columna", (.65, 2.29, 12.71, 5.32)),
    (7, "compactacion-por-archivo", (.64, 2.30, 12.69, 5.74)),
    (8, "cola-y-servicio", (.64, 2.33, 12.71, 5.73)),
]


def run(*cmd):
    subprocess.run(cmd, check=True)


def overview(pages, target):
    tile_width, tile_height, gap = 570, 321, 12
    sheet = Image.new("RGB", (2 * tile_width + 3 * gap,
                             ((len(pages) + 1) // 2) * (tile_height + gap) + gap), "#CADCE2")
    for i, page in enumerate(pages):
        with Image.open(page) as source:
            tile = source.resize((tile_width, tile_height), Image.Resampling.LANCZOS)
        sheet.paste(tile, (gap + i % 2 * (tile_width + gap), gap + i // 2 * (tile_height + gap)))
    sheet.save(target, optimize=True)


def export_diagrams():
    for number, filename, box in DIAGRAMS:
        with Image.open(PREVIEW / f"slide-{number:02}.png") as source:
            scales = (source.width / SLIDE_WIDTH, source.height / SLIDE_HEIGHT)
            pixels = tuple(round(coordinate * scales[i % 2]) for i, coordinate in enumerate(box))
            source.crop(pixels).save(ASSETS / (filename + ".png"), optimize=True)


def main():
    PREVIEW.mkdir(exist_ok=True)
    SPEECH.mkdir(exist_ok=True)
    run(sys.executable, "-B", str(BUILD / "generate.py"))
    with TemporaryDirectory(prefix=".lo-", dir=BUILD) as profile:
        run("soffice", "-env:UserInstallation=" + Path(profile).as_uri(), "--headless",
            "--convert-to", "pdf", "--outdir", str(OUT), str(OUT / "LSDFMS.pptx"))
    run("pdftoppm", "-r", "135", "-png", str(OUT / "LSDFMS.pdf"), str(PREVIEW / "slide"))
    pages = sorted(PREVIEW.glob("slide-*.png"))
    assert len(pages) == 20
    overview(pages[:8], PREVIEW / "overview-a.png")
    overview(pages[8:14], PREVIEW / "overview-b.png")
    overview(pages[14:], PREVIEW / "overview-c.png")
    export_diagrams()
    run(sys.executable, "-B", str(BUILD / "generate_speech.py"))
    for page in SPEECH.glob("guion-*.png"):
        page.unlink()
    run("pdftoppm", "-r", "125", "-png", str(OUT / "LSDFMS-speech.pdf"), str(SPEECH / "guion"))
    assert len(list(SPEECH.glob("guion-*.png"))) == 10


if __name__ == "__main__":
    main()
