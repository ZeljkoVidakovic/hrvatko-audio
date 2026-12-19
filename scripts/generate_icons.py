"""Generate Hrvatko app icons: music note, audio wave, and Croatian checkerboard."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SIZES = (16, 32, 48, 64, 128, 256)


def draw_icon(size: int) -> Image.Image:
    scale = 8
    canvas = size * scale
    img = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = int(canvas * 0.035)
    draw.rounded_rectangle(
        [pad, pad, canvas - pad - 1, canvas - pad - 1],
        radius=int(canvas * 0.22),
        fill=(16, 18, 24, 255),
    )
    inner = int(canvas * 0.09)
    draw.rounded_rectangle(
        [inner, inner, canvas - inner - 1, canvas - inner - 1],
        radius=int(canvas * 0.17),
        fill=(24, 27, 36, 255),
        outline=(44, 51, 68, 255),
        width=max(scale, canvas // 128),
    )

    note = (245, 247, 250, 255)
    hx, hy = int(canvas * 0.34), int(canvas * 0.64)
    hw, hh = int(canvas * 0.20), int(canvas * 0.145)
    draw.ellipse([hx - hw // 2, hy - hh // 2, hx + hw // 2, hy + hh // 2], fill=note)
    stem_w = max(scale * 2, int(canvas * 0.048))
    stem_x = hx + hw // 2 - stem_w + int(canvas * 0.01)
    stem_top = int(canvas * 0.18)
    draw.rounded_rectangle(
        [stem_x, stem_top, stem_x + stem_w, hy + int(canvas * 0.01)],
        radius=stem_w // 3,
        fill=note,
    )
    flag = [
        (stem_x + stem_w - scale, stem_top),
        (int(canvas * 0.62), int(canvas * 0.24)),
        (int(canvas * 0.68), int(canvas * 0.33)),
        (int(canvas * 0.60), int(canvas * 0.40)),
        (stem_x + stem_w - scale, int(canvas * 0.34)),
    ]
    draw.polygon(flag, fill=note)

    wave = (56, 189, 248, 255)
    heights = [0.08, 0.14, 0.22, 0.30, 0.22, 0.14, 0.08]
    bar_w = max(scale, int(canvas * 0.022))
    gap = int(canvas * 0.014)
    bx = int(canvas * 0.50)
    mid = int(canvas * 0.48)
    for index, hfrac in enumerate(heights):
        bh = int(canvas * hfrac)
        x0 = bx + index * (bar_w + gap)
        draw.rounded_rectangle(
            [x0, mid - bh // 2, x0 + bar_w, mid + bh // 2],
            radius=max(1, bar_w // 2),
            fill=wave,
        )

    cells = 5
    board = int(canvas * (0.36 if size <= 32 else 0.30))
    cell = max(1, board // cells)
    board = cell * cells
    ox = canvas - inner - board - int(canvas * 0.035)
    oy = canvas - inner - board - int(canvas * 0.035)
    red = (215, 38, 61, 255)
    white = (255, 255, 255, 255)
    border = max(scale, cell // 6)
    draw.rounded_rectangle(
        [ox - border, oy - border, ox + board + border, oy + board + border],
        radius=max(scale, cell // 2),
        fill=(16, 18, 24, 255),
    )
    for row in range(cells):
        for col in range(cells):
            color = red if (row + col) % 2 == 0 else white
            draw.rectangle(
                [ox + col * cell, oy + row * cell, ox + (col + 1) * cell - 1, oy + (row + 1) * cell - 1],
                fill=color,
            )

    return img.resize((size, size), Image.Resampling.LANCZOS)


SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="Hrvatko MP3 Downloader">
  <rect x="8" y="8" width="240" height="240" rx="52" fill="#101218"/>
  <rect x="22" y="22" width="212" height="212" rx="42" fill="#181b24" stroke="#2c3344" stroke-width="4"/>
  <ellipse cx="87" cy="164" rx="26" ry="19" fill="#f5f7fa"/>
  <rect x="104" y="46" width="13" height="122" rx="4" fill="#f5f7fa"/>
  <path d="M116 46c28 8 48 22 52 40-10 10-28 16-52 10V46z" fill="#f5f7fa"/>
  <g fill="#38bdf8">
    <rect x="128" y="112" width="6" height="20" rx="3"/>
    <rect x="138" y="104" width="6" height="36" rx="3"/>
    <rect x="148" y="94" width="6" height="56" rx="3"/>
    <rect x="158" y="84" width="6" height="76" rx="3"/>
    <rect x="168" y="94" width="6" height="56" rx="3"/>
    <rect x="178" y="104" width="6" height="36" rx="3"/>
    <rect x="188" y="112" width="6" height="20" rx="3"/>
  </g>
  <rect x="154" y="154" width="70" height="70" rx="8" fill="#101218"/>
  <g>
    <rect x="160" y="160" width="12" height="12" fill="#d7263d"/>
    <rect x="172" y="160" width="12" height="12" fill="#ffffff"/>
    <rect x="184" y="160" width="12" height="12" fill="#d7263d"/>
    <rect x="196" y="160" width="12" height="12" fill="#ffffff"/>
    <rect x="208" y="160" width="12" height="12" fill="#d7263d"/>
    <rect x="160" y="172" width="12" height="12" fill="#ffffff"/>
    <rect x="172" y="172" width="12" height="12" fill="#d7263d"/>
    <rect x="184" y="172" width="12" height="12" fill="#ffffff"/>
    <rect x="196" y="172" width="12" height="12" fill="#d7263d"/>
    <rect x="208" y="172" width="12" height="12" fill="#ffffff"/>
    <rect x="160" y="184" width="12" height="12" fill="#d7263d"/>
    <rect x="172" y="184" width="12" height="12" fill="#ffffff"/>
    <rect x="184" y="184" width="12" height="12" fill="#d7263d"/>
    <rect x="196" y="184" width="12" height="12" fill="#ffffff"/>
    <rect x="208" y="184" width="12" height="12" fill="#d7263d"/>
    <rect x="160" y="196" width="12" height="12" fill="#ffffff"/>
    <rect x="172" y="196" width="12" height="12" fill="#d7263d"/>
    <rect x="184" y="196" width="12" height="12" fill="#ffffff"/>
    <rect x="196" y="196" width="12" height="12" fill="#d7263d"/>
    <rect x="208" y="196" width="12" height="12" fill="#ffffff"/>
    <rect x="160" y="208" width="12" height="12" fill="#d7263d"/>
    <rect x="172" y="208" width="12" height="12" fill="#ffffff"/>
    <rect x="184" y="208" width="12" height="12" fill="#d7263d"/>
    <rect x="196" y="208" width="12" height="12" fill="#ffffff"/>
    <rect x="208" y="208" width="12" height="12" fill="#d7263d"/>
  </g>
</svg>
"""


def write_ico(path: Path, images: list[Image.Image]) -> None:
    largest = images[-1]
    largest.save(path, format="ICO", sizes=[(im.width, im.height) for im in images], append_images=images[:-1])


def main() -> None:
    assets = ROOT / "hrvatko" / "assets"
    public = ROOT / "web" / "public"
    app_dir = ROOT / "web" / "src" / "app"
    assets.mkdir(parents=True, exist_ok=True)
    public.mkdir(parents=True, exist_ok=True)
    app_dir.mkdir(parents=True, exist_ok=True)

    images = [draw_icon(size) for size in SIZES]
    master = draw_icon(512)
    master.save(assets / "icon.png")
    write_ico(assets / "app.ico", images)
    images[1].save(assets / "icon-32.png")

    master.resize((256, 256), Image.Resampling.LANCZOS).save(public / "icon.png")
    master.resize((180, 180), Image.Resampling.LANCZOS).save(public / "apple-touch-icon.png")
    write_ico(public / "favicon.ico", images)
    (public / "icon.svg").write_text(SVG, encoding="utf-8")

    write_ico(app_dir / "favicon.ico", images)
    master.resize((256, 256), Image.Resampling.LANCZOS).save(app_dir / "icon.png")
    master.resize((180, 180), Image.Resampling.LANCZOS).save(app_dir / "apple-icon.png")
    print(f"Wrote icons under {assets} and {public}")


if __name__ == "__main__":
    main()
