# -*- coding: utf-8 -*-
"""扫描联轴器键槽相位：固定其它件，只改 LT7/LT6 的绕轴转角，找干涉最小角。"""
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_assembly import get_interference_detection

OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")
BAK = os.path.join(OUT, "_bak_asm1.SLDASM")
AL1, AL4, AL3 = -3.214, 1.10, -3.462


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
    if os.path.exists(BAK):
        shutil.copy2(BAK, ASM)
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        for d in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(d, "GetTitle"))
            except Exception:
                pass
        m = s.open(ASM)
        comps = {str(g(c, "Name2")): c for c in (g(m, "GetComponents", False) or [])}
        k7 = next(c for n, c in comps.items() if "联轴器LT7" in n)
        k6 = next(c for n, c in comps.items() if "联轴器LT6" in n)
        print("组件:", [n for n in comps if "联轴器" in n], flush=True)
        best = None
        Ry90 = rot("y", 90)
        k4c = next((c for n, c in comps.items() if "CS-05" in n), None)
        k2c = next((c for n, c in comps.items() if "CS-04" in n), None)
        place(k7, rot("x", AL4 + 89.8), (317.3, 260, 0))
        place(k6, rot("x", AL1 + 89.8), (-116.5, 0, 0))
        place(k4c, mul(rot("x", AL4), Ry90), (80.0, 260, 0))
        place(k2c, mul(rot("x", AL3), Ry90), (22.0, 125, 0))
        for g4 in (2.7, 2.8, 2.9, 3.0, 3.1, 3.2, 3.3):
            place(k4c, mul(rot("x", g4), Ry90), (80.0, 260, 0))
            m.ForceRebuild3(False)
            rep = get_interference_detection(m)
            items = rep.get("items") or []
            tot = sum(float(x.get("volume_mm3") or 0) for x in items)
            low = sum(float(x.get("volume_mm3") or 0) for x in items
                      if any("CS-05" in cc["name"] for cc in x["components"]))
            print(f"  g4={g4:5.2f}  总={tot:8.1f}  低速级={low:8.1f}  处数={len(items)}",
                  flush=True)
            if best is None or tot < best[1]:
                best = (g4, tot)
        print("最佳:", best, flush=True)


if __name__ == "__main__":
    main()
