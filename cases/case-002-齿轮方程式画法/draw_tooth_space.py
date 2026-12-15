# -*- coding: utf-8 -*-
"""把齿槽草图的解析轮廓画成复核图（含相邻齿、三个基准圆、关键角度标注）。

不依赖 SolidWorks，直接用与建草图完全相同的公式重算，保证"图上看到的就是草里的"。
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

M, Z, ALPHA = 2.0, 29, 20.0
D = M * Z
DA = (Z + 2) * M
DF = (Z - 2.5) * M
DB = D * math.cos(math.radians(ALPHA))
RB, RA, RP, RF = DB / 2, DA / 2, D / 2, DF / 2
INV_A = math.tan(math.radians(ALPHA)) - math.radians(ALPHA)
HALF = math.pi / (2 * Z)
ROT_L = math.pi / 2 + HALF - INV_A
ROT_R = math.pi / 2 - HALF + INV_A
T_TIP = math.sqrt((RA / RB) ** 2 - 1)
PITCH = 2 * math.pi / Z


def involute(t, rot):
    x = RB * (math.cos(t) + t * math.sin(t))
    y = RB * (math.sin(t) - t * math.cos(t))
    return (x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot))


def involute_mirror(t, rot):
    x = RB * (math.cos(t) + t * math.sin(t))
    y = -RB * (math.sin(t) - t * math.cos(t))
    return (x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot))


def tooth_space_polylines():
    """返回齿槽轮廓的若干折线（左齿面、齿顶弧、右齿面、齿根部分）。"""
    n = 240
    left = [involute(T_TIP * i / n, ROT_L) for i in range(n + 1)]
    right = [involute_mirror(T_TIP * i / n, ROT_R) for i in range(n + 1)]
    return left, right


def rot(pt, ang):
    c, s = math.cos(ang), math.sin(ang)
    return (pt[0] * c - pt[1] * s, pt[0] * s + pt[1] * c)


def arc(radius, a0, a1, n=60):
    return [(radius * math.cos(a0 + (a1 - a0) * i / n), radius * math.sin(a0 + (a1 - a0) * i / n))
            for i in range(n + 1)]


def draw_zoom(out_path, size=1500, x_half=9.5, y0=23.0, y1=32.6):
    """放大视图：只看顶部一块（x∈[-x_half,x_half], y∈[y0,y1]），看清 2 齿 3 槽。"""
    left, right = tooth_space_polylines()
    ang_l0, ang_r0 = math.degrees(ROT_L), math.degrees(ROT_R)
    inv_tip = math.tan(math.acos(RB / RA)) - math.acos(RB / RA)
    tip_l, tip_r = ang_l0 + math.degrees(inv_tip), ang_r0 - math.degrees(inv_tip)

    W = size
    H = int(size * (y1 - y0) / (2 * x_half))
    img = Image.new("RGB", (W, H + 120), "white")
    d = ImageDraw.Draw(img)

    k = min(W / (2 * x_half), H / (y1 - y0))
    cx = W / 2
    cy = 120 + H - (0 - y0) * k * -1 + H   # 占位，下面重算
    # y 轴向上：屏幕 y = top + (y1 - y_mm) * k
    top = 120
    def P(pt):
        return (cx + pt[0] * k, top + (y1 - pt[1]) * k)

    try:
        font = ImageFont.truetype("msyh.ttc", 26)
        font_s = ImageFont.truetype("msyh.ttc", 21)
    except Exception:
        font = ImageFont.load_default(); font_s = font

    # 三个圆：用折线画（只画视图范围内的部分）
    for r, color, dash in ((RA, (210, 60, 60), False), (RP, (140, 140, 140), True), (RF, (60, 120, 200), False)):
        pts = []
        n = 400
        for i in range(n + 1):
            a = math.radians(60 + 60 * i / n)
            pts.append((r * math.cos(a), r * math.sin(a)))
        if dash:
            for i in range(0, n, 12):
                d.line([P(p) for p in pts[i:i + 6]], fill=color, width=2)
        else:
            d.line([P(p) for p in pts], fill=color, width=3)

    for shift_i in range(-2, 3):
        shift = shift_i * PITCH
        col = (215, 25, 25) if shift_i == 0 else (245, 165, 165)
        w = 5 if shift_i == 0 else 3
        d.line([P(rot(p, shift)) for p in left], fill=col, width=w)
        d.line([P(rot(p, shift)) for p in right], fill=col, width=w)
        d.line([P(rot(p, shift)) for p in arc(RA, math.radians(tip_r), math.radians(tip_l))], fill=col, width=w)
        bl = rot((RB * math.cos(ROT_L), RB * math.sin(ROT_L)), shift)
        br = rot((RB * math.cos(ROT_R), RB * math.sin(ROT_R)), shift)
        rl = rot((RF * math.cos(ROT_L), RF * math.sin(ROT_L)), shift)
        rr = rot((RF * math.cos(ROT_R), RF * math.sin(ROT_R)), shift)
        d.line([P(bl), P(rl)], fill=col, width=w)
        d.line([P(br), P(rr)], fill=col, width=w)
        d.line([P(rot(p, shift)) for p in arc(RF, ROT_R, ROT_L)], fill=col, width=w)

    s_a = 2 * RA * (0.5 * math.pi * M / (2 * RP) + INV_A - (math.tan(math.acos(RB / RA)) - math.acos(RB / RA)))
    d.text((16, 10), "齿槽轮廓：深红=本齿槽，浅红=相邻齿槽，红/灰/蓝 = φ62/φ58/φ53", fill=(0, 0, 0), font=font)
    d.text((16, 48), f"齿顶厚 {s_a:.2f} mm，齿槽在齿顶宽 {RA*math.radians(tip_l-tip_r):.2f} mm，分度圆处半齿槽角 {math.degrees(HALF):.3f}°", fill=(70,70,70), font=font_s)
    d.text((16, 78), "渐开线为方程式样条（一条曲线到底，无折线）；齿根由基圆径向引到 φ53 后加 R0.5", fill=(70,70,70), font=font_s)
    img.save(out_path)
    print("saved", out_path, img.size)


def main(out_path, size=1500):
    left, right = tooth_space_polylines()
    ang_l0, ang_r0 = math.degrees(ROT_L), math.degrees(ROT_R)
    inv_tip = math.tan(math.acos(RB / RA)) - math.acos(RB / RA)
    tip_l, tip_r = ang_l0 + math.degrees(inv_tip), ang_r0 - math.degrees(inv_tip)

    image = Image.new("RGB", (size, size), "white")
    d = ImageDraw.Draw(image)
    cx = cy = size / 2
    k = (size * 0.46) / RA           # mm -> px

    def P(pt):
        return (cx + pt[0] * k, cy - pt[1] * k)

    try:
        font = ImageFont.truetype("msyh.ttc", 26)
        font_s = ImageFont.truetype("msyh.ttc", 20)
    except Exception:
        font = ImageFont.load_default()
        font_s = font

    # 三个基准圆
    for r, color, dash, label in ((RA, (210, 60, 60), False, "齿顶圆 φ62"),
                                  (RP, (120, 120, 120), True, "分度圆 φ58（构造）"),
                                  (RF, (60, 120, 200), False, "齿根圆 φ53")):
        if dash:
            seg = 14
            for i in range(0, 360, seg * 2):
                d.arc([cx - r * k, cy - r * k, cx + r * k, cy + r * k], i, i + seg, fill=color, width=2)
        else:
            d.ellipse([cx - r * k, cy - r * k, cx + r * k, cy + r * k], outline=color, width=2)
    d.text((cx + RA * k * 0.72, cy - RA * k * 0.72), "齿顶圆 φ62", fill=(200, 50, 50), font=font_s)
    d.text((cx - RP * k * 0.1, cy - RP * k - 28), "分度圆 φ58", fill=(110, 110, 110), font=font_s)
    d.text((cx + RF * k * 0.55, cy + RF * k * 0.55), "齿根圆 φ53", fill=(50, 110, 190), font=font_s)

    # 齿槽（本齿）——红色粗线
    for poly in (left, right):
        d.line([P(p) for p in poly], fill=(220, 30, 30), width=4)
    d.line([P(p) for p in arc(RA, math.radians(tip_r), math.radians(tip_l))], fill=(220, 30, 30), width=4)
    # 齿根：径向线 + 齿根弧
    bl = (RB * math.cos(ROT_L), RB * math.sin(ROT_L))
    br = (RB * math.cos(ROT_R), RB * math.sin(ROT_R))
    rl = (RF * math.cos(ROT_L), RF * math.sin(ROT_L))
    rr = (RF * math.cos(ROT_R), RF * math.sin(ROT_R))
    d.line([P(bl), P(rl)], fill=(220, 30, 30), width=4)
    d.line([P(br), P(rr)], fill=(220, 30, 30), width=4)
    d.line([P(p) for p in arc(RF, ROT_R, ROT_L)], fill=(220, 30, 30), width=4)

    # 相邻齿槽（浅红）用于看齿形
    for shift in (-2 * PITCH, -PITCH, PITCH, 2 * PITCH):
        pts = [rot(p, shift) for p in left] + \
              list(reversed([rot(p, math.radians(tip_l)) for p in []])) + \
              [rot(p, shift) for p in reversed(right)]
        d.line([P(p) for p in [rot(p, shift) for p in left]], fill=(245, 170, 170), width=3)
        d.line([P(p) for p in [rot(p, shift) for p in right]], fill=(245, 170, 170), width=3)
        d.line([P(p) for p in [rot(p, shift) for p in arc(RA, math.radians(tip_r), math.radians(tip_l))]],
               fill=(245, 170, 170), width=3)

    # 中心线与角度标注
    d.line([P((0, 0)), P((0, RA * 1.06))], fill=(80, 80, 80), width=2)
    d.line([P((0, 0)), P((RA * 1.02 * math.cos(ROT_R), RA * 1.02 * math.sin(ROT_R)))],
           fill=(80, 80, 80), width=1)
    d.arc([cx - 150, cy - 150, cx + 150, cy + 150],
          -(90), -(90 - math.degrees(HALF)), fill=(0, 140, 0), width=3)
    d.text((cx + 30, cy - 205), f"半齿槽角 {math.degrees(HALF):.2f}°", fill=(0, 130, 0), font=font_s)

    # 齿顶 / 齿根弦长标注
    tip_w = RA * math.radians(tip_l - tip_r)
    root_w = RF * math.radians(ang_l0 - ang_r0)
    d.text((cx + 40, 30), "齿槽轮廓（红色）由两条对称渐开线样条 + 齿顶弧 + 齿根弧组成", fill=(0, 0, 0), font=font)
    d.text((cx + 40, 66), f"齿槽在齿顶圆处宽 ≈ {tip_w:.2f} mm，在齿根圆处宽 ≈ {root_w:.2f} mm", fill=(60, 60, 60), font=font_s)
    d.text((cx + 40, 96), f"齿槽半角 {math.degrees(HALF):.3f}° = 90°/z；渐开线基圆 rb={RB:.3f}", fill=(60, 60, 60), font=font_s)
    d.text((cx + 40, 126), "渐开线：x=rb(cos t+t·sin t)，y=rb(sin t−t·cos t)，t=0…0.542", fill=(60, 60, 60), font=font_s)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    image.save(out_path)
    print("saved", out_path)
    print(f"齿槽半角 {math.degrees(HALF):.4f}°  左齿面旋转 {ang_l0:.4f}°  右齿面 {ang_r0:.4f}°")
    print(f"齿顶弧 {tip_r:.4f}°→{tip_l:.4f}°  齿根弧 {ang_r0:.4f}°→{ang_l0:.4f}°")
    print(f"齿顶弦长 {tip_w:.3f} mm  齿根弦长 {root_w:.3f} mm")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1
         else r"out/case-002\齿槽轮廓.png")
