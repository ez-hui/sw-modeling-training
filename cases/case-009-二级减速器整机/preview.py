# -*- coding: utf-8 -*-
"""出整机预览图（等轴测 + 侧视 + 俯视），并打印包围盒。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession

OUT = os.environ.get("GB_OUT", r"out/assembly")
ASM = os.path.join(OUT, "减速器总装.SLDASM")

VIEWS = [("轴测", 7), ("正视", 3), ("侧视", 1), ("俯视", 5)]


def save_png(m, path):
    bmp = path.replace(".png", ".bmp")
    try:
        g(m, "SaveBMP", bmp, 980, 660)
    except Exception as e:
        print("  SaveBMP 失败", e, flush=True)
        return
    try:
        from PIL import Image
        Image.open(bmp).save(path)
        os.remove(bmp)
    except Exception as e:
        print("  转 png 失败", e, flush=True)


with SolidWorksSession(version=None) as s:
    s.sw.Visible = True
    for d in list(g(s.sw, "GetDocuments") or []):
        try:
            s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception:
            pass
    m = s.open(ASM)
    try:
        m.ShowNamedView2("*Isometric", 7)
    except Exception:
        pass
    m.ViewZoomtofit2()
    try:
        m.ViewDisplayShaded()
    except Exception:
        pass
    print("asm 已打开", flush=True)
    for name, vid in VIEWS:
        try:
            m.ShowNamedView2("", vid)
            m.ViewZoomtofit2()
        except Exception as e:
            print("  视图失败", name, e, flush=True)
        save_png(m, os.path.join(OUT, f"预览_{name}.png"))
        print("  saved", name, flush=True)
