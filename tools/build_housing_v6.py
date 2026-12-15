"""减速器下箱体 v6 —— 按样本的建模顺序重排

学自 零件1.SLDPRT 的顺序：
  ① 底座先做（基准：安装面、地脚、总长）
  ② 主体（外轮廓 + 内腔轮廓，一条草图两个轮廓 → 一次拉伸就空心）
  ③ 座凸台
  ④ 圆角在光坯上先倒（座根 R5、外角 R3）——不是最后补
  ⑤ 法兰 + 加强筋（全部在腔外，不占运动件包络）
  ⑥ 集中切除：削平、止口、座孔、地脚孔、螺孔
  ⑦ 对称部分镜向（本件两端已由同一组特征覆盖，未再镜向）

尺寸：a=100（z1=30/z2=70），δ=8，法兰12，地脚20，座孔φ62/凸台φ106/宽34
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
    sketch, sketch_corner_rectangle, sketch_line, sketch_circle,
    extrude_boss, extrude_cut, fillet,
)

D, FLG_T, FOOT_T = 8.0, 12.0, 20.0
OX0, OX1, OY0, OY1, OH = 92.0, 236.0, -144.0, 104.0, 103.0
IX0, IX1, IY0, IY1 = 100.0, 228.0, -132.0, 92.0
FX0, FX1, FY0, FY1 = 72.0, 256.0, -164.0, 124.0
TX0, TX1, TY0, TY1 = 62.0, 266.0, -176.0, 136.0
SEAT_Y = (-50.0, 50.0)
SEAT_D2, SEAT_D, SEAT_OUT = 106.0, 62.0, 26.0
SPIGOT_D, SPIGOT_T = 66.0, 2.0
TAP_D, TAP_PCD, TAP_T = 6.0, 82.0, 12.0
FOOT_HOLE_D = 16.0
FOOT_HOLE_XY = [(77.0, -156.0), (77.0, 116.0), (251.0, -156.0), (251.0, 116.0)]
NOTCH = 102.0                     # 法兰缺口半宽（两座连体）
RIB_W = 8.0                       # 筋厚 ≈0.85δ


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


def plane(model, base, d):
    if d < -1e-9:
        raise ValueError(f"偏移必须为正：{d}")
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2(base, "PLANE", 0, 0, 0, False, 0,
                                       create_empty_dispatch_variant(), 0):
        raise RuntimeError(f"选不中 {base}")
    pl = model.FeatureManager.InsertRefPlane(8, mm(max(d, 0.0)), 0, 0, 0, 0)
    if pl is None:
        raise RuntimeError(f"基准面 {base}+{d} 失败")
    return str(g(pl, "Name"))


def cyl_count(model, r, tol=0.05):
    n = 0
    for b in model.GetBodies2(0, False) or []:
        for f in g(b, "GetFaces") or []:
            su = g(f, "GetSurface")
            if su is not None and bool(g(su, "IsCylinder")):
                cp = [float(x) for x in (g(su, "CylinderParams") or [])]
                if len(cp) == 7 and abs(cp[6] * 1000 - r) < tol:
                    n += 1
    return n


def cyl_centers(model, r, tol=0.05):
    out = []
    for b in model.GetBodies2(0, False) or []:
        for f in g(b, "GetFaces") or []:
            su = g(f, "GetSurface")
            if su is not None and bool(g(su, "IsCylinder")):
                cp = [float(x) for x in (g(su, "CylinderParams") or [])]
                if len(cp) == 7 and abs(cp[6] * 1000 - r) < tol:
                    out.append(round(cp[0] * 1000, 1))
    return out


def select_edges(model, pred):
    model.ClearSelection2(True)
    n = 0
    for b in model.GetBodies2(0, False) or []:
        for e in g(b, "GetEdges") or []:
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


def poly(model, pts):
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        sketch_line(model, mm(x1), mm(y1), mm(x2), mm(y2))


def main():
    out_dir = r"out/housing"
    path = os.path.join(out_dir, "下箱体_v6.SLDPRT")
    if os.path.exists(path):
        try:
            os.chmod(path, 0o777)          # 只改权限，不删；保存时覆盖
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

        # ① 底座（基准件先做）
        pbase = plane(model, "前视基准面", OH)
        with sketch(model, pbase) as s1:
            sketch_corner_rectangle(model, mm(TX0), mm(TY0), mm(TX1), mm(TY1))
        f = extrude_boss(model, s1, mm(FOOT_T), direction=False)
        if f is None:
            raise RuntimeError("底座失败")
        f.Name = "底座"
        log("①底座", "ok", bbox=bbox(model))

        # ② 主体：一条草图两个轮廓（外 + 内腔）→ 一次拉伸，空心
        with sketch(model, "前视基准面") as s2:
            sketch_corner_rectangle(model, mm(OX0), mm(OY0), mm(OX1), mm(OY1))
            sketch_corner_rectangle(model, mm(IX0), mm(IY0), mm(IX1), mm(IY1))
        f = extrude_boss(model, s2, mm(OH), direction=False)
        if f is None:
            raise RuntimeError("主体失败：轮廓是否闭合")
        f.Name = "主体_双轮廓"
        v_solid = (OX1 - OX0) * (OY1 - OY0) * OH
        log("②主体", "ok", faces=n_faces(model), volume=volume(model),
            空心占比=round(volume(model) / v_solid * 100, 1))

        # ③ 座凸台
        x_l, x_r = OX0 - SEAT_OUT, OX1 + SEAT_OUT
        pl, pr = plane(model, "右视基准面", x_l), plane(model, "右视基准面", x_r)

        def boss(p, lo, hi):
            """方向判据：φ106 圆柱面增加，且新圆柱的轴向中心落在 [lo, hi] 内。
            只看数量不行——长到空气里也会多一个圆柱面（实测右侧曾长到 296）。"""
            n = 0
            for y in SEAT_Y:
                for direction in (False, True):
                    before = cyl_centers(model, SEAT_D2 / 2)
                    with sketch(model, p) as sk:
                        sketch_circle(model, 0.0, mm(y), mm(SEAT_D2 / 2))
                    ft = extrude_boss(model, sk, mm(SEAT_OUT + D), direction=direction)
                    after = cyl_centers(model, SEAT_D2 / 2)
                    fresh = [c for c in after if c not in before]
                    if ft is not None and any(lo <= c <= hi for c in fresh):
                        n += 1
                        break
                    if ft is not None:
                        model.ClearSelection2(True)
                        ft.Select2(False, 0)
                        model.Extension.DeleteSelection2(0)
            return n

        nb = boss(pl, 60.0, 105.0) + boss(pr, 223.0, 268.0)   # 反向会落到 32 / 296，窗口内必为正
        log("③座凸台", "ok" if nb == 4 else "fail", count=nb, cyl=cyl_count(model, SEAT_D2 / 2))

        # ④ 圆角：在光坯上先倒（座根 R5、外角 R3）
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
        log("④座根R5", "ok" if f is not None else "warn", edges=n)

        def is_outer_corner(p1, p2):
            if abs(p1[0] - p2[0]) > 0.02 or abs(p1[1] - p2[1]) > 0.02:
                return False
            if abs(p1[2] - p2[2]) < 80.0:
                return False
            return (abs(p1[0] - OX0) < 0.02 or abs(p1[0] - OX1) < 0.02) and \
                   (abs(p1[1] - OY0) < 0.02 or abs(p1[1] - OY1) < 0.02)

        n = select_edges(model, is_outer_corner)
        f = fillet(model, mm(3.0)) if n else None
        log("④外角R3", "ok" if f is not None else "warn", edges=n)

        # ⑤ 法兰（U 形包座孔，不横穿）
        yl, yr, xl, xr = OY0 - 20, OY1 + 20, FX0, FX1
        pts = [(xl, yl), (xl, -NOTCH), (OX0, -NOTCH), (OX0, NOTCH), (xl, NOTCH), (xl, yr),
               (xr, yr), (xr, NOTCH), (OX1, NOTCH), (OX1, -NOTCH), (xr, -NOTCH), (xr, yl)]
        with sketch(model, "前视基准面") as s5:
            poly(model, pts)
        f = extrude_boss(model, s5, mm(FLG_T), direction=False)
        if f is None:
            raise RuntimeError("法兰失败")
        f.Name = "法兰_U形"

        # ⑤b 加强筋：全部在腔外，座凸台下方到箱底
        pri = plane(model, "前视基准面", 40.0)             # z=40，落在座凸台内部，保证能合并
        with sketch(model, pri) as s6:
            for x0, x1 in ((x_l, OX0), (OX1, x_r)):
                for y in SEAT_Y:
                    sketch_corner_rectangle(model, mm(x0), mm(y - RIB_W / 2),
                                            mm(x1), mm(y + RIB_W / 2))
        f = extrude_boss(model, s6, mm(OH - 40.0), direction=False)
        f.Name = "座下外置筋_4"
        log("⑤法兰+外置筋", "ok", faces=n_faces(model), bbox=bbox(model))

        # ⑥ 集中切除
        with sketch(model, "前视基准面") as s7:
            sketch_corner_rectangle(model, mm(TX0 - 40), mm(TY0 - 40), mm(TX1 + 40), mm(TY1 + 40))
        t = extrude_cut(model, s7, mm(90), direction=False)
        if t is None:
            raise RuntimeError("削平失败")
        t.Name = "剖分面以上削平"

        # 止口 + 座孔：固定方向（v5 实测可用），再加一轮"只补不删"的兜底，
        # 不再删除特征——删特征会重置选择集，后面的草图接不上（v6 earlier 丢座孔就是这个原因）
        def spigot(p, direction):
            with sketch(model, p) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SPIGOT_D / 2))
            return extrude_cut(model, sk, mm(SPIGOT_T), direction=direction)

        def bore(p, direction):
            with sketch(model, p) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SEAT_D / 2))
            return extrude_cut(model, sk, mm(SEAT_OUT + D), direction=direction)

        spigot(pl, True)
        spigot(pr, False)
        if cyl_count(model, SPIGOT_D / 2) < 4:          # 哪端没切出来，换向补一次
            spigot(pl, False)
            spigot(pr, True)

        bore(pl, True)
        bore(pr, False)
        if cyl_count(model, SEAT_D / 2) < 4:
            bore(pl, False)
            bore(pr, True)

        log("⑥止口+座孔", "ok", 止口=cyl_count(model, SPIGOT_D / 2),
            座孔=cyl_count(model, SEAT_D / 2))

        pbot = plane(model, "前视基准面", OH + FOOT_T)
        with sketch(model, pbot) as sk:
            for x, y in FOOT_HOLE_XY:
                sketch_circle(model, mm(x), mm(y), mm(FOOT_HOLE_D / 2))
        extrude_cut(model, sk, mm(FOOT_T), direction=False)
        log("⑥地脚孔", "ok", cyl=cyl_count(model, FOOT_HOLE_D / 2))

        dy = TAP_PCD / 2 * math.cos(math.radians(45))
        dz = -TAP_PCD / 2 * math.sin(math.radians(45))
        for p, direction in ((pl, True), (pr, False)):
            with sketch(model, p) as sk:
                sm = model.SketchManager
                sm.AddToDB = True
                for y in SEAT_Y:
                    for k in (-1, 1):
                        sketch_circle(model, mm(dz), mm(y + k * dy), mm(TAP_D / 2))
                sm.AddToDB = False
            extrude_cut(model, sk, mm(TAP_T), direction=direction)
        log("⑥端盖螺孔", "ok", cyl=cyl_count(model, TAP_D / 2))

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
            save_review_previews(model, os.path.join(out_dir, "preview_v6"), basename="v6")
            log("四视图", "ok")
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))


if __name__ == "__main__":
    main()
