"""Generate Hrvatko icons from the approved checkerboard music-note artwork."""

from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 24, 32, 48, 64, 128, 256)
SOURCE_CANDIDATES = (
    ROOT / "hrvatko" / "assets" / "logo-approved.jpg",
    Path("/home/ubuntu/.cursor/projects/agent-repos-hrvatko-audio/uploads/hrvatko-logo-approved_04b0.jpg"),
    Path("/home/ubuntu/.cursor/projects/agent-repos-hrvatko-audio/assets/hrvatko-logo-approved.jpg"),
)


def _luminance(pixel: tuple[int, int, int]) -> float:
    return (pixel[0] + pixel[1] + pixel[2]) / 3.0


def _find_source() -> Path:
    for candidate in SOURCE_CANDIDATES:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("Approved logo artwork was not found.")


def _badge_box(image: Image.Image) -> tuple[int, int, int, int]:
    rgb = image.convert("RGB")
    width, height = rgb.size
    min_x, min_y, max_x, max_y = width, height, 0, 0
    pixels = rgb.load()
    for y in range(height):
        for x in range(width):
            if _luminance(pixels[x, y]) < 90:
                min_x = min(min_x, x)
                min_y = min(min_y, y)
                max_x = max(max_x, x)
                max_y = max(max_y, y)
    if max_x <= min_x or max_y <= min_y:
        raise RuntimeError("Could not find the dark logo badge in the approved artwork.")
    return min_x, min_y, max_x, max_y


def _corner_radius(image: Image.Image, box: tuple[int, int, int, int]) -> int:
    rgb = image.convert("RGB")
    pixels = rgb.load()
    min_x, min_y, max_x, max_y = box
    mid_y = (min_y + max_y) // 2
    left = min_x
    for y in range(min_y, min(min_y + 280, max_y)):
        xs = [x for x in range(min_x, max_x + 1) if _luminance(pixels[x, y]) < 90]
        if xs and abs(xs[0] - left) <= 1 and y - min_y > 40:
            return max(24, y - min_y)
    width = max_x - min_x + 1
    return max(24, int(width * 0.18))


def rounded_logo(source: Path, size: int = 1024) -> Image.Image:
    """Crop the badge, drop the white JPEG corners, and keep anti-aliased edges."""
    artwork = Image.open(source).convert("RGBA")
    box = _badge_box(artwork)
    radius = _corner_radius(artwork, box)
    pad = 2
    crop_box = (
        max(0, box[0] - pad),
        max(0, box[1] - pad),
        min(artwork.width, box[2] + 1 + pad),
        min(artwork.height, box[3] + 1 + pad),
    )
    cropped = artwork.crop(crop_box)
    local_radius = radius + pad

    scale = 4
    mask = Image.new("L", (cropped.width * scale, cropped.height * scale), 0)
    draw = ImageDraw.Draw(mask)
    inset = pad * scale
    draw.rounded_rectangle(
        [inset, inset, cropped.width * scale - inset - 1, cropped.height * scale - inset - 1],
        radius=max(scale, local_radius * scale),
        fill=255,
    )
    mask = mask.resize(cropped.size, Image.Resampling.LANCZOS)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=0.35))

    # Knock out leftover near-white JPEG fringe outside the badge.
    pixels = cropped.load()
    mask_pixels = mask.load()
    for y in range(cropped.height):
        for x in range(cropped.width):
            r, g, b, _a = pixels[x, y]
            if r >= 248 and g >= 248 and b >= 248:
                mask_pixels[x, y] = 0
            elif r >= 236 and g >= 236 and b >= 236:
                mask_pixels[x, y] = min(mask_pixels[x, y], 40)

    cropped.putalpha(mask)

    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fitted = cropped.copy()
    fitted.thumbnail((size, size), Image.Resampling.LANCZOS)
    offset = ((size - fitted.width) // 2, (size - fitted.height) // 2)
    canvas.paste(fitted, offset, fitted)
    return canvas


def write_ico(path: Path, images: list[Image.Image]) -> None:
    largest = images[-1]
    largest.save(path, format="ICO", sizes=[(im.width, im.height) for im in images], append_images=images[:-1])


def svg_wrapper() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="Hrvatko MP3 Downloader">
  <image href="/icon.png" width="256" height="256" preserveAspectRatio="xMidYMid meet"/>
</svg>
"""


def main() -> None:
    source = _find_source()
    assets = ROOT / "hrvatko" / "assets"
    public = ROOT / "web" / "public"
    app_dir = ROOT / "web" / "src" / "app"
    assets.mkdir(parents=True, exist_ok=True)
    public.mkdir(parents=True, exist_ok=True)
    app_dir.mkdir(parents=True, exist_ok=True)

    stored = assets / "logo-approved.jpg"
    if source.resolve() != stored.resolve():
        shutil.copy2(source, stored)

    master = rounded_logo(stored, 1024)
    images = [master.resize((size, size), Image.Resampling.LANCZOS) for size in SIZES]
    master.resize((512, 512), Image.Resampling.LANCZOS).save(assets / "icon.png")
    write_ico(assets / "app.ico", images)
    images[1].save(assets / "icon-32.png")

    master.resize((256, 256), Image.Resampling.LANCZOS).save(public / "icon.png")
    master.resize((180, 180), Image.Resampling.LANCZOS).save(public / "apple-touch-icon.png")
    write_ico(public / "favicon.ico", images)
    (public / "icon.svg").write_text(svg_wrapper(), encoding="utf-8")

    write_ico(app_dir / "favicon.ico", images)
    master.resize((256, 256), Image.Resampling.LANCZOS).save(app_dir / "icon.png")
    master.resize((180, 180), Image.Resampling.LANCZOS).save(app_dir / "apple-icon.png")
    print(f"Wrote transparent icons from {stored} under {assets} and {public}")


if __name__ == "__main__":
    main()
