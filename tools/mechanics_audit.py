# -*- coding: utf-8 -*-
"""力学与可靠性审计（课设级快速校核，用于拦「明显不合理」；不替代详细课设说明书计算）。

检查项（任一 FAIL = 未完成，回改参数/结构后重跑）：
  1) 齿轮轮缘厚度 s=(df−bore)/2 ≥ 2.5m；键槽底剩余轮缘 s−t2 ≥ 1.5m（防轮缘断裂/键槽撕裂）
  2) 齿根弯曲（Lewis）：σF = Ft/(b·m·y) ≤ [σF] = 0.35σb/SF_b；y=0.484−2.87/z（20° 标准齿）
  3) 齿面接触（简化）：σH = 189.8√(Ft/(b·d1)·(u+1)/u) ≤ [σH] = 550/SF_h（45 钢调质）
  4) 平键：挤压 σp = 4T/(d·h·l_eff) ≤ [σp]；剪切 τ = 2T/(d·b·l_eff) ≤ [τ]；l_eff 按类型（A:L−b, B:L, C:L−b/2）
  5) 轴危险截面（键槽处）：τ = T/Wt，Wt = 0.9·πd³/16 ≤ [τ]；并检查 φ 是否 ≥ 估算最小轴径 dmin=110·(P/n)^(1/3)/[τ]^... 简化为 τ 判据
  6) 轴承寿命：L10h = 10^6/(60n)·(C/P)^3 ≥ 目标小时（默认 15000 h）；P 取 K·Ft（K 默认 1.5）
- 失效模式也写入 references/19（点蚀/齿根折断/胶合/磨损/键剪断/轴疲劳/轴承点蚀/干涉顶死）。

输入 JSON（示例见 设计参数_力学.json）：
{
 "power_kW": 4.0, "n_in_rpm": 1440, "target_hours": 15000,
 "material": {"sigma_b_MPa": 600, "SF_bending": 1.4, "SF_contact": 1.1,
              "allow_key_crush": 100, "allow_key_shear": 60, "allow_shaft_tau": 40},
 "stages": [
   {"name": "高速级", "m": 2, "z1": 30, "z2": 130, "b1": 60, "b2": 55,
    "bore1": 35, "bore2": 50, "t2_1": 3.3, "t2_2": 3.8,
    "key1": {"name": "齿轮1键", "d": 35, "b": 10, "h": 8, "L": 50, "type": "A"},
    "key2": {"name": "齿轮2键", "d": 50, "b": 14, "h": 9, "L": 45, "type": "A"}}
 ],
 "shafts": [{"name": "高速轴", "d": 35, "key": {...}}],
 "bearings": [{"name": "6208", "C_kN": 29.5, "stage": "高速级", "shaft": "高速轴"}]
}
"""
from __future__ import annotations

import argparse
import json
import math
import sys

ZE = 189.8


def _key_leff(k):
    t = str(k.get("type", "A")).upper()
    L, b = float(k["L"]), float(k["b"])
    if t == "A":
        return max(0.0, L - b)
    if t == "B":
        return L
    if t == "C":
        return max(0.0, L - b / 2.0)
    raise ValueError("未知键型 %s（A/B/C）" % t)


def audit(cfg):
    P_kw = float(cfg.get("power_kW", 4.0))
    n_in = float(cfg.get("n_in_rpm", 1440.0))
    target_h = float(cfg.get("target_hours", 15000.0))
    mat = cfg.get("material") or {}
    sigma_b = float(mat.get("sigma_b_MPa", 600.0))
    SF_b = float(mat.get("SF_bending", 1.4))
    SF_h = float(mat.get("SF_contact", 1.1))
    allow_F = 0.35 * sigma_b / SF_b
    allow_H = 550.0 / SF_h
    allow_kp = float(mat.get("allow_key_crush", 100.0))
    allow_ks = float(mat.get("allow_key_shear", 60.0))
    allow_tau = float(mat.get("allow_shaft_tau", 40.0))

    items = []

    def add(name, value, limit, unit, ok_msg="", fail_msg="", ge=False):
        ok = (value >= limit) if ge else (value <= limit)
        items.append({"item": name, "value": round(value, 2), "limit": round(limit, 2),
                      "unit": unit, "status": "PASS" if ok else "FAIL",
                      "note": ok_msg if ok else fail_msg})

    n = n_in
    T = 9.55e6 * P_kw / n        # N·mm on stage input shaft
    stage_info = {}
    for st in cfg.get("stages", []):
        nm = st.get("name", "级")
        m, z1, z2 = float(st["m"]), int(st["z1"]), int(st["z2"])
        b1, b2 = float(st["b1"]), float(st["b2"])
        bore1, bore2 = float(st["bore1"]), float(st["bore2"])
        t2_1, t2_2 = float(st["t2_1"]), float(st["t2_2"])
        u = z2 / z1
        d1, d2 = m * z1, m * z2
        Ft = 2.0 * T / d1
        n1 = n
        T2 = T * u
        stage_info[nm] = {"n1": n1, "T1": T, "Ft": Ft, "T2": T2, "u": u}
        # 轮缘
        for tag, z, bore, t2k, b, d, Tn, is_pinion in (
                ("小齿轮", z1, bore1, t2_1, b1, d1, T, True),
                ("大齿轮", z2, bore2, t2_2, b2, d2, T2, False)):
            df = (z - 2.5) * m
            s = (df - bore) / 2.0
            add("%s %s 轮缘厚 s=(df−孔)/2" % (nm, tag), s, 2.5 * m, "mm", "≥2.5m=%.1f" % (2.5 * m),
                "轮缘过薄：减小孔径/增大模数或改为齿轮轴", ge=True)
            add("%s %s 键槽底剩余轮缘 s−t2" % (nm, tag), s - t2k, 1.5 * m, "mm", "≥1.5m=%.1f" % (1.5 * m),
                "键槽切穿轮缘风险：减小孔径/键槽深或改结构", ge=True)
            # 弯曲（Lewis，齿宽取该齿轮）
            y = 0.484 - 2.87 / z
            sigF = Ft / (b * m * y)
            add("%s %s 齿根弯曲 σF" % (nm, tag), sigF, allow_F, "MPa", "≤[σF]=%.1f" % allow_F,
                "齿根弯曲超限：增大 m/b 或提高材料/热处理")
            # 接触（按齿宽较小侧；简化用 b=min(b1,b2)）
            bc = min(b1, b2)
            sigH = ZE * math.sqrt(Ft / (bc * d1) * (u + 1.0) / u)
            if is_pinion:
                add("%s 齿面接触 σH" % nm, sigH, allow_H, "MPa", "≤[σH]=%.1f" % allow_H,
                    "接触疲劳超限：增大 d1/b 或提高硬度")
            # 键
            k = st.get("key1" if is_pinion else "key2")
            if k:
                l_eff = _key_leff(k)
                dk = float(k["d"])
                bk, hk = float(k["b"]), float(k["h"])
                sigp = 4.0 * Tn / (dk * hk * l_eff)
                tau = 2.0 * Tn / (dk * bk * l_eff)
                add("%s %s 挤压 σp" % (nm, k.get("name", "键")), sigp, allow_kp, "MPa",
                    "l_eff=%.1f（%s型）≤[σp]" % (l_eff, k.get("type", "A")), "键挤压超限：加长键/增大 d")
                add("%s %s 剪切 τ" % (nm, k.get("name", "键")), tau, allow_ks, "MPa",
                    "l_eff=%.1f ≤[τ]" % l_eff, "键剪切超限：加长键/增大 b")
        n = n1 / u
        T = T * u

    # 轴键槽处扭转
    n_inv = n_in
    for sh in cfg.get("shafts", []):
        d = float(sh["d"])
        Tn = float(sh["T_Nmm"]) if "T_Nmm" in sh else None
        if Tn is None:
            Tn = 9.55e6 * P_kw / float(sh.get("n_rpm", n_inv))
        Wt = 0.9 * math.pi * d ** 3 / 16.0
        tau = Tn / Wt
        add("%s 键槽截面扭转 τ（d=%g）" % (sh.get("name", "轴"), d), tau, allow_tau, "MPa",
            "Wt=0.9πd³/16，T=%.0f N·mm" % Tn, "轴扭转超限/轴径不足：加大轴径或键槽改双键")

    # 轴承 L10h
    for br in cfg.get("bearings", []):
        st = stage_info.get(br.get("stage"), {})
        Ft = st.get("Ft")
        if Ft is None:
            continue
        nbr = st.get("n1", n_in)
        C = float(br["C_kN"]) * 1000.0
        K = float(br.get("load_factor", 1.5))
        P = K * Ft
        L10h = 1e6 / (60.0 * nbr) * (C / P) ** 3
        add("%s 轴承 L10h（P=K·Ft）" % br.get("name", "轴承"), L10h, target_h, "h",
            "≥%g h（C=%.1f kN）" % (target_h, C / 1000.0), "轴承寿命不足：选大轴承/加大直径", ge=True)

    fails = [x for x in items if x["status"] == "FAIL"]
    return {"schema": "sw-modeling-training/mechanics-audit/1",
            "status": "pass" if not fails else "fail",
            "summary": {"items": len(items), "pass": len(items) - len(fails), "fail": len(fails)},
            "stage_info": {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in stage_info.items()},
            "items": items}


def main(argv=None):
    ap = argparse.ArgumentParser(description="力学与可靠性审计（课设级快速校核）")
    ap.add_argument("design_json", help="设计参数 JSON")
    ap.add_argument("--json", dest="json_out", default="", help="输出 JSON")
    args = ap.parse_args(argv)
    cfg = json.load(open(args.design_json, "r", encoding="utf-8"))
    res = audit(cfg)
    if args.json_out:
        json.dump(res, open(args.json_out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for it in res["items"]:
        print("[mechanics] %-4s %s = %s %s（限 %s）%s" % (
            it["status"], it["item"], it["value"], it["unit"], it["limit"],
            ("｜" + it["note"]) if it["status"] == "FAIL" else ""))
    print("[mechanics] 判定：%s（%d/%d 通过）" % (
        res["status"].upper(), res["summary"]["pass"], res["summary"]["items"]))
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
