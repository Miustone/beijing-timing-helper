"""
Generate app icons (.png, .ico, .icns) for Windows, Linux, and macOS builds.
If assets/icon.png already exists, it is used as the source for .ico and .icns.
"""

import math
import os
from PIL import Image, ImageDraw

ASSETS_DIR = "assets"
PNG_PATH = os.path.join(ASSETS_DIR, "icon.png")
ICO_PATH = os.path.join(ASSETS_DIR, "icon.ico")
ICNS_PATH = os.path.join(ASSETS_DIR, "icon.icns")


def render_default_icon(size: int = 1024) -> Image.Image:
    """Draw a clean, minimalist midnight-trigger icon at high resolution."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(size * 0.06)
    radius = int(size * 0.22)

    # Dark slate rounded background (#12141a) with subtle border (#262c3a)
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(18, 20, 26, 255),
        outline=(42, 48, 64, 255),
        width=max(2, int(size * 0.015)),
    )

    cx, cy = size // 2, size // 2

    # Outer accent ring (#4f8cff)
    ring_r = int(size * 0.34)
    ring_w = max(4, int(size * 0.032))
    draw.ellipse(
        [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
        outline=(79, 140, 255, 255),
        width=ring_w,
    )

    # Cardinal tick marks (3, 6, 9 o'clock — 12 o'clock gets the green trigger dot)
    tick_outer = int(size * 0.285)
    tick_inner = int(size * 0.235)
    tick_w = max(3, int(size * 0.02))
    for angle_deg in (0, 90, 180):
        rad = math.radians(angle_deg)
        x1 = cx + math.cos(rad) * tick_inner
        y1 = cy + math.sin(rad) * tick_inner
        x2 = cx + math.cos(rad) * tick_outer
        y2 = cy + math.sin(rad) * tick_outer
        draw.line([(x1, y1), (x2, y2)], fill=(148, 160, 184, 255), width=tick_w)

    # Midnight hand pointing straight up to 12:00 (#eef1f7)
    hand_top = cy - int(size * 0.22)
    hand_w = max(4, int(size * 0.036))
    draw.line([(cx, cy), (cx, hand_top)], fill=(238, 241, 247, 255), width=hand_w)

    # Green precision trigger dot at 12:00 (#38d996)
    top_dot_r = int(size * 0.055)
    top_dot_y = cy - ring_r
    draw.ellipse(
        [
            cx - top_dot_r,
            top_dot_y - top_dot_r,
            cx + top_dot_r,
            top_dot_y + top_dot_r,
        ],
        fill=(56, 217, 150, 255),
        outline=(18, 20, 26, 255),
        width=max(2, int(size * 0.012)),
    )

    # Center pivot dot (#38d996)
    pivot_r = int(size * 0.048)
    draw.ellipse(
        [cx - pivot_r, cy - pivot_r, cx + pivot_r, cy + pivot_r],
        fill=(56, 217, 150, 255),
    )

    return img


def main() -> None:
    os.makedirs(ASSETS_DIR, exist_ok=True)

    if os.path.isfile(PNG_PATH):
        base = Image.open(PNG_PATH).convert("RGBA")
        print(f"Using existing custom icon: {PNG_PATH}")
    else:
        base = render_default_icon(1024)
        base.resize((256, 256), Image.Resampling.LANCZOS).save(PNG_PATH, format="PNG")
        print(f"Generated {PNG_PATH}")

    # Windows multi-resolution .ico
    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(ICO_PATH, format="ICO", sizes=ico_sizes)
    print(f"Generated {ICO_PATH}")

    # macOS .icns
    icns_base = base.resize((512, 512), Image.Resampling.LANCZOS)
    icns_base.save(ICNS_PATH, format="ICNS")
    print(f"Generated {ICNS_PATH}")


if __name__ == "__main__":
    main()
