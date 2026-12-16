# -*- coding: utf-8 -*-
"""特征选型审计：查「拉伸/切除终止类型滥用 + 非单实体 + 草图未全定义」。

背景（2026-12-16 外部坏例 rebuild_v2_减速器总装_完整.zip）：
  - 01_箱座 16 草图全定义 0%、尺寸 0 个、2 个实体；15 个拉伸里 11 个「两侧对称 MidPlane」+ 4 个「双向完全贯穿」；
  - 02_箱盖 11 草图 0%、2 个实体；切除-拉伸2 用「两侧对称 300mm」把盖切出大洞；
  - 三根轴 8/7/9 草图里各只有 2 张全定义（只有键槽草图有尺寸），轴段草图全是 0 尺寸。
  这些用旧审计（草图全定义 + 几何体检）能查一部分，但查不到「整件滥用 MidPlane / 双向贯穿」这种特征选型问题。

硬规则（SKILL 第 8 要则，2026-12-16 重写）：
  1) 默认给定深度 Blind；贴合壁/曲面/止口才用 UpToBody / UpToSurface；
  2) 对称件：做一边（Blind）再镜像；**禁止用 MidPlane（两侧对称）做切除**；
  3) MidPlane 凸台只允许个别「以基准面/剖分面对称的立筋/凸台」，整件不得全是 MidPlane；
  4) 禁止「双向完全贯穿 ThroughAll + ThroughAll」当默认（通孔用单侧 ThroughAll，油路孔用 ThroughNext）；
  5) 非 Blind 拉伸特征占比 > 50%（拉伸特征 ≥ 4 个时）= 选型异常；
  6) 每个零件必须是单实体、草图 100% 全定义、无 0 尺寸草图。

用法：
    python tools\\feature_audit.py "模型\\箱体"                # 目录取一级 *.SLDPRT
    python tools\\feature_audit.py a.SLDPRT b.SLDPRT --json feat.json

退出码：0 全过；1 有零件不合规；2 环境/参数错误。
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:  # noqa: E402
    from sw_bootstrap import ensure_sw_path
    ensure_sw_path()
    from sw_connect import get_com_member as g
    from sw_sketch_quality import inspect_sketch
    from sw_session import SolidWorksSession
except (ImportError, RuntimeError) as _exc:
    print("[feature_audit] ⛔ 环境不满足，无法审计：%s" % _exc)
    print("[feature_audit] 处理：运行 python tools\\install_guide.py（必须弹窗，不要加 --no-gui）→ 装好底座 → "
          "重跑 check_env.py 判 L2 → 再重跑本审计。")
    print("[feature_audit] 红线：缺环境时禁止用自建校验替代审计，禁止交付已建模型（SKILL §-3 / 第 5 要则）。")
    raise SystemExit(2)

END_NAMES = {
    0: "Blind(给定深度)", 1: "ThroughAll(完全贯穿)", 2: "ThroughNext(到下一面)",
    3: "UpToVertex", 4: "UpToSurface(到面)", 5: "OffsetFromSurface(离面偏移)",
    6: "MidPlane(两侧对称)", 7: "UpToBody(到实体)", 8: "UpToVertex?",
    9: "ThroughAllBoth?", 10: "UpToSelection", 11: "UpToNext(到下一面)",
}


def _end_name(code):
    try:
        return END_NAMES.get(int(code), str(code))
    except Exception:
        return str(code)


def _is_cut(name, type_name):
    """区分切除/凸台：中文界面名 切除-拉伸N / 凸台-拉伸N；英文 Cut-Extrude / Boss-Extrude。"""
    s = "%s %s" % (name or "", type_name or "")
    if "切除" in s or "Cut" in s or "cut" in s:
        return True
    return False


def _read_extrude(feat):
    """读取拉伸特征定义：返回 dict 或 None（非拉伸特征）。"""
    try:
        fd = g(feat, "GetDefinition")
    except Exception:
        return None
    if fd is None or not hasattr(fd, "GetEndCondition"):
        return None
    try:
        e1 = int(fd.GetEndCondition(True))
        d1 = float(fd.GetDepth(True) or 0.0) * 1000.0
    except Exception:
        return None
    try:
        e2 = int(fd.GetEndCondition(False))
        d2 = float(fd.GetDepth(False) or 0.0) * 1000.0
    except Exception:
        e2, d2 = 0, 0.0
    return {"e1": e1, "d1": round(d1, 2), "e2": e2, "d2": round(d2, 2)}


def audit_doc(m, path):
    name = os.path.basename(path)
    rec = {
        "part": name, "path": path, "status": "pass",
        "sketches": 0, "fully_defined": 0, "zero_dim_sketches": 0,
        "extrudes": 0, "blind": 0, "non_blind_ratio": 0.0,
        "midplane_bosses": [], "midplane_cuts": [], "through_all_both": [],
        "through_all": [], "through_next": [], "up_to_body": [], "up_to_surface": [],
        "patterns": [], "bodies": None, "problems": [],
    }
    try:
        feats = g(m.FeatureManager, "GetFeatures", False) or []
    except Exception as exc:
        rec["problems"].append("读取特征树失败: %s" % str(exc)[:120])
        rec["status"] = "fail"
        return rec

    non_blind = 0
    for f in feats:
        try:
            tn = str(g(f, "GetTypeName2") or "")
            nm = str(g(f, "Name") or "")
        except Exception:
            continue
        if tn in ("ProfileFeature", "3DProfileFeature"):
            rec["sketches"] += 1
            try:
                sk = g(f, "GetSpecificFeature2")
                info = inspect_sketch(sk)
                st = info.get("constrained_status")
                dims = info.get("dimension_count") or 0
                if st == 3:
                    rec["fully_defined"] += 1
                if dims == 0:
                    rec["zero_dim_sketches"] += 1
            except Exception as exc:
                rec["problems"].append("草图 %s 读取失败: %s" % (nm, str(exc)[:80]))
            continue

        # 镜像/阵列类：只统计并展示
        if any(k in tn for k in ("Mirror", "Pattern", "Array")) or any(k in nm for k in ("镜像", "阵列")):
            rec["patterns"].append({"name": nm, "type": tn})

        ex = _read_extrude(f)
        if not ex:
            continue
        rec["extrudes"] += 1
        cut = _is_cut(nm, tn)
        e1, e2, d1, d2 = ex["e1"], ex["e2"], ex["d1"], ex["d2"]
        if e1 == 0:
            rec["blind"] += 1
        else:
            non_blind += 1
            if e1 == 6 or e2 == 6:
                item = {"name": nm, "type": "cut" if cut else "boss", "e1": _end_name(e1),
                        "d1_mm": d1, "e2": _end_name(e2), "d2_mm": d2}
                (rec["midplane_cuts"] if cut else rec["midplane_bosses"]).append(item)
            if e1 in (1, 2) and e2 in (1, 2):
                # 双向贯穿 / 双向到下一面（例：T1=1,T2=1 两侧完全贯穿）——当默认用会误切
                rec["through_all_both"].append({"name": nm, "cut": cut, "e1": _end_name(e1), "e2": _end_name(e2)})
            elif e1 == 2:
                rec["through_next"].append({"name": nm, "cut": cut})
            elif e1 == 1:
                rec["through_all"].append({"name": nm, "cut": cut})
            if e1 == 7 or e2 == 7:
                rec["up_to_body"].append({"name": nm, "cut": cut})
            if e1 == 4 or e2 == 4:
                rec["up_to_surface"].append({"name": nm, "cut": cut})

    rec["non_blind_ratio"] = round(non_blind / rec["extrudes"], 3) if rec["extrudes"] else 0.0

    try:
        bodies = m.GetBodies2(0, False) or []
        rec["bodies"] = len(bodies)
    except Exception as exc:
        rec["problems"].append("读取实体数失败: %s" % str(exc)[:80])

    # ---- 判据 ----
    p = rec["problems"]
    if rec["sketches"] > 0 and rec["fully_defined"] < rec["sketches"]:
        p.append("草图未全定义 %d/%d（缺 %d）" % (rec["fully_defined"], rec["sketches"],
                                            rec["sketches"] - rec["fully_defined"]))
    if rec["zero_dim_sketches"] > 0:
        p.append("0 尺寸草图 %d 张（只用几何关系不算定义）" % rec["zero_dim_sketches"])
    if rec["bodies"] is not None and rec["bodies"] != 1:
        p.append("实体数=%s（应为 1 个实体；多实体检查合并/多余体）" % rec["bodies"])
    if rec["midplane_cuts"]:
        p.append("MidPlane(两侧对称) 切除 %d 处（禁止：应单侧 Blind/ThroughNext + 镜像）：%s"
                 % (len(rec["midplane_cuts"]), ", ".join(x["name"] for x in rec["midplane_cuts"])))
    if rec["through_all_both"]:
        p.append("双向完全贯穿 %d 处（禁止当默认；通孔用单侧 ThroughAll，油路孔用 ThroughNext）：%s"
                 % (len(rec["through_all_both"]), ", ".join(x["name"] for x in rec["through_all_both"])))
    if len(rec["midplane_bosses"]) > 2:
        p.append("MidPlane 凸台 %d 处（仅个别对称中心凸台/立筋可用；对称件应一侧 Blind + 镜像）"
                 % len(rec["midplane_bosses"]))
    if rec["extrudes"] >= 4 and rec["non_blind_ratio"] > 0.5:
        p.append("非 Blind 拉伸占比 %.0f%%（%d/%d）> 50%%：默认应为给定深度 Blind（或 UpToBody 斜凸台）"
                 % (rec["non_blind_ratio"] * 100, rec["extrudes"] - rec["blind"], rec["extrudes"]))

    rec["status"] = "pass" if not p else "fail"
    return rec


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
    seen, out = set(), []
    for f in files:
        k = os.path.normcase(f)
        if k not in seen:
            seen.add(k)
            out.append(f)
    if not out:
        raise SystemExit("没有找到 .SLDPRT 文件")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="特征选型审计：MidPlane 切除/双向贯穿/非 Blind 占比/单实体/草图全定义")
    ap.add_argument("paths", nargs="+", help=".SLDPRT 文件或目录（目录取一级 *.SLDPRT）")
    ap.add_argument("--json", dest="json_out", default=None, help="结果写入 JSON")
    args = ap.parse_args(argv)

    parts = collect_parts(args.paths)
    results = []
    with SolidWorksSession(version=None, max_documents=max(60, len(parts) * 3)) as s:
        for p in parts:
            try:
                m = s.open(p, read_only=True)
                rec = audit_doc(m, p)
                try:
                    s.sw.CloseDoc(g(m, "GetTitle"))
                except Exception:
                    pass
            except Exception as exc:
                rec = {"part": os.path.basename(p), "path": p, "status": "fail",
                       "problems": ["打开/审计失败: %s" % str(exc)[:200]]}
            results.append(rec)

    passed = sum(1 for r in results if r["status"] == "pass")
    summary = {
        "schema": "sw-modeling-training/feature-audit/1",
        "status": "pass" if passed == len(results) else "fail",
        "parts": len(results), "pass": passed, "fail": len(results) - passed,
        "results": results,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=1)

    for r in results:
        flag = "PASS" if r["status"] == "pass" else "FAIL"
        print("[feature_audit] %s %s | 草图 %s/%s 全定义 | 拉伸 %s（Blind %s，非Blind %.0f%%）| 实体 %s | MidPlane切 %d / 贯穿双向 %d / 阵列 %d"
              % (flag, r["part"], r.get("fully_defined"), r.get("sketches"), r.get("extrudes"),
                 r.get("blind"), (r.get("non_blind_ratio") or 0) * 100, r.get("bodies"),
                 len(r.get("midplane_cuts") or []), len(r.get("through_all_both") or []),
                 len(r.get("patterns") or [])))
        for prob in (r.get("problems") or []):
            print("    - %s" % prob)
    print("[feature_audit] 判定：%s（%d/%d 通过）" % (summary["status"].upper(), passed, len(results)))
    return 0 if summary["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
