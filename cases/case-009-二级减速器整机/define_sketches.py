# -*- coding: utf-8 -*-
"""对已建零件逐张草图调用官方 FullyDefineSketch 补全（以原点为基准，不用 Fix）。

只加约束/尺寸，不改几何；补完回读体积与包围盒，变了就报警。
"""
import json
import math
import os
import sys

sys.path.insert(0, os.environ.get("SW_SCRIPTS", r"solidworks-automation/scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_sketch_quality import fully_define_sketch, inspect_sketch

OUT = os.environ.get("GB_OUT", r"out/assembly")
TARGETS = sys.argv[1:] or ["箱座.SLDPRT", "箱盖.SLDPRT"]


def sketch_names(m):
    out = []
    f = g(m, "FirstFeature")
    while f is not None:
        try:
            if str(g(f, "GetTypeName2")) == "ProfileFeature":
                out.append(str(g(f, "Name")))
        except Exception:
            pass
        f = g(f, "GetNextFeature")
    return out


def pin_centerline(m):
    """把旋转轮廓的中心线（y=0、横跨全长的直线）与原点重合，补上 X 定位自由度。"""
    sk = g(m.SketchManager, "ActiveSketch")
    segs = list(g(sk, "GetSketchSegments") or [])
    cl = None
    for seg in segs:
        try:
            sp, ep = g(seg, "GetStartPoint2"), g(seg, "GetEndPoint2")
            x1, y1 = float(g(sp, "X")) * 1000, float(g(sp, "Y")) * 1000
            x2, y2 = float(g(ep, "X")) * 1000, float(g(ep, "Y")) * 1000
        except Exception:
            continue
        if abs(y1) < 0.01 and abs(y2) < 0.01 and abs(x2 - x1) > 150:
            cl = seg
            break
    if cl is None:
        return False
    m.ClearSelection2(True)
    cl.Select2(False, 0)
    ok = False
    for nm in ("点1@原点", "Point1@Origin", "点1@Origin", "Point1@原点"):
        ok = m.Extension.SelectByID2(nm, "EXTSKETCHPOINT", 0, 0, 0, True, 6, EV(), 0)
        if ok:
            break
    if not ok:
        m.ClearSelection2(True)
        return False
    m.SketchAddConstraints("sgCOINCIDENT")
    m.ClearSelection2(True)
    return True


def main():
    rep = []
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        for d in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(g(d, "GetTitle"))
            except Exception:
                pass
        for name in TARGETS:
            path = os.path.join(OUT, name)
            if not os.path.exists(path):
                p2 = os.path.join(OUT, "更改零件位", name)
                path = p2 if os.path.exists(p2) else path
            if not os.path.exists(path):
                print(f"[MISS] {name}", flush=True)
                continue
            m = s.open(path)
            v0 = volume_mm3(m)
            b0 = [round(v, 2) for v in box_mm(m)]
            names = sketch_names(m)
            print(f"[{name}] 草图 {len(names)} 张  体积 {v0:.0f} bbox {b0}", flush=True)
            okn = bad = skip = 0
            for nm in names:
                m.ClearSelection2(True)
                f = g(m, "FeatureByName", nm)
                if f is None:
                    skip += 1
                    continue
                try:
                    f.Select2(False, 0)
                    m.EditSketch()
                except Exception as e:
                    skip += 1
                    print(f"    [skip] {nm} 进不了编辑态 {e}", flush=True)
                    continue
                try:
                    rec = fully_define_sketch(m)
                    okn += 1
                except Exception as e:
                    pinned = False
                    if not os.environ.get("NO_PIN"):
                        try:
                            pinned = pin_centerline(m)
                        except Exception:
                            pinned = False
                    if pinned:
                        try:
                            fully_define_sketch(m)
                            okn += 1
                            print(f"    [pin ] {nm} 中心线钉原点后全定义", flush=True)
                            continue
                        except Exception as e2:
                            e = e2
                    try:
                        if (not os.environ.get("NO_PIN")) and pin_first_point(m):
                            fully_define_sketch(m)
                            okn += 1
                            bad -= 1
                            print(f"    [dim ] {nm} 补原点水平尺寸后全定义", flush=True)
                            continue
                    except Exception as e3:
                        e = e3
                    bad += 1
                    print(f"    [bad ] {nm} {str(e)[:130]}", flush=True)
                finally:
                    try:
                        m.SketchManager.InsertSketch(True)
                    except Exception:
                        pass
            m.ForceRebuild3(False)
            v1 = volume_mm3(m)
            b1 = [round(v, 2) for v in box_mm(m)]
            dv = abs(v1 - v0) / max(1.0, v0)
            flag = "体积变化 %.4f%%" % (dv * 100)
            if dv > 0.002 or b0 != b1:
                flag += f"  !!! bbox {b0} -> {b1}"
            print(f"  补全 {okn} / 失败 {bad} / 跳过 {skip}  {flag}", flush=True)
            s.save(m)
            s.sw.CloseDoc(m.GetTitle)
            rep.append(dict(file=name, sketches=len(names), ok=okn, bad=bad, skip=skip,
                            v0=round(v0), v1=round(v1), b0=b0, b1=b1))
    with open(os.path.join(OUT, "草图补全记录.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)




def pin_first_point(m):
    """给轮廓最左端（y=0）与原点加一个水平尺寸，锁死沿轴线的平移自由度。"""
    sk = g(m.SketchManager, "ActiveSketch")
    pts = list(g(sk, "GetSketchPoints2") or [])
    cand = []
    for pt in pts:
        try:
            x = float(g(pt, "X")) * 1000.0
            y = float(g(pt, "Y")) * 1000.0
        except Exception:
            continue
        if abs(y) < 0.01:
            cand.append((x, pt))
    if not cand:
        return False
    x0, p0 = min(cand, key=lambda t: t[0])
    m.ClearSelection2(True)
    p0.Select2(False, 0)
    ok = False
    for nm in ("点1@原点", "Point1@Origin", "点1@Origin", "Point1@原点"):
        ok = m.Extension.SelectByID2(nm, "EXTSKETCHPOINT", 0, 0, 0, True, 6, EV(), 0)
        if ok:
            break
    if not ok:
        m.ClearSelection2(True)
        return False
    d = m.AddDimension2(x0 / 2000.0, 0.02, 0)
    m.ClearSelection2(True)
    return d is not None

if __name__ == "__main__":
    main()
