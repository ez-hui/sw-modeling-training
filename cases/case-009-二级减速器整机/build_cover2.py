# -*- coding: utf-8 -*-
"""箱盖（弧形顶）：YZ 剖面沿 X 拉伸，再挖内腔、做轴承座、视孔（锪平不外凸）。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from build_box import (frame_rect, sx, XC0, XC1, XW0, XW1, YI0, YI1, YO0, YO1,
                       FX0, FX1, BFY0, BFY1, FY0, FY1, BOLT_X, BOLT_Y, PIN,
                       ref_plane_y, circles_front, rect_added, rep)
from sw_session import SolidWorksSession

OUT = os.environ.get("GB_OUT", r"out/assembly")

# 圆弧：过 (-48,70)、(167.5,140)、(383,70)，圆心 (167.5,-226.7)，R=366.7
YC, ZC, R_OUT = 167.5, -226.7, 366.7
R_IN = R_OUT - WALL


def z_arc(y, R):
    return ZC + math.sqrt(R * R - (y - YC) ** 2)


def build(s):
    m = s.new_part()
    p = ref_plane_x(m, XW0)
    zL = z_arc(YO0, R_OUT)          # 70
    zR = z_arc(YO1, R_OUT)
    zLi = z_arc(YI0, R_IN)
    zRi = z_arc(YI1, R_IN)
    print(f"  弧面端点 Z: 外 {zL:.2f}/{zR:.2f}  内 {zLi:.2f}/{zRi:.2f}", flush=True)

    # 外轮廓（u=-Z, v=Y）
    with sketch(m, p) as sk:
        sm = m.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        sketch_line(m, 0.0, mm(YO0), -mm(zL), mm(YO0))
        sketch_arc(m, mm(-ZC), mm(YC), -mm(zL), mm(YO0), -mm(zR), mm(YO1), -1)
        sketch_line(m, -mm(zR), mm(YO1), 0.0, mm(YO1))
        sketch_line(m, 0.0, mm(YO1), 0.0, mm(YO0))
        try:
            sm.AddToDB = False
        except Exception:
            pass
        _join(m, [(-mm(zL), mm(YO0)), (-mm(zR), mm(YO1)), (0.0, mm(YO0)), (0.0, mm(YO1))])
    ft = g(m, "FeatureByName", str(sk))
    cs = g(g(ft, "GetSpecificFeature2"), "GetSketchContours") or []
    print("  外轮廓", len(cs), flush=True)
    f = boss_x(m, str(sk), XW1 - XW0, True)
    print("  主体", f is not None, flush=True)
    rep("箱盖弧形毛坯", m)

    # 内腔
    p2 = ref_plane_x(m, XC0)
    with sketch(m, p2) as sk:
        sm = m.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        sketch_line(m, 0.0, mm(YI0), -mm(zLi), mm(YI0))
        sketch_arc(m, mm(-ZC), mm(YC), -mm(zLi), mm(YI0), -mm(zRi), mm(YI1), -1)
        sketch_line(m, -mm(zRi), mm(YI1), 0.0, mm(YI1))
        sketch_line(m, 0.0, mm(YI1), 0.0, mm(YI0))
        try:
            sm.AddToDB = False
        except Exception:
            pass
        _join(m, [(-mm(zLi), mm(YI0)), (-mm(zRi), mm(YI1)), (0.0, mm(YI0)), (0.0, mm(YI1))])
    cs = g(g(g(m, "FeatureByName", str(sk)), "GetSpecificFeature2"), "GetSketchContours") or []
    print("  内轮廓", len(cs), flush=True)
    f = cut_x(m, str(sk), XC1 - XC0, True)
    print("  内腔", f is not None, flush=True)
    rep("+内腔", m)

    # 剖分面凸缘
    sk = frame_rect(m, FX0, FX1, FY0, FY1, 16, XC0, XC1, YI0, YI1, 6)
    f = boss_z(m, sk, 12.0, True)
    print("  剖分面凸缘", f is not None, flush=True)

    # 轴承座（上半）
    for a in AX:
        d, b, y = a["d_brg"], a["b"], a["y"]
        dep = bore_depth(b)
        for side in (-1, 1):
            xf = sx(boss_face_x(a["no"], side))
            dep2 = (XC0 - xf) if side < 0 else (xf - XC1)
            p3 = ref_plane_x(m, xf)
            sk = half_disc_x(m, p3, y, BOSS_R[d], True)
            f1 = boss_x(m, sk, dep2, side < 0)
            sk = circles_x(m, p3, [(0.0, y, float(d))])
            f2 = cut_x(m, sk, dep2, side < 0)
            pr = PCD_R[d]
            off = pr / math.sqrt(2.0)
            sk = circles_x(m, p3, [(-off, y - off, 6.8), (-off, y + off, 6.8)])
            f3 = cut_x(m, sk, 14.0, side < 0)
            print(f"  座{a['no']}-{'L' if side < 0 else 'R'} {f1 is not None} "
                  f"{f2 is not None} {f3 is not None}", flush=True)

    # 剖分面螺栓孔 + 销孔
    its = [(xb, yb, db) for xb, db in BOLT_X for yb in BOLT_Y]
    its += [(xb, yb, 8.0) for xb, yb in PIN]
    f = cut_z(m, circles_front(m, its), 14.0, True)
    print("  螺栓孔+销孔", f is not None, flush=True)

    # 视孔：局部凸台（弧顶处仅高出 2 mm）+ 开口 + 螺孔
    VX, VY = sx(86.0), 167.5
    p134 = ref_plane_z(m, 134.0)
    p142 = ref_plane_z(m, 142.0)
    sk = rounded_rect(m, p134, VX - 49, VX + 49, VY - 64, VY + 64, 10)
    f = boss_z(m, sk, 8.0, True)
    print("  视孔凸台", f is not None, flush=True)
    sk = rounded_rect(m, p142, VX - 33, VX + 33, VY - 48, VY + 48, 8)
    f = cut_z(m, sk, 40.0, False)
    print("  视孔口", f is not None, flush=True)
    with sketch(m, p142) as sk3:
        sm = m.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        for dx in (-35.0, 35.0):
            for dy in (-50.0, 50.0):
                sketch_circle(m, mm(VX + dx), mm(VY + dy), mm(2.5))
        try:
            sm.AddToDB = False
        except Exception:
            pass
    f = cut_z(m, str(sk3), 12.0, False)
    print("  视孔盖螺孔", f is not None, flush=True)
    rep("箱盖成品", m)
    return m


def _join(model, pts, tol=0.02):
    pts2 = g(g(model.SketchManager, "ActiveSketch"), "GetSketchPoints2") or []
    for jx, jy in pts:
        near = []
        for pt in pts2:
            try:
                px = float(g(pt, "X"))
                py = float(g(pt, "Y"))
            except Exception:
                continue
            if math.hypot(px - jx, py - jy) < 1e-6:
                near.append(pt)
        for k in range(1, len(near)):
            model.ClearSelection2(True)
            near[0].Select2(False, 0)
            near[k].Select2(True, 0)
            model.SketchAddConstraints("sgCOINCIDENT")
    model.ClearSelection2(True)


if __name__ == "__main__":
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        m = build(s)
        m.ForceRebuild3(False)
        m.ViewZoomtofit2()
        print("  保存:", s.save(m, os.path.join(OUT, "箱盖.SLDPRT")), flush=True)
