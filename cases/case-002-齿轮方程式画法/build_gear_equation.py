# -*- coding: utf-8 -*-
"""LJT01.01 齿轮 —— 方程式画法（光滑渐开线样条 + 齿槽切除 + 圆周阵列）

    python build_gear_equation.py --stage sketch   # 只到齿槽草图，用于人工确认
    python build_gear_equation.py --stage full     # 继续切除/圆角/阵列/保存

与旧版的根本区别：
    旧版把渐开线离散成 40 段直线（92 个点）→ 齿面一条条平面片，不合格。
    本版用 ISketchManager.CreateEquationSpline2 写参数方程，得到**一条光滑的
    渐开线样条**；齿槽 = 两条对称渐开线 + 齿顶弧 + 齿根弧，拉伸切除后
    圆周阵列 29。整颗齿只有 4 个面。

渐开线参数方程（基圆 rb，参数 t）：
    x(t) = rb*(cos t + t*sin t)
    y(t) = rb*(sin t - t*cos t)
    t 从 0（基圆）到 t_tip = sqrt((ra/rb)^2 - 1)（齿顶圆）
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time

SKILL_DIR = r"solidworks-automation"
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))

from sw_connect import mm, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import (  # noqa: E402
    sketch, sketch_circle, sketch_line, sketch_arc, sketch_corner_rectangle,
    extrude_boss, extrude_cut, fillet, chamfer, circular_pattern,
)

# ------------------------------------------------------------------ 图纸参数
M = 2.0          # 模数
Z = 29           # 齿数
ALPHA = 20.0     # 压力角
B = 15.0         # 齿宽
L = 25.0         # 总长
DH = 42.0        # 轮毂外径
DBORE = 25.0     # 孔径 φ25H7
KW = 8.0         # 键槽宽
KH = 28.3        # 键槽底至对侧孔壁
R_FILLET_HUB = 3.0
C_EDGE = 2.0     # 未注倒角 C2（技术要求）
R_ROOT = 0.5     # 齿根圆角 R0.5（答案工艺）
TIP_EXT = 0.3    # 齿槽切除轮廓在齿顶圆外多留的余量（避免与外圆柱面重合造成零厚度）

# 派生
D = M * Z                     # 58
DA = (Z + 2) * M              # 62
DF = (Z - 2.5) * M            # 53
DB = M * Z * math.cos(math.radians(ALPHA))   # 54.50
RB = DB / 2                   # 27.25
RA, RP, RF = DA / 2, D / 2, DF / 2
R_CUT_TIP = RA + TIP_EXT                     # 切除轮廓的齿顶半径（比 φ62 大 0.3）
T_TIP = math.sqrt((R_CUT_TIP / RB) ** 2 - 1.0)
INV_ALPHA = math.tan(math.radians(ALPHA)) - math.radians(ALPHA)
HALF_SPACE = math.pi / (2 * Z)               # 半齿槽角（分度圆处）rad
ROT_L = math.pi / 2 + HALF_SPACE - INV_ALPHA  # 左齿面旋转角
ROT_R = math.pi / 2 - HALF_SPACE + INV_ALPHA  # 右齿面（镜像）旋转角

LOG = []
T0 = time.time()


def log(step, status, **kw):
    item = {"step": step, "status": status, "t": round(time.time() - T0, 2), **kw}
    LOG.append(item)
    print(f"[{item['t']:8.2f}s] {status:5s} {step} {json.dumps(kw, ensure_ascii=False)}", flush=True)


def body_box_mm(model):
    boxes = []
    for body in model.GetBodies2(0, False) or []:
        b = list(get_com_member(body, "GetBodyBox"))
        boxes.append([v * 1000.0 for v in b])
    if not boxes:
        return None
    return [round(min(b[i] for b in boxes), 3) for i in range(3)] + \
           [round(max(b[i + 3] for b in boxes), 3) for i in range(3)]


def face_count(model):
    return sum(len(get_com_member(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume_mm3(model):
    total = 0.0
    for body in model.GetBodies2(0, False) or []:
        props = [float(v) for v in (get_com_member(body, "GetMassProperties", 7800.0) or [])]
        total += props[3]
    return round(total * 1e9, 2)


def add_global_variables(model):
    """写入全局变量（与答案一致：m/z/a/d/da/df/db/rb/s/r + 本项目补充）。"""
    mgr = get_com_member(model, "GetEquationMgr")
    defined = [
        ("m", "2", "模数"),
        ("z", "29", "齿数"),
        ("a", "20", "压力角"),
        ("d", '"m"*"z"', "分度圆"),
        ("da", '("z"+2)*"m"', "齿顶圆"),
        ("df", '("z"-2.5)*"m"', "齿根圆"),
        ("db", '"m"*"z"*cos("a")', "基圆直径"),
        ("rb", '"db"/2', "基圆半径"),
        ("s", '0.5*pi*"m"', "分度圆齿厚"),
        ("r", '0.38*"m"', "齿根圆角"),
        ("q", '90/"z"', "半齿槽角(度)"),
        ("b", "15", "齿宽"),
        ("L", "25", "总长"),
        ("dh", "42", "轮毂外径"),
        ("dbore", "25", "内孔直径"),
    ]
    for name, expr, comment in defined:
        mgr.Add(-1, f'"{name}" = {expr}\'{comment}')
    log("全局变量", "ok", count=len(defined),
        names=[n for n, _, _ in defined])


def select_circle_edges(model, diameter_mm, z_mm, tol=0.3, append=False):
    if not append:
        model.ClearSelection2(True)
    target_r = diameter_mm / 2.0
    picked = []
    for body in model.GetBodies2(0, False) or []:
        for face in get_com_member(body, "GetFaces") or []:
            for edge in get_com_member(face, "GetEdges") or []:
                try:
                    curve = get_com_member(edge, "GetCurve")
                    if curve is None or not bool(get_com_member(curve, "IsCircle")):
                        continue
                    cp = [float(v) for v in (get_com_member(curve, "CircleParams") or [])]
                    if len(cp) != 7:
                        continue
                    if abs(cp[6] * 1000.0 - target_r) > tol or abs(cp[2] * 1000.0 - z_mm) > tol:
                        continue
                except Exception:
                    continue
                key = (round(cp[0] * 1000, 3), round(cp[1] * 1000, 3), round(cp[2] * 1000, 3))
                if key in picked:
                    continue
                picked.append(key)
                try:
                    edge.Select2(True, 0)
                except Exception:
                    pass
    return {"count": len(picked)}


def select_root_edges(model):
    """选齿根区（r≈26.5 齿根弧 与 r≈27.25 基圆拐角）的纵向直边，用于 R0.5 圆角。"""
    model.ClearSelection2(True)
    count = 0
    seen = set()
    for body in model.GetBodies2(0, False) or []:
        for face in get_com_member(body, "GetFaces") or []:
            for edge in get_com_member(face, "GetEdges") or []:
                try:
                    curve = get_com_member(edge, "GetCurve")
                    if curve is None or not bool(get_com_member(curve, "IsLine")):
                        continue
                    lp = [float(v) for v in (get_com_member(curve, "LineParams") or [])]
                    if len(lp) != 6 or abs(abs(lp[5]) - 1.0) > 0.01:
                        continue
                    r = math.hypot(lp[0], lp[1]) * 1000.0
                    if not (26.2 <= r <= 27.45):
                        continue
                    key = (round(lp[0], 6), round(lp[1], 6), round(lp[5], 3))
                    if key in seen:
                        continue
                    seen.add(key)
                except Exception:
                    continue
                try:
                    if edge.Select2(True, 0):
                        count += 1
                except Exception:
                    pass
    return count


def select_concave_root_edges(model):
    """选齿槽根部（r≈26.5 圆柱面）的纵向凹边，用于 R0.5 圆角。"""
    model.ClearSelection2(True)
    count = 0
    seen = set()
    for body in model.GetBodies2(0, False) or []:
        for face in get_com_member(body, "GetFaces") or []:
            surf = get_com_member(face, "GetSurface")
            if surf is None or not bool(get_com_member(surf, "IsCylinder")):
                continue
            params = [float(v) for v in (get_com_member(surf, "CylinderParams") or [])]
            if len(params) != 7 or abs(params[6] * 1000 - RF) > 0.2:
                continue
            for edge in get_com_member(face, "GetEdges") or []:
                try:
                    curve = get_com_member(edge, "GetCurve")
                    if curve is None or not bool(get_com_member(curve, "IsLine")):
                        continue
                    lp = [float(v) for v in (get_com_member(curve, "LineParams") or [])]
                    d = lp[3:6]
                    if abs(abs(d[2]) - 1.0) > 0.01:      # 只要沿 Z 的纵向边
                        continue
                    key = tuple(round(v, 5) for v in lp[:3]) + tuple(round(v, 4) for v in lp[3:6])
                    if key in seen:
                        continue
                    seen.add(key)
                except Exception:
                    continue
                try:
                    if edge.Select2(True, 0):
                        count += 1
                except Exception:
                    pass
    return count


def make_z_axis(model):
    pairs = (("Right Plane", "右视基准面"), ("Top Plane", "上视基准面"))
    model.ClearSelection2(True)
    selected = 0
    for names in pairs:
        for name in names:
            try:
                if model.Extension.SelectByID2(name, "PLANE", 0, 0, 0, selected > 0, 0,
                                               create_empty_dispatch_variant(), 0):
                    selected += 1
                    break
            except Exception:
                continue
    if selected < 2:
        raise RuntimeError("无法选中右视/上视基准面")
    model.InsertAxis2(True)
    model.ClearSelection2(True)
    for feature in model.FeatureManager.GetFeatures(False) or []:
        if str(get_com_member(feature, "GetTypeName2") or "") == "RefAxis":
            return str(get_com_member(feature, "Name"))
    raise RuntimeError("未生成基准轴")


def polar(r_mm, deg):
    a = math.radians(deg)
    return r_mm * math.cos(a), r_mm * math.sin(a)


def make_reference_sketch(model):
    """参考草图：φ53/φ58/φ62 三个构造圆 + 竖直中心线（不参与切除）。"""
    with sketch(model, "Front Plane") as sk_ref:
        for r_mm in (RF, RP, RA):
            seg = sketch_circle(model, 0.0, 0.0, mm(r_mm))
            try:
                seg.ConstructionGeometry = True
            except Exception:
                pass
        cl = sketch_line(model, 0.0, -mm(RA + 3), 0.0, mm(RA + 3))
        try:
            cl.ConstructionGeometry = True
        except Exception:
            pass
    return sk_ref


def build_tooth_space_sketch(model):
    """齿槽草图：两条对称渐开线 + 齿顶弧 + 齿根过渡 + 齿根弧（不含参考圆）。"""
    tip_l = 90.0 + math.degrees(HALF_SPACE - INV_ALPHA) + math.degrees(INV_ALPHA)  # 左齿面齿顶点角
    # 直接用解析值，避免度数来回换算误差
    ang_start_l = math.degrees(ROT_L)                       # 左齿面基圆点
    ang_start_r = math.degrees(ROT_R)                       # 右齿面基圆点
    ang_tip_l = ang_start_l + math.degrees(math.sqrt((RA / RB) ** 2 - 1))  # 不是角度，占位
    # 渐开线极角 = inv(alpha_r)；基圆 0，齿顶 inv(acos(rb/ra))
    inv_tip = math.tan(math.acos(RB / R_CUT_TIP)) - math.acos(RB / R_CUT_TIP)
    tip_l_deg = ang_start_l + math.degrees(inv_tip)
    tip_r_deg = ang_start_r - math.degrees(inv_tip)

    with sketch(model, "Front Plane") as sk:
        sm = model.SketchManager
        old_add, old_disp = None, None
        try:
            old_add, old_disp = bool(sm.AddToDB), bool(sm.DisplayWhenAdded)
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            old_add = old_disp = None
        # 左齿面：标准渐开线绕原点旋转 ROT_L。
        # 实测 CreateEquationSpline2 的 RotationAngle 参数在本机不生效（端点仍在 0°），
        # 所以把旋转直接写进方程：x' = A·cosφ − B·sinφ，y' = A·sinφ + B·cosφ。
        c, sn = math.cos(ROT_L), math.sin(ROT_L)
        ax = '"rb"*(cos(t)+t*sin(t))'
        by = '"rb"*(sin(t)-t*cos(t))'
        xl_expr = f'({ax})*{c:.12f} - ({by})*{sn:.12f}'
        yl_expr = f'({ax})*{sn:.12f} + ({by})*{c:.12f}'
        s_l = model.SketchManager.CreateEquationSpline2(
            xl_expr, yl_expr, "0", "0", f"{T_TIP:.12f}", False, 0.0, 0.0, 0.0, False, False)
        # 右齿面 = 左齿面关于 Y 轴镜像（x 取负）
        s_r = model.SketchManager.CreateEquationSpline2(
            "-(" + xl_expr + ")", yl_expr, "0", "0", f"{T_TIP:.12f}", False, 0.0, 0.0, 0.0, False, False)
        if s_l is None or s_r is None:
            raise RuntimeError(f"方程式曲线创建失败: left={s_l} right={s_r}")

        created = {"spline_l": s_l is not None, "spline_r": s_r is not None}
        segs = {}
        # 齿顶弧（左齿顶点 -> 右齿顶点）
        px1, py1 = polar(R_CUT_TIP, tip_l_deg)
        px2, py2 = polar(R_CUT_TIP, tip_r_deg)
        segs["tip_arc"] = sketch_arc(model, 0.0, 0.0, mm(px1), mm(py1), mm(px2), mm(py2), 1)
        created["tip_arc"] = segs["tip_arc"] is not None
        # 左基圆点 -> 齿根圆（径向线），右基圆点同理
        bx1, by1 = polar(RB, ang_start_l)
        bx2, by2 = polar(RB, ang_start_r)
        rx1, ry1 = polar(RF, ang_start_l)
        rx2, ry2 = polar(RF, ang_start_r)
        segs["line_l"] = sketch_line(model, mm(bx1), mm(by1), mm(rx1), mm(ry1))
        created["line_l"] = segs["line_l"] is not None
        segs["line_r"] = sketch_line(model, mm(rx2), mm(ry2), mm(bx2), mm(by2))
        created["line_r"] = segs["line_r"] is not None
        if not created["line_r"]:      # 兜底：交换端点再试
            segs["line_r"] = sketch_line(model, mm(bx2), mm(by2), mm(rx2), mm(ry2))
            created["line_r"] = segs["line_r"] is not None
        # 齿根弧
        segs["root_arc"] = sketch_arc(model, 0.0, 0.0, mm(rx1), mm(ry1), mm(rx2), mm(ry2), -1)
        created["root_arc"] = segs["root_arc"] is not None

        # AddToDB 会关掉自动合并：端点必须显式加"重合"关系，否则轮廓不闭合、切除必然失败。
        # 方程式样条（ISketchSpline）拿不到 GetStartPoint2/EndPoint2，所以改用
        # ISketch::GetSketchPoints2() 按坐标找出每个接缝上的两个点，再让它们重合。
        if all(created.values()):
            active = model.SketchManager.ActiveSketch
            all_pts = list(get_com_member(active, "GetSketchPoints2") or [])
            coords = []
            for pt in all_pts:
                # ISketchPoint 暴露的是 X/Y/Z 属性，没有 GetPoint()
                try:
                    x = float(get_com_member(pt, "X")) * 1000.0
                    y = float(get_com_member(pt, "Y")) * 1000.0
                except Exception:
                    continue
                coords.append((pt, x, y))
            log("草图点", "info", total=len(coords))
            junctions = [polar(R_CUT_TIP, tip_l_deg), polar(R_CUT_TIP, tip_r_deg),
                         polar(RB, ang_start_l), polar(RB, ang_start_r),
                         polar(RF, ang_start_l), polar(RF, ang_start_r)]
            joined = 0
            for jx, jy in junctions:
                near = [pt for pt, px, py in coords if math.hypot(px - jx, py - jy) < 1e-3]
                if len(near) < 2:
                    log("接缝点", "warn", x=round(jx, 3), y=round(jy, 3), found=len(near))
                    continue
                try:
                    model.ClearSelection2(True)
                    near[0].Select2(False, 0)
                    near[1].Select2(True, 0)
                    model.SketchAddConstraints("sgCOINCIDENT")
                    joined += 1
                except Exception as exc:
                    log("接缝重合失败", "warn", error=repr(exc))
            model.ClearSelection2(True)
            created["joins"] = joined
        log("齿槽实体", "ok" if all(v for k, v in created.items() if k != "joins") else "warn", **created)
        try:
            if old_add is not None:
                sm.AddToDB = old_add
                sm.DisplayWhenAdded = old_disp
        except Exception:
            pass
        missing = [k for k, v in created.items() if k != "joins" and not v]
        if missing:
            raise RuntimeError(f"齿槽草图缺少实体: {missing}")

    return sk, {
        "sketch": str(sk),
        "rot_left_deg": ang_start_l, "rot_right_deg": ang_start_r,
        "tip_left_deg": tip_l_deg, "tip_right_deg": tip_r_deg,
        "half_space_deg": math.degrees(HALF_SPACE), "inv_alpha_deg": math.degrees(INV_ALPHA),
        "t_tip": T_TIP, "reb": RB, "ra": RA, "rf": RF,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=r"out/case-002")
    ap.add_argument("--stage", choices=("sketch", "full"), default="full")
    ap.add_argument("--name", default="方程式")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    sldprt = os.path.join(args.out_dir, f"{args.name}.SLDPRT")
    step_file = os.path.join(args.out_dir, f"{args.name}.STEP")

    result = {"part": "LJT01.01 圆柱直齿轮（方程式画法）", "stage": args.stage,
              "params": {"m": M, "z": Z, "alpha": ALPHA, "b": B, "L": L,
                         "da": DA, "df": DF, "d": D, "db": DB, "rb": RB},
              "steps": LOG}

    with SolidWorksSession(version=None) as session:
        for doc in list(get_com_member(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(get_com_member(doc, "GetTitle"))
            except Exception:
                pass
        model = session.new_part()
        log("新建零件", "ok")

        add_global_variables(model)

        # 1 光坯 φ62 × 15
        with sketch(model, "Front Plane") as sk_rim:
            sketch_circle(model, 0.0, 0.0, mm(RA))
        rim = extrude_boss(model, sk_rim, mm(B))
        rim.Name = "光坯_φ62x15"
        box = body_box_mm(model)
        z_sign = 1.0 if box[2] >= 0 else -1.0
        z_end = box[5] if z_sign > 0 else box[2]
        z_far = z_sign * L
        log("光坯拉伸", "ok", bbox=box)

        # 2 轮毂 φ42 × 25
        with sketch(model, "Front Plane") as sk_hub:
            sketch_circle(model, 0.0, 0.0, mm(DH / 2))
        hub = extrude_boss(model, sk_hub, mm(L))
        hub.Name = "轮毂_φ42x25"
        log("轮毂拉伸", "ok", bbox=body_box_mm(model))

        # 3 内孔 φ25 + 键槽 8×3.3（一条轮廓一次切出）
        y_mid = math.sqrt((DBORE / 2) ** 2 - (KW / 2) ** 2)
        key_bottom = KH - DBORE / 2
        with sketch(model, "Front Plane") as sk_bore:
            sketch_arc(model, 0.0, 0.0, mm(KW / 2), mm(y_mid), mm(-KW / 2), mm(y_mid), -1)
            sketch_line(model, mm(-KW / 2), mm(y_mid), mm(-KW / 2), mm(key_bottom))
            sketch_line(model, mm(-KW / 2), mm(key_bottom), mm(KW / 2), mm(key_bottom))
            sketch_line(model, mm(KW / 2), mm(key_bottom), mm(KW / 2), mm(y_mid))
        bore = extrude_cut(model, sk_bore, 0, both_directions=True)
        if bore is None:
            raise RuntimeError("内孔+键槽切除失败")
        bore.Name = "内孔_φ25H7_键槽_8x3.3"
        log("内孔+键槽", "ok", faces=face_count(model))

        # 4 倒角 C2（φ62 两端，切齿前做 → 齿顶自然继承）
        s1 = select_circle_edges(model, DA, 0.0)
        s2 = select_circle_edges(model, DA, z_end, append=True)
        ch = chamfer(model, mm(C_EDGE))
        log("齿顶倒角C2", "ok" if ch is not None else "fail", edges=s1["count"] + s2["count"])

        # 5 R3（齿圈端面 × 轮毂外圆）
        s3 = select_circle_edges(model, DH, z_end)
        fl = fillet(model, mm(R_FILLET_HUB))
        log("R3圆角", "ok" if fl is not None else "fail", edges=s3["count"])

        v_before_cut = volume_mm3(model)
        # 6 齿槽草图（光滑渐开线）
        make_reference_sketch(model)
        sketch_name, info = build_tooth_space_sketch(model)
        result["tooth_space"] = info
        log("齿槽草图", "ok", **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()})
        model.ForceRebuild3(False)
        model.ViewZoomtofit2()

        if args.stage == "sketch":
            tmp = os.path.join(args.out_dir, f"{args.name}_草稿.SLDPRT")
            session.save(model, tmp)
            log("草稿保存", "ok", path=tmp)
            from sw_review import save_review_previews
            previews = save_review_previews(model, os.path.join(args.out_dir, "preview"), basename=args.name)
            log("预览", "ok", count=len(previews or []))
            result["draft"] = tmp
        else:
            # 7 齿槽切除
            # flip=True 是必须的：本轮廓的绕向与圆孔相反，用默认 flip=False 会切掉"轮廓外"
            # （实测体积从 45666 掉到 196）。flip=True 时只减一个槽的 196.8 mm³。
            gap = extrude_cut(model, sketch_name, 0, both_directions=True, flip=True)
            if gap is None:
                raise RuntimeError("齿槽切除失败")
            gap.Name = "齿槽切除"
            v_after_cut = volume_mm3(model)
            log("齿槽切除", "ok", faces=face_count(model), volume=v_after_cut,
                removed=round(v_before_cut - v_after_cut, 2))

            # 8 圆周阵列 29（先阵列、再统一做齿根圆角，避免圆角被阵列重复）
            axis = make_z_axis(model)
            pat = circular_pattern(model, "齿槽切除", axis, 2 * math.pi, Z)
            if pat is None:
                raise RuntimeError("圆周阵列失败")
            pat.Name = "齿槽阵列_29"
            log("圆周阵列", "ok", faces=face_count(model))

            # 9 齿根 R0.5（29 个槽一次选边、一次圆角）
            n_edges = select_root_edges(model)
            fl_root = fillet(model, mm(R_ROOT))
            log("齿根R0.5", "ok" if fl_root is not None else "fail", edges=n_edges,
                faces=face_count(model))

            # 10 保存 + 导出 + 预览
            model.ForceRebuild3(False)
            model.ViewZoomtofit2()
            ok_save = session.save(model, sldprt)
            ok_step = session.export(model, step_file)
            log("保存", "ok" if ok_save else "fail",
                size=os.path.getsize(sldprt) if os.path.exists(sldprt) else 0)
            log("导出STEP", "ok" if ok_step else "fail",
                size=os.path.getsize(step_file) if os.path.exists(step_file) else 0)
            from sw_review import save_review_previews
            prev = save_review_previews(model, os.path.join(args.out_dir, "preview"), basename=args.name)
            log("四视图", "ok", count=len(prev or []))

            faces = face_count(model)
            result["final"] = {
                "bbox_mm": body_box_mm(model), "faces": faces,
                "faces_per_tooth": round(faces / Z, 1),
                "volume_mm3": volume_mm3(model),
                "feature_count": len([f for f in (model.FeatureManager.GetFeatures(False) or [])]),
            }
            result["ok"] = bool(ok_save and ok_step and pat is not None)

    with open(os.path.join(args.out_dir, "build_equation_report.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print("done")


if __name__ == "__main__":
    main()
