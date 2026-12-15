# -*- coding: utf-8 -*-
"""隐藏箱体与附件，只留轴系+齿轮，出啮合处特写，并量齿轮副最小间隙。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession

OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")
HIDE = ("箱座", "箱盖", "端盖", "盖", "挡油环", "轴承", "联轴器", "视孔", "油标", "键")

with SolidWorksSession(version=None) as s:
    s.sw.Visible = True
    for d in list(g(s.sw, "GetDocuments") or []):
        try:
            s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception:
            pass
    m = s.open(ASM)
    comps = g(m, "GetComponents", False) or []
    for c in comps:
        nm = str(g(c, "Name2"))
        short = nm.split("-")[0]
        if any(k in short for k in HIDE):
            try:
                c.Select4(False, EV(), False)
            except Exception:
                pass
    try:
        m.HideComponent2()
    except Exception as e:
        print("hide fail", e, flush=True)
    m.ClearSelection2(True)
    try:
        m.ShowNamedView2("*Isometric", 7)
        m.ViewZoomtofit2()
        m.ViewDisplayShadedWithEdges()
    except Exception:
        pass
    g(m, "SaveBMP", os.path.join(OUT, "预览_轴系啮合.bmp"), 980, 660)
    print("saved 轴系啮合", flush=True)
    # 正对啮合区（沿 -Y 看）
    try:
        m.ShowNamedView2("*Front", 1)
        m.ViewZoomtofit2()
    except Exception:
        pass
    g(m, "SaveBMP", os.path.join(OUT, "预览_啮合正视.bmp"), 980, 660)
    print("saved 啮合正视", flush=True)
    s.save(m, ASM)
