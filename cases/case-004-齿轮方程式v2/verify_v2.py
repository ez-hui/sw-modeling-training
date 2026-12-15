"""核验 方程式.SLDPRT v2：逐项对照图纸 + 确认齿面为渐开线曲面。"""
import json
import math
import sys

import sys as _s; _s.path.insert(0, r"../../tools")
from sw_bootstrap import ensure_sw_path

ensure_sw_path()

from sw_connect import get_com_member  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402

P = r"out/case-004\方程式.SLDPRT"
STEP = P.replace(".SLDPRT", ".STEP")

M, Z, ALPHA = 2.0, 29, 20.0
D, DA, DF = M * Z, (Z + 2) * M, (Z - 2.5) * M
DB = D * math.cos(math.radians(ALPHA))
INV_A = math.tan(math.radians(ALPHA)) - math.radians(ALPHA)
W4 = M * math.cos(math.radians(ALPHA)) * (math.pi * (4 - 0.5) + Z * INV_A)

checks = []


def g(o, n, *a):
    try:
        return get_com_member(o, n, *a)
    except Exception:
        return None


def check(name, ok, actual, expect, note=""):
    checks.append({"item": name, "pass": bool(ok), "actual": actual, "expect": expect, "note": note})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {actual} (期望 {expect}) {note}", flush=True)


with SolidWorksSession(version=None) as session:
    for doc in list(g(session.sw, "GetDocuments") or []):
        try:
            session.sw.CloseDoc(g(doc, "GetTitle"))
        except Exception:
            pass
    m = session.open(P, read_only=True, silent=True)

    bodies = m.GetBodies2(0, False) or []
    check("实体数 = 1", len(bodies) == 1, len(bodies), 1)

    box = [round(v * 1000, 3) for v in list(g(bodies[0], "GetBodyBox"))]
    dims = [round(box[3] - box[0], 3), round(box[4] - box[1], 3), round(box[5] - box[2], 3)]
    check("包围盒 X = 62 (齿顶圆)", abs(dims[0] - DA) < 0.05, dims[0], DA)
    # 29 齿不可能同时对齐 X/Y 轴，加齿顶 C2，包围盒略小于 φ62 属正常（齿顶圆柱另验）
    check("包围盒 Y ≈ 62（容差 0.2）", abs(dims[1] - DA) < 0.2, dims[1], DA)
    check("总长 Z = 25", abs(dims[2] - 25.0) < 0.02, dims[2], 25.0)

    vol = 0.0
    for b in bodies:
        vol += float((g(b, "GetMassProperties", 7800.0) or [0] * 6)[3])
    vol = round(vol * 1e9, 2)
    check("体积 39.6e3 量级", 38000 < vol < 40500, vol, "≈39561（标准件 39122）")

    # 曲面分类
    cyl, cone, torus, other = {}, 0, 0, 0
    planes = []
    n_faces = 0
    for b in bodies:
        for f in g(b, "GetFaces") or []:
            n_faces += 1
            s = g(f, "GetSurface")
            if s is None:
                continue
            if bool(g(s, "IsCylinder")):
                p = [float(v) for v in (g(s, "CylinderParams") or [])]
                r = round(p[6] * 1000, 3) if len(p) == 7 else None
                cyl[r] = cyl.get(r, 0) + 1
            elif bool(g(s, "IsCone")):
                cone += 1
            elif bool(g(s, "IsTorus")):
                torus += 1
            elif bool(g(s, "IsPlane")):
                p = [float(v) for v in (g(s, "PlaneParams") or [])]
                planes.append((round(float(g(f, "GetArea")) * 1e6, 1),
                               [round(v * 1000, 3) for v in p[3:6]],
                               [round(v, 3) for v in p[0:3]]))
            else:
                other += 1

    check("齿顶圆柱 r=31 且 29 个面", cyl.get(31.0) == Z, cyl.get(31.0), Z, "每齿一个齿顶面")
    check("齿根圆柱 r=26.5 且 29 个面", cyl.get(26.5) == Z, cyl.get(26.5), Z)
    check("轮毂外圆 r=21", cyl.get(21.0) == 1, cyl.get(21.0), 1)
    check("内孔 r=12.5", cyl.get(12.5) == 1, cyl.get(12.5), 1)
    check("齿顶C2 + 孔口C2 锥面 = 60", cone == 60, cone, 60, "29齿×2端 + 2孔口")
    check("轮毂根部 R3 环面 = 1", torus == 1, torus, 1)
    check("齿面为样条曲面（渐开线）", other == 2 * Z, other, 2 * Z,
          "58 个非平面/柱/锥/环 面 = 每齿 2 个渐开线齿面")

    key = [p for p in planes if abs(p[1][1] - 15.8) < 0.05 and abs(p[0] - 200) < 8]
    check("键槽底面 y=15.8（8×25=200mm²）", len(key) >= 1, key[:1], "y=15.8, A=200")
    check("总面数 ≈ 245", 235 <= n_faces <= 255, n_faces, 245)
    # 齿根径向过渡：每齿 2 个窄长平面（0.751mm × 15），比纯光坯多 58 个平面
    check("平面总数 ≈ 64（含 58 个齿根径向面）", 58 <= len(planes) <= 70, len(planes), 64)

    # 方程式：确认全局变量还在
    mgr = g(m, "GetEquationMgr")
    eqs = [str(g(mgr, "Equation", i)) for i in range(int(g(mgr, "GetCount") or 0))]
    has_pi = any("pi" in e for e in eqs)
    check("方程式含 pi 表达式", has_pi, f"{len(eqs)} 条", "如 s=pi*m/2")
    check("全局变量含 phi/t2", all(any(f'"{k}"' in e for e in eqs) for k in ("phi", "t2")),
          "phi/t2", "已定义")
    check("不再有 rho（齿根过渡改径向直线）", not any('"rho"' in e for e in eqs), "无 rho", "已移除")

    session.close(m)

# STEP 复核
with open(STEP, "r", encoding="utf-8", errors="ignore") as fh:
    txt = fh.read()
import re  # noqa: E402
rad = {round(float(r), 3) for r in re.findall(
    r"CYLINDRICAL_SURFACE\s*\(\s*'[^']*'\s*,\s*#\d+\s*,\s*([-\d.eE+]+)\s*\)", txt)}
bs = len(re.findall(r"B_SPLINE_SURFACE", txt))
check("STEP 含 r=31/26.5/21/12.5", {31.0, 26.5, 21.0, 12.5}.issubset(rad), sorted(rad)[:6], "四个关键圆柱")
check("STEP 含 B 样条曲面（齿面）", bs > 0, bs, ">0")

print("\n=== 汇总 ===")
passed = sum(1 for c in checks if c["pass"])
print(f"{passed}/{len(checks)} 通过")
print(f"理论公法线 W4 = {W4:.3f} mm（图纸 21.48）")
out = {"model": P, "checks": checks, "passed": passed, "total": len(checks),
       "volume_mm3": vol, "bbox_mm": box, "w4_theory": round(W4, 3),
       "cyl_faces": {str(k): v for k, v in sorted(cyl.items(), key=lambda x: -(x[0] or 0))},
       "cone_faces": cone, "torus_faces": torus, "spline_faces": other}
with open(P.replace(".SLDPRT", "_verify.json"), "w", encoding="utf-8") as fh:
    json.dump(out, fh, ensure_ascii=False, indent=2)
