# -*- coding: utf-8 -*-
"""case-011 对照案例：对称件（中心线过原点、从原点起笔、尺寸对中心）。

正例 A：CreateCenterRectangle 画 200×100，中心=原点 → 构造对角线过原点、尺寸对称 → guard OK
反例 B：同尺寸矩形整体偏移到 (40,30)~(240,130) → 与原点无关系、基准不唯一、含串联链 → guard 拒
反例 C：对称矩形 (-100,-50)~(100,50) 但没画过原点中心线 → 缺构造中心线 → guard 拒

运行（SolidWorks 开着）：
    python demo.py
产物：_sym_ok.SLDPRT / _sym_bad_offset.SLDPRT / _sym_bad_nocenter.SLDPRT（同目录）
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from sw_bootstrap import ensure_sw_path  # noqa: E402
ensure_sw_path()

from sw_connect import get_com_member as g  # noqa: E402


def mm(v):
    return float(v) / 1000.0          # 毫米 → 米
from sw_part import sketch, extrude_boss  # noqa: E402
from sw_connect import create_empty_dispatch_variant as EV  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_sketch_quality import inspect_sketch, fully_define_sketch  # noqa: E402
from sketch_guard import (  # noqa: E402
    require_defined, check_sketch, analyze_dimensions, construction_centerline,
)


def ensure_defined(m):
    rec = inspect_sketch(g(m.SketchManager, "ActiveSketch"))
    if rec["constrained_status"] != 3:
        fully_define_sketch(m)


def report(m, label, symmetric):
    sk = g(m.SketchManager, "ActiveSketch")
    an = analyze_dimensions(sk)
    rec = check_sketch(sk, symmetric=symmetric)
    print("[%s]" % label)
    print("  datum=%s(%s)  串联链=%d  构造中心线=%s  全定义=%s" % (
        an["datum"]["kind"], an["datum"]["label"], len(an["chained"]),
        construction_centerline(sk), rec["status"] == 3))
    for d in an["dimensions"]:
        print("    %s %s %s" % (d["name"], [(round(x, 1), round(y, 1)) for x, y in d["anchors"]],
                                d["orientation"] + ("·对中心" if d["centered"] else "")))
    for p in rec["problems"]:
        print("    ✗", p)
    return rec


def main():
    with SolidWorksSession(version=None, max_documents=40) as s:
        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(str(g(doc, "GetTitle")))
            except Exception:
                pass

        # ---------- 正例 A：中心矩形，中心=原点 ----------
        m = s.new_part()
        with sketch(m, "前视基准面") as sk:
            m.SketchManager.CreateCenterRectangle(0.0, 0.0, 0.0, mm(100.0), mm(50.0), 0.0)
            ensure_defined(m)
            rec = report(m, "A 对称正例 中心矩形 200×100", True)
            require_defined(m, symmetric=True, label="A 对称中心矩形")
        extrude_boss(m, sk, mm(10.0))
        s.save(m, os.path.join(HERE, "_sym_ok.SLDPRT"))

        # ---------- 反例 B：矩形偏到一边 ----------
        m = s.new_part()
        with sketch(m, "前视基准面") as sk:
            m.SketchManager.CreateCornerRectangle(mm(40.0), mm(30.0), 0.0,
                                                  mm(240.0), mm(130.0), 0.0)
            ensure_defined(m)
            report(m, "B 反例 偏移矩形 (40,30)~(240,130)", True)
            require_defined(m, symmetric=True, label="B 偏移矩形", raise_on_fail=False)
        s.save(m, os.path.join(HERE, "_sym_bad_offset.SLDPRT"))

        # ---------- 反例 C：对称矩形但没有过原点中心线 ----------
        m = s.new_part()
        with sketch(m, "前视基准面") as sk:
            m.SketchManager.CreateCornerRectangle(mm(-100.0), mm(-50.0), 0.0,
                                                  mm(100.0), mm(50.0), 0.0)
            ensure_defined(m)
            report(m, "C 反例 对称矩形但无中心线 (-100,-50)~(100,50)", True)
            require_defined(m, symmetric=True, label="C 对称无中心线", raise_on_fail=False)
        s.save(m, os.path.join(HERE, "_sym_bad_nocenter.SLDPRT"))

        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(str(g(doc, "GetTitle")))
            except Exception:
                pass
    print("done")


if __name__ == "__main__":
    main()
