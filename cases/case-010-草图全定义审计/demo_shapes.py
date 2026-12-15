# -*- coding: utf-8 -*-
"""对称图形四种：圆 / 正六边形 / 腰形槽 / 菱形，中心都与原点重合。"""
import os, sys
sys.path.insert(0, os.getcwd())
sys.path.insert(0, r"solidworks-automation/scripts")
from partlib import g, mm
from sw_part import (sketch, sketch_circle, sketch_polygon, sketch_slot,
                     sketch_line, extrude_boss)
from sw_session import SolidWorksSession
from sw_sketch_quality import inspect_sketch, fully_define_sketch

OUT = os.getcwd()

def finish(m, sk, name, path):
    rec = inspect_sketch(g(m.SketchManager, "ActiveSketch"))
    print(f"{name}: 草图状态={rec['constrained_status']} 尺寸={rec['dimension_count']}")
    extrude_boss(m, sk, mm(10.0))
    s.save(m, os.path.join(OUT, path))

with SolidWorksSession(version=None, max_documents=60) as s:
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass

    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sketch_circle(m, 0.0, 0.0, mm(60.0))
        rec = inspect_sketch(g(m.SketchManager, "ActiveSketch"))
        if rec["constrained_status"] != 3:
            fully_define_sketch(m)
    finish(m, sk, "圆", "_demoC_circle.SLDPRT")

    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sketch_polygon(m, 0.0, 0.0, mm(50.0), 6)
        if inspect_sketch(g(m.SketchManager, "ActiveSketch"))["constrained_status"] != 3:
            fully_define_sketch(m)
    finish(m, sk, "正六边形", "_demoD_hexagon.SLDPRT")

    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sketch_slot(m, mm(-60.0), 0.0, mm(60.0), 0.0, mm(15.0))
        if inspect_sketch(g(m.SketchManager, "ActiveSketch"))["constrained_status"] != 3:
            fully_define_sketch(m)
    finish(m, sk, "腰形槽", "_demoE_slot.SLDPRT")

    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sm = m.SketchManager
        sm.AddToDB = True
        for a, b in (((0,-80),(120,0)), ((120,0),(0,80)), ((0,80),(-120,0)), ((-120,0),(0,-80))):
            sketch_line(m, mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1]))
        sm.AddToDB = False
        if inspect_sketch(g(m.SketchManager, "ActiveSketch"))["constrained_status"] != 3:
            fully_define_sketch(m)
    finish(m, sk, "菱形", "_demoF_rhombus.SLDPRT")
