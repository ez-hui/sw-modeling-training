# -*- coding: utf-8 -*-
"""草图验收闸门：扫目录里的 .SLDPRT，逐张草图读约束状态。

用途（五要则之第 5 条）：交付前证明"每张草图都全定义、第一张从原点出发"，
而不是靠肉眼看颜色。

用法：
    python tools\\sketch_audit.py "out/减速器"            # 扫目录
    python tools\\sketch_audit.py a.SLDPRT b.SLDPRT --json out.json
    python tools\\sketch_audit.py "out" --min-defined 1.0  # 阈值（默认 1.0=100%）

退出码：0 全部通过；1 有零件未通过；2 环境/参数错误。

判据（与 references/12-草图原点基准与全定义.md 一致）：
  - 全定义率 = 100%（GetConstrainedStatus == 3）
  - 零约束草图（尺寸=0 且关系=0）数量 = 0
  - 第一张草图必须有点落在原点（point_at_origin=True）
  - 固定关系（Fix）数量 = 0（Fix 是掩盖，不是设计）
  - ① 包络中心在原点的对称草图：必须有过原点构造中心线（construction_centerline）
  - ② 尺寸同一基准（datum_uniform；中心 / 角点 / 基准线；mixed=不唯一）
  - ③ 无串联尺寸链（chained_dimensions 为空）
  - ④ 剩余自由度 = 0（remaining_dof_zero；欠定义草图数 0）
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:  # noqa: E402
    from sw_bootstrap import ensure_sw_path
    ensure_sw_path()
    from sw_connect import get_com_member as g
    from sw_sketch_quality import inspect_sketch
    from sw_session import SolidWorksSession
    from sketch_guard import (
        analyze_dimensions, construction_centerline, sketch_bbox, status_label,
    )
except (ImportError, RuntimeError) as _exc:
    print("[sketch_audit] ⛔ 环境不满足，无法审计：%s" % _exc)
    print("[sketch_audit] 处理：运行 python tools\\install_guide.py（必须弹窗，不要加 --no-gui）→ 装好底座 → "
          "重跑 check_env.py 判 L2 → 再重跑本审计。")
    print("[sketch_audit] 红线：缺环境时禁止用自建校验替代审计，禁止交付已建模型（SKILL §-3 / 第 5 要则）。")
    raise SystemExit(2)


TOL = 1e-9          # 米，约 1e-6 mm
TOL_MM = 1e-6


def origin_reference(sketch):
    """草图是否与原点发生关系：点在原点 / 线过原点 / 圆(弧)心在原点。

    使用者的要求是"草图里至少有一条线与原点重合"，因此不能只查端点，
    还要查穿过原点的线（对称图形的中心、对角线交点都属这一类）。
    """
    hits = []
    for point in (g(sketch, "GetSketchPoints2") or []):
        try:
            if abs(float(g(point, "X"))) < TOL and abs(float(g(point, "Y"))) < TOL:
                hits.append("point@origin")
                break
        except Exception:
            continue

    for segment in (g(sketch, "GetSketchSegments") or []):
        try:
            a, b = g(segment, "GetStartPoint2"), g(segment, "GetEndPoint2")
            x1, y1 = float(g(a, "X")), float(g(a, "Y"))
            x2, y2 = float(g(b, "X")), float(g(b, "Y"))
        except Exception:
            continue
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        if length2 < TOL * TOL:
            # 退化（圆/弧）：查圆心
            try:
                center = g(segment, "GetCenterPoint2")
                if center is not None and abs(float(g(center, "X"))) < TOL and abs(float(g(center, "Y"))) < TOL:
                    hits.append("circle-center@origin")
                    break
            except Exception:
                pass
            continue
        # 原点到线段的距离，且投影落在段内
        cross = abs(x1 * y2 - x2 * y1) / (length2 ** 0.5)
        dot = x1 * x2 + y1 * y2
        if cross < TOL_MM and dot <= 0.0:
            hits.append("line-through-origin")
            break

    return {"hit": bool(hits), "kinds": hits}


def audit_part(session, path, close_docs=True):
    if close_docs:
        for doc in list(g(session.sw, "GetDocuments") or []):
            try:
                session.sw.CloseDoc(str(g(doc, "GetTitle")))
            except Exception:
                pass
    model = session.open(path, read_only=True)
    rows = []
    features = g(model.FeatureManager, "GetFeatures", False) or []
    for feature in features:
        if str(g(feature, "GetTypeName2")) not in ("ProfileFeature", "3DProfileFeature"):
            continue
        sketch = g(feature, "GetSpecificFeature2")
        if sketch is None:
            continue
        record = inspect_sketch(sketch)
        record["name"] = str(g(feature, "Name"))
        record["zero_constraint"] = (record["dimension_count"] == 0 and record["relation_count"] == 0)

        # ---- 2026-12-15 新增 4 项检查（待做栏 4） ----
        # ① 过原点构造中心线  ② 尺寸同一基准  ③ 串联尺寸链  ④ 剩余自由度
        ref = origin_reference(sketch)
        analysis = analyze_dimensions(sketch)
        record["origin"] = ref
        record["construction_centerline"] = construction_centerline(sketch)
        record["datum"] = analysis["datum"]
        record["chained_dimensions"] = analysis["chained"]
        record["driven_dimensions"] = analysis.get("driven_dimensions", [])
        record["duplicate_dimensions"] = analysis.get("duplicate_dimensions", [])
        st = record["constrained_status"]
        record["status_label"] = status_label(st)
        record["over_defined"] = (st == 4)
        # 自由度：只有 3=全定义→0；2=欠定义→>0；其余（过定义/无解/无效解/未求解）记 None（不是“>0”）
        record["remaining_dof"] = 0 if st == 3 else (">0" if st == 2 else None)
        record["dimension_count"] = max(record.get("dimension_count") or 0, analysis["count"])
        bbox = sketch_bbox(sketch)
        centered = bool(bbox) and abs((bbox[0] + bbox[1]) / 2.0) <= 0.01 \
            and abs((bbox[2] + bbox[3]) / 2.0) <= 0.01
        record["bbox_center_at_origin"] = centered
        # ①只对“包络中心在原点”的对称草图强制；非对称草图记 None（不适用）
        if centered:
            record["centerline_ok"] = record["construction_centerline"] or \
                ("circle-center@origin" in ref["kinds"])
        else:
            record["centerline_ok"] = None
        rows.append(record)

    first = rows[0] if rows else None
    origin_ok = None
    origin_kind = []
    if first is not None:
        for feature in features:
            if str(g(feature, "Name")) == first["name"]:
                ref = origin_reference(g(feature, "GetSpecificFeature2"))
                origin_ok = ref["hit"]
                origin_kind = ref["kinds"]
                break

    total = len(rows)
    defined = sum(1 for r in rows if r["constrained_status"] == 3)
    zero = sum(1 for r in rows if r["zero_constraint"])
    fixes = sum(r["fix_count"] or 0 for r in rows)
    datum_issues = [r["name"] for r in rows if r["datum"]["uniform"] is False]
    chained = [dict(sketch=r["name"], **c) for r in rows for c in r["chained_dimensions"]]
    centerline_missing = [r["name"] for r in rows if r["centerline_ok"] is False]
    under_defined = [r["name"] for r in rows if r["constrained_status"] == 2]
    over_defined = [r["name"] for r in rows if r["constrained_status"] == 4]
    other_status = [r["name"] for r in rows
                    if r["constrained_status"] not in (2, 3, 4)]
    driven_dims = [dict(sketch=r["name"], dims=r.get("driven_dimensions", []))
                   for r in rows if r.get("driven_dimensions")]
    dup_dims = [dict(sketch=r["name"], **c) for r in rows for c in r.get("duplicate_dimensions", [])]
    result = {
        "part": os.path.basename(path),
        "sketches": total,
        "fully_defined": defined,
        "defined_ratio": round(defined / total, 4) if total else 0.0,
        "zero_constraint": zero,
        "fix_count": fixes,
        "first_sketch": first["name"] if first else None,
        "first_sketch_from_origin": origin_ok,
        "origin_reference": origin_kind,
        "datum_uniform": not datum_issues,
        "datum_issues": datum_issues,
        "chained_dimensions": chained,
        "construction_centerline_sketches": sum(1 for r in rows if r["construction_centerline"]),
        "centerline_missing": centerline_missing,
        "remaining_dof_zero": not under_defined and not over_defined and not other_status,
        "remaining_dof_nonzero": under_defined,
        "under_defined": under_defined,
        "over_defined": over_defined,
        "other_status": other_status,
        "status_labels": {r["name"]: r.get("status_label") for r in rows
                          if r["constrained_status"] != 3},
        "driven_dimensions": driven_dims,
        "duplicate_dimensions": dup_dims,
        "dimension_clean": not driven_dims and not dup_dims,
        "details": [{k: r.get(k) for k in
                     ("name", "constrained_status", "status_label", "over_defined",
                      "dimension_count", "relation_count",
                      "fix_count", "zero_constraint", "remaining_dof", "datum",
                      "chained_dimensions", "driven_dimensions", "duplicate_dimensions",
                      "construction_centerline", "centerline_ok")}
                    for r in rows],
    }
    session.sw.CloseDoc(model.GetTitle)
    return result


def verdict(result, min_defined):
    problems = []
    if not result["sketches"]:
        problems.append("无草图")
    if result.get("over_defined"):
        problems.append("过定义/约束冲突 %d 张: %s（删掉冲突或多余的约束/尺寸，不要用 Fix 掩盖）" % (
            len(result["over_defined"]), ", ".join(result["over_defined"][:5])))
    if result.get("other_status"):
        detail = ", ".join("%s=%s" % (n, result.get("status_labels", {}).get(n, "?"))
                           for n in result["other_status"][:4])
        problems.append("草图状态异常（无解/无效解/自动求解关闭）%d 张: %s" % (
            len(result["other_status"]), detail))
    if result["defined_ratio"] < min_defined:
        problems.append(f"全定义率 {result['defined_ratio']:.0%} < {min_defined:.0%}")
    if result["zero_constraint"]:
        problems.append(f"零约束草图 {result['zero_constraint']} 张")
    if result["first_sketch_from_origin"] is False:
        problems.append("首草图不含原点")
    if result["fix_count"]:
        problems.append(f"固定关系 {result['fix_count']} 处（应用尺寸代替 Fix）")
    if result.get("datum_issues"):
        problems.append("尺寸基准不唯一（%d 张）: %s" % (
            len(result["datum_issues"]), ", ".join(result["datum_issues"][:5])))
    if result.get("chained_dimensions"):
        first = result["chained_dimensions"][0]
        problems.append("串联尺寸链 %d 处（例：%s @(%g,%g): %s）" % (
            len(result["chained_dimensions"]), first["sketch"],
            first["at_mm"][0], first["at_mm"][1], "+".join(first["dims"])))
    if result.get("centerline_missing"):
        problems.append("对称草图缺过原点构造中心线: %s" % ", ".join(result["centerline_missing"][:5]))
    if result.get("driven_dimensions"):
        detail = "; ".join("%s:%s" % (d["sketch"], ",".join(d["dims"][:4]))
                           for d in result["driven_dimensions"][:4])
        problems.append("从动/多余尺寸 %d 张（尺寸重复，SW 自动转从动）: %s —— 删掉多余尺寸，只留驱动尺寸"
                        % (len(result["driven_dimensions"]), detail))
    if result.get("duplicate_dimensions"):
        d0 = result["duplicate_dimensions"][0]
        at = d0.get("anchors") or [[0, 0]]
        problems.append("重复标注 %d 处（例：%s %s @(%g,%g)）——同一对图元只标一个驱动尺寸" % (
            len(result["duplicate_dimensions"]), d0["sketch"], "+".join(d0["dims"]),
            at[0][0], at[0][1]))
    if result.get("remaining_dof_nonzero") and result["defined_ratio"] >= min_defined:
        problems.append("剩余自由度>0（欠定义）草图 %d 张" % len(result["remaining_dof_nonzero"]))
    result["problems"] = problems
    result["status"] = "pass" if not problems else "fail"
    return result


def collect(targets):
    paths = []
    for target in targets:
        if os.path.isdir(target):
            paths.extend(sorted(glob.glob(os.path.join(target, "**", "*.SLDPRT"), recursive=True)))
        elif os.path.isfile(target):
            paths.append(target)
        else:
            raise SystemExit(f"路径不存在: {target}")
    return list(dict.fromkeys(paths))


def main(argv=None):
    parser = argparse.ArgumentParser(description="SolidWorks 草图全定义审计")
    parser.add_argument("paths", nargs="+", help="目录或 .SLDPRT 文件")
    parser.add_argument("--json", dest="json_out", default="", help="结果写入 JSON")
    parser.add_argument("--min-defined", type=float, default=1.0, help="全定义率阈值，默认 1.0")
    parser.add_argument("--keep-open", action="store_true", help="不关闭 SolidWorks 里已打开的文档")
    args = parser.parse_args(argv)

    paths = collect(args.paths)
    if not paths:
        print("没有找到 .SLDPRT")
        return 2

    results = []
    with SolidWorksSession(version=None, max_documents=200) as session:
        for path in paths:
            try:
                result = audit_part(session, path, close_docs=not args.keep_open)
            except Exception as error:  # 单件失败不终止整批
                results.append({"part": os.path.basename(path), "status": "error", "error": str(error)})
                print(f"ERROR {os.path.basename(path)}: {error}")
                continue
            results.append(verdict(result, args.min_defined))
            flag = "OK  " if results[-1]["status"] == "pass" else "FAIL"
            print(f"{flag} {result['part']:28s} 草图{result['sketches']:3d} "
                  f"全定义{result['fully_defined']:3d} 零约束{result['zero_constraint']:3d} "
                  f"首图原点={result['first_sketch_from_origin']} "
                  f"基准唯一={result['datum_uniform']} 尺寸链={len(result['chained_dimensions'])} "
                  f"自由度0={result['remaining_dof_zero']} 过定义={len(result['over_defined'])} "
                  f"多余尺寸={sum(len(x['dims']) for x in result.get('driven_dimensions', []))}")

    total_sketch = sum(r.get("sketches", 0) for r in results)
    total_defined = sum(r.get("fully_defined", 0) for r in results)
    failed = [r for r in results if r.get("status") != "pass"]
    summary = {
        "parts": len(results),
        "sketches": total_sketch,
        "fully_defined": total_defined,
        "defined_ratio": round(total_defined / total_sketch, 4) if total_sketch else 0.0,
        "failed_parts": [r["part"] for r in failed],
        "status": "pass" if not failed else "fail",
    }
    print(f"\n合计 {summary['parts']} 件 / 草图 {summary['sketches']} / "
          f"全定义 {summary['fully_defined']} ({summary['defined_ratio']:.0%}) / "
          f"不合格 {len(failed)} 件")
    for item in failed:
        print(f"  - {item['part']}: {'; '.join(item.get('problems') or [item.get('error', '')])}")

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump({"summary": summary, "parts": results}, handle, ensure_ascii=False, indent=1)
        print(f"结果已写入 {args.json_out}")

    return 0 if summary["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
