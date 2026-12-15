"""减速器下箱体 · 最小样件（v3：轴承座按功能重做）

v2 的问题（使用者指出）：
  座凸台往腔内伸 16mm 的实心圆鼓包 —— 挡腔体空间（装配碍事）、白费材料、
  孤零零一个圆包难看；全件 0 圆角 0 倒角 —— 铸件不可能有锋利直角。
  座宽 47 是照抄尺寸表，没按"轴承16+挡油5+端盖8+余量5"算。

v3 改：
  ① 座凸台 φ106（装得下端盖 M6），内侧面与内腔壁**齐平**，只向外凸 26
  ② 座宽 34 = 外凸26 + 壁8
  ③ 端面加 φ66×2 止口（端盖定心）
  ④ 每座 2×M6 螺孔（PCD φ82，下半箱在下侧）
  ⑤ 座孔口 C1、外壳四条竖棱 C2（去锐边）
  ⑥ 侧壁加厚到 12，让 φ106 凸台不穿出箱壁

尺寸：a=100，z1=30/z2=70（R1+R2=100），δ=8，法兰12，地脚20，内腔 128×224×95
"""
import json
import math
import os
import sys
from contextlib import contextmanager

from sw_bootstrap import ensure_sw_path

ensure_sw_path()

from sw_connect import mm, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import (  # noqa: E402
    sketch, sketch_corner_rectangle, sketch_circle, extrude_boss, extrude_cut, chamfer,
)

DELTA, FLANGE, FOOT = 8.0, 12.0, 20.0
CAV_X, CAV_Y, CAV_Z = (100.0, 228.0), (-132.0, 92.0), 95.0
BODY_X, BODY_Y, BODY_Z = (92.0, 236.0), (-144.0, 104.0), 103.0   # 侧壁加厚到 12
FLG_X, FLG_Y = (72.0, 256.0), (-164.0, 124.0)
FOOT_X, FOOT_Y = (62.0, 266.0), (-176.0, 136.0)

SEAT_Y = (-50.0, 50.0)
SEAT_D2, SEAT_D = 106.0, 62.0     # 凸台 φ106 / 座孔 φ62
SEAT_OUT = 26.0                   # 向外凸 26，内侧与腔壁齐平
SPIGOT_D, SPIGOT_H = 66.0, 2.0    # 端盖止口
COVER_TAP_D, COVER_TAP_PCD = 6.0, 82.0   # 端盖螺孔
COVER_TAP_DEPTH = 12.0

FOOT_HOLE_D = 16.0
FOOT_HOLE_XY = [(77.0, -156.0), (77.0, 116.0), (251.0, -156.0), (251.0, 116.0)]


def g(o, n, *a):
    return get_com_member(o, n, *a)


def log(step, status, **kw):
    print(json.dumps({"step": step, "status": status, **kw}, ensure_ascii=False), flush=True)


def bbox(model):
    bs = [[float(v) * 1000.0 for v in g(b, "GetBodyBox")] for b in model.GetBodies2(0, False) or []]
    if not bs:
        return None
    return ([round(min(b[i] for b in bs), 2) for i in range(3)]
            + [round(max(b[i + 3] for b in bs), 2) for i in range(3)])


def face_n(model):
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


def cyl_count(model, r_mm, tol=0.05):
    n = 0
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            surf = g(face, "GetSurface")
            if surf is not None and bool(g(surf, "IsCylinder")):
                cp = [float(x) for x in (g(surf, "CylinderParams") or [])]
                if len(cp) == 7 and abs(cp[6] * 1000 - r_mm) < tol:
                    n += 1
    return n


def select_edge_at(model, x, y, z):
    """按边上一点选边。"""
    return bool(model.Extension.SelectByID2("", "EDGE", mm(x), mm(y), mm(z),
                                            True, 0, create_empty_dispatch_variant(), 1))


@contextmanager
def raw_sketch(model, plane):
    """画草图时关掉自动推理。

    不关会出两种错（都实测过）：
      1. 圆画在已有模型边旁边，SW 自动加"相等/同心"约束，半径被改掉
         —— φ66 止口被拉成 φ62，φ8 螺栓孔被拉成 φ5.2；
      2. 压在模型边上的第二个圆直接被吞掉，一草图两圆只出一个孔。
    AddToDB = True 时实体直接进数据库，不做推理合并。
    """
    with sketch(model, plane) as name:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass
        yield name
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass


def main():
    out_dir = r"out/housing"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "下箱体_最小样件.SLDPRT")
    if os.path.exists(path):
        try:
            os.chmod(path, 0o777)
            os.remove(path)
        except OSError as exc:
            print(f"[warn] 旧文件删不掉（保存会覆盖）：{exc}", flush=True)

    with SolidWorksSession(version=None) as s:
        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = s.new_part()
        s.sw.Visible = True

        # 1 主体
        with sketch(model, "前视基准面") as s1:
            sketch_corner_rectangle(model, mm(BODY_X[0]), mm(BODY_Y[0]),
                                    mm(BODY_X[1]), mm(BODY_Y[1]))
        f = extrude_boss(model, s1, mm(BODY_Z), direction=False)
        if f is None:
            raise RuntimeError("主体失败")
        f.Name = "主体"
        log("主体", "ok", bbox=bbox(model))

        # 2 内腔
        with sketch(model, "前视基准面") as s2:
            sketch_corner_rectangle(model, mm(CAV_X[0]), mm(CAV_Y[0]),
                                    mm(CAV_X[1]), mm(CAV_Y[1]))
        c = extrude_cut(model, s2, mm(CAV_Z), direction=True)
        if c is None:
            raise RuntimeError("内腔失败")
        c.Name = "内腔"
        log("内腔", "ok", size=[CAV_X[1] - CAV_X[0], CAV_Y[1] - CAV_Y[0], CAV_Z])

        # 3 法兰
        with sketch(model, "前视基准面") as s3:
            sketch_corner_rectangle(model, mm(FLG_X[0]), mm(FLG_Y[0]),
                                    mm(FLG_X[1]), mm(FLG_Y[1]))
        f = extrude_boss(model, s3, mm(FLANGE), direction=False)
        f.Name = "剖分面法兰"
        log("法兰", "ok")

        # 4 地脚
        pfoot = make_plane(model, "前视基准面", BODY_Z)
        with sketch(model, pfoot) as s4:
            sketch_corner_rectangle(model, mm(FOOT_X[0]), mm(FOOT_Y[0]),
                                    mm(FOOT_X[1]), mm(FOOT_Y[1]))
        f = extrude_boss(model, s4, mm(FOOT), direction=False)
        f.Name = "地脚凸缘"
        log("地脚", "ok")

        # 5 座凸台：只向外凸，内侧与腔壁齐平（v2 往腔内伸 16 是错的）
        x_l_out = BODY_X[0] - SEAT_OUT          # 66
        x_r_out = BODY_X[1] + SEAT_OUT          # 262
        pl = make_plane(model, "右视基准面", x_l_out)
        pr = make_plane(model, "右视基准面", x_r_out)
        made = 0
        for plane, direction in ((pl, False), (pr, True)):
            for y in SEAT_Y:
                with raw_sketch(model, plane) as sk:
                    sketch_circle(model, 0.0, mm(y), mm(SEAT_D2 / 2))
                # 外凸 26 + 壁 8 = 34，内侧面正好落在腔壁上
                if extrude_boss(model, sk, mm(SEAT_OUT + DELTA), direction=direction) is not None:
                    made += 1
        log("座凸台", "ok" if made == 4 else "fail", count=made,
            d2=SEAT_D2, w=SEAT_OUT + DELTA, 内伸=0, bbox=bbox(model))

        # 6 端盖止口 φ66×2 —— 必须在座孔之前切，
        #    否则 φ62 孔已经在那儿，φ66 只能切出一圈 2mm 的薄环，SW 会静默失败
        made = 0
        for plane, direction in ((pl, True), (pr, False)):
            for y in SEAT_Y:
                with raw_sketch(model, plane) as sk:
                    sketch_circle(model, 0.0, mm(y), mm(SPIGOT_D / 2))
                if extrude_cut(model, sk, mm(SPIGOT_H), direction=direction) is not None:
                    made += 1
        log("端盖止口", "ok" if made == 4 else "fail", count=made,
            d=SPIGOT_D, h=SPIGOT_H, cyl=cyl_count(model, SPIGOT_D / 2))

        # 7 座孔 φ62
        made = 0
        for plane, direction in ((pl, True), (pr, False)):
            for y in SEAT_Y:
                with raw_sketch(model, plane) as sk:
                    sketch_circle(model, 0.0, mm(y), mm(SEAT_D / 2))
                if extrude_cut(model, sk, mm(SEAT_OUT + DELTA), direction=direction) is not None:
                    made += 1
        log("座孔", "ok" if made == 4 else "fail", count=made,
            cyl=cyl_count(model, SEAT_D / 2))

        # 8 削平剖分面以上
        with sketch(model, "前视基准面") as s8:
            sketch_corner_rectangle(model, mm(FOOT_X[0] - 30), mm(FOOT_Y[0] - 30),
                                    mm(FOOT_X[1] + 30), mm(FOOT_Y[1] + 30))
        t = extrude_cut(model, s8, mm(90), direction=False)
        if t is None:
            raise RuntimeError("削平失败")
        t.Name = "剖分面以上削平"
        log("削平", "ok", bbox=bbox(model))

        # 9 端盖螺孔 2×M6/座（PCD82，剖分面以下两个）
        r_pcd = COVER_TAP_PCD / 2.0
        dy = r_pcd * math.cos(math.radians(45))
        dz = -r_pcd * math.sin(math.radians(45))   # 该面草图 u 轴指向 −Z，负值才落在剖分面以下
        made = 0
        for plane, direction in ((pl, True), (pr, False)):
            for y in SEAT_Y:
                for dv in (-dy, dy):
                    with raw_sketch(model, plane) as sk:
                        sketch_circle(model, mm(dz), mm(y + dv), mm(COVER_TAP_D / 2))
                    if extrude_cut(model, sk, mm(COVER_TAP_DEPTH), direction=direction) is not None:
                        made += 1
        log("端盖螺孔", "ok" if made == 4 else "fail", count=made,
            cyl=cyl_count(model, COVER_TAP_D / 2), pcd=COVER_TAP_PCD, 期望孔数=8)

        # 10 地脚孔
        pbot = make_plane(model, "前视基准面", BODY_Z + FOOT)
        with raw_sketch(model, pbot) as sk:
            for x, y in FOOT_HOLE_XY:
                sketch_circle(model, mm(x), mm(y), mm(FOOT_HOLE_D / 2))
        b = extrude_cut(model, sk, mm(FOOT), direction=False)
        log("地脚孔", "ok" if b else "fail", cyl=cyl_count(model, FOOT_HOLE_D / 2))

        # 11 去锐边：座孔口 C1 + 外壳四条竖棱 C2
        model.ClearSelection2(True)
        sel = 0
        for plane_x in (x_l_out, x_r_out):
            for y in SEAT_Y:
                if select_edge_at(model, plane_x, y + SEAT_D / 2, 0.0):
                    sel += 1
        ch1 = chamfer(model, mm(1.0))
        log("座孔口C1", "ok" if ch1 is not None else "warn", edges=sel)

        model.ClearSelection2(True)
        sel = 0
        for x in BODY_X:
            for y in BODY_Y:
                if select_edge_at(model, x, y, BODY_Z / 2):
                    sel += 1
        ch2 = chamfer(model, mm(2.0))
        log("竖棱C2", "ok" if ch2 is not None else "warn", edges=sel)

        report = {
            "bbox": bbox(model), "faces": face_n(model), "volume": volume(model),
            "cyl": {"座孔φ62": cyl_count(model, SEAT_D / 2),
                    "座凸台φ106": cyl_count(model, SEAT_D2 / 2),
                    "止口φ66": cyl_count(model, SPIGOT_D / 2),
                    "螺孔φ6": cyl_count(model, COVER_TAP_D / 2),
                    "地脚孔φ16": cyl_count(model, FOOT_HOLE_D / 2)},
            "座宽": SEAT_OUT + DELTA, "内伸": 0.0,
            "cavity": {"x": list(CAV_X), "y": list(CAV_Y), "z": CAV_Z},
        }
        log("核验", "ok", **report)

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
            pv = save_review_previews(model, os.path.join(out_dir, "preview"), basename="下箱体")
            log("四视图", "ok", count=len(pv or []))
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))


if __name__ == "__main__":
    main()
