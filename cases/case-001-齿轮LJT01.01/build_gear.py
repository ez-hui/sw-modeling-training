# -*- coding: utf-8 -*-
"""LJT01.01 圆柱直齿轮 (m=2, z=29) 的 SolidWorks 参数化建模脚本。

数据来源：合肥工业大学《机械零件图》1.1 圆柱直齿轮 LJT01.01。
本脚本是"已验证建模路径"，可被 DSH/solidworks-automation 直接复用：

    python build_gear.py [--out-dir 输出目录]

图纸参数（详见 params.json）：
    齿圈   m=2, z=29, α=20°, β=0, 齿宽 15, 齿顶 φ62, 齿根 φ53, 分度圆 φ58
    轮毂   φ42 × 总长 25（比齿圈端面凸出 10）
    内孔   φ25H7 通孔，两端 C2
    键槽   宽 8JS9，槽底至对侧孔壁 28.3 ⇒ 槽深 3.3，全长贯通
    圆角   齿圈端面与轮毂外圆交线 R3
    倒钝   齿顶两端 1.5×45°（图纸引出 1.5，技术要求"齿顶圆需修缘，齿端倒钝"）

建模顺序（重要，勿改，每条都是踩过的坑）：
    1. 光坯：φ62×15 拉伸 + φ42×25 拉伸合并
    2. 光坯上先做 R3、C1.5(齿顶)、C2(轮毂端面)
       齿顶倒角必须先于切齿：切完齿每颗齿的端面自然继承该倒角；切齿后再逐条
       齿顶边倒角要处理上千条碎边，必然失败。
    3. 内孔 + 键槽用【同一条闭合轮廓】一次切出（孔弧 + 3 段直线）
       实测：先切 φ25 孔、再单独切键槽，FeatureCut4 一律返回空特征（切槽轮廓
       与已有通孔重叠时失败）；合成一条轮廓一次切成功。
    4. 内孔口 C2（用破圆仍能按 φ25 找边）
    5. 单齿槽切除（1 条闭合轮廓 ≈ 40 段）+ 圆周阵列 29
       不要把整圈 29 齿的 1250 段线一次性画进草图再拉伸：SW2025 实测 25 分钟
       仍未完成（草图增量求解接近 O(n²)），单槽+阵列 < 1 分钟。
       齿槽轮廓落在齿顶圆上的端点必须沿径向外推 3mm，否则切除得到零厚度而失败。
    6. 保存 SLDPRT / STEP / 预览图 / 审查报告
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

from sw_connect import mm, deg, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import (  # noqa: E402
    sketch, sketch_circle, sketch_line, sketch_arc,
    extrude_boss, extrude_cut, fillet, chamfer, circular_pattern,
)
from sw_gear import SpurGearSpec, calculate_external_spur_gear  # noqa: E402

P = {
    "module": 2.0,
    "teeth": 29,
    "pressure_angle": 20.0,
    "face_width": 15.0,
    "total_length": 25.0,
    "hub_diameter": 42.0,
    "bore_diameter": 25.0,
    "keyway_width": 8.0,
    "keyway_depth_total": 28.3,   # 槽底到对侧孔壁，配合 φ25 得槽深 3.3
    "fillet_r": 3.0,
    "tip_chamfer": 1.5,
    "face_chamfer": 2.0,          # 技术要求：未注倒角 C2
    "involute_segments": 40,   # 渐开线弦离散：40 段/齿面，弦高差 <0.001mm
    "tip_arc_segments": 8,
    "root_arc_segments": 8,
    "gap_extend_outside": 3.0,    # 齿槽轮廓外推量（必须 >0）
}

LOG = []
T0 = time.time()


def log(step, status, **kw):
    item = {"step": step, "status": status, "t": round(time.time() - T0, 2), **kw}
    LOG.append(item)
    print(f"[{item['t']:8.2f}s] {status:5s} {step} {json.dumps(kw, ensure_ascii=False)}", flush=True)
    return item


def doc_title(model):
    value = getattr(model, "GetTitle", "")
    return value() if callable(value) else value


def body_box_mm(model):
    bodies = model.GetBodies2(0, False) or []
    if not bodies:
        return None
    xs, ys, zs = [], [], []
    for body in bodies:
        box = list(body.GetBodyBox())
        xs += [box[0], box[3]]
        ys += [box[1], box[4]]
        zs += [box[2], box[5]]
    return [round(v * 1000.0, 3) for v in (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))]


def face_count(model):
    return sum(len(get_com_member(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume_mm3(model):
    """体积（mm³）。本机 GetMassProperties2 会抛类型错误，改用 IMassProperty。"""
    try:
        volume = 0.0
        for body in model.GetBodies2(0, False) or []:
            props = [float(v) for v in (get_com_member(body, "GetMassProperties", 7800.0) or [])]
            volume += props[3]
        return round(volume * 1e9, 2)
    except Exception:
        return None


def select_circle_edges(model, diameter_mm, z_mm, tol=0.3, append=False):
    """按【圆直径 + 圆心 z】选圆边。

    不走 sw_edge_select.filter_edges 的 position 过滤：闭合圆的中点取的是起止顶点
    均值（圆周上一点），不是圆心，位置条件会误判。这里直接读 ICurve::CircleParams。
    键槽切出后孔口是"破圆"，仍能按半径识别。
    """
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
                    radius, cz = cp[6] * 1000.0, cp[2] * 1000.0
                    if abs(radius - target_r) > tol or abs(cz - z_mm) > tol:
                        continue
                except Exception:
                    continue
                key = (round(cp[0] * 1000, 3), round(cp[1] * 1000, 3), round(cz, 3), round(radius, 3))
                if key in picked:
                    continue
                picked.append(key)
                try:
                    edge.Select2(True, 0)
                except Exception:
                    pass
    return {"count": len(picked), "circles": picked}


def cut_with_diagnostics(model, sketch_ref, depth_m=0.0, both=True, flip=False, direction=True):
    """切除并回传选择集状态：FeatureCut4 返回空时能区分"没选中草图"和"几何失败"。"""
    model.ClearSelection2(True)
    name = str(sketch_ref)
    selected = model.Extension.SelectByID2(name, "SKETCH", 0, 0, 0, False, 0,
                                           create_empty_dispatch_variant(), 0)
    try:
        count = model.SelectionManager.GetSelectedObjectCount2(-1)
    except Exception:
        count = -1
    t1 = 1 if depth_m == 0 else 0          # swEndCondThroughAll / swEndCondBlind
    d1 = 0.01 if depth_m == 0 else depth_m
    feature = model.FeatureManager.FeatureCut4(
        not both, flip, direction,
        t1, t1 if both else 0, d1, d1 if both else 0,
        False, False, False, False, 0.0, 0.0,
        False, False, False, False, False,
        True, True, False, False,
        False, 0, 0, False, False)
    return {"feature": feature, "sketch": name, "selected": bool(selected), "count": count}


def make_z_axis(model):
    """用右视/上视基准面的交线创建基准轴（= 零件 Z 轴），返回轴特征名。

    注意：中文版 SW 的基准面名是"右视基准面/上视基准面"，用英文名 SelectByID2 直接
    返回 False；接口在 IModelDoc2::InsertAxis2（本机返回 bool，不返回特征对象），
    IFeatureManager 上没有 InsertAxis2。
    """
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
        raise RuntimeError("无法选中右视/上视基准面创建基准轴")
    model.InsertAxis2(True)
    model.ClearSelection2(True)
    for feature in model.FeatureManager.GetFeatures(False) or []:
        if str(get_com_member(feature, "GetTypeName2") or "") == "RefAxis":
            return str(get_com_member(feature, "Name"))
    raise RuntimeError("InsertAxis2 未能创建基准轴特征")


def gap_contour_mm(spec: SpurGearSpec, extend_outside_mm: float = 3.0):
    """从一个完整齿廓里切出"齿槽"闭合轮廓（mm）。

    整圈齿廓点序：齿根点→左齿面→齿顶弧→右齿面→齿根点→齿根弧→下一齿…
    取两齿顶之间那一段（半径 < 齿顶圆）作为槽的两侧齿面与齿根，两端各补一个齿顶点，
    再用弦线闭合；落在齿顶圆上的端点沿径向外推 extend_outside_mm。
    """
    geo = calculate_external_spur_gear(spec)
    ra = geo.outside_diameter_mm / 2.0
    pts = [(x * 1000.0, y * 1000.0) for x, y in geo.outline_points_m]
    radii = [math.hypot(x, y) for x, y in pts]
    tol = 1e-6

    start = None
    for i in range(len(pts)):
        if radii[i] < ra - tol and radii[(i - 1) % len(pts)] >= ra - tol:
            start = i
            break
    if start is None:
        raise RuntimeError("齿廓点序中未找到齿槽段")
    run = []
    i = start
    while radii[i] < ra - tol:
        run.append(pts[i])
        i = (i + 1) % len(pts)
    contour = [pts[(start - 1) % len(pts)]] + run + [pts[i % len(pts)]]

    area = 0.5 * sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(contour, contour[1:] + contour[:1]))
    if area < 0:
        contour.reverse()
        area = -area

    extended = []
    for x, y in contour:
        radius = math.hypot(x, y)
        if abs(radius - ra) < 1e-6:
            scale = (ra + extend_outside_mm) / radius
            extended.append((x * scale, y * scale))
        else:
            extended.append((x, y))
    return extended, area


def analytic_volume_mm3(gap_area: float):
    """解析体积估算（扣除齿槽、键槽），用于和 SW 实测体积对照。"""
    ra = P["module"] * (P["teeth"] + 2) / 2.0
    v_blank = math.pi * ra ** 2 * P["face_width"] + math.pi * (P["hub_diameter"] / 2) ** 2 * (
        P["total_length"] - P["face_width"])
    v_gaps = P["teeth"] * gap_area * P["face_width"]
    bore_r = P["bore_diameter"] / 2.0
    v_bore = math.pi * bore_r ** 2 * P["total_length"]
    half_w = P["keyway_width"] / 2.0
    chord = math.sqrt(max(0.0, bore_r ** 2 - half_w ** 2))
    v_key = P["keyway_width"] * (P["keyway_depth_total"] - bore_r - chord) * P["total_length"]
    return v_blank - v_bore - v_gaps - v_key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=r"out")
    parser.add_argument("--involute-segments", type=int, default=P["involute_segments"])
    args = parser.parse_args()
    P["involute_segments"] = args.involute_segments

    out_dir = args.out_dir
    os.makedirs(out_dir, exist_ok=True)
    sldprt = os.path.join(out_dir, "LJT01.01_圆柱直齿轮.SLDPRT")
    step_file = os.path.join(out_dir, "LJT01.01_圆柱直齿轮.STEP")
    report_path = os.path.join(out_dir, "build_report.json")

    spec = SpurGearSpec(
        module_mm=P["module"], teeth=P["teeth"],
        pressure_angle_deg=P["pressure_angle"],
        face_width_mm=P["face_width"],
        bore_diameter_mm=P["bore_diameter"],
        involute_segments=P["involute_segments"],
        tip_arc_segments=P["tip_arc_segments"],
        root_arc_segments=P["root_arc_segments"],
    )
    contour, gap_area = gap_contour_mm(spec, P["gap_extend_outside"])
    v_expect = analytic_volume_mm3(gap_area)
    result = {
        "part": "LJT01.01 圆柱直齿轮", "params": P, "steps": LOG,
        "analytic": {
            "gap_area_mm2": round(gap_area, 4), "gap_contour_points": len(contour),
            "da": 2 * (P["module"] * P["teeth"] / 2 + P["module"]),
            "df": 2 * (P["module"] * P["teeth"] / 2 - 1.25 * P["module"]),
            "volume_before_chamfer_mm3": round(v_expect, 1),
        },
    }
    log("齿槽轮廓", "ok", points=len(contour), area_mm2=round(gap_area, 4))

    with SolidWorksSession(version=None) as session:
        # 关掉 SW 里所有残留文档：上一次中断留下的同名文档会锁住 .SLDPRT，导致
        # SaveAs 返回错误码 1（"保存失败"）。这里全部关掉再新建。
        for doc in list(get_com_member(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(get_com_member(doc, "GetTitle"))
            except Exception:
                pass
        model = session.new_part()
        log("新建零件", "ok", title=doc_title(model), sw_rev=str(session.sw.RevisionNumber))

        # ---------- 1. 光坯：齿圈 φ62×15 ----------
        with sketch(model, "Front Plane") as sk_rim:
            sketch_circle(model, 0.0, 0.0, mm(P["module"] * (P["teeth"] + 2) / 2.0))
        rim = extrude_boss(model, sk_rim, mm(P["face_width"]))
        rim.Name = "齿圈光坯_φ62x15"
        box = body_box_mm(model)
        z_sign = 1.0 if box[2] >= 0 else -1.0
        z_rim_end = box[5] if z_sign > 0 else box[2]
        z_far = z_sign * P["total_length"]
        log("齿圈光坯", "ok", bbox=box, z_sign=z_sign, z_rim_end=z_rim_end)

        # ---------- 2. 轮毂 φ42×25 ----------
        with sketch(model, "Front Plane") as sk_hub:
            sketch_circle(model, 0.0, 0.0, mm(P["hub_diameter"] / 2.0))
        hub = extrude_boss(model, sk_hub, mm(P["total_length"]))
        hub.Name = "轮毂_φ42x25"
        log("轮毂拉伸", "ok", bbox=body_box_mm(model), solids=len(model.GetBodies2(0, False) or []))

        # ---------- 3. 齿圈端面与轮毂外圆 R3 ----------
        sel = select_circle_edges(model, P["hub_diameter"], z_rim_end)
        f = fillet(model, mm(P["fillet_r"]))
        log("R3圆角", "ok" if f is not None else "fail", edges=sel["count"],
            feature=getattr(f, "Name", None))

        # ---------- 4. 齿顶两端 C1.5（切齿前做，切完自然继承） ----------
        da = 2 * (P["module"] * P["teeth"] / 2 + P["module"])
        s1 = select_circle_edges(model, da, 0.0)
        s2 = select_circle_edges(model, da, z_rim_end, append=True)
        ch_tip = chamfer(model, mm(P["tip_chamfer"]))
        log("齿顶倒钝C1.5", "ok" if ch_tip is not None else "fail",
            edges=s1["count"] + s2["count"], feature=getattr(ch_tip, "Name", None))

        # ---------- 5. 轮毂端面 C2 ----------
        s3 = select_circle_edges(model, P["hub_diameter"], z_far)
        ch_hub = chamfer(model, mm(P["face_chamfer"]))
        log("轮毂倒角C2", "ok" if ch_hub is not None else "fail",
            edges=s3["count"], feature=getattr(ch_hub, "Name", None))

        # ---------- 6. 内孔 φ25 + 键槽 8×3.3：同一条轮廓一次切出 ----------
        bore_r = P["bore_diameter"] / 2.0
        half_w = P["keyway_width"] / 2.0
        key_bottom = P["keyway_depth_total"] - bore_r
        y_mid = math.sqrt(max(0.0, bore_r ** 2 - half_w ** 2))
        with sketch(model, "Front Plane") as sk_bore:
            sketch_arc(model, 0.0, 0.0, mm(half_w), mm(y_mid), mm(-half_w), mm(y_mid), -1)
            sketch_line(model, mm(-half_w), mm(y_mid), mm(-half_w), mm(key_bottom))
            sketch_line(model, mm(-half_w), mm(key_bottom), mm(half_w), mm(key_bottom))
            sketch_line(model, mm(half_w), mm(key_bottom), mm(half_w), mm(y_mid))
        diag = cut_with_diagnostics(model, sk_bore, 0, both=True)
        if diag["feature"] is None:
            raise RuntimeError(f"内孔+键槽切除失败: {diag}")
        diag["feature"].Name = "内孔_φ25H7_键槽_8x3.3"
        log("内孔+键槽", "ok", bbox=body_box_mm(model), faces=face_count(model))

        # ---------- 7. 内孔口 C2（键槽处是破圆，仍按 φ25 找边） ----------
        b1 = select_circle_edges(model, P["bore_diameter"], 0.0)
        b2 = select_circle_edges(model, P["bore_diameter"], z_far, append=True)
        ch_bore = chamfer(model, mm(P["face_chamfer"]))
        log("内孔倒角C2", "ok" if ch_bore is not None else "fail",
            edges=b1["count"] + b2["count"], feature=getattr(ch_bore, "Name", None))

        # ---------- 8. 单齿槽切除 + 圆周阵列 29 ----------
        with sketch(model, "Front Plane") as sk_gap:
            made = 0
            for (x1, y1), (x2, y2) in zip(contour, contour[1:] + contour[:1]):
                made += 1 if sketch_line(model, mm(x1), mm(y1), mm(x2), mm(y2)) is not None else 0
        log("齿槽草图", "ok" if made == len(contour) else "warn", lines=made, expect=len(contour))
        diag = cut_with_diagnostics(model, sk_gap, 0, both=True)
        if diag["feature"] is None:
            raise RuntimeError(f"齿槽切除失败: {diag}")
        diag["feature"].Name = "齿槽切除"
        log("齿槽切除", "ok", bbox=body_box_mm(model), faces=face_count(model))

        axis_name = make_z_axis(model)
        pat = circular_pattern(model, "齿槽切除", axis_name, 2 * math.pi, P["teeth"])
        if pat is None:
            raise RuntimeError("齿槽圆周阵列失败")
        pat.Name = "齿槽阵列_29"
        log("齿槽阵列", "ok", axis=axis_name, bbox=body_box_mm(model), faces=face_count(model))

        # ---------- 9. 保存 / 导出 / 预览 ----------
        model.ForceRebuild3(False)
        model.ViewZoomtofit2()
        ok_save = session.save(model, sldprt)
        ok_step = session.export(model, step_file)
        log("保存SLDPRT", "ok" if ok_save else "fail", path=sldprt,
            size=os.path.getsize(sldprt) if os.path.exists(sldprt) else 0)
        log("导出STEP", "ok" if ok_step else "fail", path=step_file,
            size=os.path.getsize(step_file) if os.path.exists(step_file) else 0)

        volume = volume_mm3(model)
        bbox = body_box_mm(model)
        result["final"] = {
            "bbox_mm": bbox,
            "volume_mm3": volume,
            "volume_expected_mm3": round(v_expect, 1),
            "volume_delta_pct": round((volume - v_expect) / v_expect * 100, 2) if volume else None,
            "solids": len(model.GetBodies2(0, False) or []),
            "faces": face_count(model),
            "features": [str(getattr(ft, "Name", ft)) for ft in (model.FeatureManager.GetFeatures(False) or [])],
        }
        result["ok"] = bool(ok_save and ok_step)

        # 四视图预览（run_review 的 build_review_report 在本机上千面模型上会崩，
        # 这里只导出预览图，量化核验交给 verify_model.py）
        try:
            from sw_review import save_review_previews
            previews = save_review_previews(model, os.path.join(out_dir, "review"), basename="gear")
            log("四视图预览", "ok", count=len(previews) if previews else 0)
        except Exception as exc:
            log("四视图预览", "warn", error=repr(exc))

    with open(report_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print("report ->", report_path)
    print("ALL OK" if result.get("ok") else "FAILED")


if __name__ == "__main__":
    main()
