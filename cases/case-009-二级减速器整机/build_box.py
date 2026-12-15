# -*- coding: utf-8 -*-
"""箱座、箱盖建模（数据全部来自 gb.py 参数表）。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *           # noqa
from sw_session import SolidWorksSession

S = SHIFT
OUT = os.environ.get("GB_OUT", r"out/assembly")
LOG = []


def sx(x):
    return x + S


# 尺寸
XC0, XC1 = sx(X_CAV[0]), sx(X_CAV[1])
XW0, XW1 = sx(X_CAV[0] - WALL), sx(X_CAV[1] + WALL)
YI0, YI1 = Y_IN
YO0, YO1 = Y_OUT
BX0, BX1 = sx(-48.0), sx(232.0)          # 底板/地脚凸缘
FX0, FX1 = sx(-31.0), sx(203.0)          # 剖分面凸缘与轴承座端面平齐
BFY0, BFY1 = YO0 - 40.0, YO1 + 40.0      # 底板/地脚凸缘
FY0, FY1 = YO0 - 48.0, YO1 + 48.0          # 剖分面凸缘（更宽，容纳销孔）
FLT = 12.0                                # 剖分面凸缘厚
RIB_T = 7.0
RIB_D = 12.0

BOLT_X = [(52.0, 13.5), (115.0, 11.0), (177.0, 11.0), (240.0, 13.5)]
BOLT_Y = (-72.0, 407.0)
PIN = [(82.0, -84.0), (210.0, 419.0)]
FOOT = [(34.0, -66.0), (258.0, -66.0), (34.0, 401.0), (258.0, 401.0)]


def rr_loop(model, x0, x1, y0, y1, r):
    """在同一激活草图内画一个圆角矩形闭环。"""
    sketch_line(model, mm(x0 + r), mm(y0), mm(x1 - r), mm(y0))
    sketch_arc(model, mm(x1 - r), mm(y0 + r), mm(x1 - r), mm(y0), mm(x1), mm(y0 + r), 1)
    sketch_line(model, mm(x1), mm(y0 + r), mm(x1), mm(y1 - r))
    sketch_arc(model, mm(x1 - r), mm(y1 - r), mm(x1), mm(y1 - r), mm(x1 - r), mm(y1), 1)
    sketch_line(model, mm(x1 - r), mm(y1), mm(x0 + r), mm(y1))
    sketch_arc(model, mm(x0 + r), mm(y1 - r), mm(x0 + r), mm(y1), mm(x0), mm(y1 - r), 1)
    sketch_line(model, mm(x0), mm(y1 - r), mm(x0), mm(y0 + r))
    sketch_arc(model, mm(x0 + r), mm(y0 + r), mm(x0), mm(y0 + r), mm(x0 + r), mm(y0), 1)


def frame_rect(model, x0, x1, y0, y1, r_out, x2, x3, y2, y3, r_in):
    with sketch(model, "前视基准面") as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        rr_loop(model, x0, x1, y0, y1, r_out)
        rr_loop(model, x2, x3, y2, y3, r_in)
        try:
            sm.AddToDB = False
        except Exception:
            pass
    return str(sk)


def ref_plane_z(model, z_mm):
    if z_mm <= 0.2:
        raise ValueError(f"Z 偏距必须为正：{z_mm}")
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        ok = model.Extension.SelectByID2("Front Plane", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    f = model.FeatureManager.InsertRefPlane(8, mm(z_mm), 0, 0.0, 0, 0.0)
    if f is None:
        raise RuntimeError(f"Z 基准面失败 {z_mm}")
    pl = g(f, "GetSpecificFeature2")
    arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
    pos = round(arr[11] * 1000.0, 3)
    if abs(pos - z_mm) > 0.5:
        raise RuntimeError(f"Z 基准面位置异常 {pos} 期望 {z_mm}")
    model.ClearSelection2(True)
    return str(g(f, "Name"))



def rect_added(model, plane, x0, x1, y0, y1):
    """AddToDB 模式画矩形并补重合约束（避开草图自动推理导致的拉伸失败）。"""
    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)),
                     ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            sketch_line(model, mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1]))
        try:
            sm.AddToDB = False
        except Exception:
            pass
        pts = g(sm.ActiveSketch, "GetSketchPoints2") or []
        for jx, jy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            near = []
            for pt in pts:
                try:
                    px = float(g(pt, "X")) * 1000.0
                    py = float(g(pt, "Y")) * 1000.0
                except Exception:
                    continue
                if math.hypot(px - jx, py - jy) < 0.02:
                    near.append(pt)
            for k in range(1, len(near)):
                model.ClearSelection2(True)
                near[0].Select2(False, 0)
                near[k].Select2(True, 0)
                model.SketchAddConstraints("sgCOINCIDENT")
        model.ClearSelection2(True)
    return str(sk)


def new_doc(s):
    m = s.new_part()
    try:
        m.Extension.SelectByID2("", "EDGE", 0, 0, 0, False, 0, EV(), 0)
    except Exception:
        pass
    m.ClearSelection2(True)
    return m


def rep(tag, m, expect=None):
    bx = [round(v, 1) for v in box_mm(m)]
    v = volume_mm3(m)
    print(f"    [{tag}] bbox={bx} 体积={v:.0f} 面={face_count(m)}", flush=True)
    LOG.append((tag, bx, round(v), face_count(m)))
    if expect:
        got = [round(bx[3] - bx[0], 1), round(bx[4] - bx[1], 1), round(bx[5] - bx[2], 1)]
        print(f"        外廓 {got}  期望 {expect}", flush=True)


# ==================================================================== 箱座
def build_base(s):
    print("[箱座]", flush=True)
    m = new_doc(s)
    # 1 主体块（含地脚凸缘整块）
    sk = rounded_rect(m, "前视基准面", BX0, BX1, BFY0, BFY1, 16)
    f = boss_z(m, sk, 160.0, False)
    print("  主体块", f is not None, flush=True)
    # 2 内腔
    sk = rounded_rect(m, "前视基准面", XC0, XC1, YI0, YI1, 6)
    f = cut_z(m, sk, 140.0, False)
    print("  内腔", f is not None, flush=True)
    # 3 外台阶（把凸缘以外的部分削到只剩 20 厚底板）
    sk = frame_rect(m, BX0, BX1, BFY0, BFY1, 16, XW0, XW1, YO0, YO1, 12)
    f = cut_z(m, sk, 140.0, False)
    print("  外台阶", f is not None, flush=True)
    rep("箱座毛坯", m)

    # 3b 地脚螺栓孔（必须在剖分面凸缘之前切，避免切穿凸缘）
    v0 = volume_mm3(m)
    f = cut_z(m, circles_front(m, [(xb, yb, 17.5) for xb, yb in FOOT]), 165.0, False)
    print(f"  地脚孔 {f is not None} 去料={v0 - volume_mm3(m):.0f}", flush=True)

    # 3c 加强筋（端壁、轴承座下方，先做再切座孔）
    for a in AX:
        y = a["y"]
        for xr in ((sx(X_CAV[0] - WALL - RIB_D), sx(X_CAV[0] - WALL) + 4.0),
                   (sx(X_CAV[1] + WALL) - 4.0, sx(X_CAV[1] + WALL + RIB_D))):
            sk = rect_added(m, "前视基准面", xr[0], xr[1], y - RIB_T / 2, y + RIB_T / 2)
            v0 = volume_mm3(m)
            f = boss_z(m, sk, 140.0, False)
            print(f"  筋 y={y} x={xr[0]:.0f} {f is not None} 加料={volume_mm3(m) - v0:.0f}",
                  flush=True)
    rep("+筋", m)


    # 4 剖分面凸缘（环形：外扩凸缘 - 内腔，避免把内腔顶面填实）
    sk = frame_rect(m, FX0, FX1, FY0, FY1, 16, XC0, XC1, YI0, YI1, 6)
    f = boss_z(m, sk, FLT, False)
    print("  剖分面凸缘", f is not None, flush=True)
    rep("+剖分面凸缘", m)

    # 5 轴承座凸台 + 座孔 + 端盖螺钉孔
    for a in AX:
        d, b, y = a["d_brg"], a["b"], a["y"]
        R = BOSS_R[d]
        dep = bore_depth(b)
        for side in (-1, 1):
            xf = sx(boss_face_x(a["no"], side))
            dep = (XC0 - xf) if side < 0 else (xf - XC1)
            p = ref_plane_x(m, xf)
            sk = half_disc_x(m, p, y, R, False)
            f = boss_x(m, sk, dep, side < 0)
            ok1 = f is not None
            sk = circles_x(m, p, [(0.0, y, float(d))])
            f = cut_x(m, sk, dep, side < 0)
            ok2 = f is not None
            pr = PCD_R[d]
            off = pr / math.sqrt(2.0)
            sk = circles_x(m, p, [(off, y - off, 6.8), (off, y + off, 6.8)])
            f = cut_x(m, sk, 14.0, side < 0)
            ok3 = f is not None
            print(f"  座{a['no']}-{'L' if side < 0 else 'R'} 凸台{ok1} 孔{ok2} 螺孔{ok3} "
                  f"face={xf - S:.1f}", flush=True)
    rep("+轴承座", m)

    # 6 剖分面螺栓孔 / 定位销孔
    its = [(xb, yb, db) for xb, db in BOLT_X for yb in BOLT_Y]
    its += [(xb, yb, 8.0) for xb, yb in PIN]
    v0 = volume_mm3(m)
    f = cut_z(m, circles_front(m, its), 14.0, False)
    print(f"  剖分面螺栓孔+销孔 {f is not None} 去料={v0 - volume_mm3(m):.0f}", flush=True)

    # 7 地脚螺栓孔

    # 9 回油沟（剖分面 3×2，沿内腔两侧长边，朝腔内开通）
    m.ClearSelection2(True)
    with sketch(m, "前视基准面") as sk:
        for yy in ((YI0 - 3.0, YI0), (YI1, YI1 + 3.0)):
            sketch_line(m, mm(XC0), mm(yy[0]), mm(XC1), mm(yy[0]))
            sketch_line(m, mm(XC1), mm(yy[0]), mm(XC1), mm(yy[1]))
            sketch_line(m, mm(XC1), mm(yy[1]), mm(XC0), mm(yy[1]))
            sketch_line(m, mm(XC0), mm(yy[1]), mm(XC0), mm(yy[0]))
    f = cut_z(m, str(sk), 2.0, False)
    print("  回油沟", f is not None, flush=True)

    # 10 油标孔 + 放油孔（Y=383 侧壁）
    # 油标：侧壁凸台 φ34×6（Z=-90 实际油面）+ M16 螺孔贯通
    p = ref_plane_y(m, YO1 + 6.0)
    sk = circles_y(m, p, [(sx(40.0), 90.0, 34.0)])
    f0 = cut_y(m, sk, 6.0, False)          # 先切同轴让位（无料则失败，无妨）
    if f0 is not None:
        m.ClearSelection2(True)
        f0.Select2(False, 0)
        m.EditDelete()
    sk = circles_y(m, p, [(sx(40.0), 90.0, 34.0)])
    f0 = boss_y(m, sk, 6.0, False)
    sk = circles_y(m, p, [(sx(40.0), 90.0, 16.5)])
    f = cut_y(m, sk, 30.0, False)
    ok1 = (f0 is not None) and (f is not None)
    sk = circles_y(m, p, [(sx(150.0), 130.0, 16.5)])     # 放油孔 Z=-130
    f = cut_y(m, sk, 30.0, False)
    ok2 = f is not None
    print(f"  油标凸台/孔 {ok1} 放油孔 {ok2}", flush=True)

    rep("箱座成品", m)
    return m



def circles_front(model, items):
    """前视类基准面多圆草图（AddToDB 防吞圆，坑 8.5）。items=[(x,y,d)]"""
    with sketch(model, "前视基准面") as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        for x, y, d in items:
            sketch_circle(model, mm(x), mm(y), mm(d / 2.0))
        try:
            sm.AddToDB = False
        except Exception:
            pass
    return str(sk)


def ref_plane_y(model, y_mm):
    if y_mm <= 0.2:
        raise ValueError(f"Y 偏距必须为正：{y_mm}")
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("上视基准面", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        ok = model.Extension.SelectByID2("Top Plane", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        raise RuntimeError("选不中上视基准面")
    f = model.FeatureManager.InsertRefPlane(8, mm(y_mm), 0, 0.0, 0, 0.0)
    if f is None:
        raise RuntimeError(f"Y 基准面失败 {y_mm}")
    pl = g(f, "GetSpecificFeature2")
    arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
    pos = round(arr[10] * 1000.0, 3)
    if abs(pos - y_mm) > 0.5:
        raise RuntimeError(f"Y 基准面位置异常 {pos} 期望 {y_mm}")
    model.ClearSelection2(True)
    return str(g(f, "Name"))


def circles_y(model, plane, items):
    """上视类基准面（法向 Y）：(u,v) = (X, -Z)。"""
    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        for u, v, d in items:
            sketch_circle(model, mm(u), mm(v), mm(d / 2.0))
        try:
            sm.AddToDB = False
        except Exception:
            pass
    return str(sk)


def boss_y(model, sk, depth_mm, pos_y):
    from sw_part import extrude_boss
    f = extrude_boss(model, sk, mm(depth_mm), direction=(not pos_y))
    if f is None:
        f = extrude_boss(model, sk, mm(depth_mm), direction=pos_y)
    return f


def cut_y(model, sk, depth_mm, pos_y):
    from sw_part import extrude_cut
    f = extrude_cut(model, sk, mm(depth_mm), direction=pos_y)
    if f is None:
        f = extrude_cut(model, sk, mm(depth_mm), direction=not pos_y)
    return f


# ==================================================================== 箱盖
def build_cover(s):
    print("[箱盖]", flush=True)
    m = new_doc(s)
    sk = rounded_rect(m, "前视基准面", XW0, XW1, YO0, YO1, 12)
    f = boss_z(m, sk, 123.0, True)
    print("  主体", f is not None, flush=True)
    sk = rounded_rect(m, "前视基准面", XC0, XC1, YI0, YI1, 6)
    f = cut_z(m, sk, 115.0, True)
    print("  内腔", f is not None, flush=True)
    rep("箱盖毛坯", m)

    sk = frame_rect(m, FX0, FX1, FY0, FY1, 16, XC0, XC1, YI0, YI1, 6)
    f = boss_z(m, sk, FLT, True)
    print("  剖分面凸缘", f is not None, flush=True)

    for a in AX:
        d, b, y = a["d_brg"], a["b"], a["y"]
        R = BOSS_R[d]
        for side in (-1, 1):
            xf = sx(boss_face_x(a["no"], side))
            dep = (XC0 - xf) if side < 0 else (xf - XC1)
            p = ref_plane_x(m, xf)
            sk = half_disc_x(m, p, y, R, True)
            f = boss_x(m, sk, dep, side < 0)
            ok1 = f is not None
            sk = circles_x(m, p, [(0.0, y, float(d))])
            f = cut_x(m, sk, dep, side < 0)
            ok2 = f is not None
            pr = PCD_R[d]
            off = pr / math.sqrt(2.0)
            sk = circles_x(m, p, [(-off, y - off, 6.8), (-off, y + off, 6.8)])
            f = cut_x(m, sk, 14.0, side < 0)
            ok3 = f is not None
            print(f"  座{a['no']}-{'L' if side < 0 else 'R'} 凸台{ok1} 孔{ok2} 螺孔{ok3}",
                  flush=True)
    rep("+轴承座", m)

    # 剖分面螺栓孔 / 销孔（向上）
    its = [(xb, yb, db) for xb, db in BOLT_X for yb in BOLT_Y]
    its += [(xb, yb, 8.0) for xb, yb in PIN]
    v0 = volume_mm3(m)
    f = cut_z(m, circles_front(m, its), 14.0, True)
    print(f"  螺栓孔+销孔 {f is not None} 去料={v0 - volume_mm3(m):.0f}", flush=True)

    # 视孔凸台 + 开口 + 螺孔（基准面 Z=123 / 128）
    VX, VY = sx(86.0), 125.0
    p123 = ref_plane_z(m, Z_TOP)
    p128 = ref_plane_z(m, Z_TOP + 5.0)
    sk = rounded_rect(m, p123, VX - 62, VX + 62, VY - 47, VY + 47, 10)
    f = boss_z(m, sk, 5.0, True)
    print("  视孔凸台", f is not None, flush=True)
    sk = rounded_rect(m, p128, VX - 48, VX + 48, VY - 33, VY + 33, 8)
    f = cut_z(m, sk, 13.0, False)
    print("  视孔口", f is not None, flush=True)
    with sketch(m, p128) as sk2:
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
    f = cut_z(m, str(sk2), 10.0, False)
    print("  视孔盖螺孔", f is not None, flush=True)

    # 吊耳 ×2（Z=123 起，高 32，φ20 起吊孔）
    for ye in (-20.0, 405.0):
        sk = rounded_rect(m, p123, VX - 18, VX + 18, ye - 12, ye + 12, 6)
        f = boss_z(m, sk, 32.0, True)
        ok1 = f is not None
        sk = circles_x(m, ref_plane_x(m, VX - 22.0), [(0.0, ye, 20.0)])
        f = cut_x(m, sk, 44.0, True)
        ok2 = f is not None
        print(f"  吊耳@{ye} 凸台{ok1} 孔{ok2}", flush=True)
    rep("箱盖成品", m)
    return m


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    os.makedirs(OUT, exist_ok=True)
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        if which in ("base", "both"):
            m = build_base(s)
            m.ForceRebuild3(False)
            m.ViewZoomtofit2()
            print("  保存:", s.save(m, os.path.join(OUT, "箱座.SLDPRT")), flush=True)
            s.sw.CloseDoc(m.GetTitle)
        if which in ("cover", "both"):
            m = build_cover(s)
            m.ForceRebuild3(False)
            m.ViewZoomtofit2()
            print("  保存:", s.save(m, os.path.join(OUT, "箱盖.SLDPRT")), flush=True)
            s.sw.CloseDoc(m.GetTitle)
    import json
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "box_log.json"),
              "w", encoding="utf-8") as fh:
        json.dump(LOG, fh, ensure_ascii=False, indent=1)
