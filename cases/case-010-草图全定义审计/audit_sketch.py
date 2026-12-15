# -*- coding: utf-8 -*-
"""逐零件审计草图：全定义率、无约束草图、首草图是否落在原点。"""
import json, os, sys
sys.path.insert(0, os.getcwd())
sys.path.insert(0, r"solidworks-automation/scripts")
from partlib import g
from sw_session import SolidWorksSession
from sw_sketch_quality import inspect_sketch

ROOT = r"out/assembly"
CHG = os.path.join(ROOT, "更改零件位")
PARTS = [
    ("箱座", os.path.join(ROOT, "箱座.SLDPRT")),
    ("箱盖", os.path.join(ROOT, "箱盖.SLDPRT")),
    ("高速轴", os.path.join(CHG, "CS-01_高速轴.SLDPRT")),
    ("中间轴", os.path.join(CHG, "CS-02_中间轴.SLDPRT")),
    ("低速轴", os.path.join(CHG, "CS-03_低速轴.SLDPRT")),
    ("大齿轮2", os.path.join(ROOT, "CS-04_大齿轮2.SLDPRT")),
    ("大齿轮4", os.path.join(ROOT, "CS-05_大齿轮4.SLDPRT")),
    ("透盖80", os.path.join(CHG, "CS-08-01_透盖φ80.SLDPRT")),
    ("透盖100", os.path.join(CHG, "CS-08-02_透盖φ100.SLDPRT")),
    ("闷盖80", os.path.join(CHG, "CS-09-01_闷盖φ80.SLDPRT")),
    ("闷盖85", os.path.join(CHG, "CS-09-02_闷盖φ85.SLDPRT")),
    ("闷盖100", os.path.join(CHG, "CS-09-03_闷盖φ100.SLDPRT")),
    ("挡油环80", os.path.join(ROOT, "CS-11-01_挡油环φ80.SLDPRT")),
    ("视孔盖", os.path.join(ROOT, "CS-12_视孔盖.SLDPRT")),
    ("油标M16", os.path.join(ROOT, "CS-14_杆式油标M16.SLDPRT")),
]

def first_sketch_origin(sk):
    """首草图是否从原点出发：有点落在原点 或 有指向原点的重合关系。"""
    pts = 0
    at_origin = False
    for p in (g(sk, "GetSketchPoints2") or []):
        pts += 1
        try:
            if abs(float(g(p, "X"))) < 1e-9 and abs(float(g(p, "Y"))) < 1e-9:
                at_origin = True
        except Exception:
            pass
    rel_origin = False
    try:
        for r in (g(g(sk, "RelationManager"), "GetRelations", 0) or []):
            if int(g(r, "GetRelationType")) in (17, 70, 74):   # coincident 类
                rel_origin = True
    except Exception:
        pass
    return {"points": pts, "point_at_origin": at_origin, "has_coincident": rel_origin}

def audit(s, path):
    for d in list(g(s.sw, "GetDocuments") or []):
        try: s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception: pass
    m = s.open(path, read_only=True)
    rows = []
    for f in (g(m.FeatureManager, "GetFeatures", False) or []):
        if str(g(f, "GetTypeName2")) not in ("ProfileFeature", "3DProfileFeature"):
            continue
        sk = g(f, "GetSpecificFeature2")
        if sk is None:
            continue
        rec = inspect_sketch(sk)
        rec["name"] = str(g(f, "Name"))
        rec["zero_constraint"] = (rec["dimension_count"] == 0 and rec["relation_count"] == 0)
        rows.append(rec)
    first = rows[0] if rows else None
    out = {
        "part": os.path.basename(path),
        "sketches": len(rows),
        "fully_defined": sum(1 for r in rows if r["constrained_status"] == 3),
        "under_defined": sum(1 for r in rows if r["constrained_status"] != 3),
        "zero_constraint": sum(1 for r in rows if r["zero_constraint"]),
        "dims_total": sum(r["dimension_count"] or 0 for r in rows),
        "first_sketch": first["name"] if first else None,
        "first_dims": first["dimension_count"] if first else None,
        "first_relations": first["relation_count"] if first else None,
        "first_origin": None,
    }
    if first is not None:
        for f in (g(m.FeatureManager, "GetFeatures", False) or []):
            if str(g(f, "Name")) == first["name"]:
                out["first_origin"] = first_sketch_origin(g(f, "GetSpecificFeature2"))
                break
    s.sw.CloseDoc(m.GetTitle)
    return out, rows

report = []
detail = {}
with SolidWorksSession(version=None, max_documents=60) as s:
    for label, path in PARTS:
        if not os.path.exists(path):
            print("MISS", label, path, flush=True)
            continue
        out, rows = audit(s, path)
        out["label"] = label
        report.append(out)
        detail[label] = [(r["name"], r["constrained_status"], r["dimension_count"], r["relation_count"]) for r in rows]
        fo = out["first_origin"] or {}
        print(f"{label:8s} 草图{out['sketches']:3d} 全定义{out['fully_defined']:3d} "
              f"零约束{out['zero_constraint']:3d} 首图{out['first_sketch']} "
              f"尺寸{out['first_dims']} 点@原点={fo.get('point_at_origin')}", flush=True)

json.dump({"summary": report, "detail": detail}, open("sketch_audit.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
T = sum(r["sketches"] for r in report)
F = sum(r["fully_defined"] for r in report)
Z = sum(r["zero_constraint"] for r in report)
print(f"\n合计：{len(report)} 件 / 草图 {T} / 全定义 {F} ({F/T*100:.0f}%) / 零约束 {Z} ({Z/T*100:.0f}%)")
