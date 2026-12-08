"""
Zero-dependency PNG card generator for YarScout Telegram notifications.
Generates crisp 960x480 dark-glass cards with subtle grid, glow, and large metric badges.
"""
import struct
import zlib
from typing import Tuple

WIDTH = 960
HEIGHT = 480

# 5x7 crisp bitmap font (uppercase Latin, Cyrillic subset, digits, symbols)
GLYPHS = {
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "−": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    "₽": ["11110", "10001", "10001", "11110", "10000", "11110", "10000"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "А": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "Б": ["11111", "10000", "10000", "11110", "10001", "10001", "11110"],
    "В": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "Г": ["11111", "10000", "10000", "10000", "10000", "10000", "10000"],
    "Д": ["00110", "01010", "01010", "01010", "01010", "11111", "10001"],
    "Е": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "Ё": ["01010", "11111", "10000", "11110", "10000", "10000", "11111"],
    "Ж": ["10101", "10101", "01110", "00100", "01110", "10101", "10101"],
    "З": ["01110", "10001", "00001", "00110", "00001", "10001", "01110"],
    "И": ["10001", "10001", "10011", "10101", "11001", "10001", "10001"],
    "Й": ["01110", "10001", "10011", "10101", "11001", "10001", "10001"],
    "К": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "Л": ["00111", "01001", "01001", "01001", "01001", "01001", "10001"],
    "М": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "Н": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "О": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "П": ["11111", "10001", "10001", "10001", "10001", "10001", "10001"],
    "Р": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "С": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "Т": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "У": ["10001", "10001", "10001", "01111", "00001", "10001", "01110"],
    "Ф": ["00100", "01110", "10101", "10101", "01110", "00100", "00100"],
    "Х": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Ц": ["10001", "10001", "10001", "10001", "10001", "11111", "00001"],
    "Ч": ["10001", "10001", "10001", "01111", "00001", "00001", "00001"],
    "Ш": ["10101", "10101", "10101", "10101", "10101", "10101", "11111"],
    "Щ": ["10101", "10101", "10101", "10101", "10101", "11111", "00001"],
    "Ъ": ["11000", "01000", "01000", "01110", "01001", "01001", "01110"],
    "Ы": ["10001", "10001", "10001", "11101", "10011", "10011", "11101"],
    "Ь": ["10000", "10000", "10000", "11110", "10001", "10001", "11110"],
    "Э": ["01110", "10001", "00001", "01111", "00001", "10001", "01110"],
    "Ю": ["10010", "10101", "10101", "11101", "10101", "10101", "10010"],
    "Я": ["01111", "10001", "10001", "01111", "00101", "01001", "10001"],
}


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _blend_pixel(buf: bytearray, x: int, y: int, rgb: Tuple[int, int, int], alpha: float) -> None:
    if not (0 <= x < WIDTH and 0 <= y < HEIGHT) or alpha <= 0:
        return
    idx = (y * WIDTH + x) * 3
    inv = 1.0 - alpha
    buf[idx] = min(255, int(buf[idx] * inv + rgb[0] * alpha))
    buf[idx + 1] = min(255, int(buf[idx + 1] * inv + rgb[1] * alpha))
    buf[idx + 2] = min(255, int(buf[idx + 2] * inv + rgb[2] * alpha))


def _fill_rect(buf: bytearray, x0: int, y0: int, w: int, h: int, rgb: Tuple[int, int, int], alpha: float = 1.0) -> None:
    for y in range(max(0, y0), min(HEIGHT, y0 + h)):
        for x in range(max(0, x0), min(WIDTH, x0 + w)):
            _blend_pixel(buf, x, y, rgb, alpha)


def _draw_text(
    buf: bytearray,
    text: str,
    x: int,
    y: int,
    scale: int,
    rgb: Tuple[int, int, int],
    spacing: int = 2,
    alpha: float = 1.0,
) -> int:
    cursor_x = x
    for ch in text.upper():
        glyph = GLYPHS.get(ch)
        if not glyph:
            cursor_x += 4 * scale
            continue
        for row_idx, row in enumerate(glyph):
            for col_idx, bit in enumerate(row):
                if bit == "1":
                    _fill_rect(
                        buf,
                        cursor_x + col_idx * scale,
                        y + row_idx * scale,
                        scale,
                        scale,
                        rgb,
                        alpha,
                    )
        cursor_x += (5 + spacing) * scale
    return cursor_x - x


def _text_width(text: str, scale: int, spacing: int = 2) -> int:
    if not text:
        return 0
    return len(text) * (5 + spacing) * scale - spacing * scale


def render_status_card(
    title: str,
    subtitle: str,
    metric: str,
    metric_caption: str = "",
    accent: str = "cyan",
) -> bytes:
    """
    Renders a dark YarScout notification card (960x480 RGB PNG bytes).
    accent: "cyan" (#00d2ff) or "amber" (#f59e0b)
    """
    accent_rgb = (245, 178, 52) if accent == "amber" else (0, 210, 255)
    soft_rgb = (255, 218, 128) if accent == "amber" else (164, 244, 253)

    # 1. Base background + radial ambient glow (fast row/col math)
    buf = bytearray(WIDTH * HEIGHT * 3)
    glow_cx, glow_cy = int(WIDTH * 0.78), int(HEIGHT * 0.45)
    glow_r2 = 420 * 420
    for y in range(HEIGHT):
        dy2 = (y - glow_cy) ** 2
        row_off = y * WIDTH * 3
        is_hline = (y % 48 == 0)
        for x in range(WIDTH):
            d2 = (x - glow_cx) ** 2 + dy2
            g = max(0.0, 1.0 - d2 / glow_r2)
            g2 = g * g * 0.24
            r = int(11 + accent_rgb[0] * g2)
            gr = int(14 + accent_rgb[1] * g2)
            b = int(20 + accent_rgb[2] * g2)
            if is_hline or (x % 48 == 0):
                r = min(255, r + 9)
                gr = min(255, gr + 10)
                b = min(255, b + 12)
            i = row_off + x * 3
            buf[i] = r
            buf[i + 1] = gr
            buf[i + 2] = b

    # 2. Decorative subtle grid tiles (like Invoxy card aesthetic)
    for gx, gy, op in ((528, 96, 0.08), (624, 144, 0.05), (768, 48, 0.07), (816, 288, 0.06), (480, 336, 0.05)):
        _fill_rect(buf, gx + 1, gy + 1, 46, 46, accent_rgb, op)

    # 3. Top-left brand mark + YARSCOUT label
    _fill_rect(buf, 52, 48, 18, 18, accent_rgb, 1.0)
    _fill_rect(buf, 57, 53, 8, 8, (11, 14, 20), 1.0)
    _draw_text(buf, "YARSCOUT", 82, 47, scale=3, rgb=(235, 244, 255), spacing=1)

    # 4. Left headline & subtitle
    lines = [line.strip() for line in title.split("\n") if line.strip()][:2]
    y_cursor = 172
    for idx, line in enumerate(lines):
        color = (255, 255, 255) if idx == 0 else soft_rgb
        _draw_text(buf, line[:18], 52, y_cursor, scale=6, rgb=color, spacing=1)
        y_cursor += 58

    if subtitle:
        _draw_text(buf, subtitle[:30], 52, y_cursor + 18, scale=3, rgb=(165, 178, 198), spacing=1)

    # 5. Right large metric + caption
    metric_clean = metric.strip()[:7]
    m_scale = 14 if len(metric_clean) <= 4 else 11
    m_w = _text_width(metric_clean, m_scale, spacing=1)
    m_x = max(480, WIDTH - 56 - m_w)
    m_y = 176 if m_scale == 14 else 190
    _draw_text(buf, metric_clean, m_x, m_y, scale=m_scale, rgb=accent_rgb, spacing=1)

    if metric_caption:
        cap_w = _text_width(metric_caption[:16], 3, spacing=1)
        cap_x = max(480, WIDTH - 56 - cap_w)
        _draw_text(buf, metric_caption[:16], cap_x, m_y + 7 * m_scale + 18, scale=3, rgb=(165, 178, 198), spacing=1)

    # 6. Encode PNG
    raw_rows = bytearray()
    stride = WIDTH * 3
    for y in range(HEIGHT):
        raw_rows.append(0)  # filter type 0
        start = y * stride
        raw_rows.extend(buf[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )
