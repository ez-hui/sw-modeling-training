"""用 COM 驱动 SolidWorks Toolbox 主零件，生成指定参数的正齿轮。

原理（本文件已实测跑通）：
    Toolbox 的"配置零部件"页面没有 API，但页面填的值最终落到主零件的
    71 条方程式里。复制主零件 → 改这些变量/尺寸 → 阵列加 ModifyDefinition
    → 解除毂/键槽的抑制（必须用 EditUnsuppress）→ 存 → 关 → 重开即可。

用法：
    python toolbox_gear.py --module 2 --teeth 29 --face-width 15 \
        --bore 25 --hub-dia 42 --overall-len 25 --key-way 8 --key-depth 4 \
        --out "out/gear_m2_z29.SLDPRT"

    python toolbox_gear.py --probe          # 只打印主零件的方程式与特征

注意：
    * 库文件只读，本脚本只在副本上操作；复制后会自动去掉只读属性。
    * `ForceRebuild3` 在该零件上会报 RPC_E_CALL_FAILED，这里改用"关→重开"重建。
    * 解除抑制只能用 `Select2 + EditUnsuppress()`；`SetSuppression2` 返回 True 但无效。
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys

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

from sw_connect import get_com_member, create_empty_dispatch_variant, mm  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_part import extrude_boss, extrude_cut  # noqa: E402

MASTER = r"C:\SOLIDWORKS Data\browser\Ansi Metric\Power Transmission\Gears\spur gear_am.sldprt"


def g(obj, name, *args):
    """取 COM 成员，失败返回 None（本机很多成员是属性不是方法）。"""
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


def find_eq(mgr, name):
    """按变量名找方程式下标 —— 不能按固定下标，Delete 后会漂移。"""
    for i in range(int(g(mgr, "GetCount") or 0)):
        text = str(g(mgr, "Equation", i) or "")
        if f'"{name}"' in text or f'"{name}@' in text:
            return i
    return -1


def set_eq(mgr, name, value, suffix="@HoldingSke"):
    """改一条方程：Delete + Add2。

    不能带前导单引号（那是 SW 内部标记，Add2 会返回 -1）。
    Add2 返回值不可信：返回 0 也可能成功，一律以读回文本为准。
    """
    idx = find_eq(mgr, name)
    if idx < 0:
        return None
    text = f'"{name}{suffix}" = {value}'
    mgr.Delete(idx)
    g(mgr, "Add2", idx, text, True)
    return str(g(mgr, "Equation", idx) or "")


def kill_eq(mgr, keys):
    """删掉锁死目标的方程（孔径、阵列数、毂长、键槽定位）。返回删掉的条数。"""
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


def set_dim(model, name, mm_value):
    """直写尺寸（绕过方程）。返回读回值（文档单位=mm）。"""
    dim = g(model, "Parameter", name)
    if dim is None:
        return None
    dim.SystemValue = mm_value / 1000.0
    try:
        return round(float(g(dim, "Value")), 3)
    except Exception:
        return None


def set_pattern_instances(model, feature_name, count):
    """改圆周阵列实例数。

    只 `d.TotalInstances = n` 不提交是无效的（实测保存后回弹），
    必须调 IFeature::ModifyDefinition。
    """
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


def unsuppress(model, feature_name):
    """解除压缩。

    ★ 必须用 `Select2 + EditUnsuppress()`。
      `IFeature::SetSuppression2(1, 0, ...)` 会返回 True 但状态不变（实测），
      这就是"毂恢复后不长出来"的真正原因。
    返回解除后的抑制状态（False = 已解除）。
    """
    feat = g(model, "FeatureByName", feature_name)
    if feat is None:
        return None
    model.ClearSelection2(True)
    if not feat.Select2(False, 0):
        return None
    try:
        model.EditUnsuppress()
    except Exception:
        return None
    return g(feat, "IsSuppressed")


def _xmax(model):
    bodies = model.GetBodies2(0, False) or []
    if not bodies:
        return None
    return [float(v) * 1000 for v in list(g(bodies[0], "GetBodyBox"))][3]


def _sketch_on_end_face(model, probe_y_mm):
    """在 x 最大的端面上进入草图；probe_y 是面上一（半径方向）的点，必须避开内孔。"""
    x = _xmax(model)
    if x is None:
        return False
    model.ClearSelection2(True)
    ok = model.Extension.SelectByID2("", "FACE", x / 1000.0, probe_y_mm / 1000.0, 0,
                                     False, 0, create_empty_dispatch_variant(), 0)
    if not ok:
        return False
    model.InsertSketch2(True)
    return True


def _last_sketch(model):
    names = [str(g(f, "Name")) for f in g(model.FeatureManager, "GetFeatures", False) or []
             if str(g(f, "GetTypeName2")) == "ProfileFeature"]
    return names[-1] if names else None


def _drop_feature(model, feat):
    if feat is None:
        return
    model.ClearSelection2(True)
    if feat.Select2(False, 0):
        model.EditDelete()


def build_hub_bore_keyway(model, bore, hub_dia, hub_len, key_width, key_depth):
    """毂（凸台）→ 贯穿孔 → 键槽。顺序不能换。

    为什么不用 Toolbox 自带的三个特征：
      * `HubNearOne` 解除压缩后不出几何 —— Boss 的终止条件无法从 API 驱动；
      * Toolbox 自带孔切除深度只按齿宽设置 → 盖不到 15~25 的毂，毂会是实心的；
      * 毂的键槽必须在毂之后切，否则只切到齿圈那一段。
    """
    out = {}
    hub_r = hub_dia / 2.0
    bore_r = bore / 2.0
    probe = (bore_r + hub_r) / 2.0          # 落在“孔壁 ~ 毂外圆”之间的实体上
    x0 = _xmax(model)

    # 1) 毂
    if _sketch_on_end_face(model, probe):
        model.SketchManager.CreateCircle(0, 0, 0, hub_r / 1000.0, 0, 0)
        model.InsertSketch2(True)                     # 退出草图
        name = _last_sketch(model)
        feat = extrude_boss(model, name, mm(hub_len), direction=False)
        grown = abs((_xmax(model) or 0) - (x0 + hub_len)) < 0.5
        if feat is not None and not grown:            # 方向反了，删掉重来
            _drop_feature(model, feat)
            name = _last_sketch(model)
            if name is not None:
                feat = extrude_boss(model, name, mm(hub_len), direction=True)
                grown = abs((_xmax(model) or 0) - (x0 + hub_len)) < 0.5
            out["hub_flipped"] = True
        out["hub_ok"] = bool(feat is not None and grown)
        if feat is not None and grown:
            feat.Name = "轮毂_自建"
        else:
            return out                                  # 毂没长出来，后面的孔/键槽没意义

    # 2) 贯穿孔
    if _sketch_on_end_face(model, probe):
        model.SketchManager.CreateCircle(0, 0, 0, bore_r / 1000.0, 0, 0)
        model.InsertSketch2(True)
        name = _last_sketch(model)
        cut = extrude_cut(model, name, 0, both_directions=True)
        out["bore_ok"] = cut is not None
        if cut is not None:
            cut.Name = "内孔_贯穿"

    # 3) 键槽（矩形从轴心切到槽底，贯穿）
    if key_width and key_depth and _sketch_on_end_face(model, probe):
        sm = model.SketchManager
        half = key_width / 2.0
        bottom = bore_r + key_depth
        sm.AddToDB = True
        pts = [(-half, 0.0), (half, 0.0), (half, bottom), (-half, bottom)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            sm.CreateLine(x1 / 1000.0, y1 / 1000.0, 0, x2 / 1000.0, y2 / 1000.0, 0)
        sm.AddToDB = False
        model.InsertSketch2(True)
        name = _last_sketch(model)
        cut = extrude_cut(model, name, 0, both_directions=True)
        out["keyway_ok"] = cut is not None
        if cut is not None:
            cut.Name = "键槽_贯穿"
    return out


def body_stats(model):
    out = []
    for body in model.GetBodies2(0, False) or []:
        box = [round(float(v) * 1000, 2) for v in list(g(body, "GetBodyBox"))]
        out.append({"bbox": box, "faces": len(g(body, "GetFaces") or [])})
    return out


def cylinder_stats(model):
    from collections import Counter
    counter = Counter()
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            surf = g(face, "GetSurface")
            if surf is None or not bool(g(surf, "IsCylinder")):
                continue
            params = [float(v) for v in (g(surf, "CylinderParams") or [])]
            if len(params) == 7:
                counter[round(params[6] * 1000, 2)] += 1
    return dict(sorted(counter.items(), key=lambda kv: -kv[0]))


def keyway_bottom(model):
    """键槽底面：法向 ±Y 的平面，返回 y 值列表（mm）。"""
    ys = []
    for body in model.GetBodies2(0, False) or []:
        for face in g(body, "GetFaces") or []:
            surf = g(face, "GetSurface")
            if surf is None or not bool(g(surf, "IsPlane")):
                continue
            params = [float(v) for v in (g(surf, "PlaneParams") or [])]
            if len(params) >= 6 and abs(abs(params[1]) - 1.0) < 1e-3:
                ys.append(round(params[4] * 1000, 2))
    return sorted(set(ys))


def probe(path=MASTER):
    """打印主零件的方程式与关键特征，用于换版本/换库后重新对照。"""
    with SolidWorksSession(version=None) as session:
        close_all(session)
        model = session.open(path, read_only=True, silent=True)
        mgr = g(model, "GetEquationMgr")
        print(f"方程式 {g(mgr, 'GetCount')} 条，Status={g(mgr, 'Status')}")
        for i in range(int(g(mgr, "GetCount") or 0)):
            print(f"[{i:2d}] {g(mgr, 'Equation', i)}")
        print("\n关键特征：")
        for feat in g(model.FeatureManager, "GetFeatures", False) or []:
            fname = str(g(feat, "Name"))
            if any(k in fname for k in ("Hub", "Keyway", "ToothCut", "TeethCuts",
                                        "RootFillets", "Breaks", "Ske", "FarPln")):
                print(f"  {fname:20s} {g(feat, 'GetTypeName2'):16s} 抑制={g(feat, 'IsSuppressed')}")
        session.close(model)


def make_gear(module, teeth, pressure_angle, face_width, bore, out_path,
              hub_dia=None, overall_len=None, key_width=None, key_depth=None,
              master=None, verbose=True):
    """生成一个正齿轮，返回统计字典。"""
    if os.path.exists(out_path):
        os.chmod(out_path, stat.S_IWRITE)
        os.remove(out_path)
    shutil.copy2(master or MASTER, out_path)
    os.chmod(out_path, stat.S_IWRITE)   # copy2 会带只读属性，不改就 SaveAs 报错误码 1

    log = print if verbose else (lambda *a, **k: None)
    result = {"out": out_path, "warnings": [], "steps": {}}

    with SolidWorksSession(version=None) as session:
        close_all(session)
        model = session.open(out_path)
        mgr = g(model, "GetEquationMgr")

        # 1) 尺寸型变量（名字能对上真实草图尺寸，可走方程）
        pairs = [("Module", module), ("Num_teeth", teeth),
                 ("Ap", pressure_angle), ("Width", face_width)]
        if hub_dia:
            pairs.append(("Hub_dia", hub_dia))
        for name, value in pairs:
            log(f"  方程 {name} = {value} -> {set_eq(mgr, name, value)}")

        # 2) 解除锁定方程（孔径与阵列数被方程钳制）
        killed = kill_eq(mgr, ("Diameter@BorSke", "Num_teeth@TeethCuts"))
        log(f"  删除锁定方程 {killed} 条")

        # 3) 直写孔径（Toolbox 自带孔深只到齿宽，加了毂之后要重切，见第 5 步）
        result["bore_mm"] = set_dim(model, "Diameter@BorSke", bore)

        # 4) 阵列实例数
        result["steps"]["pattern"] = set_pattern_instances(model, "TeethCuts", teeth)
        log(f"  阵列 {teeth} -> {result['steps']['pattern']}  (孔 φ{bore})")

        # 5) 毂 + 贯穿孔 + 键槽（Toolbox 自带的那三个特征驱动不了，改用自建）
        if hub_dia and overall_len:
            built = build_hub_bore_keyway(model, bore, hub_dia,
                                          overall_len - face_width,
                                          key_width, key_depth)
            result["steps"].update(built)
            log(f"  自建 毂/孔/键槽 -> {built}")
            if not built.get("hub_ok"):
                result["warnings"].append("毂没长出来，检查端面选择与拉伸方向")
            if key_width and not built.get("keyway_ok"):
                result["warnings"].append("键槽没切出来")
        elif key_width and key_depth:
            result["warnings"].append("只给了键槽参数、没给毂参数：Toolbox 自带键槽需要毂，暂不处理")

        session.save(model, out_path)
        session.close(model)

        # 6) 关 → 重开，靠重开触发重建（ForceRebuild3 在此零件上必失败）
        close_all(session)
        model = session.open(out_path)
        result["bodies"] = body_stats(model)
        result["cylinders"] = cylinder_stats(model)
        result["keyway_y"] = keyway_bottom(model)
        session.close(model)

    return result


def main():
    parser = argparse.ArgumentParser(description="Toolbox 正齿轮参数化生成")
    parser.add_argument("--probe", action="store_true", help="只打印主零件方程与特征")
    parser.add_argument("--module", type=float, default=2.0)
    parser.add_argument("--teeth", type=int, default=29)
    parser.add_argument("--pressure-angle", type=float, default=20.0, dest="pressure_angle")
    parser.add_argument("--face-width", type=float, default=15.0, dest="face_width")
    parser.add_argument("--bore", type=float, default=25.0)
    parser.add_argument("--hub-dia", type=float, default=None, dest="hub_dia")
    parser.add_argument("--overall-len", type=float, default=None, dest="overall_len")
    parser.add_argument("--key-way", type=float, default=None, dest="key_width")
    parser.add_argument("--key-depth", type=float, default=None, dest="key_depth")
    parser.add_argument("--master", default=None,
                        help="主零件路径，默认 Ansi Metric 正齿轮；GB 库传 GB 路径")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    if args.probe:
        probe()
        return

    out = args.out or os.path.join(
        os.getcwd(), f"Toolbox_m{args.module:g}_z{args.teeth}.SLDPRT")
    result = make_gear(args.module, args.teeth, args.pressure_angle,
                       args.face_width, args.bore, out,
                       hub_dia=args.hub_dia, overall_len=args.overall_len,
                       key_width=args.key_width, key_depth=args.key_depth,
                       master=args.master)
    print("\n=== 结果 ===")
    for body in result["bodies"]:
        print(f"  bbox {body['bbox']}  面数 {body['faces']}")
    print(f"  圆柱统计 {result['cylinders']}")
    print(f"  键槽底面 y = {result['keyway_y']}")
    for warn in result["warnings"]:
        print(f"  [告警] {warn}")
    print(f"  文件 {out}")


if __name__ == "__main__":
    main()
