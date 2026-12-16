# -*- coding: utf-8 -*-
"""装配干涉审计：对 .SLDASM 运行 SolidWorks 干涉检查，按「零件对」汇总并设阈值门禁。

背景（2026-12-16 测试减速器）：箱盖按对称圆弧建，低速级大齿轮（齿轮4 r=92.5 @y=160）与箱盖内腔
干涉约 15 600 mm³，但只跑了零件级三闸门（草图/特征/几何），没跑装配干涉 → 漏检。
规则：装配体交付前必须跑本脚本；任一零件对干涉体积合计 > 阈值（默认 100 mm³）= 未完成，
必须**回改模型**（不是把干涉写成脚注/公差）后重跑；接触/配合面（轴承内圈-轴颈、键-键槽）
通常为 0 或极小；齿轮啮合需按相位 + 侧隙把齿面重叠降到阈值内。

用法：
    python tools\\assembly_audit.py "总装\\减速器总装.SLDASM"
    python tools\\assembly_audit.py a.SLDASM --threshold 100 --json 干涉.json

退出码：0 全部零件对 ≤ 阈值；1 有超阈值干涉；2 环境/参数错误。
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
    from sw_session import SolidWorksSession
    from sw_assembly import get_interference_detection
except (ImportError, RuntimeError) as _exc:
    print("[assembly_audit] 环境不满足，无法审计：%s" % _exc)
    print("[assembly_audit] 处理：python tools\\install_guide.py（必须弹窗）→ 判 L2 后重跑。")
    print("[assembly_audit] 红线：缺环境禁止自建校验替代审计、禁止交付（SKILL §-3）。")
    raise SystemExit(2)


def collect(paths):
    out = []
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isdir(p):
            out.extend(sorted(glob.glob(os.path.join(p, "*.SLDASM"))))
        elif os.path.isfile(p) and p.upper().endswith(".SLDASM"):
            out.append(p)
        else:
            raise SystemExit("路径不是 .SLDASM 或目录: %s" % p)
    if not out:
        raise SystemExit("没有找到 .SLDASM 文件")
    return out


def _comp_names(item):
    cs = item.get("components") or []
    names = []
    for c in cs:
        nm = str(c.get("name") or os.path.basename(str(c.get("path") or "")))
        names.append(nm)
    return names


def audit_asm(session, path, threshold):
    m = session.open(path, read_only=True)
    try:
        rep = get_interference_detection(m)
    finally:
        try:
            session.sw.CloseDoc(g(m, "GetTitle"))
        except Exception:
            pass
    items = rep.get("items") or []
    # SolidWorks 有时对同一零件对返回重复相同体积的条目 → 按 (零件对, 四舍五入体积) 去重
    seen = set()
    pairs = {}
    for it in items:
        names = _comp_names(it)
        if len(names) < 2:
            continue
        key_pair = tuple(sorted(names[:2]))
        vol = round(float(it.get("volume_mm3") or 0.0), 3)
        sig = (key_pair, vol)
        if sig in seen:
            continue
        seen.add(sig)
        rec = pairs.setdefault(key_pair, {"pair": list(key_pair), "volume_mm3": 0.0, "zones": 0})
        rec["volume_mm3"] += vol
        rec["zones"] += 1
    out = []
    for rec in sorted(pairs.values(), key=lambda r: -r["volume_mm3"]):
        rec["volume_mm3"] = round(rec["volume_mm3"], 1)
        rec["status"] = "FAIL" if rec["volume_mm3"] > threshold else "ok"
        out.append(rec)
    bad = [r for r in out if r["status"] == "FAIL"]
    return {
        "assembly": os.path.basename(path),
        "path": path,
        "raw_items": len(items),
        "pairs": out,
        "fail_pairs": bad,
        "status": "pass" if not bad else "fail",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="装配干涉审计（按零件对汇总，阈值门禁）")
    ap.add_argument("paths", nargs="+", help=".SLDASM 或目录")
    ap.add_argument("--threshold", type=float, default=100.0, help="零件对干涉体积告警阈值 mm³（默认 100）")
    ap.add_argument("--json", dest="json_out", default="", help="输出 JSON")
    args = ap.parse_args(argv)
    asms = collect(args.paths)
    results = []
    with SolidWorksSession(version=None, max_documents=200) as s:
        for a in asms:
            try:
                results.append(audit_asm(s, a, args.threshold))
            except Exception as exc:
                results.append({"assembly": os.path.basename(a), "status": "fail",
                                "error": repr(exc)[:300], "fail_pairs": []})
    overall = "pass" if all(r["status"] == "pass" for r in results) else "fail"
    summary = {"schema": "sw-modeling-training/assembly-audit/1", "threshold_mm3": args.threshold,
               "status": overall, "results": results}
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=1)
    for r in results:
        flag = "PASS" if r["status"] == "pass" else "FAIL"
        print("[assembly_audit] %s %s | 零件对 %d | 超阈值 %d（阈值 %.0f mm³）" % (
            flag, r["assembly"], len(r.get("pairs") or []), len(r.get("fail_pairs") or []), args.threshold))
        for p in r.get("fail_pairs") or []:
            print("    - %s ↔ %s：%s mm³（%d 区域）→ 回改模型后重审" % (
                p["pair"][0], p["pair"][1], p["volume_mm3"], p["zones"]))
        if r.get("error"):
            print("    - 错误: %s" % r["error"])
    print("[assembly_audit] 判定：%s" % overall.upper())
    return 0 if overall == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
