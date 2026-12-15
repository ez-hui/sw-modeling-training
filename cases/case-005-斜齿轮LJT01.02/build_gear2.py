"""LJT01.02 圆柱斜齿轮（z=63, mn=2, β=12° 左旋, xn=-0.33）

本轮范围：除螺旋外的全部几何 —— 齿圈/辐板/轮毂/6×φ17/内孔φ40H7+键槽12/端面齿槽/阵列/倒角。
螺旋角 β=12° 的齿面扭转未能通过 SW COM 实现（见 README 的接口测试记录），
本脚本先按【直齿】出几何（端面齿廓仍用斜齿轮的端面参数 mt/αt，齿形正确），
螺旋部分给人工步骤。

端面参数（全部由图纸参数派生，不写死小数）：
  mt = mn/cosβ, αt = atan(tanαn/cosβ)
  d = mt·z, da = d+2mn(ha*+xn), df = d−2mn(ha*+c*−xn)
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
    extrude_boss, extrude_cut, fillet, chamfer,
)

# ---------------- 图纸参数 ----------------
MN = 2.0
Z = 63
BETA = 12.0
ALPHAN = 20.0
XN = -0.33
B = 35.0            # 齿宽
L_HUB = 43.0        # 轮毂总长
D_RIM_IN = 110.0    # 齿圈内径
D_HUB = 56.0        # 轮毂外径
T_WEB = 8.0         # 辐板厚
D_BORE = 40.0       # 内孔 φ40H7
KEY_W = 12.0        # 键槽宽（深度图纸未标，按 GB/T 1095 φ40 轴 12×8 → 毂槽深 3.3）
KEY_D = 3.3
D_HOLE = 17.0       # 6×φ17
D_HOLE_PCD = 83.0   # 孔分布圆
N_HOLE = 6
CH = 1.0            # 未注倒角 C1

# ---------------- 派生 ----------------
BETA_R = math.radians(BETA)
MT = MN / math.cos(BETA_R)
D = MT * Z
ALPHAT = math.atan(math.tan(math.radians(ALPHAN)) / math.cos(BETA_R))
DB = D * math.cos(ALPHAT)
RB = DB / 2.0
DA = D + 2 * MN * (1.0 + XN)
DF = D - 2 * MN * (1.0 + 0.25 - XN)
RA, RF = DA / 2.0, DF / 2.0
# 分度圆齿槽半角（含变位）：(pt - st)/d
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

Z_WEB = -(B - T_WEB) / 2.0        # 辐板中心 z = -13.5
Z_HUB_TOP = (L_HUB - B) / 2.0     # 轮毂上端 z = +4


def log(step, status, **kw):
    rec = {"step": step, "status": status}
    rec.update(kw)
    print(json.dumps(rec, ensure_ascii=False), flush=True)


def g(o, n, *a):
    return get_com_member(o, n, *a)


def body_box_mm(model):
    boxes = []
    for b in model.GetBodies2(0, False) or []:
        boxes.append([float(v) * 1000.0 for v in list(g(b, "GetBodyBox"))])
    if not boxes:
        return None
    return ([round(min(b[i] for b in boxes), 3) for i in range(3)]
            + [round(max(b[i + 3] for b in boxes), 3) for i in range(3)])


def face_count(model):
    return sum(len(g(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume_mm3(model):
    v = 0.0
    for b in model.GetBodies2(0, False) or []:
        props = [float(x) for x in (g(b, "GetMassProperties", 7800.0) or [])]
        if len(props) >= 4:
            v += props[3]
    return round(v * 1e9, 2)


def polar(r_mm, deg):
    a = math.radians(deg)
    return r_mm * math.cos(a), r_mm * math.sin(a)


def add_global_variables(model):
    mgr = g(model, "GetEquationMgr")
    defined = [
        ("modn", "2", "法向模数"),
        ("z", "63", "齿数"),
        ("beta", "12", "螺旋角"),
        ("alphan", "20", "法向压力角"),
        ("xn", "-0.33", "径向变位系数"),
        ("b", "35", "齿宽"),
        ("mt", '"modn"/cos("beta")', "端面模数"),
        ("d", '"mt"*"z"', "分度圆"),
        ("alphat", 'atn(tan("alphan")/cos("beta"))*180/pi', "端面压力角"),
        ("db", '"d"*cos("alphat")', "基圆"),
        ("rb", '"db"/2', "基圆半径"),
        ("da", '"d"+2*"modn"*(1+"xn")', "齿顶圆"),
        ("df", '"d"-2*"modn"*(1.25-"xn")', "齿根圆"),
        ("ra", '"da"/2', "齿顶半径"),
        ("rf", '"df"/2', "齿根半径"),
        ("dra", "0.02", "齿顶切除余量"),
        ("t2", 'sqr((("ra"+"dra")/"rb")^2-1)', "渐开线参数上限"),
        ("phi", '90+90/"z"-(tan("alphat")*180/pi-"alphat")', "渐开线起点旋转角（近似）"),
    ]
    failed = []
    for name, expr, comment in defined:
        try:
            if not mgr.Add(-1, f'"{name}" = {expr}\'{comment}'):
                failed.append(name)
        except Exception as exc:
            failed.append(f"{name}({exc.__class__.__name__})")
    model.ForceRebuild3(False)
    if failed:
        log("全局变量", "warn", failed=failed)
    else:
        log("全局变量", "ok", count=len(defined))


def make_plane(model, z_mm):
    """在前视基准面偏移处建基准面，返回名称。"""
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0,
                                       create_empty_dispatch_variant(), 0):
        raise RuntimeError("选不中前视基准面")
    pl = model.FeatureManager.InsertRefPlane(8, z_mm / 1000.0, 0, 0, 0, 0)
    if pl is None:
        raise RuntimeError(f"基准面 z={z_mm} 创建失败")
    return str(g(pl, "Name"))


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


def build_tooth_sketch(model):
    """端面齿槽：2 条方程式渐开线 + 齿顶弧 + 2 径向直线 + 齿根弧。"""
    t_tip = T2
    inv_tip = math.degrees(math.tan(math.acos(RB / RA_CUT)) - math.acos(RB / RA_CUT))
    tip_l = PHI + inv_tip
    tip_r = 180.0 - tip_l
    base_r = 180.0 - PHI

    with sketch(model, "前视基准面") as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        # 全局变量在本机新零件里不可靠（Add 返回 False，"rb" 求值为 0），
        # 渐开线系数全部内联数值，保证端点与弧精确重合。
        ax = f'{RB:.9f}*(cos(t)+t*sin(t))'
        by = f'{RB:.9f}*(sin(t)-t*cos(t))'
        c_phi = math.cos(math.radians(PHI))
        s_phi = math.sin(math.radians(PHI))
        xl = f'({ax})*{c_phi:.15f} - ({by})*{s_phi:.15f}'
        yl = f'({ax})*{s_phi:.15f} + ({by})*{c_phi:.15f}'
        # RangeEnd 与旋转角都用数值：本机新零件里全局变量引用不稳定（实测 Add 返回 False、
        # 样条求值失败），只有内联数值能保证样条生成。
        c_phi = math.cos(math.radians(PHI))
        s_phi = math.sin(math.radians(PHI))
        ax2 = f'({ax}*{c_phi:.15f} - ({by}*{s_phi:.15f}))'
        s_l = sm.CreateEquationSpline2(xl, yl, "0", "0", f"{T2:.12f}", False, 0.0, 0.0, 0.0, True, True)
        s_r = sm.CreateEquationSpline2(f"-({xl})", yl, "0", "0", f"{T2:.12f}", False, 0.0, 0.0, 0.0, True, True)
        log("渐开线", "ok" if (s_l and s_r) else "fail",
            t2=round(t_tip, 8), phi=round(PHI, 4), half_slot=round(HALF, 4))

        p1, p2 = polar(RA_CUT, tip_l), polar(RA_CUT, tip_r)
        sketch_arc(model, 0.0, 0.0, mm(p1[0]), mm(p1[1]), mm(p2[0]), mm(p2[1]), -1)
        pb_r, pr_r = polar(RB, base_r), polar(RF, base_r)
        sketch_line(model, mm(pb_r[0]), mm(pb_r[1]), mm(pr_r[0]), mm(pr_r[1]))
        pr_l, pb_l = polar(RF, PHI), polar(RB, PHI)
        sketch_arc(model, 0.0, 0.0, mm(pr_r[0]), mm(pr_r[1]), mm(pr_l[0]), mm(pr_l[1]), 1)
        sketch_line(model, mm(pr_l[0]), mm(pr_l[1]), mm(pb_l[0]), mm(pb_l[1]))
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass

    ft = g(model, "FeatureByName", str(sk))
    sk_obj = g(ft, "GetSpecificFeature2")
    contours = g(sk_obj, "GetSketchContours") or []
    log("齿槽草图", "ok" if len(contours) == 1 else "warn", contours=len(contours))
    if len(contours) != 1:
        raise RuntimeError(f"齿槽轮廓不闭合（{len(contours)} 个）")
    return str(sk)


def main():
    out_dir = r"out/case-005"
    os.makedirs(out_dir, exist_ok=True)
    sldprt = os.path.join(out_dir, "LJT01.02_圆柱斜齿轮_直齿版.SLDPRT")
    report = {
        "part": "LJT01.02 圆柱斜齿轮",
        "scope": "除螺旋角外全部几何；齿面未做 β=12° 扭转",
        "params": {"mn": MN, "z": Z, "beta": BETA, "alphan": ALPHAN, "xn": XN, "b": B,
                   "hub_len": L_HUB, "rim_in": D_RIM_IN, "hub_od": D_HUB, "web_t": T_WEB,
                   "bore": D_BORE, "key": [KEY_W, KEY_D], "holes": [N_HOLE, D_HOLE, D_HOLE_PCD]},
        "derived": {"mt": round(MT, 6), "d": round(D, 4), "alphat_deg": round(math.degrees(ALPHAT), 4),
                    "db": round(DB, 4), "da": round(DA, 4), "df": round(DF, 4),
                    "phi_deg": round(PHI, 4), "slot_half_deg": round(HALF, 4), "t2": round(T2, 8)},
        "steps": [],
    }
    result = {"ok": False}
    with SolidWorksSession(version=None) as session:
        for doc in list(g(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = session.new_part()
        session.sw.Visible = True
        add_global_variables(model)

        # 1 齿圈环 φ131.495 / φ110 × 35
        with sketch(model, "前视基准面") as s1:
            sketch_circle(model, 0.0, 0.0, mm(RA))
            sketch_circle(model, 0.0, 0.0, mm(D_RIM_IN / 2.0))
        ring = extrude_boss(model, s1, mm(B))
        ring.Name = "齿圈_φ131.5x35"
        log("齿圈", "ok", bbox=body_box_mm(model), volume=volume_mm3(model))

        # 2 辐板环 φ110 / φ56 × 8（居中）
        pname = make_plane(model, Z_WEB)
        with sketch(model, pname) as s2:
            sketch_circle(model, 0.0, 0.0, mm(D_RIM_IN / 2.0))
            sketch_circle(model, 0.0, 0.0, mm(D_HUB / 2.0))
        web = extrude_boss(model, s2, mm(T_WEB))
        web.Name = "辐板_φ110x8"
        log("辐板", "ok", bbox=body_box_mm(model), volume=volume_mm3(model))

        # 3 轮毂 φ56 × 43（上端 z=+4）
        pname2 = make_plane(model, Z_HUB_TOP)
        with sketch(model, pname2) as s3:
            sketch_circle(model, 0.0, 0.0, mm(D_HUB / 2.0))
        hub = extrude_boss(model, s3, mm(L_HUB))
        hub.Name = "轮毂_φ56x43"
        log("轮毂", "ok", bbox=body_box_mm(model), volume=volume_mm3(model))

        box = body_box_mm(model)
        z_front, z_back = box[5], box[2]

        # 4 6×φ17（辐板中面起，贯穿）
        pname3 = make_plane(model, Z_WEB)
        r_pcd = D_HOLE_PCD / 2.0
        with sketch(model, pname3) as s4:
            sketch_circle(model, mm(r_pcd), 0.0, mm(D_HOLE / 2.0))
        h1 = extrude_cut(model, s4, 0, both_directions=True)
        h1.Name = "孔_φ17"
        axis = make_z_axis(model)
        pat_h = __import__("sw_pattern").circular_pattern(model, "孔_φ17", axis, 2 * math.pi, N_HOLE)
        if pat_h is not None:
            pat_h.Name = "孔阵列_6"
        log("6×φ17", "ok" if (h1 and pat_h) else "fail", faces=face_count(model))

        # 5 内孔 φ40 贯穿（从轮毂上端面）
        pname4 = make_plane(model, Z_HUB_TOP)
        with sketch(model, pname4) as s5:
            sketch_circle(model, 0.0, 0.0, mm(D_BORE / 2.0))
        bore = extrude_cut(model, s5, 0, both_directions=True)
        bore.Name = "内孔_φ40H7"
        log("内孔", "ok" if bore else "fail", faces=face_count(model))

        # 6 键槽 12 × 3.3（矩形越过孔心）
        y_bot = D_BORE / 2.0 + KEY_D
        with sketch(model, pname4) as s6:
            sketch_line(model, mm(-KEY_W / 2), mm(0.0), mm(-KEY_W / 2), mm(y_bot))
            sketch_line(model, mm(-KEY_W / 2), mm(y_bot), mm(KEY_W / 2), mm(y_bot))
            sketch_line(model, mm(KEY_W / 2), mm(y_bot), mm(KEY_W / 2), mm(0.0))
            sketch_line(model, mm(KEY_W / 2), mm(0.0), mm(-KEY_W / 2), mm(0.0))
        key = extrude_cut(model, s6, 0, both_directions=True)
        key.Name = "键槽_12x3.3"
        log("键槽", "ok" if key else "fail", y_bot=round(y_bot, 2))

        # 7 孔口 C1（键槽之前）
        n1 = select_circle_edges(model, D_BORE, z_front, tol=3.0)
        n2 = select_circle_edges(model, D_BORE, z_back, tol=3.0, append=True)
        ch1 = chamfer(model, mm(CH))
        log("孔口C1", "ok" if ch1 is not None else "warn", edges=n1 + n2)

        # 8 齿顶 C1（切齿前）
        n3 = select_circle_edges(model, DA, 0.0, tol=0.4)      # 齿圈上端面
        n4 = select_circle_edges(model, DA, -B, tol=0.4, append=True)  # 齿圈下端面
        ch2 = chamfer(model, mm(CH))
        log("齿顶C1", "ok" if ch2 is not None else "warn", edges=n3 + n4)

        # 9 齿槽 + 阵列 63
        v0 = volume_mm3(model)
        sk_name = build_tooth_sketch(model)
        cut = extrude_cut(model, sk_name, 0, both_directions=True, flip=False)
        if cut is None:
            cut = extrude_cut(model, sk_name, 0, both_directions=True, flip=True)
        if cut is None:
            raise RuntimeError("齿槽切除失败")
        cut.Name = "齿槽切除"
        v1 = volume_mm3(model)
        log("齿槽切除", "ok", removed=round(v0 - v1, 1), faces=face_count(model))

        pat = __import__("sw_pattern").circular_pattern(model, "齿槽切除", axis, 2 * math.pi, Z)
        if pat is None:
            raise RuntimeError("齿阵列失败")
        pat.Name = "齿槽阵列_63"
        log("齿槽阵列", "ok", faces=face_count(model))

        # 10 保存 + 导出 + 预览
        try:
            model.BlankRefGeom()
        except Exception:
            pass
        model.ForceRebuild3(False)
        model.ViewZoomtofit2()
        ok_save = session.save(model, sldprt)
        step_file = sldprt.replace(".SLDPRT", ".STEP")
        ok_step = session.export(model, step_file)
        log("保存", "ok" if ok_save else "fail",
            size=os.path.getsize(sldprt) if os.path.exists(sldprt) else 0)
        log("导出STEP", "ok" if ok_step else "fail")

        result["final"] = {"bbox_mm": body_box_mm(model), "faces": face_count(model),
                           "faces_per_tooth": round(face_count(model) / Z, 1),
                           "volume_mm3": volume_mm3(model)}
        result["ok"] = bool(ok_save and ok_step)
        try:
            from sw_review import save_review_previews
            prev = save_review_previews(model, os.path.join(out_dir, "preview"), basename="直齿版")
            log("四视图", "ok", count=len(prev or []))
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))

    report["result"] = result
    with open(os.path.join(out_dir, "build_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=1), flush=True)


if __name__ == "__main__":
    main()
