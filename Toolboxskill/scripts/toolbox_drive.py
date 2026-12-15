"""通用 Toolbox 驱动器：按映射表改参数，不写死任何零件。

用法：
    python toolbox_drive.py --part spur_gb --set module=2 --set teeth=29 \
        --set pressure_angle=20 --set face_width=15 --out "out/gear.SLDPRT"

    python toolbox_drive.py --list                 # 列出可用映射表
    python toolbox_drive.py --part bevel_gb --show  # 只看映射表字段

映射表在 masters/<part>.json，字段格式：
    {"var": "Module", "kind": "equation", "label": "模数"}
    kind: equation（写方程） | dimension（写草图尺寸） | auto（先方程后尺寸）

核心规则（踩过的坑都在这）：
  1. 只按“等号左边”的名字找方程，否则会把引用它的派生方程删掉；
  2. 写方程用 Delete + Add2，文本不能带前导单引号；
  3. 阵列实例数必须 ModifyDefinition 提交；
  4. 复制后要去掉只读属性；
  5. 重建靠“存 → 关 → 重开”，ForceRebuild3 在该类零件上会报 RPC_E_CALL_FAILED。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import stat
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MASTERS = os.path.join(os.path.dirname(HERE), "masters")

def _find_sw_scripts():
    """自解析驱动脚本目录：环境变量 -> 向上查找 -> 用户目录默认位置。不写死盘符。"""
    env = os.environ.get("SW_SKILL_SCRIPTS")
    if env and os.path.exists(os.path.join(env, "sw_connect.py")):
        return env
    cur = os.path.dirname(os.path.abspath(__file__))
    for _ in range(6):
        cand = os.path.join(cur, "solidworks-automation", "scripts")
        if os.path.exists(os.path.join(cand, "sw_connect.py")):
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    for d in (os.path.expandvars(r"%USERPROFILE%\.workbuddy\skills\solidworks-automation\scripts"),):
        if os.path.exists(os.path.join(d, "sw_connect.py")):
            return d
    raise RuntimeError("找不到 solidworks-automation/scripts；请设置环境变量 SW_SKILL_SCRIPTS=<路径>")


SW_SCRIPTS = _find_sw_scripts()
if SW_SCRIPTS not in sys.path:
    sys.path.insert(0, SW_SCRIPTS)

from sw_connect import get_com_member, create_empty_dispatch_variant  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402


def g(obj, name, *args):
    try:
        return get_com_member(obj, name, *args)
    except Exception:
        return None


def close_all(session):
    for doc in list(g(session.sw, "GetDocuments") or []):
        try:
            session.sw.CloseDoc(g(doc, "GetTitle"))
        except Exception:
            pass


LHS = re.compile(r'''^\s*'?\s*"([^"]+)"\s*=''')


def find_eq(mgr, name):
    """只匹配等号左边的变量名，避免误删引用它的派生方程。"""
    for i in range(int(g(mgr, "GetCount") or 0)):
        text = str(g(mgr, "Equation", i) or "")
        m = LHS.match(text)
        if not m:
            continue
        left = m.group(1)
        if left == name or left.startswith(name + "@"):
            return i
    return -1


def set_eq(mgr, name, value):
    idx = find_eq(mgr, name)
    if idx < 0:
        return None
    text = f'"{name}" = {value}' if "@" in name else f'"{name}@HoldingSke" = {value}'
    mgr.Delete(idx)
    g(mgr, "Add2", idx, text, True)
    return str(g(mgr, "Equation", idx) or "")


def set_dim(model, name, value):
    """写尺寸：按尺寸自身类型换算 —— 角度写弧度，长度写米。

    判据：abs(SystemValue - radians(Value)) < 1e-6 → 角度型。
    写错会把 12° 写成 0.688°，整颗齿轮缩成 5 mm（踩过）。
    """
    dim = g(model, "Parameter", name)
    if dim is None:
        return None
    sv, val = float(g(dim, "SystemValue")), float(g(dim, "Value"))
    angular = abs(val) > 1e-9 and abs(sv - math.radians(val)) < 1e-6
    dim.SystemValue = math.radians(value) if angular else value / 1000.0
    return round(float(g(dim, "Value")), 4)


def kill_eq(mgr, keys):
    removed = 0
    i = int(g(mgr, "GetCount") or 0) - 1
    while i >= 0:
        text = str(g(mgr, "Equation", i) or "")
        if any(k in text for k in keys) and not text.strip().startswith("'"):
            try:
                mgr.Delete(i)
                removed += 1
            except Exception:
                pass
        i -= 1
    return removed


def set_pattern(model, feature_name, count):
    feat = g(model, "FeatureByName", feature_name)
    if feat is None:
        return False
    data = g(feat, "GetDefinition")
    if data is None:
        return False
    if not data.AccessSelections(model, create_empty_dispatch_variant()):
        return False
    data.TotalInstances = count
    return bool(g(feat, "ModifyDefinition", data, model, create_empty_dispatch_variant()))


def apply_field(model, mgr, spec, value, log):
    """按 kind 写入；auto 时先试方程、再试尺寸（含 @HoldingSke 后缀）。"""
    kind = spec.get("kind", "auto")
    var = spec["var"]
    if kind == "equation":
        r = set_eq(mgr, var, value)
        if r:
            return f"方程 {r}"
    if kind in ("dimension", "auto"):
        for cand in (var, var if "@" in var else var + "@HoldingSke"):
            got = set_dim(model, cand, value)
            if got is not None:
                return f"尺寸 {cand} = {got}"
    if kind == "auto":
        r = set_eq(mgr, var, value)
        if r:
            return f"方程 {r}"
    return None


def body_info(model):
    out = {"bodies": [], "faces": 0}
    for body in model.GetBodies2(0, False) or []:
        box = [round(float(v) * 1000, 2) for v in list(g(body, "GetBodyBox"))]
        nf = len(g(body, "GetFaces") or [])
        out["bodies"].append({"bbox": box, "faces": nf})
        out["faces"] += nf
    return out


def pattern_count(model, feature_name):
    feat = g(model, "FeatureByName", feature_name)
    if feat is None:
        return None
    data = g(feat, "GetDefinition")
    if data is None:
        return None
    return g(data, "TotalInstances")


def run(part_id, values, out_path, verbose=True):
    mapping = json.load(open(os.path.join(MASTERS, part_id + ".json"), encoding="utf-8"))
    master = mapping["master"]
    log = print if verbose else (lambda *a, **k: None)

    if os.path.exists(out_path):
        os.chmod(out_path, stat.S_IWRITE)
        os.remove(out_path)
    shutil.copy2(master, out_path)
    os.chmod(out_path, stat.S_IWRITE)

    report = {"part": part_id, "master": master, "applied": {}, "failed": [],
              "out": out_path}

    with SolidWorksSession(version=None) as session:
        close_all(session)
        model = session.open(out_path)
        mgr = g(model, "GetEquationMgr")

        for key, val in values.items():
            spec = mapping["fields"].get(key)
            if spec is not None and spec.get("kind") == "param":
                continue
            if spec is None:
                report["failed"].append(f"{key}: 映射表里没有这个字段")
                continue
            done = apply_field(model, mgr, spec, val, log)
            if done:
                report["applied"][key] = done
                log(f"  {spec.get('label', key)} = {val} -> {done}")
            else:
                report["failed"].append(f"{key}: 写入失败")
                log(f"  {spec.get('label', key)} = {val} -> 失败")

        # 齿数同步（斜齿轮的阵列由 Show_teeth 驱动，不是 Num_teeth）
        alias = mapping.get("teeth_alias")
        if alias and "teeth" in values:
            log(f"  齿数同步 {alias} -> {set_dim(model, alias, values['teeth'])}")

        # 变位：一次改 4 条方程，顺序不能反（螺旋线必须先改成按分度圆算）
        if "shift" in values and mapping.get("shift_patches"):
            x = float(values["shift"])
            for patch in mapping["shift_patches"]:
                expr = patch["expr"].replace("{x}", f"({x})")
                idx = find_eq(mgr, patch["var"])
                if idx < 0:
                    report["failed"].append(f"变位补丁找不到 {patch['var']}")
                    continue
                mgr.Delete(idx)
                g(mgr, "Add2", idx, f'"{patch["var"]}" = {expr}', True)
            log(f"  变位 x={x}：已改 {len(mapping['shift_patches'])} 条方程")

        killed = kill_eq(mgr, mapping.get("lock_equations", []))
        report["killed_equations"] = killed
        log(f"  解除锁定方程 {killed} 条")

        teeth = values.get("teeth")
        pattern = mapping.get("pattern")
        if teeth and pattern:
            report["pattern_ok"] = set_pattern(model, pattern, teeth)
            log(f"  阵列 {pattern} = {teeth} -> {report['pattern_ok']}")

        session.save(model, out_path)
        session.close(model)

        close_all(session)
        model = session.open(out_path)
        report.update(body_info(model))
        report["pattern_instances"] = pattern_count(model, pattern) if pattern else None

        # 锥齿轮/等径锥齿：出件即验收（da/齿数/节锥角）
        # 齿顶高系数按 Gleason 变位经验关系（不是教材 ha*=1；非母版源码转录）
        if part_id in ("bevel_gb", "miter_gb"):
            try:
                from toolbox_verify import check_bevel
                rows, exp, meas = check_bevel(
                    model,
                    float(values.get("module", 0)),
                    int(values.get("teeth", 0)),
                    int(values.get("mating_teeth", values.get("teeth", 0))),
                )
                report["verify"] = rows
                report["expect"] = {k: round(v, 4) for k, v in exp.items()}
                report["measured"] = meas
            except Exception as exc:
                report["verify_error"] = repr(exc)

        session.close(model)

    return report


def main():
    ap = argparse.ArgumentParser(description="通用 Toolbox 驱动器（映射表驱动）")
    ap.add_argument("--part", help="映射表 id，见 --list")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--show", action="store_true", help="打印映射表字段")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="字段=值，可重复，如 --set module=2")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.list:
        for f in sorted(os.listdir(MASTERS)):
            if f.endswith(".json"):
                d = json.load(open(os.path.join(MASTERS, f), encoding="utf-8"))
                print(f"{d['id']:12s} {d['name']:18s} 字段: {', '.join(d['fields'])}")
        return

    if not args.part:
        ap.error("需要 --part（或用 --list 查看）")

    mapping = json.load(open(os.path.join(MASTERS, args.part + ".json"), encoding="utf-8"))
    if args.show:
        print(json.dumps(mapping, ensure_ascii=False, indent=2))
        return

    values = {}
    for item in args.set:
        if "=" not in item:
            ap.error(f"--set 需要 KEY=VALUE，收到 {item}")
        k, v = item.split("=", 1)
        values[k.strip()] = float(v) if "." in v else int(v)

    out = args.out or os.path.join(os.getcwd(), f"{args.part}_{'_'.join(f'{k}{v}' for k, v in values.items())}.SLDPRT")
    report = run(args.part, values, out)
    print("\n=== 结果 ===")
    for b in report["bodies"]:
        print(f"  bbox {b['bbox']}  面数 {b['faces']}")
    print(f"  阵列实例 {report.get('pattern_instances')}")
    if report.get("verify"):
        print("  --- 验收 ---")
        for r in report["verify"]:
            print(f"    {r['item']:16s} 期望 {r['expect']}  实测 {r['actual']}  [{r['status']}]")
        bad = [r for r in report["verify"] if r["status"] == "FAIL"]
        print(f"  结论: {'全部通过' if not bad else str(len(bad)) + ' 项不通过'}")
    if report.get("verify_error"):
        print(f"  验收失败: {report['verify_error']}")
    if report["failed"]:
        print(f"  未写入: {report['failed']}")
    print(f"  文件 {out}")


if __name__ == "__main__":
    main()
