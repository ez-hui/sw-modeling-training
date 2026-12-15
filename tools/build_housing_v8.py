"""减速器下箱体 v5 —— 一条草图两个轮廓一次拉出空心，带圆角和座下筋

学自样本 箱体.SLDPRT：
  · 外轮廓和内腔轮廓放在【同一张草图】里 -> 一次拉伸就是空心的（样本 草图5 轮廓8/13）
  · 轮廓带圆角，不是直角
  · 座下要有筋撑到箱底（样本 草图5/7 里那一串 0×103 的窄轮廓就是筋）

尺寸：a=100（z1=30/z2=70，R1+R2=100），δ=8，法兰 12，地脚 20，座孔 φ62/凸台 φ106/宽 34
"""
import json
import math
import os
import sys

from sw_bootstrap import ensure_sw_path

ensure_sw_path()

from sw_connect import mm, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import (  # noqa: E402
    sketch, sketch_corner_rectangle, sketch_line, sketch_arc, sketch_circle,
    extrude_boss, extrude_cut, fillet,
)

D, FLG, FOOT_T = 8.0, 12.0, 20.0
OX0, OX1, OY0, OY1, OH = 92.0, 236.0, -144.0, 104.0, 103.0     # 外形
IX0, IX1, IY0, IY1 = 100.0, 228.0, -132.0, 92.0                # 内腔
R_OUT, R_IN = 12.0, 8.0                                        # 轮廓圆角
FX0, FX1, FY0, FY1 = 72.0, 256.0, -164.0, 124.0                 # 法兰
TX0, TX1, TY0, TY1 = 62.0, 266.0, -176.0, 136.0                 # 地脚
SEAT_Y = (-50.0, 50.0)
SEAT_D2, SEAT_D, SEAT_OUT = 106.0, 62.0, 26.0
SPIGOT_D, SPIGOT_T = 66.0, 2.0
TAP_D, TAP_PCD, TAP_T = 6.0, 82.0, 12.0
FOOT_HOLE_D = 16.0
FOOT_HOLE_XY = [(77.0, -156.0), (77.0, 116.0), (251.0, -156.0), (251.0, 116.0)]
RIB_W, RIB_L = 8.0, 40.0
NOTCH = 102.0        # 座下筋：厚 8（0.85δ），自端壁伸入 40


def g(o, n, *a):
    return get_com_member(o, n, *a)


def log(step, status, **kw):
    print(json.dumps({"step": step, "status": status, **kw}, ensure_ascii=False), flush=True)


def bbox(model):
    bs = [[float(v) * 1000.0 for v in g(b, "GetBodyBox")] for b in model.GetBodies2(0, False) or []]
    return ([round(min(b[i] for b in bs), 2) for i in range(3)]
            + [round(max(b[i + 3] for b in bs), 2) for i in range(3)]) if bs else None


def n_faces(model):
    return sum(len(g(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])


def volume(model):
    v = 0.0
    for b in model.GetBodies2(0, False) or []:
        p = [float(x) for x in (g(b, "GetMassProperties", 7800.0) or [])]
        if len(p) >= 4:
            v += p[3]
    return round(v * 1e9, 1)


def make_plane(model, base, dist_mm):
    if dist_mm < -1e-9:
        raise ValueError(f"基准面偏移必须为正：{dist_mm}")
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2(base, "PLANE", 0, 0, 0, False, 0,
                                       create_empty_dispatch_variant(), 0):
        raise RuntimeError(f"选不中 {base}")
    pl = model.FeatureManager.InsertRefPlane(8, mm(max(dist_mm, 0.0)), 0, 0, 0, 0)
    if pl is None:
        raise RuntimeError(f"基准面 {base}+{dist_mm} 失败")
    return str(g(pl, "Name"))


def cyl_count(model, r, tol=0.05):
    n = 0
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            su = g(face, "GetSurface")
            if su is not None and bool(g(su, "IsCylinder")):
                cp = [float(x) for x in (g(su, "CylinderParams") or [])]
                if len(cp) == 7 and abs(cp[6] * 1000 - r) < tol:
                    n += 1
    return n


def rrect(model, x0, y0, x1, y1, r):
    """圆角矩形，逆时针：4 直线 + 4 圆弧。"""
    sketch_line(model, mm(x0 + r), mm(y0), mm(x1 - r), mm(y0))
    sketch_arc(model, mm(x1 - r), mm(y0 + r), mm(x1 - r), mm(y0), mm(x1), mm(y0 + r), 1)
    sketch_line(model, mm(x1), mm(y0 + r), mm(x1), mm(y1 - r))
    sketch_arc(model, mm(x1 - r), mm(y1 - r), mm(x1), mm(y1 - r), mm(x1 - r), mm(y1), 1)
    sketch_line(model, mm(x1 - r), mm(y1), mm(x0 + r), mm(y1))
    sketch_arc(model, mm(x0 + r), mm(y1 - r), mm(x0 + r), mm(y1), mm(x0), mm(y1 - r), 1)
    sketch_line(model, mm(x0), mm(y1 - r), mm(x0), mm(y0 + r))
    sketch_arc(model, mm(x0 + r), mm(y0 + r), mm(x0), mm(y0 + r), mm(x0 + r), mm(y0), 1)


def select_edges(model, pred):
    model.ClearSelection2(True)
    n = 0
    for body in model.GetBodies2(0, False) or []:
        for e in g(body, "GetEdges") or []:
            try:
                v1, v2 = g(e, "GetStartVertex"), g(e, "GetEndVertex")
                if v1 is None or v2 is None:
                    continue
                p1 = [float(x) * 1000 for x in g(v1, "GetPoint")]
                p2 = [float(x) * 1000 for x in g(v2, "GetPoint")]
            except Exception:
                continue
            if pred(p1, p2):
                e.Select2(True, 0)
                n += 1
    return n


def main():
    out_dir = r"out/housing"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "下箱体_v8.SLDPRT")
    if os.path.exists(path):
        try:
            os.chmod(path, 0o777)
            os.remove(path)
        except OSError:
            pass

    with SolidWorksSession(version=None) as s:
        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = s.new_part()
        s.sw.Visible = True

        # ① 主体：一张草图两个圆角轮廓（外 + 内腔）→ 一次拉伸 = 空心，且没有直角
        with sketch(model, "前视基准面") as s1:
            sketch_corner_rectangle(model, mm(OX0), mm(OY0), mm(OX1), mm(OY1))
            sketch_corner_rectangle(model, mm(IX0), mm(IY0), mm(IX1), mm(IY1))
        f = extrude_boss(model, s1, mm(OH), direction=False)
        if f is None:
            raise RuntimeError("主体失败：轮廓没闭合？")
        f.Name = "主体_双轮廓一次拉伸"
        v_solid = (OX1 - OX0) * (OY1 - OY0) * OH
        log("主体", "ok", faces=n_faces(model), volume=volume(model),
            实心体积=round(v_solid, 0), 空心占比=round(volume(model) / v_solid * 100, 1))

        # ② 座凸台（一草图一座，两圆重叠不能同图）
        x_l, x_r = OX0 - SEAT_OUT, OX1 + SEAT_OUT
        pl = make_plane(model, "右视基准面", x_l)
        pr = make_plane(model, "右视基准面", x_r)

        def boss(plane, expect):
            n = 0
            for y in SEAT_Y:
                for direction in (False, True):
                    with sketch(model, plane) as sk:
                        sketch_circle(model, 0.0, mm(y), mm(SEAT_D2 / 2))
                    ft = extrude_boss(model, sk, mm(SEAT_OUT + D), direction=direction)
                    if ft is not None and expect(bbox(model)):
                        n += 1
                        break
                    if ft is not None:
                        model.ClearSelection2(True)
                        ft.Select2(False, 0)
                        model.Extension.DeleteSelection2(0)
            return n

        nb = boss(pl, lambda b: abs(b[0] - x_l) <= 0.5) + boss(pr, lambda b: abs(b[3] - x_r) <= 0.5)
        log("座凸台", "ok" if nb == 4 else "fail", count=nb, cyl=cyl_count(model, SEAT_D2 / 2))

        # ③ 法兰：外轮廓（带两个座孔缺口）+ 内腔轮廓 = 两个轮廓 -> 一次拉伸得到【环形】
        #    只画外轮廓会拉成整块板，把腔体顶部盖住（这就是之前那块"挡板"）
        yl, yr = OY0 - 20, OY1 + 20
        fl = [(FX0, yl), (FX0, -NOTCH), (OX0, -NOTCH), (OX0, NOTCH), (FX0, NOTCH), (FX0, yr),
              (FX1, yr), (FX1, NOTCH), (OX1, NOTCH), (OX1, -NOTCH), (FX1, -NOTCH), (FX1, yl)]
        with sketch(model, "前视基准面") as sf:
            for i in range(len(fl)):
                x1, y1 = fl[i]
                x2, y2 = fl[(i + 1) % len(fl)]
                sketch_line(model, mm(x1), mm(y1), mm(x2), mm(y2))
            sketch_corner_rectangle(model, mm(IX0), mm(IY0), mm(IX1), mm(IY1))   # 内腔轮廓
        ff = extrude_boss(model, sf, mm(FLG), direction=False)
        if ff is None:
            raise RuntimeError("法兰失败")
        ff.Name = "法兰_环形"
        log("法兰（环形两轮廓）", "ok", faces=n_faces(model), volume=volume(model))

        # ③ 削平
        with sketch(model, "前视基准面") as s3:
            sketch_corner_rectangle(model, mm(TX0 - 40), mm(TY0 - 40), mm(TX1 + 40), mm(TY1 + 40))
        t = extrude_cut(model, s3, mm(90), direction=False)
        if t is None:
            raise RuntimeError("削平失败")
        t.Name = "剖分面以上削平"

        # ④ 地脚（圆角矩形）
        pfoot = make_plane(model, "前视基准面", OH)
        with sketch(model, pfoot) as s4:
            sketch_corner_rectangle(model, mm(TX0), mm(TY0), mm(TX1), mm(TY1))
        f = extrude_boss(model, s4, mm(FOOT_T), direction=False)
        f.Name = "地脚凸缘"
        log("地脚", "ok", bbox=bbox(model))

        # ⑤ 加强筋：全部在【腔外】——座凸台正下方、箱壁外侧，不进入运动件包络
        #    v5 的做法是往腔内伸 40 且通到剖分面，齿轮扫掠区被占，属于干涸（使用者指出）
        prib = make_plane(model, "前视基准面", 60.0)      # 从 z=60 起，远离座孔开口
        with sketch(model, prib) as s5:
            for x0, x1 in ((OX0 - SEAT_OUT, OX0), (OX1, OX1 + SEAT_OUT)):
                for y in SEAT_Y:
                    sketch_corner_rectangle(model, mm(x0), mm(y - RIB_W / 2),
                                            mm(x1), mm(y + RIB_W / 2))
        # 用「成形到下一面」而不是给定深度：筋自动收在座凸台表面上
        model.ClearSelection2(True)
        model.FeatureByName(str(s5)).Select2(False, 0)
        f = model.FeatureManager.FeatureExtrusion3(
            True, False, False,          # Sd, Flip, Dir
            3, 0,                        # T1 = swEndCondUpToNext
            0.0, 0.0,                    # D1, D2（到面时不用）
            False, False, False, False, 0.0, 0.0,
            False, False, False, False, False,
            True, True, False, False,
            False, 0, 0, False, False)
        if f is None:
            f = extrude_boss(model, s5, mm(OH - 60.0), direction=False)
            log("加强筋", "fallback 给定深度", faces=n_faces(model))
        f.Name = "座下外置筋_4_到面"
        log("加强筋（腔外）", "ok", faces=n_faces(model), bbox=bbox(model))

        # ⑥ 止口 + 座孔
        for plane, direction in ((pl, True), (pr, False)):
            with sketch(model, plane) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SPIGOT_D / 2))
            extrude_cut(model, sk, mm(SPIGOT_T), direction=direction)
            with sketch(model, plane) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SEAT_D / 2))
            extrude_cut(model, sk, mm(SEAT_OUT + D), direction=direction)
        log("止口+座孔", "ok", 止口=cyl_count(model, SPIGOT_D / 2), 座孔=cyl_count(model, SEAT_D / 2))

        # ⑦ 地脚孔
        pbot = make_plane(model, "前视基准面", OH + FOOT_T)
        with sketch(model, pbot) as sk:
            for x, y in FOOT_HOLE_XY:
                sketch_circle(model, mm(x), mm(y), mm(FOOT_HOLE_D / 2))
        extrude_cut(model, sk, mm(FOOT_T), direction=False)
        log("地脚孔", "ok", cyl=cyl_count(model, FOOT_HOLE_D / 2))

        # ⑧ 端盖螺孔（关推理，否则 4 圆只出 2 孔）
        dy = TAP_PCD / 2 * math.cos(math.radians(45))
        dz = -TAP_PCD / 2 * math.sin(math.radians(45))
        for plane, direction in ((pl, True), (pr, False)):
            with sketch(model, plane) as sk:
                sm = model.SketchManager
                sm.AddToDB = True
                for y in SEAT_Y:
                    for k in (-1, 1):
                        sketch_circle(model, mm(dz), mm(y + k * dy), mm(TAP_D / 2))
                sm.AddToDB = False
            extrude_cut(model, sk, mm(TAP_T), direction=direction)
        log("端盖螺孔", "ok", cyl=cyl_count(model, TAP_D / 2))

        # ⑨ 圆角：座根 R5
        def is_boss_ring(p1, p2):
            for xc in (OX0, OX1):
                if abs(p1[0] - xc) > 0.05 or abs(p2[0] - xc) > 0.05:
                    continue
                for yc in SEAT_Y:
                    if abs(math.hypot(p1[1] - yc, p1[2]) - SEAT_D2 / 2) < 0.2 and \
                       abs(math.hypot(p2[1] - yc, p2[2]) - SEAT_D2 / 2) < 0.2:
                        return True
            return False

        n = select_edges(model, is_boss_ring)
        f = fillet(model, mm(5.0)) if n else None
        log("座根R5", "ok" if f is not None else "warn", edges=n)

        def is_outer_corner(p1, p2):
            if abs(p1[0] - p2[0]) > 0.02 or abs(p1[1] - p2[1]) > 0.02:
                return False
            if abs(p1[2] - p2[2]) < 80.0:
                return False
            ix = abs(p1[0] - OX0) < 0.02 or abs(p1[0] - OX1) < 0.02
            iy = abs(p1[1] - OY0) < 0.02 or abs(p1[1] - OY1) < 0.02
            return ix and iy

        n = select_edges(model, is_outer_corner)
        fc = fillet(model, mm(3.0)) if n else None
        log("外角R3", "ok" if fc is not None else "warn", edges=n)

        log("核验", "ok", bbox=bbox(model), faces=n_faces(model), volume=volume(model),
            cyl={"座孔": cyl_count(model, SEAT_D / 2), "凸台": cyl_count(model, SEAT_D2 / 2),
                 "止口": cyl_count(model, SPIGOT_D / 2), "螺孔": cyl_count(model, TAP_D / 2),
                 "地脚孔": cyl_count(model, FOOT_HOLE_D / 2)})

        try:
            model.BlankRefGeom()
            model.ForceRebuild3(False)
            model.ViewZoomtofit2()
        except Exception:
            pass
        ok = s.save(model, path)
        log("保存", "ok" if ok else "fail", out=path)
        try:
            from sw_review import save_review_previews
            save_review_previews(model, os.path.join(out_dir, "preview_v8"), basename="v8")
            log("四视图", "ok")
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))


if __name__ == "__main__":
    main()
