# -*- coding: utf-8 -*-
"""终检：打开总装 → 重建 → 干涉检查 → 出图。"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_assembly import get_interference_detection

OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")

with SolidWorksSession(version=None) as s:
    s.sw.Visible = True
    for d in list(g(s.sw, "GetDocuments") or []):
        try:
            s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception:
            pass
    m = s.open(ASM)
    m.ForceRebuild3(False)
    comps = g(m, "GetComponents", False) or []
    print("组件数", len(comps), flush=True)
    rep = get_interference_detection(m)
    items = rep.get("items") or []
    tot = sum(float(x.get("volume_mm3") or 0) for x in items)
    print(f"干涉 {len(items)} 处 / {tot:.1f} mm3", flush=True)
    items.sort(key=lambda x: -float(x.get("volume_mm3") or 0))
    for x in items[:6]:
        print("   ", round(float(x["volume_mm3"]), 1),
              [c["name"] for c in x["components"]], flush=True)
    with open(os.path.join(OUT, "干涉检查.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)
    s.save(m, ASM)
    # 出图
    try:
        m.ShowNamedView2("*Isometric", 7)
        m.ViewZoomtofit2()
        m.ViewDisplayShadedWithEdges()
    except Exception:
        pass
    for nm, vid in (("轴测", 7), ("正视", 3), ("侧视", 1), ("俯视", 5)):
        try:
            m.ShowNamedView2("", vid)
            m.ViewZoomtofit2()
        except Exception:
            pass
        p = os.path.join(OUT, f"预览_{nm}")
        g(m, "SaveBMP", p + ".bmp", 980, 660)
        print("  图", nm, flush=True)
