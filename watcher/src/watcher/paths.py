"""把 Frigate 记录的移动轨迹（path_data）画到图片上。

path_data 每个点为 [[x, y], timestamp]，x/y 是检测框底边中点（≈ 脚下位置）相对画面的比例坐标。
"""

import io
import math

from PIL import Image, ImageDraw

GREEN = (40, 200, 60)
RED = (235, 40, 40)
GRAY = (170, 170, 170)


def draw_paths(base_jpeg: bytes, tracks: list[tuple[list, tuple[int, int, int]]]) -> bytes:
    """tracks: [(path_data, 颜色)]。起点画空心圆，终点画箭头。"""
    img = Image.open(io.BytesIO(base_jpeg)).convert("RGB")
    draw = ImageDraw.Draw(img)
    w, h = img.size
    width = max(4, w // 240)

    for path, color in tracks:
        pts = _smooth([(x * w, y * h) for (x, y), _ts in path])
        if len(pts) < 2:
            continue
        draw.line(pts, fill=color, width=width, joint="curve")
        r = width * 2.5
        x0, y0 = pts[0]
        draw.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), outline=color, width=width)
        _arrow(draw, pts[-2], pts[-1], color, size=width * 5)

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()


def _smooth(pts: list[tuple[float, float]], window: int = 5) -> list[tuple[float, float]]:
    """滑动平均，压掉检测框逐帧抖动造成的锯齿。"""
    half = window // 2
    out = []
    for i in range(len(pts)):
        seg = pts[max(0, i - half) : i + half + 1]
        out.append((sum(p[0] for p in seg) / len(seg), sum(p[1] for p in seg) / len(seg)))
    return out


def _arrow(draw: ImageDraw.ImageDraw, prev, tip, color, size: float) -> None:
    angle = math.atan2(tip[1] - prev[1], tip[0] - prev[0])
    left = (tip[0] - size * math.cos(angle - 0.5), tip[1] - size * math.sin(angle - 0.5))
    right = (tip[0] - size * math.cos(angle + 0.5), tip[1] - size * math.sin(angle + 0.5))
    draw.polygon([tip, left, right], fill=color)
