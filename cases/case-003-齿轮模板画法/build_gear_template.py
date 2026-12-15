# -*- coding: utf-8 -*-
"""模板（Toolbox 标准件）画法：复制 SW 标准件齿轮 → 改参数 → 开特征 → 加倒角。

铁律：**只操作副本**。`C:\\SOLIDWORKS Data\\browser\\...` 下的标准件原件只读引用，
绝不写回、不改它的方程式，否则 Toolbox 会报"找不到文件/数据缺失"。

    python build_gear_template.py [--out-dir ...]

Toolbox 主零件（spur gear_am.sldprt）的实测参数入口（字段名 → 含义；不是母版方程原文）：
    Module@HoldingSke → 模数(mm)        Num_teeth@HoldingSke → 齿数
    Ap@HoldingSke → 压力角              Width@HoldingSke → 齿宽
    Hub_dia@HoldingSke → 轮毂外径       Overall_len@HoldingSke → 总长
    Bore@HoldingSke → 孔径              Width@KeySke → 键槽宽
    Backlash@HoldingSke → 侧隙（图纸 x=0，取 0）
默认被抑制、需要打开的特征：HubNearOne（单侧轮毂）、Keyway、RootFillets。
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
import time

SKILL_DIR = r"solidworks-automation"
sys.path.insert(0, os.path.join(SKILL_DIR, "scripts"))

from sw_connect import mm, get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402

MASTER = r"C:\SOLIDWORKS Data\browser\Ansi Metric\Power Transmission\Gears\spur gear_am.sldprt"

TARGETS = {
    "Module@HoldingSke": "2",
    "Num_teeth@HoldingSke": "29",
    "Ap@HoldingSke": "20",
    "Width@HoldingSke": "15",
    "Hub_dia@HoldingSke": "42",
    "Overall_len@HoldingSke": "25",
    "Bore@HoldingSke": "25",
    "Width@KeySke": "8",
    "Backlash@HoldingSke": "0",
    # 齿数由 Show_teeth 驱动阵列实例数；总长 OAL 默认等于齿宽（无轮毂），必须改
    "Show_teeth@HoldingSke": "29",
    "OAL@HoldingSke": "25",
}
UNSUPPRESS = ("HubNearOne", "Keyway", "RootFillets")

LOG = []
T0 = time.time()


def log(step, status, **kw):
    item = {"step": step, "status": status, "t": round(time.time() - T0, 2), **kw}
    LOG.append(item)
    print(f"[{item['t']:7.2f}s] {status:5s} {step} {json.dumps(kw, ensure_ascii=False)}", flush=True)


def g(obj, name, *a):
    try:
        return get_com_member(obj, name, *a)
    except Exception:
        return None


def body_box(m):
    boxes = []
    for body in m.GetBodies2(0, False) or []:
        b = list(g(body, "GetBodyBox"))
        boxes.append([v * 1000.0 for v in b])
    if not boxes:
        return None
    return [round(min(b[i] for b in boxes), 3) for i in range(3)] + \
           [round(max(b[i + 3] for b in boxes), 3) for i in range(3)]


def volume_mm3(m):
    v = 0.0
    for body in m.GetBodies2(0, False) or []:
        props = [float(x) for x in (g(body, "GetMassProperties", 7800.0) or [])]
        v += props[3]
    return round(v * 1e9, 2)


def face_count(m):
    return sum(len(g(b, "GetFaces") or []) for b in m.GetBodies2(0, False) or [])


def set_equations(m, targets):
    mgr = g(m, "GetEquationMgr")
    done = {}
    for i in range(int(g(mgr, "GetCount") or 0)):
        eq = str(g(mgr, "Equation", i) or "")
        for name, value in targets.items():
            if f'"{name}"' in eq and "limit" not in eq.lower():
                try:
                    mgr.Delete(i)
                    mgr.Add(i, f'"{name}" = {value}')
                    done[name] = value
                except Exception as exc:
                    done[name] = f"失败 {exc}"
    return done


def set_suppression(m, names, state):
    """state=True 表示恢复（取消抑制）。"""
    out = {}
    for name in names:
        ft = g(m, "FeatureByName", name)
        if ft is None:
            out[name] = "未找到"
            continue
        try:
            # SetSuppression2(SuppressionState, Config_opt, Config_names)；1=恢复，0=本配置
            ft.SetSuppression2(1 if state else 0, 0, "")
            out[name] = "已恢复" if state else "已抑制"
        except Exception as exc:
            out[name] = f"失败 {exc}"
    return out


def select_circle_edges(m, diameter_mm, axis_pos_mm, axis=0, tol=0.3, append=False):
    """按圆半径 + 圆心在指定轴上的坐标选圆边（轴向可为 X/Y/Z）。"""
    if not append:
        m.ClearSelection2(True)
    target_r = diameter_mm / 2.0
    idx = {"x": 0, "y": 1, "z": 2}[axis]
    picked = []
    for body in m.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            for edge in g(face, "GetEdges") or []:
                try:
                    curve = g(edge, "GetCurve")
                    if curve is None or not bool(g(curve, "IsCircle")):
                        continue
                    cp = [float(v) for v in (g(curve, "CircleParams") or [])]
                    if len(cp) != 7:
                        continue
                    if abs(cp[6] * 1000 - target_r) > tol or abs(cp[idx] * 1000 - axis_pos_mm) > tol:
                        continue
                except Exception:
                    continue
                key = (round(cp[0] * 1000, 3), round(cp[1] * 1000, 3), round(cp[2] * 1000, 3))
                if key in picked:
                    continue
                picked.append(key)
                try:
                    edge.Select2(True, 0)
                except Exception:
                    pass
    return {"count": len(picked)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=r"out/case-002")
    args = ap.parse_args()
    out = os.path.join(args.out_dir, "模板.SLDPRT")
    step_file = os.path.join(args.out_dir, "模板.STEP")
    os.makedirs(args.out_dir, exist_ok=True)

    if not os.path.exists(MASTER):
        raise SystemExit(f"找不到 Toolbox 标准件: {MASTER}")
    shutil.copy2(MASTER, out)
    try:
        os.chmod(out, 0o666)                       # 去掉只读属性，否则 SaveAs 报错误码 1
    except Exception:
        pass
    log("复制标准件副本", "ok", size=os.path.getsize(out))
    result = {"part": "LJT01.01 圆柱直齿轮（模板/Toolbox 画法）", "master": MASTER, "steps": LOG}

    with SolidWorksSession(version=None) as session:
        for doc in list(g(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(g(doc, "GetTitle"))
            except Exception:
                pass
        model = session.open(out)
        log("打开副本", "ok")

        result["equations"] = set_equations(model, TARGETS)
        log("改方程式", "ok")
        result["unsuppress"] = set_suppression(model, UNSUPPRESS, True)
        log("打开轮毂/键槽/齿根圆角", "ok", **result["unsuppress"])
        model.ForceRebuild3(False)
        log("重建", "ok", bbox=body_box(model), volume=volume_mm3(model), faces=face_count(model))

        # 齿顶 C2：按答案的做法——把特征树退回到切齿之前，在 φ62 光坯上倒角，再退回来。
        # 这样倒角特征落在 ToothCut 之前，切完齿每颗齿自然继承 C2。
        from sw_part import chamfer
        fm = model.FeatureManager
        cut_ft = g(model, "FeatureByName", "ToothCut")
        ch = None
        try:
            fm.EditRollback(1, cut_ft)          # 1 = 退回到该特征之前
            model.EditRebuild3()
            box = body_box(model)
            s1 = select_circle_edges(model, 62.0, box[0], axis="x")
            s2 = select_circle_edges(model, 62.0, box[3], axis="x", append=True)
            ch = chamfer(model, mm(2.0)) if (s1["count"] + s2["count"]) else None
            log("齿顶倒角C2", "ok" if ch is not None else "warn", edges=s1["count"] + s2["count"])
        except Exception as exc:
            log("齿顶倒角C2", "warn", error=repr(exc))
        finally:
            try:
                fm.EditRollback(2, None)        # 2 = 退回到末尾
                model.EditRebuild3()
            except Exception as exc:
                log("退回末尾", "warn", error=repr(exc))
        log("退回后状态", "ok", bbox=body_box(model), faces=face_count(model))

        model.ForceRebuild3(False)
        model.ViewZoomtofit2()
        ok_save = session.save(model, out)
        ok_step = session.export(model, step_file)
        log("保存", "ok" if ok_save else "fail",
            size=os.path.getsize(out) if os.path.exists(out) else 0)
        log("导出STEP", "ok" if ok_step else "fail",
            size=os.path.getsize(step_file) if os.path.exists(step_file) else 0)

        try:
            from sw_review import save_review_previews
            prev = save_review_previews(model, os.path.join(args.out_dir, "preview_template"), basename="模板")
            log("四视图", "ok", count=len(prev or []))
        except Exception as exc:
            log("四视图", "warn", error=repr(exc))

        result["final"] = {"bbox_mm": body_box(model), "volume_mm3": volume_mm3(model),
                           "faces": face_count(model), "saved": bool(ok_save)}
        session.close(model)

    with open(os.path.join(args.out_dir, "build_template_report.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print("done ->", out)


if __name__ == "__main__":
    main()
