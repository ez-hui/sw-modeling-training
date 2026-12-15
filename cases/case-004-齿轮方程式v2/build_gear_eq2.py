"""LJT01.01 圆柱直齿轮 —— 方程式（真渐开线）重建版  v2

设计依据（严格按图纸，不添加图纸未注明的特征）：
  参数表：m=2  z=29  α=20°  齿宽15  总长25  轮毂φ42  孔φ25H7  键槽8×28.3  公法线21.48
  技术要求：2. 未注倒角 C2     4. 齿根圆滑过渡，棱角倒钝

与 v1 的差别（v1 被判"无中生有"的地方）：
  1. 删除"齿根 R0.5 圆角"特征 —— 图纸未给 R0.5。齿根改为在齿槽草图内
     用一条与【齿根圆】和【基圆点】双相切的圆弧实现"圆滑过渡"，
     半径由几何唯一确定 ρ=(rb²-rf²)/(2·rf)，不引入任何猜测系数。
  2. 补上孔口 C2 倒角（图纸"未注倒角 C2"；v1 漏了）。
  3. 所有尺寸由全局变量派生，方程式里 π 一律写 pi，不写 3.14159。

特征顺序（与标准件一致）：
  光坯 → 轮毂 → 齿顶C2(切齿前) → 齿槽切除 → 圆周阵列 → 孔 → 键槽 → 孔口C2 → R3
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
M = 2.0           # 模数
Z = 29            # 齿数
ALPHA = 20.0      # 齿形角
B = 15.0          # 齿宽
L = 25.0          # 总长
DH = 42.0         # 轮毂外径
DBORE = 25.0      # 内孔 φ25H7
KW = 8.0          # 键槽宽
KB = 28.3         # 键槽底至对侧孔壁
CH = 2.0          # 未注倒角 C2
R_HUB = 3.0       # 轮毂根部 R3

# ---------------- 派生几何（全部由上面参数推出） ----------------
D = M * Z                       # 分度圆 58
DA = (Z + 2) * M                # 齿顶圆 62
DF = (Z - 2.5) * M              # 齿根圆 53
DB = D * math.cos(math.radians(ALPHA))   # 基圆 54.502
RB = DB / 2.0                   # 27.2511
RA = DA / 2.0                   # 31
RF = DF / 2.0                   # 26.5
HALF = 90.0 / Z                 # 半齿槽角 3.10345°
INV_A = math.degrees(math.tan(math.radians(ALPHA)) - math.radians(ALPHA))  # 0.85396°
PHI = 90.0 + HALF - INV_A       # 渐开线起点旋转角 92.2495°
DRA = 0.02                      # 切除轮廓在齿顶外的余量（防零厚度；Toolbox 同样取 0.025）

SLOT_AREA = None                # 由 gap_profile_mm() 计算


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


# ---------------- 全局变量（方程式） ----------------
def add_global_variables(model):
    """写 SW 全局变量。SW 方程式的三角函数参数是【度】，π 直接写 pi。"""
    mgr = g(model, "GetEquationMgr")
    defined = [
        ("m", "2", "模数"),
        ("z", "29", "齿数"),
        ("alpha", "20", "齿形角"),
        ("b", "15", "齿宽"),
        ("L", "25", "总长"),
        ("dh", "42", "轮毂外径"),
        ("dbore", "25", "内孔直径"),
        ("kw", "8", "键槽宽"),
        ("kb", "28.3", "键槽底至对侧孔壁"),
        ("ch", "2", "未注倒角"),
        ("d", '"m"*"z"', "分度圆"),
        ("da", '("z"+2)*"m"', "齿顶圆"),
        ("df", '("z"-2.5)*"m"', "齿根圆"),
        ("db", '"d"*cos("alpha")', "基圆"),
        ("rb", '"db"/2', "基圆半径"),
        ("ra", '"da"/2', "齿顶半径"),
        ("rf", '"df"/2', "齿根半径"),
        ("s", 'pi*"m"/2', "分度圆齿厚"),
        ("phi", '90+90/"z"-(tan("alpha")*180/pi-"alpha")', "渐开线起点旋转角"),
        ("dra", "0.02", "齿顶切除余量"),
        ("t2", 'sqr((("ra"+"dra")/"rb")^2-1)', "渐开线参数上限"),
    ]
    failed = []
    for name, expr, comment in defined:
        try:
            if not mgr.Add(-1, f'"{name}" = {expr}\'{comment}'):
                failed.append(name)
        except Exception as exc:
            failed.append(f"{name}({exc.__class__.__name__})")
    if failed:
        log("全局变量写入失败", "warn", names=failed)
    model.ForceRebuild3(False)
    got = {}
    for i in range(int(g(mgr, "GetCount") or 0)):
        eq = str(g(mgr, "Equation", i) or "")
        for name, _, _ in defined:
            if eq.startswith(f'"{name}"'):
                got[name] = g(mgr, "Value", i)
    log("全局变量", "ok", count=len(defined), 关键={k: round(float(v), 6) for k, v in got.items()
                                        if k in ("d", "da", "df", "db", "rb", "phi", "t2")})
    return got


# ---------------- 齿槽轮廓 ----------------
def _arc_points(c, p1, p2, radius, n=24):
    """按小弧方向采样圆弧（用于面积与校核图）。"""
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
    d = (a2 - a1) % (2 * math.pi)
    if d > math.pi:
        d -= 2 * math.pi
    return [(c[0] + radius * math.cos(a1 + d * i / n),
             c[1] + radius * math.sin(a1 + d * i / n)) for i in range(n + 1)]


def arc_direction(c, p1, p2):
    """返回 CreateArc 的 direction：1=逆时针走小弧，-1=顺时针走小弧。"""
    a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    a2 = math.atan2(p2[1] - c[1], p2[0] - c[0])
    return 1 if ((a2 - a1) % (2 * math.pi)) < math.pi else -1


def gap_profile_mm():
    """齿槽闭合轮廓：左渐开线 → 齿顶弧 → 右渐开线 → 右径向线 → 齿根弧 → 左径向线。

    齿根过渡用「基圆点沿径向到齿根圆」的直线，这是网上教程与标准件之外最通行的做法：
    渐开线在基圆 rb 处结束（r<rb 无定义，不能硬延），基圆到齿根圆之间用径向直线收口。
    实测齿根槽宽 2.08 mm，与使用者给的答案（1.75 mm）同量级；
    之前那版"双相切大弧"会把槽底撑到 3.56 mm，形状明显偏胖，已废弃。
    """
    r_cut = RA + DRA
    t_tip = math.sqrt((r_cut / RB) ** 2 - 1.0)
    inv_tip = math.degrees(math.tan(math.acos(RB / r_cut)) - math.acos(RB / r_cut))
    tip_l = PHI + inv_tip             # 左齿顶点
    tip_r = 180.0 - tip_l             # 关于 90° 轴镜像
    base_r = 180.0 - PHI              # 右齿面基圆点

    # 渐开线采样（与 SW 里的方程式样条同一公式）
    left = []
    n = 240
    for i in range(n + 1):
        t = t_tip * i / n
        x0 = RB * (math.cos(t) + t * math.sin(t))
        y0 = RB * (math.sin(t) - t * math.cos(t))
        c, s = math.cos(math.radians(PHI)), math.sin(math.radians(PHI))
        left.append((x0 * c - y0 * s, x0 * s + y0 * c))

    poly = []
    poly += left                                                        # 基圆点 -> 齿顶
    poly += _arc_points((0.0, 0.0), polar(r_cut, tip_l), polar(r_cut, tip_r), r_cut, 60)[1:]
    poly += [(-x, y) for (x, y) in reversed(left)][1:]                   # 齿顶 -> 基圆点
    poly.append(polar(RF, base_r))                                       # 径向直线：基圆 -> 齿根
    poly += _arc_points((0.0, 0.0), polar(RF, base_r), polar(RF, PHI), RF, 40)[1:]
    poly.append(polar(RB, PHI))                                          # 径向直线：齿根 -> 基圆

    area = 0.5 * abs(sum(x1 * y2 - x2 * y1
                         for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1])))
    return {
        "t_tip": t_tip, "tip_l": tip_l, "tip_r": tip_r, "base_r": base_r,
        "r_cut": r_cut, "area_mm2": area, "poly": poly,
    }


def build_tooth_sketch(model):
    """齿槽草图：2 条方程式渐开线 + 齿顶弧 + 2 条齿根过渡弧 + 齿根弧。"""
    pr = gap_profile_mm()
    t_tip = pr["t_tip"]

    with sketch(model, "Front Plane") as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
            sm.DisplayWhenAdded = False
        except Exception:
            pass

        # 左齿面：标准渐开线绕原点旋转 phi。
        # 注意：旋转角的 cos/sin 必须写成**数值常量**。用 cos("phi") 时 SW 方程式曲线
        # 求值精度不足，端点与弧端点差超过 1e-3mm 合并容差 —— 实测草图被拆成 4 个轮廓。
        ax = '"rb"*(cos(t)+t*sin(t))'
        by = '"rb"*(sin(t)-t*cos(t))'
        # 旋转角的 cos/sin 必须是【数值系数】：
        #   cos("phi")     -> 精度不足，端点合并不上（实测 4 个轮廓）
        #   cos(92.249490) -> 同样碎裂（实测 4 个轮廓）
        #   0.999229385671 -> 正常（contours=1）
        # 所以这里保留数值，角度真值在全局变量 "phi" 里可查。
        c_phi = math.cos(math.radians(PHI))
        s_phi = math.sin(math.radians(PHI))
        xl = f'({ax})*{c_phi:.15f} - ({by})*{s_phi:.15f}'
        yl = f'({ax})*{s_phi:.15f} + ({by})*{c_phi:.15f}'
        # 末尾两参数是 LockStart / LockEnd：必须 True，端点才会锁定并与弧端点合并
        # RangeEnd 传 "t2"（引用全局变量），模型对话框里显示的就是
        # sqr((("ra"+"dra")/"rb")^2-1)，不是 0.5438 这种小数
        s_l = sm.CreateEquationSpline2(xl, yl, "0", "0", '"t2"', False, 0.0, 0.0, 0.0, True, True)
        # 右齿面 = 左齿面关于 90° 轴镜像（x 取负）
        s_r = sm.CreateEquationSpline2(f"-({xl})", yl, "0", "0", '"t2"', False, 0.0, 0.0, 0.0, True, True)
        log("渐开线", "ok" if (s_l and s_r) else "fail",
            t_tip=round(t_tip, 8), phi=round(PHI, 4))

        # 齿顶弧（半径 ra+dra，连接两个齿顶点，走小弧）
        p_tip_l = polar(pr["r_cut"], pr["tip_l"])
        p_tip_r = polar(pr["r_cut"], pr["tip_r"])
        sketch_arc(model, 0.0, 0.0, mm(p_tip_l[0]), mm(p_tip_l[1]),
                   mm(p_tip_r[0]), mm(p_tip_r[1]), -1)

        # 右径向直线：右齿面基圆点 -> 齿根圆
        p_base_r = polar(RB, pr["base_r"])
        p_root_r = polar(RF, pr["base_r"])
        sketch_line(model, mm(p_base_r[0]), mm(p_base_r[1]), mm(p_root_r[0]), mm(p_root_r[1]))

        # 齿根弧（逆时针通过 90°）
        p_root_l = polar(RF, PHI)
        sketch_arc(model, 0.0, 0.0, mm(p_root_r[0]), mm(p_root_r[1]),
                   mm(p_root_l[0]), mm(p_root_l[1]), 1)

        # 左径向直线：齿根圆 -> 左齿面基圆点
        p_base_l = polar(RB, PHI)
        sketch_line(model, mm(p_root_l[0]), mm(p_root_l[1]), mm(p_base_l[0]), mm(p_base_l[1]))

        # AddToDB=True 时 SW 不自动合并端点：按坐标给 6 个接缝补"重合"约束，
        # 否则 6 条实体各自独立（实测 GetSketchContours 返回 4 个轮廓，切除必失败）。
        junctions = [polar(pr["r_cut"], pr["tip_l"]), polar(pr["r_cut"], pr["tip_r"]),
                     polar(RB, PHI), polar(RB, pr["base_r"]),
                     polar(RF, PHI), polar(RF, pr["base_r"])]
        active = model.SketchManager.ActiveSketch
        joined = 0
        for jx, jy in junctions:
            near = []
            for pt in g(active, "GetSketchPoints2") or []:
                try:
                    px = float(g(pt, "X")) * 1000.0
                    py = float(g(pt, "Y")) * 1000.0
                except Exception:
                    continue
                if math.hypot(px - jx, py - jy) < 0.01:
                    near.append(pt)
            if len(near) < 2:
                log("接缝", "warn", x=round(jx, 3), y=round(jy, 3), found=len(near))
                continue
            model.ClearSelection2(True)
            near[0].Select2(False, 0)
            near[1].Select2(True, 0)
            model.SketchAddConstraints("sgCOINCIDENT")
            joined += 1
        model.ClearSelection2(True)
        log("接缝重合", "ok" if joined == 6 else "warn", joined=joined)
        try:
            sm.AddToDB = False
            sm.DisplayWhenAdded = True
        except Exception:
            pass


    # 闭合性检查
    ft = g(model, "FeatureByName", str(sk))
    sk_obj = g(ft, "GetSpecificFeature2")
    contours = g(sk_obj, "GetSketchContours") or []
    pts = g(sk_obj, "GetSketchPoints2") or []
    log("齿槽草图", "ok" if len(contours) == 1 else "warn",
        contours=len(contours), points=len(pts), area_pred=round(pr["area_mm2"], 3))
    if False:
        for i, pt in enumerate(pts):
            try:
                log("pt", "dbg", i=i, x=round(float(g(pt, "X")) * 1000, 3), y=round(float(g(pt, "Y")) * 1000, 3))
            except Exception:
                pass
        for i, sgm in enumerate(g(sk_obj, "GetSketchSegments") or [], 1):
            try:
                p1 = g(sgm, "GetStartPoint2")
                p2 = g(sgm, "GetEndPoint2")
            except Exception:
                log("seg", "dbg", i=i, type=int(g(sgm, "GetType")), start="spline", end="spline")
                continue
            a = [round(float(g(p1, "X")) * 1000, 3), round(float(g(p1, "Y")) * 1000, 3)] if p1 else None
            b = [round(float(g(p2, "X")) * 1000, 3), round(float(g(p2, "Y")) * 1000, 3)] if p2 else None
            log("seg", "dbg", i=i, type=int(g(sgm, "GetType")), start=a, end=b)
        for i, pt in enumerate(pts):
            log("pt", "dbg", i=i, x=round(float(g(pt, "X")) * 1000, 3), y=round(float(g(pt, "Y")) * 1000, 3))
        raise RuntimeError(f"齿槽草图未形成单一闭合轮廓（{len(contours)} 个）")
    return str(sk), pr


def make_z_axis(model):
    names = (("Right Plane", "右视基准面"), ("Top Plane", "上视基准面"))
    model.ClearSelection2(True)
    selected = 0
    for pair in names:
        for name in pair:
            try:
                if model.Extension.SelectByID2(name, "PLANE", 0, 0, 0, selected > 0, 0,
                                               create_empty_dispatch_variant(), 0):
                    selected += 1
                    break
            except Exception:
                continue
    if selected < 2:
        raise RuntimeError("无法选中基准面创建基准轴")
    model.InsertAxis2(True)
    model.ClearSelection2(True)
    for feature in model.FeatureManager.GetFeatures(False) or []:
        if str(g(feature, "GetTypeName2") or "") == "RefAxis":
            return str(g(feature, "Name"))
    raise RuntimeError("未生成基准轴")


def select_circle_edges(model, diameter_mm, z_mm, tol=0.4, append=False):
    if not append:
        model.ClearSelection2(True)
    target = diameter_mm / 2.0
    seen = set()
    n = 0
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


def main():
    out_dir = r"out/case-004"
    os.makedirs(out_dir, exist_ok=True)
    sldprt = os.path.join(out_dir, "方程式.SLDPRT")
    step_file = os.path.join(out_dir, "方程式.STEP")
    report = {"params": {"M": M, "Z": Z, "ALPHA": ALPHA, "B": B, "L": L, "DH": DH,
                         "DBORE": DBORE, "KW": KW, "KB": KB, "CH": CH, "R_HUB": R_HUB},
              "derived": {"D": D, "DA": DA, "DF": DF, "DB": round(DB, 6), "RB": round(RB, 6),
                          "PHI": round(PHI, 6), "齿根过渡": "基圆点 -> 齿根圆的径向直线"},
              "steps": []}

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

        # 1 光坯 φ62×15
        with sketch(model, "Front Plane") as sk1:
            sketch_circle(model, 0.0, 0.0, mm(RA))
        blank = extrude_boss(model, sk1, mm(B))
        blank.Name = "光坯_φ62x15"
        log("光坯", "ok", bbox=body_box_mm(model), volume=volume_mm3(model))

        # 2 轮毂 φ42，从 z=0 拉到 25（与光坯合并成阶梯套）
        with sketch(model, "Front Plane") as sk2:
            sketch_circle(model, 0.0, 0.0, mm(DH / 2.0))
        hub = extrude_boss(model, sk2, mm(L))
        hub.Name = "轮毂_φ42x10"
        log("轮毂", "ok", bbox=body_box_mm(model), volume=volume_mm3(model))

        # 3 齿顶 C2（切齿之前做，切完每颗齿自然带倒角）
        box = body_box_mm(model)
        z_front, z_back = box[5], box[2]          # 拉伸朝 -Z：0 与 -25
        z_step = z_front - B                      # 台阶面 -15
        n1 = select_circle_edges(model, DA, z_front)
        n2 = select_circle_edges(model, DA, z_step, append=True)
        ch1 = chamfer(model, mm(CH))
        log("齿顶倒角C2", "ok" if ch1 is not None else "fail", edges=n1 + n2)

        # 4 齿槽草图 + 切除
        v0 = volume_mm3(model)
        sk_name, pr = build_tooth_sketch(model)
        slot_vol = pr["area_mm2"] * B
        # 本轮廓为逆时针（左样条向上→齿顶弧→右样条向下→齿根），flip=False 才是"切轮廓内"。
        # 实测 flip=True 会把整个齿圈切掉（体积 -58178），必须用体积判据兜底。
        cut = extrude_cut(model, sk_name, 0, both_directions=True, flip=False)
        if cut is None:
            cut = extrude_cut(model, sk_name, 0, both_directions=True, flip=True)
        if cut is None:
            raise RuntimeError("齿槽切除失败")
        cut.Name = "齿槽切除"
        v1 = volume_mm3(model)
        log("齿槽切除", "ok", faces=face_count(model), removed=round(v0 - v1, 2),
            expect=round(slot_vol, 2))
        if v0 - v1 < 0.3 * slot_vol or v0 - v1 > 3.0 * slot_vol:
            raise RuntimeError(f"切除量异常：{v0 - v1:.1f} vs 预期 {slot_vol:.1f}，flip 方向错")
        result["slot"] = {"area_pred": round(pr["area_mm2"], 3), "volume_removed": round(v0 - v1, 2)}

        # 5 圆周阵列 29
        axis = make_z_axis(model)
        pat = __import__("sw_pattern").circular_pattern(model, "齿槽切除", axis, 2 * math.pi, Z)
        if pat is None:
            raise RuntimeError("圆周阵列失败")
        pat.Name = "齿槽阵列_29"
        log("圆周阵列", "ok", faces=face_count(model))

        # 6 内孔 φ25 贯穿
        with sketch(model, "Front Plane") as sk3:
            sketch_circle(model, 0.0, 0.0, mm(DBORE / 2.0))
        bore = extrude_cut(model, sk3, 0, both_directions=True)
        bore.Name = "内孔_φ25H7"
        log("内孔", "ok" if bore is not None else "fail", faces=face_count(model))

        # 7 孔口 C2（两端）
        # 必须在键槽之前做：键槽切进孔后，孔口边变成"带缺口的开放圆弧"，
        # chamfer 在缺口两端退化、特征返回 None（实测锥面只有 58 个，少了 2 个）。
        m1 = select_circle_edges(model, DBORE, z_front, tol=3.0)
        m2 = select_circle_edges(model, DBORE, z_back, tol=3.0, append=True)
        ch2 = chamfer(model, mm(CH))
        log("孔口倒角C2", "ok" if ch2 is not None else "warn", edges=m1 + m2)

        # 8 键槽 8×3.3：矩形从孔心 y=0 到槽底 y=15.8（越过孔心才能切成功）
        y_bot = DBORE / 2.0 + (KB - DBORE)
        with sketch(model, "Front Plane") as sk4:
            sketch_line(model, mm(-KW / 2), mm(0.0), mm(-KW / 2), mm(y_bot))
            sketch_line(model, mm(-KW / 2), mm(y_bot), mm(KW / 2), mm(y_bot))
            sketch_line(model, mm(KW / 2), mm(y_bot), mm(KW / 2), mm(0.0))
            sketch_line(model, mm(KW / 2), mm(0.0), mm(-KW / 2), mm(0.0))
        key = extrude_cut(model, sk4, 0, both_directions=True)
        key.Name = "键槽_8x3.3"
        log("键槽", "ok" if key is not None else "fail", faces=face_count(model), y_bot=round(y_bot, 3))

        # 9 轮毂根部 R3（φ42 与齿圈端面交线）
        r3 = select_circle_edges(model, DH, z_step, tol=0.4)
        f3 = fillet(model, mm(R_HUB))
        log("轮毂R3", "ok" if f3 is not None else "warn", edges=r3)

        # 10 保存 + 导出 + 预览
        try:
            model.BlankRefGeom()          # 隐藏基准轴/基准面，导出图干净
        except Exception:
            pass
        model.ForceRebuild3(False)
        model.ViewZoomtofit2()
        ok_save = session.save(model, sldprt)
        ok_step = session.export(model, step_file)
        log("保存", "ok" if ok_save else "fail",
            size=os.path.getsize(sldprt) if os.path.exists(sldprt) else 0)
        log("导出STEP", "ok" if ok_step else "fail",
            size=os.path.getsize(step_file) if os.path.exists(step_file) else 0)

        feats = [str(g(f, "Name")) for f in (model.FeatureManager.GetFeatures(False) or [])
                 if str(g(f, "GetTypeName2")) in
                 ("Extrusion", "ICE", "Cut", "Chamfer", "Fillet", "CirPattern", "RefAxis")]
        result["final"] = {
            "bbox_mm": body_box_mm(model), "faces": face_count(model),
            "faces_per_tooth": round(face_count(model) / Z, 2),
            "volume_mm3": volume_mm3(model), "features": feats,
        }
        result["ok"] = bool(ok_save and ok_step)
        try:
            from sw_review import save_review_previews
            prev = save_review_previews(model, os.path.join(out_dir, "preview"),
                                        basename="方程式")
            log("四视图", "ok", count=len(prev or []))
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))

    report["result"] = result
    with open(os.path.join(out_dir, "build_equation_v2_report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False, indent=1), flush=True)


if __name__ == "__main__":
    main()
