# -*- coding: utf-8 -*-
"""三根轴（含齿轮轴齿部、键槽、轴肩圆角）——尺寸全部来自 gb.py。"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *       # noqa
from sw_session import SolidWorksSession

OUT = os.environ.get("GB_OUT", r"out/assembly")
CHG = os.path.join(OUT, "更改零件位")
R = []


def build(s, name, pts, radii, gear=None, keys=()):
    print(f"[{name}]", flush=True)
    m = s.new_part()
    revolve_profile(m, pts, radii, plane="前视基准面", name="轴身", add_dims=True)
    print("  旋转体完成", flush=True)
    if gear:
        m_val, z_val, b_val, x0 = gear
        p = ref_plane_x(m, x0)
        sk, pr = build_gear_gap_sketch(m, p, m_val, z_val, backlash=0.10)
        v0 = volume_mm3(m)
        f = extrude_cut(m, sk, mm(b_val), direction=False)   # 朝 +X
        if f is None or abs((v0 - volume_mm3(m)) - pr["area"] * b_val) > 0.2 * pr["area"] * b_val:
            if f is not None:
                m.ClearSelection2(True)
                f.Select2(False, 0)
                m.EditDelete()
            f = extrude_cut(m, sk, mm(b_val), direction=True)
        if f is None:
            raise RuntimeError(f"{name} 齿槽切除失败")
        f.Name = "齿槽"
        dv = v0 - volume_mm3(m)
        exp = pr["area"] * b_val
        print(f"  齿槽 {pr['branch']} 轮廓{pr['contours']} 去料={dv:.0f} 预期={exp:.0f}",
              flush=True)
        ax = make_axis(m, ["前视基准面", "上视基准面"])
        pat = circular_pattern(m, "齿槽", ax, 2 * math.pi, z_val)
        pat.Name = f"齿槽阵列{z_val}"
        print("  齿槽阵列完成", flush=True)
    for (x1, x2, rb, w, rs, tag) in keys:
        f, ends, dv = cut_keyway_x_round(m, x1, x2, rb, w, r_shaft=rs, name=tag)
        print(f"  {tag} 两端R{w/2:.1f}@{ends} 去料={dv}", flush=True)
    bx = [round(v, 1) for v in box_mm(m)]
    print(f"  => bbox={bx} 体积={volume_mm3(m):.0f} 面={face_count(m)}", flush=True)
    R.append((name, bx, round(volume_mm3(m)), face_count(m)))
    return m


if __name__ == "__main__":
    os.makedirs(CHG, exist_ok=True)
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        # 高速轴 m2 z28 b60，齿部 22~82（说明书 4.1 修订版）
        m = build(s, "CS-01_高速轴", S1_PTS, S1_RAD,
                  gear=(2.0, 28, 60.0, 22.0),
                  keys=[(-98.0, -48.0, 11.0, 10.0, 16.0, "键槽Ⅰ_10x8x50")])
        m.ForceRebuild3(False)
        m.ViewZoomtofit2()
        print("  保存", s.save(m, os.path.join(CHG, "CS-01_高速轴.SLDPRT")), flush=True)
        s.sw.CloseDoc(m.GetTitle)

        # 中间轴 m2.5 z26 b75，齿部 82~157；大齿轮2 装 22~82，键 27~77
        m = build(s, "CS-02_中间轴", S2_PTS, S2_RAD,
                  gear=(2.5, 26, 75.0, 82.0),
                  keys=[(27.0, 77.0, 19.5, 14.0, 25.0, "键槽Ⅱ_14x9x50")])
        m.ForceRebuild3(False)
        m.ViewZoomtofit2()
        print("  保存", s.save(m, os.path.join(CHG, "CS-02_中间轴.SLDPRT")), flush=True)
        s.sw.CloseDoc(m.GetTitle)

        # 低速轴
        m = build(s, "CS-03_低速轴", S3_PTS, S3_RAD, gear=None,
                  keys=[(85.0, 155.0, 25.5, 18.0, 32.5, "键槽Ⅳ_18x11x70"),
                        (221.0, 291.0, 17.0, 14.0, 22.5, "键槽Ⅰ_14x9x70")])
        m.ForceRebuild3(False)
        m.ViewZoomtofit2()
        print("  保存", s.save(m, os.path.join(CHG, "CS-03_低速轴.SLDPRT")), flush=True)
        s.sw.CloseDoc(m.GetTitle)
    import json
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "shaft_log.json"),
              "w", encoding="utf-8") as fh:
        json.dump(R, fh, ensure_ascii=False, indent=1)
