# -*- coding: utf-8 -*-
"""工程图纸像素量测小工具：把扫描/截图图纸里的轮廓线坐标量出来，用来反推尺寸。

用途：当图纸只有位图（PNG/JPG/截图）时，先把"粗轮廓线"从细线（尺寸线、剖面线、
中心线）里分离出来，再按已知尺寸（如总长）标定比例，就能校核各直径/长度标注，
避免"看错图"导致建模参数错误。

用法：
    python drawing_measure.py 图纸.png --box 400 480 640 1000        # 列/行轮廓线
    python drawing_measure.py 图纸.png --box ... --scale-line 190 25  # 用 190px=25mm 标定

方法：
    1) 二值化（灰度 < 120 视为墨线）
    2) 3×3 腐蚀：只有线宽 ≥3px 的"粗实线"能留存，尺寸线/剖面线/点划线被滤掉
    3) 统计每行/每列黑像素数与跨度，输出候选轮廓线坐标
    4) 半剖/局部视图里，用已知标注（长度、直径）标定 px/mm，再换算其余直线

经验：
    * 粗实线 3~4px，细实线 1~2px，扫描件噪声大时把腐蚀核调到 3 并配合 <110 阈值；
    * 闭合圆在剖视图里表现为水平上线+下线，取两行 y 的中点为圆心；
    * 点划线（分度圆）在剖视图中会横穿整个视图，容易被误认为轮廓——用"线段是否延伸
      到视图外"排除：轮廓线一定止于零件边界。
"""
from __future__ import annotations

import argparse

import numpy as np
from PIL import Image


def load_binary(path, threshold=120, erode=3):
    image = Image.open(path).convert("L")
    gray = np.asarray(image)
    binary = (gray < threshold).astype(np.uint8)
    if erode and erode > 1:
        pad = erode // 2
        padded = np.pad(binary, pad, mode="constant")
        thick = np.ones_like(binary)
        for dy in range(-pad, pad + 1):
            for dx in range(-pad, pad + 1):
                thick &= padded[1 + dy:1 + dy + binary.shape[0], 1 + dx:1 + dx + binary.shape[1]]
        binary = thick
    return image, binary


def scan(binary, box, axis, min_count):
    x0, y0, x1, y1 = box
    sub = binary[y0:y1, x0:x1]
    rows = []
    if axis in ("y", "both"):
        for y in range(sub.shape[0]):
            idx = np.where(sub[y])[0]
            if len(idx) >= min_count:
                rows.append(("y", y + y0, len(idx), int(idx.min()) + x0, int(idx.max()) + x0))
    if axis in ("x", "both"):
        for x in range(sub.shape[1]):
            idx = np.where(sub[:, x])[0]
            if len(idx) >= min_count:
                rows.append(("x", x + x0, len(idx), int(idx.min()) + y0, int(idx.max()) + y0))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("--box", nargs=4, type=int, required=True, metavar=("X0", "Y0", "X1", "Y1"))
    parser.add_argument("--axis", choices=["x", "y", "both"], default="both")
    parser.add_argument("--min-count", type=int, default=40)
    parser.add_argument("--threshold", type=int, default=120)
    parser.add_argument("--erode", type=int, default=3)
    parser.add_argument("--scale-line", nargs=2, type=float, metavar=("PX", "MM"),
                        help="用一条已知长度的像素值标定比例")
    parser.add_argument("--origin", nargs=2, type=float, metavar=("X", "Y"),
                        help="圆心/基准点像素坐标，用于把直线换算成直径/距离")
    args = parser.parse_args()

    _, binary = load_binary(args.image, args.threshold, args.erode)
    lines = scan(binary, args.box, args.axis, args.min_count)
    for item in lines:
        print(f"{item[0]}={item[1]:5d} count={item[2]:4d} span={item[3]}..{item[4]}")

    if args.scale_line:
        px, mm = args.scale_line
        scale = px / mm
        print(f"\nscale = {scale:.4f} px/mm  (1px = {1/scale:.4f} mm)")
        if args.origin:
            ox, oy = args.origin
            print("直径换算（以 --origin 为圆心）：")
            for axis, pos, _c, _a, _b in lines:
                if axis == "y":
                    print(f"  y={pos}  ->  φ{abs(oy - pos) * 2 / scale:.2f} mm")
                else:
                    print(f"  x={pos}  ->  {abs(ox - pos) / scale:.2f} mm  (距基准)")


if __name__ == "__main__":
    main()
