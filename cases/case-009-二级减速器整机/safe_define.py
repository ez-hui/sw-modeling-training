# -*- coding: utf-8 -*-
"""安全补全：逐件补全草图，但补全前后比对包围盒/体积，几何一变就回滚为备份版本。"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.environ.get("SW_SCRIPTS", r"solidworks-automation/scripts"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_sketch_quality import fully_define_sketch

OUT = os.environ.get("GB_OUT", r"out/assembly")
BAK = os.environ.get("GB_BAK", r"out/bak")


def sketch_names(m):
    out = []
    f = g(m, "FirstFeature")
    while f is not None:
        try:
            if str(g(f, "GetTypeName2")) == "ProfileFeature":
                out.append(str(g(f, "Name")))
        except Exception:
            pass
        f = g(f, "GetNextFeature")
    return out


def close_all(s):
    for d in list(g(s.sw, "GetDocuments") or []):
        try:
            s.sw.CloseDoc(g(d, "GetTitle"))
        except Exception:
            pass


def main():
    files = sys.argv[1:]
    rep = []
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        close_all(s)
        for name in files:
            work = None
            for cand in (os.path.join(OUT, name), os.path.join(OUT, "更改零件位", name)):
                if os.path.exists(cand):
                    work = cand
                    break
            src = os.path.join(BAK, name)
            if work is None or not os.path.exists(src):
                print(f"[SKIP] {name}", flush=True)
                continue
            close_all(s)
            shutil.copy2(src, work)
            m = s.open(work)
            v0 = volume_mm3(m)
            b0 = [round(v, 2) for v in box_mm(m)]
            names = sketch_names(m)
            ok = bad = 0
            for nm in names:
                m.ClearSelection2(True)
                f = g(m, "FeatureByName", nm)
                if f is None:
                    continue
                try:
                    f.Select2(False, 0)
                    m.EditSketch()
                    fully_define_sketch(m)
                    ok += 1
                except Exception:
                    bad += 1
                finally:
                    try:
                        m.SketchManager.InsertSketch(True)
                    except Exception:
                        pass
            m.ForceRebuild3(False)
            v1 = volume_mm3(m)
            b1 = [round(v, 2) for v in box_mm(m)]
            changed = (b0 != b1) or abs(v1 - v0) > max(1.0, v0 * 5e-4)
            if changed:
                print(f"[ROLL] {name} 几何变化 bbox {b0}->{b1} vol {v0:.0f}->{v1:.0f} 回滚", flush=True)
                close_all(s)
                shutil.copy2(src, work)
            else:
                s.save(m)
                print(f"[KEEP] {name} 草图 {len(names)} 补全{ok} 失败{bad} 几何不变", flush=True)
                close_all(s)
            rep.append(dict(file=name, sketches=len(names), ok=ok, bad=bad,
                            changed=bool(changed), b0=b0, b1=b1,
                            v0=round(v0), v1=round(v1)))
    with open(os.path.join(OUT, "草图补全记录.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
