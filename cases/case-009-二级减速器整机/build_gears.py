# -*- coding: utf-8 -*-
"""两个腹板式大齿轮（方程式渐开线）。轴线沿 Z，装配时绕 Y 转 90° 使轴线沿 X。

结构用"轮缘 + 腹板 + 轮毂"三段环形实体堆叠（比两侧切环槽可靠），再切键槽/腹板孔/齿槽。
尺寸来自说明书 2.1/2.2、4.2/4.3 与教材图 5-20 腹板式齿轮。
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession

OUT = os.environ.get("GB_OUT", r"out/assembly")

GEARS = [
    dict(name="CS-04_大齿轮2", m=2.0, z=97, b=55.0, bore=50.0, kb=14.0, kt2=3.8,
         hub_d=80.0, hub_len=60.0, rim_id=173.0, web_t=14.0,
         hole_d=23.0, hole_n=6, pcd=126.5, z0=2.5),
    dict(name="CS-05_大齿轮4", m=2.5, z=82, b=70.0, bore=65.0, kb=18.0, kt2=4.4,
         hub_d=104.0, hub_len=80.0, rim_id=188.0, web_t=14.0,
         hole_d=21.0, hole_n=6, pcd=146.0, z0=2.5),
]


def annulus(model, plane, d_out, d_in, depth, name):
    """环形拉伸（朝 +Z），失败自动反向。"""
    for direction in (False, True):
        try:
            f = extrude_annulus(model, plane, d_out, d_in, depth,
                                direction=direction, name=name)
            if f is not None:
                return f
        except Exception:
            continue
    raise RuntimeError(f"环形拉伸失败 {name}")


def keyway_z(model, bore, kb, kt2, name):
    """孔壁键槽：宽 kb、槽底半径 bore/2+kt2，沿 Z 双向贯穿。"""
    r = bore / 2.0
    p = ref_plane_z(model, 1.0)
    with sketch(model, p) as sk:
        sm = model.SketchManager
        try:
            sm.AddToDB = True
        except Exception:
            pass
        sketch_line(model, mm(-kb / 2), mm(r - 2.0), mm(kb / 2), mm(r - 2.0))
        sketch_line(model, mm(kb / 2), mm(r - 2.0), mm(kb / 2), mm(r + kt2))
        sketch_line(model, mm(kb / 2), mm(r + kt2), mm(-kb / 2), mm(r + kt2))
        sketch_line(model, mm(-kb / 2), mm(r + kt2), mm(-kb / 2), mm(r - 2.0))
        try:
            sm.AddToDB = False
        except Exception:
            pass
    from sw_part import extrude_cut
    f = extrude_cut(model, sk, 0, both_directions=True)
    if f is None:
        raise RuntimeError(f"键槽失败 {name}")
    f.Name = name
    return f


def build(s, g):
    print(f"[{g['name']}]", flush=True)
    m = s.new_part()
    da = (g["z"] + 2) * g["m"]
    z0 = g["z0"]
    # 1 轮毂 φhub_d/φbore，长 hub_len（z 0~hub_len）
    annulus(m, "前视基准面", g["hub_d"], g["bore"], g["hub_len"], "轮毂")
    print(f"  轮毂 φ{g['hub_d']:.0f}/φ{g['bore']:.0f}×{g['hub_len']:.0f}", flush=True)
    # 2 轮缘 φda/φrim_id，宽 b（居中于轮毂：z0~z0+b）
    p_rim = ref_plane_z(m, z0)
    annulus(m, p_rim, da, g["rim_id"], g["b"], "轮缘")
    print(f"  轮缘 φ{da:.1f}/φ{g['rim_id']:.0f}×{g['b']:.0f}  z {z0}~{z0 + g['b']}", flush=True)
    # 3 腹板 φrim_id/φhub_d，厚 web_t，居中
    zw = z0 + (g["b"] - g["web_t"]) / 2.0
    p_web = ref_plane_z(m, zw)
    annulus(m, p_web, g["rim_id"], g["hub_d"], g["web_t"], "腹板")
    print(f"  腹板 φ{g['rim_id']:.0f}/φ{g['hub_d']:.0f}×{g['web_t']:.0f}  z {zw:.1f}~{zw + g['web_t']:.1f}",
          flush=True)
    # 4 键槽
    keyway_z(m, g["bore"], g["kb"], g["kt2"], "键槽")
    print("  键槽", flush=True)
    # 5 腹板孔
    its = []
    for k in range(g["hole_n"]):
        a = 2 * math.pi * k / g["hole_n"] + math.pi / g["hole_n"]
        its.append((g["pcd"] / 2.0 * math.cos(a), g["pcd"] / 2.0 * math.sin(a), g["hole_d"]))
    p_hole = ref_plane_z(m, zw)
    f = cut_through_circles(m, p_hole, its, name="腹板孔")
    print(f"  腹板孔 {g['hole_n']}×φ{g['hole_d']} @φ{g['pcd']}", f is not None, flush=True)
    # 6 齿槽 + 圆周阵列（从前视基准面切，深度 覆盖 z0+b）
    sk, pr = build_gear_gap_sketch(m, "前视基准面", g["m"], g["z"], backlash=0.10)
    v0 = volume_mm3(m)
    from sw_part import extrude_cut
    fc = extrude_cut(m, sk, mm(z0 + g["b"]), direction=True)
    dv = v0 - volume_mm3(m)
    exp = pr["area"] * g["b"]
    if abs(dv - exp) > 0.25 * exp:
        if fc is not None:
            m.ClearSelection2(True)
            fc.Select2(False, 0)
            m.EditDelete()
        fc = extrude_cut(m, sk, mm(z0 + g["b"]), direction=False)
        dv = v0 - volume_mm3(m)
    if fc is None or abs(dv - exp) > 0.25 * exp:
        raise RuntimeError(f"{g['name']} 齿槽切除失败 dv={dv:.0f} exp={exp:.0f}")
    fc.Name = "齿槽"
    print(f"  齿槽 {pr['branch']} 去料={dv:.0f} 预期={exp:.0f}", flush=True)
    ax = make_axis(m, ["右视基准面", "上视基准面"])   # 交线 = Z 轴（齿轮轴线）
    pat = circular_pattern(m, "齿槽", ax, 2 * math.pi, g["z"])
    pat.Name = f"齿槽阵列{g['z']}"
    fc_n = face_count(m)
    print(f"  齿槽阵列 面数={fc_n}", flush=True)
    if fc_n < g["z"] * 2:
        raise RuntimeError(f"{g['name']} 齿槽阵列未生效（面数 {fc_n} < {g['z'] * 2}）")
    bx = [round(v, 1) for v in box_mm(m)]
    print(f"  => bbox={bx} 体积={volume_mm3(m):.0f} 面={face_count(m)}", flush=True)
    return m


if __name__ == "__main__":
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        for g in GEARS:
            m = build(s, g)
            m.ForceRebuild3(False)
            m.ViewZoomtofit2()
            print("  保存:", s.save(m, os.path.join(OUT, g["name"] + ".SLDPRT")), flush=True)
            s.sw.CloseDoc(m.GetTitle)
