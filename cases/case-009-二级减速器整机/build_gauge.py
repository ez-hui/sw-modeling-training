# -*- coding: utf-8 -*-
"""杆式油标 M16（自制简化件）：六角头→凸缘→螺纹→油尺杆。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *
from sw_session import SolidWorksSession
OUT = os.environ.get("GB_OUT", r"out/assembly")
PTS = [(0, 0), (0, 13), (7, 13), (8, 11), (10, 11), (10, 8),
       (24, 8), (24, 3), (64, 3), (64, 0)]
RAD = [0, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0]
with SolidWorksSession(version=None) as s:
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass
    m = s.new_part()
    revolve_profile(m, PTS, RAD, plane="前视基准面", name="油标体", add_dims=False)
    bx = [round(v,1) for v in box_mm(m)]
    print("油标 bbox", bx, "vol", round(volume_mm3(m)), flush=True)
    s.save(m, os.path.join(OUT, "CS-14_杆式油标M16.SLDPRT"))
