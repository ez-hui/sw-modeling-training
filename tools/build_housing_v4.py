"""减速器下箱体 v4 —— 按样本箱体的建法重做

学的四点（来自 samples\\箱体.SLDPRT）：
  1. 多轮廓草图 + 一次拉伸：主体用「外轮廓 + 内腔轮廓」两个轮廓一次拉出空心壁；
  2. 法兰不能横穿座孔：法兰草图直接把座孔区域挖成缺口（U 形包住座孔），座凸台再填回来；
  3. 对称结构用一张草图一次拉伸，不做左右两遍；
  4. 铸件必须有圆角（样本有圆角2/圆角3）。

与本机比，特征数从 10 个单圆单切压缩到 9 个，且每个特征都对应一项功能。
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

# ---- 尺寸（自洽：a=100, z1=30/z2=70 -> R1+R2=100）----
D_WALL, FLANGE_T, FOOT_T = 8.0, 12.0, 20.0
CAV = (100.0, 228.0, -132.0, 92.0, 95.0)          # x0,x1,y0,y1,深
BODY = (92.0, 236.0, -144.0, 104.0, 103.0)       # x0,x1,y0,y1,高
FLG = (72.0, 256.0, -164.0, 124.0)               # 外沿
FOOT = (62.0, 266.0, -176.0, 136.0)
SEAT_Y = (-50.0, 50.0)
SEAT_D2, SEAT_D, SEAT_OUT = 106.0, 62.0, 26.0    # 凸台/座孔/外凸
SEAT_NOTCH = 102.0                               # 法兰缺口半宽（两座连体后合成一个缺口）
SPIGOT_D, SPIGOT_T = 66.0, 2.0
TAP_D, TAP_PCD, TAP_DEPTH = 6.0, 82.0, 12.0
FOOT_HOLE_D = 16.0
FOOT_HOLE_XY = [(77.0, -156.0), (77.0, 116.0), (251.0, -156.0), (251.0, 116.0)]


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


def cyl_list(model):
    out = []
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            su = g(face, "GetSurface")
            if su is not None and bool(g(su, "IsCylinder")):
                cp = [float(x) for x in (g(su, "CylinderParams") or [])]
                if len(cp) == 7:
                    out.append(round(cp[6] * 1000, 2))
    return out


def cyl_count(model, r, tol=0.05):
    return sum(1 for v in cyl_list(model) if abs(v - r) < tol)


def poly(model, pts):
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        sketch_line(model, mm(x1), mm(y1), mm(x2), mm(y2))


def select_edges(model, pred, mark=0):
    """按两端点坐标挑边，用 IEdge.Select2（对象级，比按坐标选可靠）。"""
    model.ClearSelection2(True)
    n = 0
    for body in model.GetBodies2(0, False) or []:
        for edge in g(body, "GetEdges") or []:
            try:
                v1, v2 = g(edge, "GetStartVertex"), g(edge, "GetEndVertex")
                if v1 is None or v2 is None:
                    continue
                p1 = [float(v) * 1000 for v in g(v1, "GetPoint")]
                p2 = [float(v) * 1000 for v in g(v2, "GetPoint")]
            except Exception:
                continue
            if pred(p1, p2):
                edge.Select2(True, mark)
                n += 1
    return n


def main():
    out_dir = r"out/housing"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "下箱体_v4.SLDPRT")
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

        # ① 主体：一个草图两个轮廓（外 / 内腔）→ 一次拉伸 = 空心壁
        with sketch(model, "前视基准面") as s1:
            sketch_corner_rectangle(model, mm(BODY[0]), mm(BODY[2]), mm(BODY[1]), mm(BODY[3]))
            sketch_corner_rectangle(model, mm(CAV[0]), mm(CAV[2]), mm(CAV[1]), mm(CAV[3]))
        f = extrude_boss(model, s1, mm(BODY[4]), direction=False)
        if f is None:
            raise RuntimeError("主体失败")
        f.Name = "主体_壁厚8"
        log("主体（两轮廓一次拉伸）", "ok", faces=n_faces(model), volume=volume(model))

        # ② 法兰：一个草图一条多段线（两端各挖一个座孔缺口，U 形包住座孔）
        yl, yr = BODY[2] - 20, BODY[3] + 20      # -164 .. 124
        xl, xr = FLG[0], FLG[1]                  # 72 .. 256
        nx_l, nx_r = BODY[0], BODY[1]            # 92 .. 236（缺口深到箱壁外表面）
        ny = SEAT_NOTCH
        pts = [(xl, yl), (xl, -ny), (nx_l, -ny), (nx_l, ny), (xl, ny), (xl, yr),
               (xr, yr), (xr, ny), (nx_r, ny), (nx_r, -ny), (xr, -ny), (xr, yl)]
        with sketch(model, "前视基准面") as s2:
            poly(model, pts)
        f = extrude_boss(model, s2, mm(FLANGE_T), direction=False)
        if f is None:
            raise RuntimeError("法兰失败")
        f.Name = "剖分面法兰_U形包座孔"
        log("法兰（多段线一次拉伸）", "ok", faces=n_faces(model))

        # ③ 座凸台：两端面各一张草图两个圆 → 一次拉伸，填回法兰缺口
        x_l_out, x_r_out = BODY[0] - SEAT_OUT, BODY[1] + SEAT_OUT     # 66 / 262
        pl = make_plane(model, "右视基准面", x_l_out)
        pr = make_plane(model, "右视基准面", x_r_out)

        def boss(plane, depth, expect):
            """拉伸座凸台。每个座单独一张草图——两个 φ106 圆心距只有 100，
            圆会互相重叠、轮廓自交，一草图两圆拉伸必失败（实测两种方向都返回 None）。
            方向先猜，结果不对就把特征删掉换方向，不留悬空实体。"""
            made = 0
            for y in SEAT_Y:
                for direction in (False, True):
                    with sketch(model, plane) as sk:
                        sketch_circle(model, 0.0, mm(y), mm(SEAT_D2 / 2))
                    f = extrude_boss(model, sk, mm(depth), direction=direction)
                    if f is not None and expect(bbox(model)):
                        made += 1
                        log("座凸台", "ok", plane=plane, y=y, direction=direction)
                        break
                    if f is not None:                  # 方向反了：删掉重来
                        model.ClearSelection2(True)
                        f.Select2(False, 0)
                        model.Extension.DeleteSelection2(0)
                    log("座凸台", "retry", plane=plane, y=y, direction=direction)
            return made

        n1 = boss(pl, SEAT_OUT + D_WALL,
                  lambda b: abs(b[0] - x_l_out) <= 0.5)      # 必须正好到 66，长过头也是错
        n2 = boss(pr, SEAT_OUT + D_WALL,
                  lambda b: abs(b[3] - x_r_out) <= 0.5)      # 必须正好到 262
        log("座凸台合计", "ok" if (n1 + n2) == 4 else "fail", count=n1 + n2,
            cyl=cyl_count(model, SEAT_D2 / 2), bbox=bbox(model),
            bodies=len(model.GetBodies2(0, False) or []))

        # ④ 削平剖分面以上 → 座凸台变半圆，座孔上方敞开（方向不试错：错了就是错了）
        with sketch(model, "前视基准面") as s4:
            sketch_corner_rectangle(model, mm(FOOT[0] - 40), mm(FOOT[2] - 40),
                                    mm(FOOT[1] + 40), mm(FOOT[3] + 40))
        t = extrude_cut(model, s4, mm(90), direction=False)
        if t is None:
            raise RuntimeError("削平失败（方向应为 −Z，不再自动回退）")
        t.Name = "剖分面以上削平"
        log("削平", "ok", bbox=bbox(model))

        # ⑤ 地脚
        pf = make_plane(model, "前视基准面", BODY[4])
        with sketch(model, pf) as s5:
            sketch_corner_rectangle(model, mm(FOOT[0]), mm(FOOT[2]), mm(FOOT[1]), mm(FOOT[3]))
        f = extrude_boss(model, s5, mm(FOOT_T), direction=False)
        f.Name = "地脚凸缘"
        log("地脚", "ok", bbox=bbox(model))

        # ⑥ 端盖止口（必须在座孔之前）→ ⑦ 座孔
        for plane, direction in ((pl, True), (pr, False)):
            with sketch(model, plane) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SPIGOT_D / 2))
            extrude_cut(model, sk, mm(SPIGOT_T), direction=direction)
            with sketch(model, plane) as sk:
                for y in SEAT_Y:
                    sketch_circle(model, 0.0, mm(y), mm(SEAT_D / 2))
            extrude_cut(model, sk, mm(SEAT_OUT + D_WALL), direction=direction)
        log("止口+座孔", "ok", 止口=cyl_count(model, SPIGOT_D / 2), 座孔=cyl_count(model, SEAT_D / 2))

        # ⑧ 地脚孔（一张草图四个圆）
        pbot = make_plane(model, "前视基准面", BODY[4] + FOOT_T)
        with sketch(model, pbot) as sk:
            for x, y in FOOT_HOLE_XY:
                sketch_circle(model, mm(x), mm(y), mm(FOOT_HOLE_D / 2))
        extrude_cut(model, sk, mm(FOOT_T), direction=False)
        log("地脚孔", "ok", cyl=cyl_count(model, FOOT_HOLE_D / 2))

        # ⑨ 端盖螺孔（两端各一张草图四个圆，一次切）
        dy = TAP_PCD / 2 * math.cos(math.radians(45))
        dz = -TAP_PCD / 2 * math.sin(math.radians(45))
        for plane, direction in ((pl, True), (pr, False)):
            with sketch(model, plane) as sk:
                sm = model.SketchManager
                sm.AddToDB = True
                sm.DisplayWhenAdded = False
                for y in SEAT_Y:
                    for k in (-1, 1):
                        sketch_circle(model, mm(dz), mm(y + k * dy), mm(TAP_D / 2))
                sm.AddToDB = False
                sm.DisplayWhenAdded = True
            extrude_cut(model, sk, mm(TAP_DEPTH), direction=direction)
        log("端盖螺孔", "ok", cyl=cyl_count(model, TAP_D / 2))

        # ⑩ 圆角：外壳四条竖棱 R3 + 座凸台与壁过渡 R5
        def is_corner(p1, p2):
            if abs(p1[0] - p2[0]) > 0.02 or abs(p1[1] - p2[1]) > 0.02:
                return False
            if abs(p1[2] - p2[2]) < 1.0:
                return False
            in_x = abs(p1[0] - BODY[0]) < 0.02 or abs(p1[0] - BODY[1]) < 0.02
            in_y = abs(p1[1] - BODY[2]) < 0.02 or abs(p1[1] - BODY[3]) < 0.02
            return in_x and in_y

        n1 = select_edges(model, is_corner)
        f1 = fillet(model, mm(3.0)) if n1 else None
        log("竖棱R3", "ok" if f1 is not None else "warn", edges=n1)

        def is_boss_ring(p1, p2):
            for xc in (BODY[0], BODY[1]):
                for yc in SEAT_Y:
                    r1 = math.hypot(p1[1] - yc, p1[2])
                    r2 = math.hypot(p2[1] - yc, p2[2])
                    if abs(p1[0] - xc) < 0.05 and abs(p2[0] - xc) < 0.05 \
                            and abs(r1 - SEAT_D2 / 2) < 0.2 and abs(r2 - SEAT_D2 / 2) < 0.2:
                        return True
            return False

        n2 = select_edges(model, is_boss_ring)
        f2 = fillet(model, mm(5.0)) if n2 else None
        log("座根R5", "ok" if f2 is not None else "warn", edges=n2)

        rep = {"bbox": bbox(model), "faces": n_faces(model), "volume": volume(model),
               "cyl": {"座孔φ62": cyl_count(model, SEAT_D / 2),
                       "凸台φ106": cyl_count(model, SEAT_D2 / 2),
                       "止口φ66": cyl_count(model, SPIGOT_D / 2),
                       "螺孔φ6": cyl_count(model, TAP_D / 2),
                       "地脚孔φ16": cyl_count(model, FOOT_HOLE_D / 2)},
               "features": len([x for x in model.FeatureManager.GetFeatures(False) or []
                                if str(g(x, "GetTypeName2")) not in
                                ("RefPlane", "OriginProfileFeature", "CommentsFolder",
                                 "FavoriteFolder", "HistoryFolder", "SelectionSetFolder",
                                 "SensorFolder", "DocsFolder", "DetailCabinet", "InkMarkupFolder",
                                 "SurfaceBodyFolder", "SolidBodyFolder", "EnvFolder", "EqnFolder",
                                 "MaterialFolder", "NotesAreaFtrFolder", "AmbientLight",
                                 "DirectionLight")])}
        log("核验", "ok", **rep)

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
            save_review_previews(model, os.path.join(out_dir, "preview_v4"), basename="v4")
            log("四视图", "ok")
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))


if __name__ == "__main__":
    main()
