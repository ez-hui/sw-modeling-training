# -*- coding: utf-8 -*-
"""验证两种原点写法：对称件用中心矩形（对角线交点=原点）；非对称件从原点起笔+补全。"""
import os, sys
sys.path.insert(0, os.getcwd())
sys.path.insert(0, r"solidworks-automation/scripts")
from partlib import g, mm, box_mm, volume_mm3
from sw_part import sketch, sketch_line, extrude_boss
from sw_session import SolidWorksSession
from sw_sketch_quality import inspect_sketch, fully_define_sketch

OUT = os.getcwd()

def status(m):
    sk = g(m.SketchManager, "ActiveSketch")
    return inspect_sketch(sk)

with SolidWorksSession(version=None, max_documents=60) as s:
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass

    # A 对称件：中心矩形，中心=原点（SW 自动生成两条构造对角线）
    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        m.SketchManager.CreateCenterRectangle(0.0, 0.0, 0, mm(330.0), mm(190.0), 0)
        rec = status(m)
        print("A 画完:", rec["constrained_status"], "尺寸", rec["dimension_count"], "关系", rec["relation_count"])
        if rec["constrained_status"] != 3:
            fully_define_sketch(m)
        print("A 验收:", status(m)["constrained_status"])
    extrude_boss(m, sk, mm(10.0))
    print("A bbox", [round(v,1) for v in box_mm(m)])
    s.save(m, os.path.join(OUT, "_demoA_centerrect.SLDPRT"))

    # B 非对称件：从原点起笔画矩形，草图内补全再退出
    m = s.new_part()
    with sketch(m, "前视基准面") as sk:
        sm = m.SketchManager
        sm.AddToDB = True
        for a, b in (((0,0),(660,0)), ((660,0),(660,380)), ((660,380),(0,380)), ((0,380),(0,0))):
            sketch_line(m, mm(a[0]), mm(a[1]), mm(b[0]), mm(b[1]))
        sm.AddToDB = False
        print("B 画完:", status(m)["constrained_status"])
        rec = fully_define_sketch(m)
        print("B 补全:", rec["constrained_status"], "尺寸", rec["dimension_count"], "fix", rec["fix_count"])
    extrude_boss(m, sk, mm(10.0))
    print("B bbox", [round(v,1) for v in box_mm(m)])
    s.save(m, os.path.join(OUT, "_demoB_originline.SLDPRT"))
