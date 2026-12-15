# -*- coding: utf-8 -*-
"""读取答案模型的特征树、草图实体构成、全局变量（只读，不修改任何文件）。"""
import os
import sys

SKILL_DIR = r"solidworks-automation"
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))

from sw_connect import get_com_member
from sw_session import SolidWorksSession

SEG_TYPE = {0: "line", 1: "arc", 2: "ellipse", 3: "parabola", 4: "spline",
            5: "text", 6: "circle?", 7: "bspLine"}


def dump(path):
    print("=" * 78)
    print(os.path.basename(path))
    print("=" * 78)
    with SolidWorksSession(version=None) as session:
        model = session.open(path, read_only=True, silent=True)
        # 全局变量 / 方程式
        try:
            mgr = get_com_member(model, "GetEquationMgr")
            count = int(get_com_member(mgr, "GetCount"))
            print(f"--- 方程式/全局变量 {count} 条 ---")
            for i in range(count):
                eq = get_com_member(mgr, "Equation", i)
                glob = get_com_member(mgr, "GlobalVariable", i)
                print(f"  [{i}] {eq!r}  global={glob}")
        except Exception as exc:
            print("方程式读取失败:", exc)

        # 特征树
        print("--- 特征树 ---")
        for ft in get_com_member(model.FeatureManager, "GetFeatures", False) or []:
            name = get_com_member(ft, "Name")
            tname = get_com_member(ft, "GetTypeName2")
            stype = get_com_member(ft, "GetSpecificFeature2") if tname == "ProfileFeature" else None
            extra = ""
            if stype is not None:
                try:
                    segs = get_com_member(stype, "GetSketchSegments") or []
                    kinds = {}
                    for s in segs:
                        t = int(get_com_member(s, "GetType"))
                        kinds[SEG_TYPE.get(t, f"type{t}")] = kinds.get(SEG_TYPE.get(t, f"type{t}"), 0) + 1
                    extra = f"  草图实体: {kinds}"
                except Exception as exc:
                    extra = f"  草图读取失败 {exc}"
            print(f"  {name}  <{tname}>{extra}")
        session.close(model)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        dump(p)
