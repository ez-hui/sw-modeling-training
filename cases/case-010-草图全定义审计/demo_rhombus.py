# -*- coding: utf-8 -*-
import os, sys
sys.path.insert(0, os.getcwd())
sys.path.insert(0, r"solidworks-automation/scripts")
from partlib import g, mm
from sw_part import sketch, sketch_line, extrude_boss
from sw_session import SolidWorksSession
from sw_sketch_quality import inspect_sketch, fully_define_sketch

with SolidWorksSession(version=None, max_documents=60) as s:
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass
    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sm = m.SketchManager
        sm.AddToDB = True
        for a, b in (((0,-80),(120,0)), ((120,0),(0,80)), ((0,80),(-120,0)), ((-120,0),(0,-80))):
            sketch_line(m, mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1]))
        # 两条构造对角线，交点=原点
        for a, b in (((0,-80),(0,80)), ((-120,0),(120,0))):
            seg = sketch_line(m, mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1]))
            try:
                seg.ConstructionGeometry = True
            except Exception as e:
                print("construction err", repr(e)[:80])
        sm.AddToDB = False
        rec = inspect_sketch(g(sm, "ActiveSketch"))
        print("画完", rec["constrained_status"], "尺寸", rec["dimension_count"])
        if rec["constrained_status"] != 3:
            fully_define_sketch(m)
        print("补全", inspect_sketch(g(sm, "ActiveSketch"))["constrained_status"])
    extrude_boss(m, sk, mm(10.0))
    s.save(m, os.path.join(os.getcwd(), "_demoF_rhombus.SLDPRT"))
