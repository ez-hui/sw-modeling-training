# -*- coding: utf-8 -*-
"""减速器非标件建模基础库（在 solidworks-automation 驱动之上）。

坐标约定（与任务书 §2 一致）：
  轴类   ：轴线沿 +X，原点在左端面圆心
  齿轮类 ：轴线沿 +Z，原点在前端面圆心，齿宽沿 +Z
  端盖类 ：轴线沿 +Z，原点在凸缘外端面圆心，凸缘向 -Z、插入段向 +Z
  小件   ：套筒/挡油环同轴 X；视孔盖厚度沿 Z，原点在底面中心

实测环境映射（probe2/probe3）：
  前视基准面 草图 x→世界 X，y→世界 Y；拉伸默认 -Z
  上视基准面 草图 x→世界 X，y→世界 -Z；默认 -Y
  右视基准面 草图 x→世界 -Z，y→世界 +Y；默认 -X
"""
import math
import os
import sys

sys.path.insert(0, r"solidworks-automation\scripts")
sys.path.insert(0, r".\tools")

from sw_bootstrap import ensure_sw_path

ensure_sw_path()

from sw_connect import mm, get_com_member as g                          # noqa: E402
from sw_session import SolidWorksSession                                # noqa: E402
from sw_part import (sketch, sketch_circle, sketch_line, sketch_arc,    # noqa: E402
                     extrude_boss, extrude_cut, revolve_boss, chamfer, fillet)
from sw_pattern import circular_pattern                                 # noqa: E402

TWO_PI = 2.0 * math.pi


# ---------------- 量测 ----------------
def boxes_mm(model):
    out = []
    for b in model.GetBodies2(0, False) or []:
        out.append([round(float(x) * 1000.0, 3) for x in (g(b, "GetBodyBox") or [])])
    return out


def box_mm(model):
    bs = boxes_mm(model)
    if not bs:
        return None
    return ([min(b[i] for b in bs) for i in range(3)]
            + [max(b[i + 3] for b in bs) for i in range(3)])


def volume_mm3(model):
    v = 0.0
    for b in model.GetBodies2(0, False) or []:
        p = [float(x) for x in (g(b, "GetMassProperties", 7800.0) or [])]
        if len(p) >= 4:
            v += p[3]
    return round(v * 1e9, 2)


def face_count(model):
    return sum(len(g(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def size_mm(model):
    b = box_mm(model)
    if not b:
        return None
    return [round(b[3] - b[0], 3), round(b[4] - b[1], 3), round(b[5] - b[2], 3)]


# ---------------- 几何工具 ----------------
def polar(r, deg):
    a = math.radians(deg)
    return r * math.cos(a), r * math.sin(a)


def arc_points(c, p1, p2, radius, n=24):
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
    d = (a2 - a1) % (2 * math.pi)
    if d > math.pi:
        d -= 2 * math.pi
    return [(c[0] + radius * math.cos(a1 + d * i / n),
             c[1] + radius * math.sin(a1 + d * i / n)) for i in range(n + 1)]


def arc_direction(c, p1, p2):
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
    return 1 if ((a2 - a1) % (2 * math.pi)) < math.pi else -1


# ---------------- 旋转体（含圆角/倒角的折线轮廓） ----------------
def _poly_area(poly):
    return 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2)
                     in zip(poly, poly[1:] + poly[:1]))



def add_profile_constraints(model):
    """给当前草图的线段补水平/竖直约束，并把轮廓起点锁到原点。"""
    from sw_connect import create_empty_dispatch_variant as EV
    sk = g(model.SketchManager, "ActiveSketch")
    if sk is None:
        return 0, 0, False
    nh = nv = 0
    for sg in g(sk, "GetSketchSegments") or []:
        try:
            a = g(sg, "GetStartPoint2")
            b = g(sg, "GetEndPoint2")
            ax, ay = float(g(a, "X")), float(g(a, "Y"))
            bx, by = float(g(b, "X")), float(g(b, "Y"))
        except Exception:
            continue
        model.ClearSelection2(True)
        sg.Select2(False, 0)
        if abs(ay - by) < 1e-9:
            model.SketchAddConstraints("sgHORIZONTAL")
            nh += 1
        elif abs(ax - bx) < 1e-9:
            model.SketchAddConstraints("sgVERTICAL")
            nv += 1
    fixed = False
    for pt in g(sk, "GetSketchPoints2") or []:
        try:
            px = float(g(pt, "X"))
            py = float(g(pt, "Y"))
        except Exception:
            continue
        if abs(px) < 1e-9 and abs(py) < 1e-9:
            model.ClearSelection2(True)
            ok = model.Extension.SelectByID2("", "EXTSKETCHPOINT", 0, 0, 0,
                                             False, 0, EV(), 0)
            pt.Select2(True, 0)
            if ok:
                model.SketchAddConstraints("sgCOINCIDENT")
                fixed = True
            break
    model.ClearSelection2(True)
    return nh, nv, fixed


def add_profile_dims(model, cl_seg=None, dy_off=10.0, dx_off=10.0):
    """在当前草图内加驱动尺寸：每条水平轮廓线 -> 直径 + 长度。

    必须配合 app.SetUserPreferenceToggle(swInputDimValOnCreate=False)，
    否则每加一条都会弹出数值输入框。
    """
    sk = g(model.SketchManager, "ActiveSketch")
    if sk is None:
        return 0, 0
    segs = g(sk, "GetSketchSegments") or []
    lines = []       # 水平轮廓线（标直径 + 长度）
    slants = []      # 倒角斜线（只标长度，用于消自由度）
    ymin = 0.0
    for sg in segs:
        try:
            a = g(sg, "GetStartPoint2")
            b = g(sg, "GetEndPoint2")
            ax, ay = float(g(a, "X")), float(g(a, "Y"))
            bx, by = float(g(b, "X")), float(g(b, "Y"))
        except Exception:
            continue
        if abs(bx - ax) < 1e-6 and abs(by - ay) < 1e-6:
            continue
        if abs(ay) < 1e-6 and abs(by) < 1e-6:
            continue                      # 轴线上的闭合底边
        if ay < ymin:
            ymin = min(ay, by)
        if abs(ay - by) < 1e-9:
            if abs(bx - ax) > 1e-6:
                lines.append((sg, ax, bx, ay))
        elif abs(bx - ax) > 1e-9:
            slants.append((sg, ax, bx, ay))
    if not lines:
        return 0, 0

    n_d = n_l = 0
    for sg, ax, bx, ay in lines:
        mx = (ax + bx) / 2.0
        model.ClearSelection2(True)
        sg.Select2(False, 0)
        if cl_seg is not None:
            cl_seg.Select2(True, 0)
        try:
            d = model.AddDimension2(mx, ay + dy_off / 1000.0, 0)
        except Exception:
            d = None
        if d is not None:
            try:
                v0 = float(g(d, "SystemValue"))
                t0 = int(g(d, "Type2"))
                d.Type2 = 15          # swDiametricLinearDimension
                v1 = float(g(d, "SystemValue"))
                if abs(v1 - 2.0 * v0) > 0.02 * max(1.0, abs(v0)):
                    d.Type2 = t0
                else:
                    n_d += 1
            except Exception:
                n_d += 1
    for sg, ax, bx, ay in lines + slants:
        mx = (ax + bx) / 2.0
        model.ClearSelection2(True)
        sg.Select2(False, 0)
        try:
            d = model.AddDimension2(mx, ymin - dx_off / 1000.0, 0)
            if d is not None:
                n_l += 1
        except Exception:
            pass
    model.ClearSelection2(True)
    return n_d, n_l


def revolve_profile(model, pts, radii=None, plane="Front Plane", centerline=None,
                   angle=TWO_PI, name=None, add_dims=False):
    """在指定基准面画闭合轮廓（可带圆角）并绕中心线旋转 360°。

    pts: [(u, v)] 闭合折线（不给闭合点，自动收尾）
    radii: 每个顶点的圆角半径（同单位 mm），None 表示全尖角
    centerline: ((u1,v1),(u2,v2))；None 时按 X 轴自动生成
    """
    if abs(pts[0][0] - pts[-1][0]) < 1e-9 and abs(pts[0][1] - pts[-1][1]) < 1e-9:
        pts = pts[:-1]
    n = len(pts)
    radii = radii or [0.0] * n
    if len(radii) < n:
        radii = list(radii) + [0.0] * (n - len(radii))

    # 计算每个顶点的入切点/出切点，再闭合绘制
    ent = []
    for i in range(n):
        p_prev = pts[(i - 1) % n]
        p = pts[i]
        p_next = pts[(i + 1) % n]
        R = radii[i]
        v1 = (p[0] - p_prev[0], p[1] - p_prev[1])
        v2 = (p_next[0] - p[0], p_next[1] - p[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        d1 = (v1[0] / l1, v1[1] / l1) if l1 > 1e-12 else (0, 0)
        d2 = (v2[0] / l2, v2[1] / l2) if l2 > 1e-12 else (0, 0)
        if R <= 0 or l1 < 1e-9 or l2 < 1e-9:
            ent.append({"p": p, "R": 0.0})
            continue
        cosang = max(-1.0, min(1.0, -(d1[0] * d2[0] + d1[1] * d2[1])))
        ang = math.acos(cosang)
        t = R / math.tan(ang / 2.0)
        tmax = 0.45 * min(l1, l2)
        if t > tmax:
            t = tmax
            R = t * math.tan(ang / 2.0)
        a = (p[0] - d1[0] * t, p[1] - d1[1] * t)
        b = (p[0] + d2[0] * t, p[1] + d2[1] * t)
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        sgn = 1.0 if cross > 0 else -1.0
        c = (a[0] - d1[1] * sgn * R, a[1] + d1[0] * sgn * R)
        ent.append({"p": p, "R": R, "a": a, "b": b, "c": c, "sgn": sgn})

    def start_of(e):
        return e["a"] if e["R"] > 0 else e["p"]

    def end_of(e):
        return e["b"] if e["R"] > 0 else e["p"]

    def near(p, q, eps=1e-9):
        return math.hypot(p[0] - q[0], p[1] - q[1]) <= eps

    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True          # 关掉自动推理，保证坐标精确（坑清单第 10 条）
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        cur = start_of(ent[0])
        for i in range(n):
            e = ent[i]
            if not near(cur, start_of(e)):
                sketch_line(model, mm(cur[0]), mm(cur[1]),
                            mm(start_of(e)[0]), mm(start_of(e)[1]))
            if e["R"] > 0:
                sketch_arc(model, mm(e["c"][0]), mm(e["c"][1]),
                           mm(e["a"][0]), mm(e["a"][1]),
                           mm(e["b"][0]), mm(e["b"][1]), 1 if e["sgn"] > 0 else -1)
            cur = end_of(e)
            nxt = start_of(ent[(i + 1) % n])
            if not near(cur, nxt):
                sketch_line(model, mm(cur[0]), mm(cur[1]), mm(nxt[0]), mm(nxt[1]))
                cur = nxt
        junctions = [start_of(e) for e in ent]
        active = sm.ActiveSketch
        allpts = g(active, "GetSketchPoints2") or []
        for jx, jy in junctions:
            nearpts = []
            for pt in allpts:
                try:
                    px = float(g(pt, "X")) * 1000.0
                    py = float(g(pt, "Y")) * 1000.0
                except Exception:
                    continue
                if math.hypot(px - jx, py - jy) < 0.02:
                    nearpts.append(pt)
            for k in range(1, len(nearpts)):
                model.ClearSelection2(True)
                nearpts[0].Select2(False, 0)
                nearpts[k].Select2(True, 0)
                model.SketchAddConstraints("sgCOINCIDENT")
        model.ClearSelection2(True)
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass
        if centerline is None:
            u0 = min(p[0] for p in pts)
            u1 = max(p[0] for p in pts)
            centerline = ((u0 - 5, 0.0), (u1 + 5, 0.0))
        cl_seg = model.SketchManager.CreateCenterLine(
            mm(centerline[0][0]), mm(centerline[0][1]), 0,
            mm(centerline[1][0]), mm(centerline[1][1]), 0)
        if add_dims:
            nh, nv, fx = add_profile_constraints(model)
            nd, nl = add_profile_dims(model, cl_seg)
            act = g(model.SketchManager, "ActiveSketch")
            try:
                st = int(g(act, "GetConstrainedStatus"))
            except Exception:
                st = None
            print(f"    草图标注: 直径{nd} 长度{nl} 约束H{nh}/V{nv} 原点{fx} 状态={st}", flush=True)

    ft = g(model, "FeatureByName", str(sk))
    obj = g(ft, "GetSpecificFeature2")
    cs = g(obj, "GetSketchContours") or []
    if len(cs) != 1:
        raise RuntimeError(f"轮廓未闭合：{len(cs)} 个闭合轮廓（{name or plane}）")
    f = revolve_boss(model, sk, angle)
    if f is None:
        raise RuntimeError(f"旋转失败：{name or plane}")
    if name:
        f.Name = name
    return f


# ---------------- 圆周边线选择 / 倒角 ----------------
def select_circle_edges(model, dia_mm, coord_mm, axis="z", tol=0.35, append=False):
    if not append:
        model.ClearSelection2(True)
    target = dia_mm / 2.0
    idx = {"x": 0, "y": 1, "z": 2}[axis]
    seen, n = set(), 0
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            for edge in g(face, "GetEdges") or []:
                try:
                    curve = g(edge, "GetCurve")
                    if curve is None or not bool(g(curve, "IsCircle")):
                        continue
                    cp = [float(v) for v in (g(curve, "CircleParams") or [])]
                    if len(cp) != 7:
                        continue
                    if abs(cp[6] * 1000.0 - target) > tol:
                        continue
                    if abs(cp[idx] * 1000.0 - coord_mm) > tol:
                        continue
                    key = (round(cp[0] * 1e6), round(cp[1] * 1e6), round(cp[2] * 1e6))
                    if key in seen:
                        continue
                    seen.add(key)
                    edge.Select2(True, 0)
                    n += 1
                except Exception:
                    continue
    return n


def chamfer_circles(model, dia, coord, axis="z", dist=1.0, tol=0.35, name=None):
    n = select_circle_edges(model, dia, coord, axis=axis, tol=tol)
    if n == 0:
        return None
    f = chamfer(model, mm(dist))
    if f is not None and name:
        f.Name = name
    return f


# ---------------- 键槽 ----------------

def plane_with_normal(model, axis="y", through_origin=True):
    """按法向找基准面（Toolbox 零件的标准面被改名成 Plane1/2/3）。"""
    idx = {"x": 0, "y": 1, "z": 2}[axis]
    hits = []
    for f in model.FeatureManager.GetFeatures(False) or []:
        if str(g(f, "GetTypeName2")) != "RefPlane":
            continue
        pl = g(f, "GetSpecificFeature2")
        arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
        if len(arr) < 12:
            continue
        n = (arr[2], arr[5], arr[8])
        if abs(n[idx]) < 0.999:
            continue
        off = abs(arr[9]) + abs(arr[10]) + abs(arr[11])
        if through_origin and off > 1e-6:
            continue
        hits.append(str(g(f, "Name")))
    if not hits:
        raise RuntimeError(f"找不到法向为 {axis} 的基准面")
    return hits[0]



def sketch_rounded_slot(model, plane, x1, x2, R):
    """在 plane 上画腰形（圆头槽）闭合轮廓，长轴沿草图 x，返回草图名。"""
    junc = [(x1 + R, -R), (x2 - R, -R), (x2 - R, R), (x1 + R, R)]
    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        sketch_line(model, mm(x1 + R), mm(-R), mm(x2 - R), mm(-R))
        sketch_arc(model, mm(x2 - R), 0.0, mm(x2 - R), mm(-R), mm(x2 - R), mm(R), 1)
        sketch_line(model, mm(x2 - R), mm(R), mm(x1 + R), mm(R))
        sketch_arc(model, mm(x1 + R), 0.0, mm(x1 + R), mm(R), mm(x1 + R), mm(-R), 1)
        pts = g(sm.ActiveSketch, "GetSketchPoints2") or []
        for jx, jy in junc:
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
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass
    ft = g(model, "FeatureByName", str(sk))
    obj = g(ft, "GetSpecificFeature2")
    cs = g(obj, "GetSketchContours") or []
    if len(cs) != 1:
        raise RuntimeError(f"腰形轮廓未闭合：{len(cs)} 个")
    return str(sk)


def keyway_round_ends(model, width, tol=0.3):
    """找圆头槽两端的半圆柱面（半径=槽宽/2、轴线沿 Y），返回其 X 中心。"""
    R = width / 2.0
    out = []
    for body in model.GetBodies2(0, False) or []:
        for f in g(body, "GetFaces") or []:
            try:
                surf = g(f, "GetSurface")
                if surf is None or not bool(g(surf, "IsCylinder")):
                    continue
                cp = [float(v) for v in (g(surf, "CylinderParams") or [])]
                if len(cp) < 7 or abs(cp[6] * 1000.0 - R) > tol:
                    continue
                if abs(abs(cp[4]) - 1.0) > 5e-2:
                    continue
                bx = [float(v) * 1000.0 for v in (g(f, "GetBox") or [])]
                out.append(round((bx[0] + bx[3]) / 2.0, 2))
            except Exception:
                continue
    return sorted(out)


def cut_keyway_x_round(model, x1, x2, r_bottom, width, r_shaft=None,
                       name=None, plane=None):
    """轴类键槽（标准圆头槽）：两端半圆 R=width/2，槽总长 = x2-x1。

    在上视基准面（X-Z）画腰形（两直边+两半圆），从 y=r_bottom 沿 +Y 贯穿切除，
    等价于 φb 立铣刀铣出的键槽。
    """
    from sw_part import _ensure_sketch_selected
    R = width / 2.0
    plane = plane or plane_with_normal(model, "y")
    v0 = volume_mm3(model)
    sk = sketch_rounded_slot(model, plane, x1, x2, R)
    _ensure_sketch_selected(model, sk)

    depth = (r_shaft - r_bottom + 5.0) if r_shaft else (r_bottom + 20.0)

    def make(dir_flag, flip_start):
        return model.FeatureManager.FeatureCut4(
            True, False, dir_flag,
            0, 0, mm(depth), 0.0,
            False, False, False, False, 0.0, 0.0,
            False, False, False, False, False,
            True, True, False, False, False,
            3, mm(r_bottom), flip_start, False)

    # 半圆柱面的包围盒中心 = x1 + R/2（不是圆心 x1+R）
    exp = (x1 + R / 2.0, x2 - R / 2.0)
    f = make(True, False)
    ends = keyway_round_ends(model, width)
    ok = (f is not None and len(ends) >= 2
          and abs(ends[0] - exp[0]) < 0.6 and abs(ends[-1] - exp[1]) < 0.6)
    if not ok:
        if f is not None:
            try:
                model.ClearSelection2(True)
                f.Select2(False, 0)
                model.EditDelete()
            except Exception:
                pass
        f = make(True, True)
        ends = keyway_round_ends(model, width)
        ok = (f is not None and len(ends) >= 2
              and abs(ends[0] - exp[0]) < 0.6 and abs(ends[-1] - exp[1]) < 0.6)
    if not ok:
        raise RuntimeError(f"圆头键槽切除异常：ends={ends} 期望{exp}")
    dv = v0 - volume_mm3(model)
    if name:
        f.Name = name
    return f, ends, round(dv, 1)


def cut_keyway_x(model, x1, x2, r_bottom, width, name=None, plane=None):
    """轴类键槽：X 轴，槽宽沿 ±Z 对称，槽底半径 r_bottom。"""
    r_top = r_bottom + 12.0
    with sketch(model, plane or "Front Plane") as sk:
        sketch_line(model, mm(x1), mm(r_bottom), mm(x2), mm(r_bottom))
        sketch_line(model, mm(x2), mm(r_bottom), mm(x2), mm(r_top))
        sketch_line(model, mm(x2), mm(r_top), mm(x1), mm(r_top))
        sketch_line(model, mm(x1), mm(r_top), mm(x1), mm(r_bottom))
    f = extrude_cut(model, sk, mm(width / 2.0), both_directions=True)
    if f is None:
        raise RuntimeError("键槽切除失败")
    if name:
        f.Name = name
    return f


def keyway_face_z(model, y_bottom, tol=0.05):
    """读键槽底面（法向 ±Y、位于 y_bottom 的平面）的 z 范围，用于位置校核。"""
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            try:
                surf = g(face, "GetSurface")
                if surf is None or not bool(g(surf, "IsPlane")):
                    continue
                pp = [float(v) for v in (g(surf, "PlaneParams") or [])]
                if len(pp) < 6:
                    continue
                if abs(abs(pp[1]) - 1.0) > 1e-3:
                    continue
                if abs(pp[4] * 1000.0 - y_bottom) > tol:
                    continue
                bx = [float(v) * 1000.0 for v in (g(face, "GetBox") or [])]
                if len(bx) >= 6:
                    return round(bx[2], 3), round(bx[5], 3)
            except Exception:
                continue
    return None


def cut_keyway_z_blind(model, y_bottom, width, z_start, length, plane="Front Plane",
                       name=None):
    """毂孔键槽：从前视基准面出发，切除起点偏移 z_start、深度 length（沿 +Z）。"""
    with sketch(model, plane) as sk:
        sketch_line(model, mm(-width / 2.0), 0.0, mm(-width / 2.0), mm(y_bottom))
        sketch_line(model, mm(-width / 2.0), mm(y_bottom), mm(width / 2.0), mm(y_bottom))
        sketch_line(model, mm(width / 2.0), mm(y_bottom), mm(width / 2.0), 0.0)
        sketch_line(model, mm(width / 2.0), 0.0, mm(-width / 2.0), 0.0)

    from sw_part import _ensure_sketch_selected
    _ensure_sketch_selected(model, sk)

    def make(flip_start):
        return model.FeatureManager.FeatureCut4(
            True, False, True,          # Sd 单向, Flip False, Dir True(+Z)
            0, 0, mm(length), 0.0,
            False, False, False, False, 0.0, 0.0,
            False, False, False, False, False,
            True, True, False, False, False,
            3, mm(z_start), flip_start, False)

    f = make(False)
    got = keyway_face_z(model, y_bottom)
    if got is None or abs(got[0] - z_start) > 0.3:
        # 起点方向反了：撤销重来
        if f is not None:
            try:
                model.ClearSelection2(True)
                f.Select2(False, 0)
                model.EditDelete()
            except Exception:
                pass
            got2 = keyway_face_z(model, y_bottom)
            if got2 is not None:
                # 原特征删除失败，直接报错，避免叠切
                raise RuntimeError(f"键槽起点方向错误且无法回退：{got2}")
        f = make(True)
        got = keyway_face_z(model, y_bottom)
        if f is None or got is None or abs(got[0] - z_start) > 0.3:
            raise RuntimeError(f"键槽位置异常：{got} 期望起点 {z_start}")
    if name:
        f.Name = name
    return f, got


def ref_plane_z(model, z_mm):
    """建一个平行于前视基准面、位于 z=z_mm 的基准面，返回 (名称, 实际z)。"""
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0,
                                     _empty_variant(), 0)
    if not ok:
        ok = model.Extension.SelectByID2("Front Plane", "PLANE", 0, 0, 0, False, 0,
                                         _empty_variant(), 0)
    if not ok:
        raise RuntimeError("选不中前视基准面")
    f = model.FeatureManager.InsertRefPlane(8, mm(z_mm), 0, 0.0, 0, 0.0)
    if f is None:
        raise RuntimeError("基准面创建失败")
    pl = g(f, "GetSpecificFeature2")
    arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
    zpos = round(arr[11] * 1000.0, 3) if len(arr) >= 12 else None
    if zpos is None or abs(zpos - z_mm) > 0.5:
        raise RuntimeError(f"基准面位置异常：{zpos} 期望 {z_mm}")
    model.ClearSelection2(True)
    return str(g(f, "Name")), zpos


def _empty_variant():
    from sw_connect import create_empty_dispatch_variant
    return create_empty_dispatch_variant()


def cut_through_circles(model, plane, circles, name=None, both=True):
    """在 plane 上画若干圆并双向完全贯穿切除。circles=[(x,y,d)]"""
    with sketch(model, plane) as sk:
        for x, y, d in circles:
            sketch_circle(model, mm(x), mm(y), mm(d / 2.0))
    f = extrude_cut(model, sk, 0, both_directions=both)
    if f is None:
        raise RuntimeError("孔切除失败")
    if name:
        f.Name = name
    return f


def extrude_annulus(model, plane, d_out, d_in, depth, direction=True,
                    start_offset=0.0, name=None):
    with sketch(model, plane) as sk:
        sketch_circle(model, 0, 0, mm(d_out / 2.0))
        sketch_circle(model, 0, 0, mm(d_in / 2.0))
    f = extrude_boss(model, sk, mm(depth), direction=direction,
                     start_offset=mm(start_offset))
    if f is None:
        raise RuntimeError("环形拉伸失败")
    if name:
        f.Name = name
    return f


def extrude_disc(model, plane, d, depth, direction=True, start_offset=0.0, name=None):
    with sketch(model, plane) as sk:
        sketch_circle(model, 0, 0, mm(d / 2.0))
    f = extrude_boss(model, sk, mm(depth), direction=direction,
                     start_offset=mm(start_offset))
    if f is None:
        raise RuntimeError("圆盘拉伸失败")
    if name:
        f.Name = name
    return f


# ---------------- 渐开线齿槽 ----------------
def gear_gap(m, z, alpha=20.0, dra=0.02, backlash=0.0):
    """backlash: 单侧齿厚减薄量(mm)，使齿槽变宽形成齿侧间隙，默认 0=理论零侧隙。"""
    d = m * z
    da = (z + 2) * m
    df = (z - 2.5) * m
    db = d * math.cos(math.radians(alpha))
    rb, ra, rf = db / 2.0, da / 2.0, df / 2.0
    half = 90.0 / z
    inv_a = math.degrees(math.tan(math.radians(alpha)) - math.radians(alpha))
    phi = 90.0 + half - inv_a
    if backlash > 0.0:
        phi += math.degrees(backlash / (d / 2.0))
    r_cut = ra + dra
    t_tip = math.sqrt((r_cut / rb) ** 2 - 1.0)

    def inv(r):
        t = math.sqrt(max(0.0, (r / rb) ** 2 - 1.0))
        return math.degrees(t - math.atan(t))

    branch = "rf>rb" if rf > rb else "rf<rb"
    t0 = math.sqrt(max(0.0, (rf / rb) ** 2 - 1.0)) if branch == "rf>rb" else 0.0
    tip_l = phi + inv(r_cut)
    tip_r = 180.0 - tip_l
    if branch == "rf>rb":
        root_l = phi + inv(rf)
        root_r = 180.0 - root_l
    else:
        root_l, root_r = phi, 180.0 - phi

    poly = []
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))

    def inv_point(t):
        x0 = rb * (math.cos(t) + t * math.sin(t))
        y0 = rb * (math.sin(t) - t * math.cos(t))
        return (x0 * c - y0 * s, x0 * s + y0 * c)

    n = 200
    for i in range(n + 1):
        t = t0 + (t_tip - t0) * i / n
        poly.append(inv_point(t))
    poly += arc_points((0.0, 0.0), polar(r_cut, tip_l), polar(r_cut, tip_r), r_cut, 60)[1:]
    right = [inv_point(t0 + (t_tip - t0) * i / n) for i in range(n + 1)]
    poly += [(-x, y) for (x, y) in reversed(right)][1:]
    poly += arc_points((0.0, 0.0), polar(rf, root_r), polar(rf, root_l), rf, 40)[1:]

    return {
        "m": m, "z": z, "alpha": alpha, "d": d, "da": da, "df": df, "db": db,
        "rb": rb, "ra": ra, "rf": rf, "phi": phi, "r_cut": r_cut,
        "t_tip": t_tip, "t0": t0, "branch": branch,
        "tip_l": tip_l, "tip_r": tip_r, "root_l": root_l, "root_r": root_r,
        "area": abs(_poly_area(poly)), "poly": poly,
    }


def build_gear_gap_sketch(model, plane, m, z, alpha=20.0, backlash=0.0):
    """在 plane 上画单齿槽闭合轮廓（方程式渐开线），返回 (草图名, 参数)。"""
    pr = gear_gap(m, z, alpha, 0.02, backlash)
    add_globals(model, [
        ("m", f"{m}", "模数"),
        ("z", f"{z}", "齿数"),
        ("alpha", f"{alpha}", "齿形角"),
        ("d", '"m"*"z"', "分度圆"),
        ("da", '("z"+2)*"m"', "齿顶圆"),
        ("df", '("z"-2.5)*"m"', "齿根圆"),
        ("db", '"d"*cos("alpha")', "基圆"),
        ("rb", '"db"/2', "基圆半径"),
        ("ra", '"da"/2', "齿顶半径"),
        ("rf", '"df"/2', "齿根半径"),
        ("phi", '90+90/"z"-(tan("alpha")*180/pi-"alpha")', "渐开线起点旋转角"),
        ("dra", "0.02", "齿顶余量"),
        ("t2", 'sqr((("ra"+"dra")/"rb")^2-1)', "渐开线参数上限"),
    ])
    rb = pr["rb"]
    phi = pr["phi"]
    c_phi = math.cos(math.radians(phi))
    s_phi = math.sin(math.radians(phi))
    ax = '"rb"*(cos(t)+t*sin(t))'
    by = '"rb"*(sin(t)-t*cos(t))'
    xl = f'({ax})*{c_phi:.15f} - ({by})*{s_phi:.15f}'
    yl = f'({ax})*{s_phi:.15f} + ({by})*{c_phi:.15f}'

    with sketch(model, plane) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        rng_start = "0" if pr["branch"] == "rf<rb" else f'{pr["t0"]:.12f}'
        rng_end = f'{pr["t_tip"]:.12f}'
        s1 = sm.CreateEquationSpline2(xl, yl, "0", rng_start, rng_end,
                                      False, 0.0, 0.0, 0.0, True, True)
        s2 = sm.CreateEquationSpline2(f"-({xl})", yl, "0", rng_start, rng_end,
                                      False, 0.0, 0.0, 0.0, True, True)

        # 齿顶弧
        p_tl = polar(pr["r_cut"], pr["tip_l"])
        p_tr = polar(pr["r_cut"], pr["tip_r"])
        sketch_arc(model, 0.0, 0.0, mm(p_tl[0]), mm(p_tl[1]),
                   mm(p_tr[0]), mm(p_tr[1]), -1)

        if pr["branch"] == "rf<rb":
            # 径向直线 + 齿根弧
            p_bl = polar(rb, phi)
            p_br = polar(rb, pr["root_r"])
            p_rl = polar(pr["rf"], phi)
            p_rr = polar(pr["rf"], pr["root_r"])
            sketch_line(model, mm(p_br[0]), mm(p_br[1]), mm(p_rr[0]), mm(p_rr[1]))
            sketch_arc(model, 0.0, 0.0, mm(p_rr[0]), mm(p_rr[1]),
                       mm(p_rl[0]), mm(p_rl[1]), 1)
            sketch_line(model, mm(p_rl[0]), mm(p_rl[1]), mm(p_bl[0]), mm(p_bl[1]))
            junctions = [p_tl, p_tr, p_bl, p_br, p_rl, p_rr]
        else:
            p_rl = polar(pr["rf"], pr["root_l"])
            p_rr = polar(pr["rf"], pr["root_r"])
            sketch_arc(model, 0.0, 0.0, mm(p_rr[0]), mm(p_rr[1]),
                       mm(p_rl[0]), mm(p_rl[1]), 1)
            junctions = [p_tl, p_tr, p_rl, p_rr]

        # AddToDB=True 不自动合并端点，按坐标补"重合"
        active = model.SketchManager.ActiveSketch
        pts = g(active, "GetSketchPoints2") or []
        joined = 0
        for jx, jy in junctions:
            near = []
            for pt in pts:
                try:
                    px = float(g(pt, "X")) * 1000.0
                    py = float(g(pt, "Y")) * 1000.0
                except Exception:
                    continue
                if math.hypot(px - jx, py - jy) < 0.01:
                    near.append(pt)
            if len(near) < 2:
                continue
            model.ClearSelection2(True)
            near[0].Select2(False, 0)
            near[1].Select2(True, 0)
            model.SketchAddConstraints("sgCOINCIDENT")
            joined += 1
        model.ClearSelection2(True)
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass

    ft = g(model, "FeatureByName", str(sk))
    obj = g(ft, "GetSpecificFeature2")
    cs = g(obj, "GetSketchContours") or []
    pr["contours"] = len(cs)
    pr["joined"] = joined
    pr["sketch"] = str(sk)
    if len(cs) != 1:
        raise RuntimeError(f"齿槽草图未闭合：{len(cs)} 个轮廓（m={m} z={z} {pr['branch']}）")
    return str(sk), pr


def add_globals(model, pairs, tag=""):
    """写 SW 全局变量，供方程式引用。pairs=[(name, expr, comment)]"""
    mgr = g(model, "GetEquationMgr")
    bad = []
    for name, expr, comment in pairs:
        try:
            if not mgr.Add(-1, f'"{name}" = {expr}\'{comment}'):
                bad.append(name)
        except Exception:
            bad.append(name)
    if bad:
        print(f"    [warn] 全局变量失败 {bad}", flush=True)
    model.ForceRebuild3(False)


def make_axis(model, planes, want="RefAxis"):
    model.ClearSelection2(True)
    sel = 0
    for name in planes:
        try:
            if model.Extension.SelectByID2(name, "PLANE", 0, 0, 0, sel > 0, 0,
                                           _empty_variant(), 0):
                sel += 1
        except Exception:
            continue
    if sel < 2:
        raise RuntimeError("基准面选择不足，无法生成基准轴")
    model.InsertAxis2(True)
    model.ClearSelection2(True)
    for f in model.FeatureManager.GetFeatures(False) or []:
        if str(g(f, "GetTypeName2")) == want:
            return str(g(f, "Name"))
    raise RuntimeError("基准轴生成失败")
