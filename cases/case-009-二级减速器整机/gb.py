# -*- coding: utf-8 -*-
"""二级直齿圆柱齿轮减速器（题目4 第5组）——统一设计参数表 + 建模工具箱。

坐标约定（全局）：
  轴心线沿 X；Z=0 为剖分面；三轴心线都在 Z=0 内：高速轴 Y=0，中间轴 Y=125，低速轴 Y=260。
  箱座底面 Z=-160（中心高 160）。
箱体建模用"平移坐标系"：SX = X + 60（全部取正，规避 InsertRefPlane 负偏距失效）。
法向 X 基准面上：(u, v) = (-Z, Y)。
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from partlib import *          # noqa
from sw_connect import create_empty_dispatch_variant as EV
from sw_part import _ensure_sketch_selected


# ============================ 参数表 ============================
SHIFT = 60.0

WALL = 8.0
FLOOR = 20.0
X_CAV = (0.0, 172.0)
Y_IN = (-40.0, 375.0)
Y_OUT = (Y_IN[0] - WALL, Y_IN[1] + WALL)
Z_SPLIT = 0.0
Z_BASE = -160.0
Z_FLOOR = Z_BASE + FLOOR
Z_CEIL = 115.0
Z_TOP = Z_CEIL + WALL

AX = [
    {"no": 1, "name": "高速轴", "y": 0.0, "d_brg": 80, "code": "6208", "b": 18},
    {"no": 2, "name": "中间轴", "y": 125.0, "d_brg": 85, "code": "6209", "b": 19},
    {"no": 3, "name": "低速轴", "y": 260.0, "d_brg": 100, "code": "6211", "b": 21},
]
BOSS_R = {80: 62.0, 85: 65.0, 100: 75.0}
PCD_R = {80: 50.0, 85: 53.0, 100: 62.5}
COVER_D = {80: 120.0, 85: 126.0, 100: 145.0}
DISC_T = 3.0
STOP = 9.0
RELIEF = 1.0


def bore_depth(b):
    return b + DISC_T + STOP + RELIEF


def boss_face_x(ax_no, side):
    a = AX[ax_no - 1]
    d = bore_depth(a["b"])
    return X_CAV[0] - d if side < 0 else X_CAV[1] + d


G1 = (12.0, 72.0)
G2H = (12.0, 72.0)
G3 = (82.0, 157.0)
G4H = (80.0, 160.0)
BRG_L = {1: (-21.0, -3.0), 2: (-22.0, -3.0), 3: (-24.0, -3.0)}
BRG_R = {1: (175.0, 193.0), 2: (175.0, 194.0), 3: (175.0, 196.0)}

# 高速轴：按说明书 4.1 修订版六段 32/40/45/60/45/40，齿轮齿部 22~82（中心距左支点 64）
S1_PTS = [(-103, 0), (-103, 16), (-43, 16), (-43, 20), (9.5, 20), (9.5, 22.5),
          (22, 22.5), (22, 30), (82, 30), (82, 22.5), (163, 22.5), (163, 20),
          (193, 20), (193, 0)]
S1_RAD = [0, 0.5, 1.0, 0.5, 0, 0.5, 0, 0.5, 0.5, 1.0, 0.5, 0.5, 0.5, 0]
# 中间轴：按说明书 4.2 修订版五段 45/50/70/56/45，取消 φ52×2.5 轴肩，φ50 直通到 82
S2_PTS = [(-22, 0), (-22, 22.5), (9.5, 22.5), (9.5, 25), (82, 25), (82, 35),
          (157, 35), (157, 28), (160, 28), (160, 22.5), (194, 22.5), (194, 0)]
S2_RAD = [0, 0.5, 1.0, 0.5, 0.5, 0.5, 0.5, 1.0, 0.5, 0.5, 0.5, 0]
S3_PTS = [(-24, 0), (-24, 27.5), (76, 27.5), (76, 35), (80, 35), (80, 32.5),
          (160, 32.5), (160, 27.5), (196, 27.5), (196, 25), (216, 25),
          (216, 22.5), (300, 22.5), (300, 0)]
S3_RAD = [0, 0.5, 1.0, 0.5, 1.0, 0.5, 1.0, 0.5, 1.0, 0.5, 1.0, 0.5, 0.5, 0]


# ============================ 工具箱 ============================
def ref_plane_x(model, x_mm):
    if x_mm <= 0.2:
        raise ValueError(f"基准面偏距必须为正：{x_mm}")
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("右视基准面", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        ok = model.Extension.SelectByID2("Right Plane", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        raise RuntimeError("选不中右视基准面")
    f = model.FeatureManager.InsertRefPlane(8, mm(x_mm), 0, 0.0, 0, 0.0)
    if f is None:
        raise RuntimeError(f"基准面创建失败 x={x_mm}")
    pl = g(f, "GetSpecificFeature2")
    arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
    pos = round(arr[9] * 1000.0, 3)
    if abs(pos - x_mm) > 0.5:
        raise RuntimeError(f"基准面位置异常 {pos} 期望 {x_mm}")
    model.ClearSelection2(True)
    return str(g(f, "Name"))


def _db(on):
    sm = None
    return None


def rounded_rect(model, plane, x0, x1, y0, y1, r):
    """圆角矩形（逆时针）。平面法向 Z，草图 x→X、y→Y。"""
    if r <= 0:
        with sketch(model, plane) as sk:
            sketch_line(model, mm(x0), mm(y0), mm(x1), mm(y0))
            sketch_line(model, mm(x1), mm(y0), mm(x1), mm(y1))
            sketch_line(model, mm(x1), mm(y1), mm(x0), mm(y1))
            sketch_line(model, mm(x0), mm(y1), mm(x0), mm(y0))
        return str(sk)
    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        sketch_line(model, mm(x0 + r), mm(y0), mm(x1 - r), mm(y0))
        sketch_arc(model, mm(x1 - r), mm(y0 + r), mm(x1 - r), mm(y0),
                   mm(x1), mm(y0 + r), 1)
        sketch_line(model, mm(x1), mm(y0 + r), mm(x1), mm(y1 - r))
        sketch_arc(model, mm(x1 - r), mm(y1 - r), mm(x1), mm(y1 - r),
                   mm(x1 - r), mm(y1), 1)
        sketch_line(model, mm(x1 - r), mm(y1), mm(x0 + r), mm(y1))
        sketch_arc(model, mm(x0 + r), mm(y1 - r), mm(x0 + r), mm(y1),
                   mm(x0), mm(y1 - r), 1)
        sketch_line(model, mm(x0), mm(y1 - r), mm(x0), mm(y0 + r))
        sketch_arc(model, mm(x0 + r), mm(y0 + r), mm(x0), mm(y0 + r),
                   mm(x0 + r), mm(y0), 1)
        try:
            sm.AddToDB = False
        except Exception:
            pass
    ft = g(model, "FeatureByName", str(sk))
    obj = g(ft, "GetSpecificFeature2")
    cs = g(obj, "GetSketchContours") or []
    if len(cs) != 1:
        raise RuntimeError(f"圆角矩形未闭合：{len(cs)}")
    return str(sk)


def half_disc_x(model, plane, cy, R, upper):
    """法向 X 基准面上的半圆盘，(u,v)=(-Z,Y)。upper=False → Z<0。"""
    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        sketch_line(model, 0.0, mm(cy - R), 0.0, mm(cy + R))
        if upper:
            sketch_arc(model, 0.0, mm(cy), 0.0, mm(cy - R), 0.0, mm(cy + R), -1)
        else:
            sketch_arc(model, 0.0, mm(cy), 0.0, mm(cy - R), 0.0, mm(cy + R), 1)
        try:
            sm.AddToDB = False
        except Exception:
            pass
    ft = g(model, "FeatureByName", str(sk))
    obj = g(ft, "GetSpecificFeature2")
    cs = g(obj, "GetSketchContours") or []
    if len(cs) != 1:
        raise RuntimeError(f"半圆盘未闭合：{len(cs)} cy={cy} R={R} up={upper}")
    return str(sk)


def circles_x(model, plane, items):
    """法向 X 基准面上画圆。items=[(u, v, d)]，(u,v)=(-Z,Y)。"""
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


def _retry(fn, sk, d, pos, merge=None):
    """先按给定方向，失败则反向重试。返回 (feature, 实际pos)。"""
    if merge is None:
        f = fn(sk, d, pos)
    else:
        f = fn(sk, d, pos, merge)
    if f is not None:
        return f, pos
    if merge is None:
        f = fn(sk, d, not pos)
    else:
        f = fn(sk, d, not pos, merge)
    return f, (not pos)


def cut_x(model, sk, depth_mm, pos_x):
    """沿 X 切除。pos_x=True → 朝 +X。depth 0 = 贯穿。"""
    from sw_part import extrude_cut
    f, _ = _retry(lambda a, b, c: extrude_cut(model, a, mm(b) if b else 0, direction=c),
                  sk, depth_mm, pos_x)
    return f


def boss_x(model, sk, depth_mm, pos_x):
    from sw_part import extrude_boss
    f, _ = _retry(lambda a, b, c: extrude_boss(model, a, mm(b), direction=c),
                  sk, depth_mm, not pos_x)
    return f


def cut_z(model, sk, depth_mm, pos_z):
    from sw_part import extrude_cut
    f, _ = _retry(lambda a, b, c: extrude_cut(model, a, mm(b), direction=c),
                  sk, depth_mm, pos_z)
    return f


def boss_z(model, sk, depth_mm, pos_z):
    from sw_part import extrude_boss
    f, _ = _retry(lambda a, b, c: extrude_boss(model, a, mm(b), direction=c),
                  sk, depth_mm, not pos_z)
    return f


def ref_plane_z(model, z_mm):
    """平行于前视基准面、位于 z=z_mm 的基准面（要求 z_mm>0）。返回名称。"""
    if z_mm <= 0.2:
        raise ValueError(f"Z 偏距必须为正：{z_mm}")
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        ok = model.Extension.SelectByID2("Front Plane", "PLANE", 0, 0, 0, False, 0, EV(), 0)
    if not ok:
        raise RuntimeError("选不中前视基准面")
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
