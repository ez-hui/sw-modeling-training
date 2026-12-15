"""LJT01.02 圆柱斜齿轮（z=63, mn=2, β=12° 左旋, xn=−0.33）—— 完整件

布局：整体建在 +Z（0..35），因为 InsertRefPlane 会忽略负距离，
      负向偏移的基准面全部落在 z=0，截面会叠在一起，放样静默失败。

齿面：多截面放样切除，θ(z) = HAND·b·tanβ/(d/2)·z/b，HAND=−1 = 左旋。
齿根：本件 rf(61.248) > rb(60.364)，渐开线在齿根圆处截断，不画径向直线。
"""
import json
import math
import os
import sys

import sys as _s; _s.path.insert(0, r"../../tools")
from sw_bootstrap import ensure_sw_path

ensure_sw_path()

from sw_connect import mm, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import (  # noqa: E402
    sketch, sketch_circle, sketch_line, sketch_arc,
    extrude_boss, extrude_cut, chamfer,
)

# ---------------- 图纸参数 ----------------
MN, Z, BETA, ALPHAN, XN, B = 2.0, 63, 12.0, 20.0, -0.33, 35.0
HA, CC = 1.0, 0.25
L_HUB, D_RIM_IN, D_HUB, T_WEB = 43.0, 110.0, 56.0, 8.0
D_BORE, KEY_W, KEY_D = 40.0, 12.0, 3.3
D_HOLE, D_HOLE_PCD, N_HOLE = 17.0, 83.0, 6
CH = 1.0
HAND = -1                    # −1 = 左旋（图纸）
N_SEC = int(os.environ.get("N_SEC", "5"))

# ---------------- 派生 ----------------
BETA_R = math.radians(BETA)
MT = MN / math.cos(BETA_R)
D = MT * Z
ALPHAT = math.atan(math.tan(math.radians(ALPHAN)) / math.cos(BETA_R))
DB = D * math.cos(ALPHAT)
RB = DB / 2.0
DA = D + 2 * MN * (HA + XN)
DF = D - 2 * MN * (HA + CC - XN)
RA, RF = DA / 2.0, DF / 2.0
SN = MN * (math.pi / 2 + 2 * XN * math.tan(math.radians(ALPHAN)))
ST = SN / math.cos(BETA_R)
PT = math.pi * MT
ET = PT - ST
HALF = math.degrees(ET / D)
INV_AT = math.degrees(math.tan(ALPHAT) - ALPHAT)
PHI = 90.0 + HALF - INV_AT
DRA = 0.02
RA_CUT = RA + DRA
T2 = math.sqrt((RA_CUT / RB) ** 2 - 1.0)
INV_TIP = math.degrees(math.tan(math.acos(RB / RA_CUT)) - math.acos(RB / RA_CUT))
T1 = math.sqrt(max(0.0, (RF / RB) ** 2 - 1.0))
INV_RF = math.degrees(T1 - math.atan(T1))
TWIST_DEG = math.degrees(B * math.tan(BETA_R) / (D / 2.0))

Z_MID = B / 2.0                      # 17.5  齿宽中面
Z_WEB_PLANE = (B + T_WEB) / 2.0      # 21.5  辐板定位面（向 −Z 长 8 -> 13.5..21.5）
Z_HUB_TOP = B + (L_HUB - B) / 2.0    # 39.0  轮毂上端（向 −Z 长 43 -> −4..39）


def g(o, n, *a):
    return get_com_member(o, n, *a)


def log(step, status, **kw):
    print(json.dumps({"step": step, "status": status, **kw}, ensure_ascii=False), flush=True)


def polar(r, deg):
    a = math.radians(deg)
    return r * math.cos(a), r * math.sin(a)


def body_box_mm(model):
    bs = [[float(v) * 1000.0 for v in g(b, "GetBodyBox")]
          for b in model.GetBodies2(0, False) or []]
    if not bs:
        return None
    return ([round(min(b[i] for b in bs), 3) for i in range(3)]
            + [round(max(b[i + 3] for b in bs), 3) for i in range(3)])


def face_count(model):
    return sum(len(g(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume_mm3(model):
    v = 0.0
    for b in model.GetBodies2(0, False) or []:
        p = [float(x) for x in (g(b, "GetMassProperties", 7800.0) or [])]
        if len(p) >= 4:
            v += p[3]
    return round(v * 1e9, 2)


def make_plane(model, z_mm):
    """只允许正距离：InsertRefPlane 会忽略负值，负值会静默落回 z=0。"""
    if z_mm < -1e-9:
        raise ValueError(f"基准面偏移必须为正，收到 {z_mm}")
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0,
                                       create_empty_dispatch_variant(), 0):
        raise RuntimeError("选不中前视基准面")
    pl = model.FeatureManager.InsertRefPlane(8, max(z_mm, 0.0) / 1000.0, 0, 0, 0, 0)
    if pl is None:
        raise RuntimeError(f"基准面 z={z_mm} 失败")
    return str(g(pl, "Name"))


def make_z_axis(model):
    model.ClearSelection2(True)
    picked = 0
    for name in ("右视基准面", "上视基准面"):
        if model.Extension.SelectByID2(name, "PLANE", 0, 0, 0, picked > 0, 0,
                                       create_empty_dispatch_variant(), 0):
            picked += 1
    if picked < 2:
        raise RuntimeError("基准面选择失败")
    model.InsertAxis2(True)
    model.ClearSelection2(True)
    for f in model.FeatureManager.GetFeatures(False) or []:
        if str(g(f, "GetTypeName2")) == "RefAxis":
            return str(g(f, "Name"))
    raise RuntimeError("基准轴创建失败")


def select_circle_edges(model, diameter_mm, z_mm, tol=0.5, append=False):
    if not append:
        model.ClearSelection2(True)
    target = diameter_mm / 2.0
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
                    if abs(cp[6] * 1000 - target) > tol or abs(cp[2] * 1000 - z_mm) > tol:
                        continue
                    key = (round(cp[0] * 1000, 3), round(cp[1] * 1000, 3), round(cp[2] * 1000, 3))
                    if key in seen:
                        continue
                    seen.add(key)
                    edge.Select2(True, 0)
                    n += 1
                except Exception:
                    continue
    return n


def tooth_sketch(model, plane, theta):
    phi = PHI + theta
    tip_l = PHI + INV_TIP + theta
    tip_r = 180.0 - PHI - INV_TIP + theta
    root_l = PHI + INV_RF + theta
    root_r = 180.0 - PHI - INV_RF + theta

    ax = f'{RB:.9f}*(cos(t)+t*sin(t))'
    by = f'{RB:.9f}*(sin(t)-t*cos(t))'
    ca, sa = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    cb, sb = math.cos(math.radians(theta - PHI)), math.sin(math.radians(theta - PHI))
    xl = f'({ax})*{ca:.15f} - ({by})*{sa:.15f}'
    yl = f'({ax})*{sa:.15f} + ({by})*{ca:.15f}'
    xr = f'-({ax})*{cb:.15f} - ({by})*{sb:.15f}'
    yr = f'-({ax})*{sb:.15f} + ({by})*{cb:.15f}'

    with sketch(model, plane):
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        t1s, t2s = f"{T1:.12f}", f"{T2:.12f}"
        sm.CreateEquationSpline2(xl, yl, "0", t1s, t2s, False, 0.0, 0.0, 0.0, True, True)
        sm.CreateEquationSpline2(xr, yr, "0", t1s, t2s, False, 0.0, 0.0, 0.0, True, True)
        p1, p2 = polar(RA_CUT, tip_l), polar(RA_CUT, tip_r)
        sketch_arc(model, 0.0, 0.0, mm(p1[0]), mm(p1[1]), mm(p2[0]), mm(p2[1]), -1)
        if T1 > 1e-9:
            q1, q2 = polar(RF, root_r), polar(RF, root_l)
            sketch_arc(model, 0.0, 0.0, mm(q1[0]), mm(q1[1]), mm(q2[0]), mm(q2[1]), 1)
        else:
            pb_r, pr_r = polar(RB, root_r), polar(RF, root_r)
            sketch_line(model, mm(pb_r[0]), mm(pb_r[1]), mm(pr_r[0]), mm(pr_r[1]))
            pr_l, pb_l = polar(RF, root_l), polar(RB, root_l)
            sketch_arc(model, 0.0, 0.0, mm(pr_r[0]), mm(pr_r[1]), mm(pr_l[0]), mm(pr_l[1]), 1)
            sketch_line(model, mm(pr_l[0]), mm(pr_l[1]), mm(pb_l[0]), mm(pb_l[1]))
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass


def last_feature(model):
    return model.FeatureByPositionReverse(0)


def check_root(model):
    rmin = 1e9
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            for edge in g(face, "GetEdges") or []:
                for vname in ("GetStartVertex", "GetEndVertex"):
                    v = g(edge, vname)
                    if v is None:
                        continue
                    p = [float(x) * 1000 for x in g(v, "GetPoint")]
                    rmin = min(rmin, math.hypot(p[0], p[1]))
    return round(rmin, 4)


def twist_probe(model, tol=0.15):
    out = []
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            for edge in g(face, "GetEdges") or []:
                try:
                    v1, v2 = g(edge, "GetStartVertex"), g(edge, "GetEndVertex")
                    if v1 is None or v2 is None:
                        continue
                    p1 = [float(v) * 1000.0 for v in g(v1, "GetPoint")]
                    p2 = [float(v) * 1000.0 for v in g(v2, "GetPoint")]
                except Exception:
                    continue
                if abs(math.hypot(p1[0], p1[1]) - RA) > tol:
                    continue
                if abs(math.hypot(p2[0], p2[1]) - RA) > tol or abs(p1[2] - p2[2]) < 2.0:
                    continue
                a1 = math.degrees(math.atan2(p1[1], p1[0]))
                a2 = math.degrees(math.atan2(p2[1], p2[0]))
                out.append((a2 - a1 + 180.0) % 360.0 - 180.0)
    return out


def main():
    out_dir = r"out/case-005"
    os.makedirs(out_dir, exist_ok=True)
    sldprt = os.path.join(out_dir, "LJT01.02_圆柱斜齿轮_螺旋版.SLDPRT")
    if os.path.exists(sldprt):
        os.chmod(sldprt, 0o777)
        os.remove(sldprt)

    result = {"ok": False}
    with SolidWorksSession(version=None) as session:
        for doc in list(g(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = session.new_part()
        session.sw.Visible = True

        # 1 齿圈 φ131.495 / φ110 × 35，沿 +Z
        with sketch(model, "前视基准面") as s1:
            sketch_circle(model, 0.0, 0.0, mm(RA))
            sketch_circle(model, 0.0, 0.0, mm(D_RIM_IN / 2))
        ring = extrude_boss(model, s1, mm(B), direction=False)
        ring.Name = "齿圈_φ131.5x35"
        log("齿圈", "ok", bbox=body_box_mm(model))

        # 2 辐板 φ110/φ56 × 8，居中（定位面 z=21.5，向 −Z 长 8 -> 13.5..21.5）
        pname = make_plane(model, Z_WEB_PLANE)
        with sketch(model, pname) as s2:
            sketch_circle(model, 0.0, 0.0, mm(D_RIM_IN / 2))
            sketch_circle(model, 0.0, 0.0, mm(D_HUB / 2))
        web = extrude_boss(model, s2, mm(T_WEB))
        web.Name = "辐板_φ110x8"
        log("辐板", "ok", volume=volume_mm3(model))

        # 3 轮毂 φ56 × 43，上端 z=39（−4..39）
        pname2 = make_plane(model, Z_HUB_TOP)
        with sketch(model, pname2) as s3:
            sketch_circle(model, 0.0, 0.0, mm(D_HUB / 2))
        hub = extrude_boss(model, s3, mm(L_HUB))
        hub.Name = "轮毂_φ56x43"
        box = body_box_mm(model)
        log("轮毂", "ok", bbox=box)

        # 4 6×φ17 贯穿
        pname3 = make_plane(model, Z_MID)
        with sketch(model, pname3) as s4:
            sketch_circle(model, mm(D_HOLE_PCD / 2), 0.0, mm(D_HOLE / 2))
        h1 = extrude_cut(model, s4, 0, both_directions=True)
        h1.Name = "孔_φ17"
        axis = make_z_axis(model)
        import sw_pattern
        pat_h = sw_pattern.circular_pattern(model, "孔_φ17", axis, 2 * math.pi, N_HOLE)
        if pat_h is not None:
            pat_h.Name = "孔阵列_6"
        log("6×φ17", "ok" if (h1 and pat_h) else "fail", faces=face_count(model))

        # 5 内孔 φ40H7 贯穿
        with sketch(model, pname2) as s5:
            sketch_circle(model, 0.0, 0.0, mm(D_BORE / 2))
        bore = extrude_cut(model, s5, 0, both_directions=True)
        bore.Name = "内孔_φ40H7"
        log("内孔", "ok" if bore else "fail")

        # 6 键槽 12 × 3.3
        y_bot = D_BORE / 2.0 + KEY_D
        with sketch(model, pname2) as s6:
            sketch_line(model, mm(-KEY_W / 2), mm(0.0), mm(-KEY_W / 2), mm(y_bot))
            sketch_line(model, mm(-KEY_W / 2), mm(y_bot), mm(KEY_W / 2), mm(y_bot))
            sketch_line(model, mm(KEY_W / 2), mm(y_bot), mm(KEY_W / 2), mm(0.0))
            sketch_line(model, mm(KEY_W / 2), mm(0.0), mm(-KEY_W / 2), mm(0.0))
        key = extrude_cut(model, s6, 0, both_directions=True)
        key.Name = "键槽_12x3.3"
        log("键槽", "ok" if key else "fail", y_bot=round(y_bot, 2))

        # 7 孔口 C1（必须在键槽之后、单独一步）
        n1 = select_circle_edges(model, D_BORE, Z_HUB_TOP, tol=3.0)
        n2 = select_circle_edges(model, D_BORE, Z_HUB_TOP - L_HUB, tol=3.0, append=True)
        ch1 = chamfer(model, mm(CH))
        log("孔口C1", "ok" if ch1 is not None else "warn", edges=n1 + n2)

        # 8 齿顶 C1（切齿之前）
        n3 = select_circle_edges(model, DA, 0.0, tol=0.4)
        n4 = select_circle_edges(model, DA, B, tol=0.4, append=True)
        ch2 = chamfer(model, mm(CH))
        log("齿顶C1", "ok" if ch2 is not None else "warn", edges=n3 + n4)

        # 9 左旋放样切齿：截面 0..36（下端齐平、上端外扩 1mm）
        v0 = volume_mm3(model)
        z_lo, z_hi = 0.0, B + 1.0
        names = []
        for i in range(N_SEC):
            z = z_lo + (z_hi - z_lo) * i / (N_SEC - 1)
            theta = HAND * TWIST_DEG * z / B
            plane = "前视基准面" if abs(z) < 1e-6 else make_plane(model, z)
            tooth_sketch(model, plane, theta)
            name = str(g(last_feature(model), "Name"))
            names.append(name)
            ft = g(model, "FeatureByName", name)
            n_contour = len(g(g(ft, "GetSpecificFeature2"), "GetSketchContours") or [])
            log("截面", "ok" if n_contour == 1 else "warn",
                z=round(z, 2), theta=round(theta, 4), sketch=name, contours=n_contour)
            if n_contour != 1:
                raise RuntimeError(f"截面轮廓不闭合（{n_contour}）")

        model.ClearSelection2(True)
        for n in reversed(names):
            model.FeatureByName(n).Select2(True, 1)
        model.InsertCutBlend3(False, False, False, 1.0, 0, 0)
        cut = last_feature(model)
        cut_name = str(g(cut, "Name"))
        v1 = volume_mm3(model)
        ok_cut = v1 < v0 - 1
        log("放样切齿", "ok" if ok_cut else "fail",
            feature=cut_name, kind=str(g(cut, "GetTypeName2")), removed=round(v0 - v1, 1))
        if not ok_cut:
            raise RuntimeError("放样切齿未切到材料")

        pat = sw_pattern.circular_pattern(model, cut_name, axis, 2 * math.pi, Z)
        if pat is not None:
            pat.Name = "齿槽阵列_63"
        log("齿阵列", "ok" if pat is not None else "fail", faces=face_count(model))

        # 10 核验
        tw = twist_probe(model)
        tw_med = round(sorted(abs(x) for x in tw)[len(tw) // 2], 4) if tw else None
        rmin = check_root(model)
        log("核验", "ok",
            bbox=body_box_mm(model), faces=face_count(model), volume=volume_mm3(model),
            rmin_mm=rmin, rf_mm=round(RF, 4), min_radius_ok=abs(rmin - RF) < 0.05,
            twist_median=tw_med, twist_design=round(TWIST_DEG, 4),
            hand="左旋" if HAND < 0 else "右旋")

        try:
            model.BlankRefGeom()
        except Exception:
            pass
        try:
            model.ForceRebuild3(False)
            model.ViewZoomtofit2()
        except Exception:
            pass
        ok_save = session.save(model, sldprt)
        step_file = sldprt.replace(".SLDPRT", ".STEP")
        ok_step = session.export(model, step_file)
        log("保存", "ok" if ok_save else "fail", out=sldprt,
            size=os.path.getsize(sldprt) if os.path.exists(sldprt) else 0)
        log("导出STEP", "ok" if ok_step else "fail")

        result.update({"ok": bool(ok_save), "file": sldprt,
                       "bbox": body_box_mm(model), "faces": face_count(model),
                       "volume": volume_mm3(model), "twist": tw_med, "rmin": rmin})
        try:
            from sw_review import save_review_previews
            prev = save_review_previews(model, os.path.join(out_dir, "preview_helical"),
                                        basename="螺旋版")
            log("四视图", "ok", count=len(prev or []))
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))

    print(json.dumps(result, ensure_ascii=False, indent=1), flush=True)


if __name__ == "__main__":
    main()
