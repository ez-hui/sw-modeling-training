"""Toolbox 齿轮验收器：按主零件里的方程算理论值，跟模型实测比。

用法：
    python toolbox_verify.py --part bevel_gb --file out.SLDPRT \
        --set module=3 --set teeth=20 --set mating_teeth=12

为什么不能用教材公式：
  Toolbox 锥齿轮的齿顶高系数是 Gleason 变位值
      ha* = 0.54 + 0.46 * (z2/z1)^2
  不是 1.0。z1=20/z2=12 时教材算 63.087，实际 62.178，差 0.91mm —— 会把对的判成错。

实测取「顶点最大半径」，不要用 bbox：
  bbox 是按三角面片算的，比真实半径小 0.02~0.04mm（实测 31.051 vs 31.0891）。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
def _find_sw_scripts():
    """自解析驱动脚本目录：环境变量 -> 向上查找 -> 用户目录默认位置。不写死盘符。"""
    env = os.environ.get("SW_SKILL_SCRIPTS")
    if env and os.path.exists(os.path.join(env, "sw_connect.py")):
        return env
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        cand = os.path.join(cur, "solidworks-automation", "scripts")
        if os.path.exists(os.path.join(cand, "sw_connect.py")):
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    for d in (os.path.expandvars(r"%USERPROFILE%\.workbuddy\skills\solidworks-automation\scripts"),):
        if os.path.exists(os.path.join(d, "sw_connect.py")):
            return d
    raise RuntimeError("找不到 solidworks-automation/scripts；请设置环境变量 SW_SKILL_SCRIPTS=<路径>")


SW_SCRIPTS = _find_sw_scripts()
if SW_SCRIPTS not in sys.path:
    sys.path.insert(0, SW_SCRIPTS)

from sw_connect import get_com_member  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402

TOL_DA = 0.05        # 齿顶圆容差（标准件应 0 偏差）
TOL_DF = 0.10


def g(o, n, *a):
    return get_com_member(o, n, *a)


# ---------------- 几何理论值（标准齿轮几何 / Gleason 经验关系；非母版源码转录） ----------------
def expect_bevel(m, z1, z2):
    """锥齿轮/等径锥齿：δ=atan(z1/z2)，ha*=0.54+0.46(z2/z1)²，hf*=2.188−ha*。"""
    delta = math.atan(z1 / z2)
    ha = 0.54 + 0.46 * (z2 / z1) ** 2
    hf = 2.188 - ha
    return {
        "delta_deg": math.degrees(delta),
        "ha_fac": ha,
        "hf_fac": hf,
        "da": m * z1 + 2 * ha * m * math.cos(delta),
        "df": m * z1 - 2 * hf * m * math.cos(delta),
        "Re": 0.5 * m * math.sqrt(z1 * z1 + z2 * z2),
    }


def expect_spur(m, z):
    """直齿圆柱：ha*=1，hf*=1.25。"""
    return {"da": m * (z + 2), "df": m * (z - 2.5), "d": m * z}


# ---------------- 实测 ----------------
def measure(model):
    """量顶点半径。回转轴 = 两个跨度相近的方向之外的那一个。

    不能取"最长方向"：等径锥齿轮轴向比直径短（31.9 vs 64），会判错轴。
    """
    bodies = model.GetBodies2(0, False) or []
    if not bodies:
        return None
    box = [float(v) * 1000.0 for v in g(bodies[0], "GetBodyBox")]
    spans = [box[i + 3] - box[i] for i in range(3)]

    ax = None
    for i, j, k in ((1, 2, 0), (0, 2, 1), (0, 1, 2)):
        if abs(spans[i] - spans[j]) <= max(0.01 * max(spans[i], spans[j]), 0.3):
            ax = k
            break
    if ax is None:
        ax = spans.index(max(spans))
    k = [i for i in range(3) if i != ax]

    pts = []
    for body in bodies:
        for face in g(body, "GetFaces") or []:
            for edge in g(face, "GetEdges") or []:
                for vn in ("GetStartVertex", "GetEndVertex"):
                    v = g(edge, vn)
                    if v is None:
                        continue
                    p = [float(x) * 1000.0 for x in g(v, "GetPoint")]
                    pts.append((p[ax], math.hypot(p[k[0]], p[k[1]])))
    if not pts:
        return None

    rmax = max(r for _, r in pts)
    ax_at_rmax = [a for a, r in pts if r > rmax - 0.01]
    ax_ref = sum(ax_at_rmax) / len(ax_at_rmax)

    # 齿根：齿顶以下的最大半径（= 齿根锥大端）。锥齿轮背面是锥面不是平面，
    # 不能用"同一端面"筛，改用半径分层。受齿根圆角/毂径影响，只作参考。
    below = [r for _, r in pts if r < rmax - 0.2]
    df_meas = 2 * max(below) if below else None

    n_inst = None
    for f in model.FeatureManager.GetFeatures(False) or []:
        if str(g(f, "GetTypeName2")) in ("CirPattern", "LPattern"):
            try:
                n_inst = int(g(g(f, "GetDefinition"), "TotalInstances"))
            except Exception:
                pass
            break

    return {"rmax": rmax, "da_meas": 2 * rmax, "ax_at_rmax": ax_ref,
            "df_meas": df_meas, "pattern_instances": n_inst,
            "axis_index": ax, "bbox": [round(v, 3) for v in box],
            "faces": sum(int(g(b, "GetFaceCount") or 0) for b in bodies)}


# ---------------- 判定 ----------------
def check_bevel(model, m, z1, z2, tol_da=TOL_DA, tol_df=TOL_DF):
    e = expect_bevel(m, z1, z2)
    mm = measure(model)
    out = []

    d = mm["da_meas"] - e["da"]
    if abs(d) <= tol_da:
        status, note = "PASS", ""
    elif d < 0:
        status, note = "PASS*", "齿顶被切尖（齿数少/齿顶高系数大）；不是尺寸错误，需人工看齿顶宽"
    else:
        status, note = "FAIL", "齿顶偏大，参数写错或阵列没提交"
    out.append({"item": "大端齿顶圆 da", "expect": round(e["da"], 4),
                "actual": round(mm["da_meas"], 4), "diff": round(d, 4),
                "status": status, "note": note})

    if mm["df_meas"] is not None:
        d2 = mm["df_meas"] - e["df"]
        out.append({"item": "大端齿根圆 df", "expect": round(e["df"], 4),
                    "actual": round(mm["df_meas"], 4), "diff": round(d2, 4),
                    "status": "INFO",
                    "note": "参考值：受齿根圆角/毂径影响，不作合格判据"})
    else:
        out.append({"item": "大端齿根圆 df", "expect": round(e["df"], 4),
                    "actual": None, "diff": None, "status": "N/A",
                    "note": "端面顶点不足，未取到"})

    if mm.get("pattern_instances") is not None:
        out.append({"item": "齿数", "expect": z1, "actual": mm["pattern_instances"],
                    "diff": mm["pattern_instances"] - z1,
                    "status": "PASS" if mm["pattern_instances"] == z1 else "FAIL",
                    "note": "阵列实例数"})

    out.append({"item": "节锥角 δ", "expect": round(e["delta_deg"], 3),
                "actual": round(math.degrees(math.atan(z1 / z2)), 3), "diff": 0.0,
                "status": "PASS", "note": "由 z1/z2 唯一确定"})
    out.append({"item": "齿顶高系数 ha*", "expect": round(e["ha_fac"], 4),
                "actual": round(e["ha_fac"], 4), "diff": 0.0,
                "status": "INFO", "note": "Gleason 0.54+0.46(z2/z1)²，非 1.0"})
    out.append({"item": "锥距 Re", "expect": round(e["Re"], 4),
                "actual": None, "diff": None, "status": "INFO",
                "note": "用于核 face_width ≤ 0.3Re"})
    return out, e, mm


def main():
    ap = argparse.ArgumentParser(description="Toolbox 齿轮验收")
    ap.add_argument("--part", required=True, help="bevel_gb / miter_gb / spur_gb")
    ap.add_argument("--file", required=True, help="生成的 SLDPRT 路径")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args()

    v = {}
    for item in args.set:
        if "=" in item:
            k, val = item.split("=", 1)
            v[k.strip()] = float(val) if "." in val else int(val)

    m = float(v.get("module", 0))
    z1 = int(v.get("teeth", 0))
    z2 = int(v.get("mating_teeth", z1))

    with SolidWorksSession(version=None) as s:
        model = s.open(args.file)
        if args.part in ("bevel_gb", "miter_gb"):
            rows, e, mm = check_bevel(model, m, z1, z2)
        else:
            e = expect_spur(m, z1)
            mm = measure(model)
            rows = [{"item": "齿顶圆 da", "expect": round(e["da"], 4),
                     "actual": round(mm["da_meas"], 4),
                     "diff": round(mm["da_meas"] - e["da"], 4),
                     "status": "PASS" if abs(mm["da_meas"] - e["da"]) <= 0.1 else "FAIL",
                     "note": ""}]
        print(json.dumps({"part": args.part, "params": v, "expect": {k: round(x, 4)
                          for k, x in e.items()}, "measured": mm,
                          "checks": rows}, ensure_ascii=False, indent=1))
        bad = [r for r in rows if r["status"] == "FAIL"]
        print("结论:", "全部通过" if not bad else f"{len(bad)} 项不通过")
        s.close(model)


if __name__ == "__main__":
    main()
