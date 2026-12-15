# -*- coding: utf-8 -*-
import math, os, sys
sys.path.insert(0, os.environ.get("SW_SCRIPTS", r"solidworks-automation/scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_assembly import get_interference_detection
OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")

def rot(axis, deg):
    a = math.radians(deg); c, s_ = math.cos(a), math.sin(a)
    if axis == "x": return [[1,0,0],[0,c,-s_],[0,s_,c]]
    if axis == "y": return [[c,0,s_],[0,1,0],[-s_,0,c]]
    return [[c,-s_,0],[s_,c,0],[0,0,1]]

def mul(A,B): return [[sum(A[i][k]*B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]

def place(comp, Rm, t):
    from win32com.client import VARIANT
    import pythoncom
    Rt = [[Rm[j][i] for j in range(3)] for i in range(3)]
    d = [Rt[0][0],Rt[0][1],Rt[0][2],Rt[1][0],Rt[1][1],Rt[1][2],Rt[2][0],Rt[2][1],Rt[2][2],
         t[0]/1000.0,t[1]/1000.0,t[2]/1000.0,1.0,0.0,0.0,0.0]
    xf = comp.Transform2; xf.ArrayData = VARIANT(pythoncom.VT_ARRAY|pythoncom.VT_R8, d)
    try: return bool(comp.SetTransformAndSolve2(xf))
    except Exception: return False

def key_pose(comp, y_axis, x_c, r_shaft, t1, h_key, theta):
    md = g(comp, "GetModelDoc2")
    bx = [float(v) for v in (box_mm(md) or [])]
    dims = [bx[3]-bx[0], bx[4]-bx[1], bx[5]-bx[2]]
    li = dims.index(max(dims))
    rest = [i for i in range(3) if i != li]
    hi = rest[0] if dims[rest[0]] < dims[rest[1]] else rest[1]
    wi = rest[0] if hi == rest[1] else rest[1]
    Rm = [[0,0,0],[0,0,0],[0,0,0]]
    for si, di in ((li,0),(hi,1),(wi,2)): Rm[di][si] = 1
    ctr = [(bx[i]+bx[i+3])/2.0 for i in range(3)]
    dc = (r_shaft - t1) + h_key/2.0 - ctr[hi]
    a = math.radians(theta)
    t = [x_c - ctr[li], y_axis + dc*math.cos(a), dc*math.sin(a)]
    return place(comp, mul(rot("x", theta), Rm), t)

with SolidWorksSession(version=None) as s:
    s.sw.Visible = True
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass
    m = s.open(ASM)
    comps = {str(g(c, "Name2")): c for c in (g(m, "GetComponents", False) or [])}
    c1 = next(c for n, c in comps.items() if "CS-01" in n)
    k1 = next(c for n, c in comps.items() if "键10x8x50" in n)
    lt6 = next(c for n, c in comps.items() if "联轴器LT6" in n)
    best = None
    for al1 in (-1.8, -1.5, -1.2, -0.9, -0.6, -0.3, 0.0):
        place(c1, rot("x", al1), (0, 0, 0))
        key_pose(k1, 0.0, -73.0, 16.0, 5.0, 8, al1)
        place(lt6, rot("x", al1 + 89.8), (-116.5, 0, 0))
        m.ForceRebuild3(False)
        rep = get_interference_detection(m)
        it = rep.get("items") or []
        tot = sum(float(x.get("volume_mm3") or 0) for x in it)
        hi = sum(float(x.get("volume_mm3") or 0) for x in it
                 if any("CS-04" in c["name"] for c in x["components"]))
        print(f"  AL1={al1:6.3f} 总={tot:8.1f} 高速级={hi:7.1f} 处数={len(it)}", flush=True)
        if best is None or tot < best[1]: best = (al1, tot)
    print("最佳:", best, flush=True)
