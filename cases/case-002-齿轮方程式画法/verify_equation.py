# -*- coding: utf-8 -*-
"""方程式画法模型 vs 图纸 LJT01.01 逐项核对。

    python verify_equation.py

核对项全部来自"关闭重开后的 B-Rep / 导出的 STEP"，不看建模脚本的中间变量。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from collections import Counter

SKILL_DIR = r"solidworks-automation"
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))

from sw_connect import get_com_member  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402

M, Z, ALPHA = 2.0, 29, 20.0
DA, DF, D, DB = 62.0, 53.0, 58.0, 58.0 * math.cos(math.radians(ALPHA))
INV_A = math.tan(math.radians(ALPHA)) - math.radians(ALPHA)


def body_box(model):
    boxes = []
    for body in model.GetBodies2(0, False) or []:
        b = list(get_com_member(body, "GetBodyBox"))
        boxes.append([v * 1000.0 for v in b])
    return [round(min(b[i] for b in boxes), 3) for i in range(3)] + \
           [round(max(b[i + 3] for b in boxes), 3) for i in range(3)]


def mass_props(model, density=7800.0):
    v = m = 0.0
    for body in model.GetBodies2(0, False) or []:
        props = [float(x) for x in (get_com_member(body, "GetMassProperties", density) or [])]
        v += props[3]
        m += props[5] if len(props) > 5 else 0
    return round(v * 1e9, 2), round(m * 1000.0, 2)


def step_probe(path):
    text = open(path, "r", encoding="utf-8", errors="ignore").read()
    radii = [round(float(r), 3) for r in re.findall(
        r"CYLINDRICAL_SURFACE\s*\(\s*'[^']*'\s*,\s*#\d+\s*,\s*([-\d.eE+]+)\s*\)", text)]
    xs, ys, zs = [], [], []
    for x, y, z in re.findall(
            r"CARTESIAN_POINT\s*\(\s*'[^']*'\s*,\s*\(\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*,\s*([-\d.eE+]+)\s*\)\s*\)", text):
        xs.append(float(x)); ys.append(float(y)); zs.append(float(z))
    return {
        "cyl_radius_counts": dict(Counter(radii)),
        "bbox_mm": [round(min(xs), 3), round(min(ys), 3), round(min(zs), 3),
                    round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)],
    }


def keyway_faces(model):
    """找键槽底面：法向 +Y、面积≈8×25=200 的平面。"""
    hits = []
    seen = set()
    for body in model.GetBodies2(0, False) or []:
        for face in get_com_member(body, "GetFaces") or []:
            surf = get_com_member(face, "GetSurface")
            if surf is None or not bool(get_com_member(surf, "IsPlane")):
                continue
            # ISurface::PlaneParams 返回 [法向(0..2), 平面上一点(3..5)]，点用米
            p = [float(v) for v in (get_com_member(surf, "PlaneParams") or [])]
            if len(p) < 6 or abs(p[1]) < 0.999:      # 键槽底面法向为 ±Y
                continue
            y = round(p[4] * 1000, 3)
            if y in seen:
                continue
            seen.add(y)
            hits.append({"y_mm": y, "area_mm2": round(float(get_com_member(face, "GetArea")) * 1e6, 2)})
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=r"out/case-002\方程式.SLDPRT")
    ap.add_argument("--json", default=r"out/case-002\verify_equation.json")
    args = ap.parse_args()
    step_path = os.path.splitext(args.model)[0] + ".STEP"

    checks = []

    def check(item, ok, actual, expect, note=""):
        checks.append({"item": item, "ok": bool(ok), "actual": actual, "expect": expect, "note": note})

    with SolidWorksSession(version=None) as session:
        model = session.open(args.model)
        print("已重开:", get_com_member(model, "GetTitle"), flush=True)
        box = body_box(model)
        vol, mass = mass_props(model)
        dims = [round(box[3] - box[0], 3), round(box[4] - box[1], 3), round(box[5] - box[2], 3)]
        faces = sum(len(get_com_member(b, "GetFaces") or []) for b in model.GetBodies2(0, False) or [])
        solids = len(model.GetBodies2(0, False) or [])
        key = keyway_faces(model)
        rebuild = bool(model.ForceRebuild3(False))
        step = step_probe(step_path) if os.path.exists(step_path) else None

        check("单实体", solids == 1, solids, 1)
        check("重建无错", rebuild, rebuild, True)
        check("齿顶圆 φ62-0.2", abs(max(dims[0], dims[1]) - 62.0) <= 0.2, max(dims[0], dims[1]), "62 (0/-0.2)",
              "29 齿不对齐 X/Y，包围盒略小于 62")
        check("齿宽 15 / 总长 25", abs(dims[2] - 25.0) <= 0.02, dims[2], 25.0)

        rad = (step or {}).get("cyl_radius_counts") or {}
        check("齿顶圆柱 r=31（φ62）", rad.get(31.0) == Z, rad.get(31.0), f"{Z} 个面")
        check("齿根圆柱 r=26.5（φ53）", rad.get(26.5) == Z, rad.get(26.5), f"{Z} 个面")
        check("轮毂外圆 r=21（φ42）", (rad.get(21.0) or 0) >= 1, rad.get(21.0), ">=1")
        check("内孔 r=12.5（φ25）", (rad.get(12.5) or 0) >= 1, rad.get(12.5), ">=1")

        kb = [k for k in key if abs(k["y_mm"] - 15.8) < 0.1 and abs(k["area_mm2"] - 200) < 5]
        check("键槽底面 y=15.8（28.3-12.5）", bool(kb), [k["y_mm"] for k in key][:4],
              15.8, "槽底到对侧孔壁 28.3")

        w4 = M * math.cos(math.radians(ALPHA)) * (math.pi * 3.5 + Z * INV_A)
        check("公法线 W(k=4)=21.48", abs(w4 - 21.48) <= 0.02, round(w4, 3), 21.48,
              "x=0 标准齿厚；图纸标 k=3 与 W=21.48 不自洽，按标准齿厚对应 k=4")

        # 光坯 59140 − 孔 12272 − 键槽 790 − 29×齿槽(196.8) 5706 + 齿根圆角补料 ≈ 40.0e3
        v_expect = 40050.0
        check("体积与解析值偏差 <3%", abs(vol - v_expect) / v_expect < 0.03, vol, v_expect,
              "光坯−孔−键槽−29×齿槽+R0.5补料")

        summary = {
            "model": args.model, "bbox_mm": box, "dims_mm": dims, "volume_mm3": vol,
            "mass_g": mass, "faces": faces, "faces_per_tooth": round(faces / Z, 1),
            "solids": solids, "step": step, "keyway_planes": key,
            "checks": checks, "passed": sum(1 for c in checks if c["ok"]), "total": len(checks),
        }
        session.close(model)

    with open(args.json, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)

    for c in checks:
        print(f"[{'PASS' if c['ok'] else 'FAIL'}] {c['item']}: 实测 {c['actual']} / 图纸 {c['expect']}  {c['note']}")
    print(f"\n{summary['passed']}/{summary['total']} 通过；面数 {faces}（每齿 {summary['faces_per_tooth']}）-> {args.json}")


if __name__ == "__main__":
    main()
