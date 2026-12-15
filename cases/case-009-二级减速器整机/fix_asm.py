# -*- coding: utf-8 -*-
"""只重定位已有装配体中的组件（不改几何），用于快速迭代角度相位。

用法：python fix_asm.py <lt6_deg> <lt7_deg> <g4_deg> <g2_deg>
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_assembly import get_interference_detection

OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")


def rot(axis, deg):
    a = math.radians(deg)
    c, s_ = math.cos(a), math.sin(a)
    if axis == "x":
        return [[1, 0, 0], [0, c, -s_], [0, s_, c]]
    if axis == "y":
        return [[c, 0, s_], [0, 1, 0], [-s_, 0, c]]
    return [[c, -s_, 0], [s_, c, 0], [0, 0, 1]]


def mul(A_, B_):
    return [[sum(A_[i][k] * B_[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def place(comp, Rm, t):
    from win32com.client import VARIANT
    import pythoncom
    Rt = [[Rm[j][i] for j in range(3)] for i in range(3)]
    data = [Rt[0][0], Rt[0][1], Rt[0][2],
            Rt[1][0], Rt[1][1], Rt[1][2],
            Rt[2][0], Rt[2][1], Rt[2][2],
            t[0] / 1000.0, t[1] / 1000.0, t[2] / 1000.0, 1.0, 0.0, 0.0, 0.0]
    xf = comp.Transform2
    xf.ArrayData = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, data)
    try:
        return bool(comp.SetTransformAndSolve2(xf))
    except Exception:
        return False


def main():
    lt6 = float(sys.argv[1]) if len(sys.argv) > 1 else None
    lt7 = float(sys.argv[2]) if len(sys.argv) > 2 else None
    g4 = float(sys.argv[3]) if len(sys.argv) > 3 else None
    g2 = float(sys.argv[4]) if len(sys.argv) > 4 else None
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        for d in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(d, "GetTitle"))
            except Exception:
                pass
        m = s.open(ASM)
        comps = list(g(m, "GetComponents", False) or [])
        Ry90 = rot("y", 90)
        for c in comps:
            nm = str(g(c, "Name2")).split("-")[0]
            tag = g(c, "Name2")
            if lt6 is not None and "CKQ" in nm or (lt6 is not None and "联轴器LT6" in nm):
                if "LT6" in nm:
                    place(c, rot("x", lt6), (-116.5, 0, 0))
                    print("  LT6 ->", lt6, flush=True)
            elif lt7 is not None and "LT7" in nm:
                place(c, rot("x", lt7), (317.3, 260, 0))
                print("  LT7 ->", lt7, flush=True)
            elif g4 is not None and "CS-05" in nm:
                place(c, mul(rot("x", g4), Ry90), (80.0, 260, 0))
                print("  G4 ->", g4, flush=True)
            elif g2 is not None and "CS-04" in nm:
                place(c, mul(rot("x", g2), Ry90), (22.0, 125, 0))
                print("  G2 ->", g2, flush=True)
        m.ForceRebuild3(False)
        rep = get_interference_detection(m)
        items = rep.get("items") or []
        tot = sum(float(x.get("volume_mm3") or 0) for x in items)
        print(f"=== {len(items)} 处 / {tot:.1f} mm3 ===", flush=True)
        items.sort(key=lambda x: -float(x.get("volume_mm3") or 0))
        for x in items[:6]:
            print("   ", round(float(x["volume_mm3"]), 1),
                  [cc["name"] for cc in x["components"]], flush=True)
        with open(os.path.join(OUT, "干涉检查.json"), "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
        s.save(m, ASM)


if __name__ == "__main__":
    main()
