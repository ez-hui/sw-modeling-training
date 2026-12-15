"""LJT01.02 斜齿轮：多截面放样切除（方案③）实测。

做法：同一个端面齿槽轮廓，在 5 个高度上各画一份，按 θ(z)=tanβ·(z−z0)/r 旋转，
再用 InsertCutBlend3 切成扭转齿槽，最后圆周阵列 63。

判据：齿顶面与齿侧面的交线（r≈ra、跨 z 的边），两端极角差应 = b·tanβ/r。
直齿版该值为 0；斜齿版应 ≈ 6.618°。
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
from sw_part import sketch, sketch_circle, sketch_line, sketch_arc, extrude_boss  # noqa: E402

# ---------------- 图纸参数 ----------------
MN, Z, BETA, ALPHAN, XN, B = 2.0, 63, 12.0, 20.0, -0.33, 35.0
HA, C = 1.0, 0.25

BETA_R = math.radians(BETA)
MT = MN / math.cos(BETA_R)
D = MT * Z
ALPHAT = math.atan(math.tan(math.radians(ALPHAN)) / math.cos(BETA_R))
DB = D * math.cos(ALPHAT)
RB = DB / 2.0
DA = D + 2 * MN * (HA + XN)
DF = D - 2 * MN * (HA + C - XN)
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

TWIST_DEG = math.degrees(B * math.tan(BETA_R) / (D / 2.0))
N_SEC = int(os.environ.get("N_SEC", "5"))

# 齿根圆与基圆的相对位置决定齿根怎么收口：
#   rf < rb（小齿数）→ 渐开线到基圆结束，再用径向直线拉到齿根圆
#   rf > rb（大齿数）→ 渐开线在齿根圆处就被截断，齿根弧直接连两侧齿面
# LJT01.02：RB=60.364, RF=61.248 -> rf > rb，必须走第二种，否则齿根多切两条缝
T1 = math.sqrt(max(0.0, (RF / RB) ** 2 - 1.0))
INV_RF = math.degrees(T1 - math.atan(T1))


def g(o, n, *a):
    return get_com_member(o, n, *a)


def log(step, status, **kw):
    print(json.dumps({"step": step, "status": status, **kw}, ensure_ascii=False), flush=True)


def polar(r, deg):
    a = math.radians(deg)
    return r * math.cos(a), r * math.sin(a)


def faces_of(model):
    return sum(len(g(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume(model):
    v = 0.0
    for b in model.GetBodies2(0, False) or []:
        p = [float(x) for x in (g(b, "GetMassProperties", 7800.0) or [])]
        if len(p) >= 4:
            v += p[3]
    return round(v * 1e9, 2)


def bbox(model):
    bs = [[float(v) * 1000.0 for v in g(b, "GetBodyBox")] for b in model.GetBodies2(0, False) or []]
    if not bs:
        return None
    return [round(min(b[i] for b in bs), 2) for i in range(3)] + \
           [round(max(b[i + 3] for b in bs), 2) for i in range(3)]


def make_plane(model, z_mm):
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2("前视基准面", "PLANE", 0, 0, 0, False, 0,
                                       create_empty_dispatch_variant(), 0):
        raise RuntimeError("选不中前视基准面")
    pl = model.FeatureManager.InsertRefPlane(8, z_mm / 1000.0, 0, 0, 0, 0)
    if pl is None:
        raise RuntimeError(f"基准面 z={z_mm} 失败")
    return str(g(pl, "Name"))


def tooth_sketch(model, plane, theta):
    """端面齿槽，整体绕原点转 theta 度。

    右齿面不能再用"左齿面取负 x"（那是关于 Y 轴镜像 = 按 -θ 旋转），
    否则左右齿面转角相反，轮廓在齿顶裂开 2θ（实测 6.6° -> 2 个轮廓）。
    正解：右齿面 = 镜像后再旋转 θ，等价于 R(θ−PHI)·M(I)。

    齿根：T1>0 时渐开线从齿根圆起画（rf>rb 的大齿数），T1=0 时用径向直线（rf<rb）。
    """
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
            # 齿根弧直接从右齿面根部连到左齿面根部，不加径向直线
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


def twist_probe(model, tol=0.15):
    """齿顶与齿侧交线：两端点都在 r≈ra、z 不同 -> 量极角差。"""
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
                r1 = math.hypot(p1[0], p1[1])
                r2 = math.hypot(p2[0], p2[1])
                if abs(r1 - RA) > tol or abs(r2 - RA) > tol or abs(p1[2] - p2[2]) < 2.0:
                    continue
                a1 = math.degrees(math.atan2(p1[1], p1[0]))
                a2 = math.degrees(math.atan2(p2[1], p2[0]))
                d = (a2 - a1 + 180.0) % 360.0 - 180.0
                out.append(d)
    return out


def main():
    out = r"tmp\helical\LJT01.02_loft.SLDPRT"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if os.path.exists(out):
        os.chmod(out, 0o777)
        os.remove(out)

    with SolidWorksSession(version=None) as s:
        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = s.new_part()
        s.sw.Visible = True

        # 光坯：φ131.5 × 35，沿 +Z
        with sketch(model, "前视基准面") as s1:
            sketch_circle(model, 0.0, 0.0, mm(RA))
        blank = extrude_boss(model, s1, mm(B), direction=False)
        blank.Name = "光坯"
        bb = bbox(model)
        log("光坯", "ok", bbox=bb, volume=volume(model), faces=faces_of(model))
        z0, z1 = bb[2], bb[5]

        # N 个截面，θ 沿 z 线性；两端各外扩 1mm，保证是穿透切除（否则端面齐平会切不动）
        z_lo, z_hi = z0 - 1.0, z1 + 1.0
        zs = [z_lo + (z_hi - z_lo) * i / (N_SEC - 1) for i in range(N_SEC)]
        names = []
        for z in zs:
            theta = TWIST_DEG * (z - z0) / B
            plane = "前视基准面" if abs(z) < 1e-6 else make_plane(model, z)
            tooth_sketch(model, plane, theta)
            name = str(g(last_feature(model), "Name"))
            names.append(name)
            ft = g(model, "FeatureByName", name)
            sk_obj = g(ft, "GetSpecificFeature2")
            n_contour = len(g(sk_obj, "GetSketchContours") or [])
            log("截面", "ok" if n_contour == 1 else "warn", z=round(z, 3),
                theta=round(theta, 4), sketch=name, contours=n_contour)

        f0, v0 = faces_of(model), volume(model)
        model.ClearSelection2(True)
        for n in reversed(names):
            model.FeatureByName(n).Select2(True, 1)
        model.InsertCutBlend3(False, False, False, 1.0, 0, 0)

        f1, v1 = faces_of(model), volume(model)
        last = last_feature(model)
        log("放样切除", "ok" if f1 > f0 else "fail",
            faces=[f0, f1], removed=round(v0 - v1, 1),
            feature=str(g(last, "Name")), kind=str(g(last, "GetTypeName2")))
        if f1 <= f0:
            log("放样切除", "fail", note="面数未变，未切到材料")
            s.save(model, out)
            return

        # 阵列
        axis = None
        model.ClearSelection2(True)
        model.Extension.SelectByID2("右视基准面", "PLANE", 0, 0, 0, False, 0,
                                    create_empty_dispatch_variant(), 0)
        model.Extension.SelectByID2("上视基准面", "PLANE", 0, 0, 0, True, 0,
                                    create_empty_dispatch_variant(), 0)
        model.InsertAxis2(True)
        model.ClearSelection2(True)
        for f in model.FeatureManager.GetFeatures(False) or []:
            if str(g(f, "GetTypeName2")) == "RefAxis":
                axis = str(g(f, "Name"))
                break

        import sw_pattern
        cut_name = str(g(last, "Name"))
        pat = sw_pattern.circular_pattern(model, cut_name, axis, 2 * math.pi, Z)
        log("阵列", "ok" if pat is not None else "fail", axis=axis,
            faces=faces_of(model), volume=volume(model))

        tw = twist_probe(model)
        log("扭转测量", "ok" if tw else "none",
            n=len(tw), median=round(sorted(abs(x) for x in tw)[len(tw) // 2], 4) if tw else None,
            expect=round(TWIST_DEG, 4))

        try:
            model.ForceRebuild3(False)
            model.ViewZoomtofit2()
        except Exception:
            pass
        ok = s.save(model, out)
        log("保存", "ok" if ok else "fail", out=out,
            bbox=bbox(model), faces=faces_of(model), volume=volume(model))


if __name__ == "__main__":
    main()
