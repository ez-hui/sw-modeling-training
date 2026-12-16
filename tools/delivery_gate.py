# -*- coding: utf-8 -*-
"""交付门禁：串联 sketch_audit + feature_audit + geometry_audit，三者退出码 0 才允许宣布交付。

用途（SKILL 第 5 要则 / references/17 箱体固化清单）：
    交付前不允许只口头说「审计过了」或只用自建校验替代。用本脚本一次跑完：

    python tools\\delivery_gate.py "模型\\箱体" --json 交付门禁.json
    python tools\\delivery_gate.py a.SLDPRT b.SLDPRT

行为：
  1) 收集路径中的 .SLDPRT（目录取一级 *.SLDPRT）；
  2) 跑 sketch_audit.py（全部零件）→ 必须 status=pass / 退出码 0；
  3) 跑 feature_audit.py（全部零件）→ 必须 status=pass / 退出码 0（MidPlane 切除=0、双向贯穿=0、
     非 Blind 占比≤50%、单实体、草图全定义）；
  4) 对每个零件找旁挂 <零件>.audit.json（功能体检规格），逐个跑 geometry_audit.py；
     缺 .audit.json 直接判 FAIL（避免"只查草图约束、不查最终几何"的漏检）；
  5) 汇总写 交付门禁.json，打印 PASS/FAIL 与失败项；
  6) 退出码：0 全过，1 有失败，2 环境/参数错误。

本脚本不建模、不改模型；只读审计。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def _run(cmd, timeout=600):
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, (proc.stdout or ""), (proc.stderr or "")


def collect_parts(paths):
    files = []
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isdir(p):
            files.extend(sorted(x for x in glob.glob(os.path.join(p, "*.SLDPRT"))
                                if not os.path.basename(x).startswith("~$")))
        elif os.path.isfile(p) and p.upper().endswith(".SLDPRT"):
            files.append(p)
        else:
            raise SystemExit("路径不是 .SLDPRT 或目录: %s" % p)
    # 去重保序
    seen = set()
    out = []
    for f in files:
        k = os.path.normcase(f)
        if k not in seen:
            seen.add(k)
            out.append(f)
    if not out:
        raise SystemExit("没有找到 .SLDPRT 文件")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="交付门禁 = sketch_audit + feature_audit + geometry_audit（全过才 PASS）")
    ap.add_argument("paths", nargs="+", help=".SLDPRT 文件或目录（目录取一级 *.SLDPRT）")
    ap.add_argument("--json", dest="json_out", default="交付门禁.json", help="汇总 JSON 输出（默认 交付门禁.json）")
    ap.add_argument("--allow-no-spec", action="store_true",
                    help="测试用：允许缺 <零件>.audit.json（仍算失败风险，不建议正式使用）")
    ap.add_argument("--asm", nargs="*", default=None,
                    help="整机交付：.SLDASM 文件或目录，追加装配干涉闸门（assembly_audit，阈值 100 mm³）")
    ap.add_argument("--mechanics", default=None,
                    help="传动整机交付：设计参数_力学.json，追加力学可靠性闸门（mechanics_audit）")
    ap.add_argument("--interference-threshold", type=float, default=100.0,
                    help="装配干涉阈值 mm³（默认 100）")
    args = ap.parse_args(argv)

    parts = collect_parts(args.paths)
    result = {
        "schema": "sw-modeling-training/delivery-gate/1",
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "parts": parts,
        "sketch_audit": None,
        "feature_audit": None,
        "geometry_audit": [],
        "assembly_audit": None,
        "mechanics_audit": None,
        "problems": [],
        "status": "fail",
    }

    # 1) sketch_audit
    sketch_json = os.path.join(tempfile.gettempdir(), "delivery_gate_sketch.json")
    if os.path.exists(sketch_json):
        os.remove(sketch_json)
    code, out, err = _run([PY, os.path.join(HERE, "sketch_audit.py")] + parts + ["--json", sketch_json])
    sa = {"exit_code": code, "stdout_tail": out.strip().splitlines()[-8:]}
    if os.path.isfile(sketch_json):
        try:
            d = json.load(open(sketch_json, encoding="utf-8"))
            sa["summary"] = d.get("summary")
        except Exception as exc:
            sa["parse_error"] = str(exc)
    else:
        sa["error"] = (err or out).strip()[:500]
    result["sketch_audit"] = sa
    if code != 0:
        result["problems"].append("sketch_audit 退出码 %d（见 sketch_audit）" % code)
    elif not (sa.get("summary") or {}).get("status") == "pass":
        result["problems"].append("sketch_audit 未返回 pass")

    # 1b) feature_audit（终止类型滥用 / MidPlane 切除 / 双向贯穿 / 实体数 / 草图全定义）
    feat_json = os.path.join(tempfile.gettempdir(), "delivery_gate_feature.json")
    if os.path.exists(feat_json):
        os.remove(feat_json)
    code, out, err = _run([PY, os.path.join(HERE, "feature_audit.py")] + parts + ["--json", feat_json], timeout=1200)
    fa = {"exit_code": code, "stdout_tail": out.strip().splitlines()[-12:]}
    if os.path.isfile(feat_json):
        try:
            d = json.load(open(feat_json, encoding="utf-8"))
            fa["summary"] = {"status": d.get("status"), "pass": d.get("pass"),
                             "fail": d.get("fail"), "parts": d.get("parts")}
            fa["failed_parts"] = [
                {"part": r.get("part"), "problems": r.get("problems") or []}
                for r in (d.get("results") or []) if r.get("status") != "pass"
            ]
        except Exception as exc:
            fa["parse_error"] = str(exc)
    else:
        fa["error"] = (err or out).strip()[:500]
    result["feature_audit"] = fa
    if code != 0:
        result["problems"].append("feature_audit 退出码 %d（特征选型/实体数/草图全定义未过）" % code)
    elif not (fa.get("summary") or {}).get("status") == "pass":
        result["problems"].append("feature_audit 未返回 pass")
    for fp in (fa.get("failed_parts") or []):
        for pr in fp.get("problems") or []:
            result["problems"].append("feature_audit[%s]: %s" % (fp.get("part"), pr))

    # 2) geometry_audit（逐件；缺规格直接判失败）
    for f in parts:
        stem = os.path.splitext(f)[0]
        spec = stem + ".audit.json"
        rec = {"part": f, "spec": spec if os.path.isfile(spec) else None}
        if not os.path.isfile(spec):
            rec["status"] = "fail"
            rec["problems"] = ["缺旁挂体检规格 %s.audit.json（按 references/15 写 air_cylinders/air_boxes/solid_points/expect）" % os.path.basename(stem)]
            if args.allow_no_spec:
                rec["note"] = "--allow-no-spec：仅测试放行（正式交付仍视为缺陷）"
            result["geometry_audit"].append(rec)
            result["problems"].append("缺体检规格: %s" % os.path.basename(f))
            continue
        gjson = os.path.join(tempfile.gettempdir(), "delivery_gate_geo_%d.json" % len(result["geometry_audit"]))
        if os.path.exists(gjson):
            os.remove(gjson)
        code, out, err = _run([PY, os.path.join(HERE, "geometry_audit.py"), f, "--spec", spec, "--json", gjson])
        rec["exit_code"] = code
        rec["stdout_tail"] = out.strip().splitlines()[-4:]
        if os.path.isfile(gjson):
            try:
                d = json.load(open(gjson, encoding="utf-8"))
                r0 = (d.get("results") or [{}])[0]
                rec["status"] = r0.get("status")
                rec["problems"] = r0.get("problems") or []
                rec["faces"] = r0.get("faces")
                rec["volume_mm3"] = r0.get("volume_mm3")
                rec["bbox_mm"] = r0.get("bbox_mm")
            except Exception as exc:
                rec["parse_error"] = str(exc)
        else:
            rec["status"] = "fail"
            rec["problems"] = [(err or out).strip()[:500]]
        if code != 0 or rec.get("status") != "pass":
            result["problems"].append("geometry_audit 失败: %s" % os.path.basename(f))
        result["geometry_audit"].append(rec)

    # 3) assembly_audit（整机：装配干涉闸门；任一零件对 > 阈值 = FAIL，必须回改模型）
    if args.asm:
        asm_json = os.path.join(tempfile.gettempdir(), "delivery_gate_asm.json")
        if os.path.exists(asm_json):
            os.remove(asm_json)
        code, out, err = _run([PY, os.path.join(HERE, "assembly_audit.py")] + list(args.asm)
                              + ["--threshold", str(args.interference_threshold), "--json", asm_json], timeout=1200)
        aa = {"exit_code": code, "stdout_tail": out.strip().splitlines()[-10:]}
        if os.path.isfile(asm_json):
            try:
                d = json.load(open(asm_json, encoding="utf-8"))
                aa["status"] = d.get("status")
                aa["results"] = d.get("results") or []
                aa["fail_pairs"] = [p for r in (d.get("results") or []) for p in (r.get("fail_pairs") or [])]
            except Exception as exc:
                aa["parse_error"] = str(exc)
        else:
            aa["error"] = (err or out).strip()[:500]
        result["assembly_audit"] = aa
        if code != 0:
            result["problems"].append("assembly_audit 退出码 %d（装配干涉超阈值：必须回改模型，不得脚注交付）" % code)
        for fp in (aa.get("fail_pairs") or []):
            result["problems"].append("干涉 %s = %s mm³ > 阈值（回改模型）" % (" ↔ ".join(fp.get("pair") or []), fp.get("volume_mm3")))

    # 4) mechanics_audit（传动整机：力学可靠性闸门；任一 FAIL = 参数/结构回改后重跑）
    if args.mechanics:
        mech_json = os.path.join(tempfile.gettempdir(), "delivery_gate_mech.json")
        if os.path.exists(mech_json):
            os.remove(mech_json)
        code, out, err = _run([PY, os.path.join(HERE, "mechanics_audit.py"), args.mechanics, "--json", mech_json], timeout=600)
        ma = {"exit_code": code, "stdout_tail": out.strip().splitlines()[-8:]}
        if os.path.isfile(mech_json):
            try:
                d = json.load(open(mech_json, encoding="utf-8"))
                ma["status"] = d.get("status")
                ma["summary"] = d.get("summary")
                ma["failed_items"] = [it for it in (d.get("items") or []) if it.get("status") != "PASS"]
            except Exception as exc:
                ma["parse_error"] = str(exc)
        else:
            ma["error"] = (err or out).strip()[:500]
        result["mechanics_audit"] = ma
        if code != 0:
            result["problems"].append("mechanics_audit 退出码 %d（力学可靠性未过：回改尺寸/参数）" % code)
        for it in (ma.get("failed_items") or []):
            result["problems"].append("力学 %s = %s %s（限 %s）" % (it.get("item"), it.get("value"), it.get("unit"), it.get("limit")))

    result["status"] = "pass" if not result["problems"] else "fail"
    with open(args.json_out, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)

    extra = ""
    if result.get("assembly_audit") is not None:
        extra += "；assembly_audit=%s" % ("PASS" if result["assembly_audit"].get("exit_code") == 0 else "FAIL")
    if result.get("mechanics_audit") is not None:
        extra += "；mechanics_audit=%s" % ("PASS" if result["mechanics_audit"].get("exit_code") == 0 else "FAIL")
    print("[delivery_gate] 零件 %d 件；sketch_audit=%s；feature_audit=%s；geometry_audit=%d/%d pass%s" % (
        len(parts), "PASS" if result["sketch_audit"]["exit_code"] == 0 else "FAIL",
        "PASS" if (result["feature_audit"] or {}).get("exit_code") == 0 else "FAIL",
        sum(1 for r in result["geometry_audit"] if r.get("status") == "pass"), len(parts), extra))
    for p in result["problems"]:
        print("  - %s" % p)
    print("[delivery_gate] 判定：%s（%s）" % (result["status"].upper(), args.json_out))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
