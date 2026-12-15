# -*- coding: utf-8 -*-
"""端盖修正：原插入段 D4=D-12 与座孔不符（会与轴承外圈干涉），
把 φ80/85/100 止口以外的长鼻切掉，只保留 φ80/85/100×9 止口 + 1 退刀。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *        # noqa
from sw_session import SolidWorksSession

SRC = os.environ.get("GB_PARTS", r"out/parts/A")
OUT = os.path.join(os.environ.get("GB_OUT", r"out/assembly"), "更改零件位")
FILES = ["CS-08-01_透盖φ80", "CS-08-02_透盖φ100", "CS-09-01_闷盖φ80",
         "CS-09-02_闷盖φ85", "CS-09-03_闷盖φ100"]

with SolidWorksSession(version=None) as s:
    for name in FILES:
        p = os.path.join(SRC, name + ".SLDPRT")
        m = s.open(p)
        print(f"[{name}] bbox={[round(v,1) for v in box_mm(m)]}", flush=True)
        pl = ref_plane_z(m, 10.0)
        sk = rounded_rect(m, pl, -110, 110, -110, 110, 0)
        f = cut_z(m, sk, 40.0, True)
        print(f"  切长鼻 {f is not None}", flush=True)
        bx = [round(v, 1) for v in box_mm(m)]
        print(f"  => bbox={bx} 体积={volume_mm3(m):.0f}", flush=True)
        tgt = os.path.join(OUT, name + ".SLDPRT")
        ok = s.save(m, tgt)
        print(f"  保存 {ok}: {tgt}", flush=True)
        s.sw.CloseDoc(m.GetTitle)
