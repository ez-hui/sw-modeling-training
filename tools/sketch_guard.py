# -*- coding: utf-8 -*-
"""开工守卫（Preflight Gate 的执行端）：草图在“编辑态里”就必须全定义 + 与原点相关。

为什么要有它：
    过去是“整件建完 → 跑 sketch_audit → 发现 81 张草图只有 2 张全定义 → 推倒重来”。
    本模块把闸门前移到“退出草图之前”：`with sketch(...)` 块里画完、标完尺寸，立刻调用
    `require_defined(...)`，不通过直接抛错，根本走不到 extrude。

用法（写在 with sketch(...) 内部、紧挨块尾）：
    from sketch_guard import require_defined

    with sketch(m, "前视基准面") as sk:
        m.SketchManager.CreateCenterRectangle(0, 0, 0, mm(W / 2), mm(H / 2), 0)
        # ...补尺寸 / 加关系...
        require_defined(m, symmetric=True, label="箱座外框")   # 不通过 → 抛 SketchNotReady
    extrude_boss(m, sk, mm(10))

判定（与 SKILL.md 第 2、3 要则、references/12 一致）：
    1) 草图处于编辑态（ActiveSketch 非空），否则说明调用时机错；
    2) GetConstrainedStatus() == 3  —— 完全定义；
    3) 与原点相关：存在点@原点 / 过原点的线（含构造中心线）/ 圆心@原点；
    4) symmetric=True  → 必须有过原点的构造中心线，或圆心在原点（或中心矩形对角线交点=原点）；
       symmetric=False → 必须有一个顶点落在原点（包络四角之一）。
    5) 尺寸基准唯一：全部尺寸能归到同一基准（中心 / 角点 / 基准线）；否则报“基准不唯一”；
    6) 尺寸并联不串联：同方向尺寸不得首尾相接（共用非基准锚点）；否则报“串联尺寸链”。

退出码/异常：
    不通过抛 SketchNotReady（RuntimeError 子类），带 problems 列表与修复提示。
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

try:                                  # 经验包自带引导器（存在则用，统一 SW 路径）
    from sw_bootstrap import ensure_sw_path  # noqa: E402

    ensure_sw_path()
except Exception:                     # 没有引导器也不影响本模块
    pass

try:                                  # 底座 com 适配器；没有就退回 getattr
    from sw_connect import get_com_member as g  # noqa: E402
except Exception:
    def g(obj, name):
        return getattr(obj, name)


TOL = 1e-9        # 米，约 1e-6 mm
TOL_MM = 1e-6

# SolidWorks swConstrainedStatus_e 的真实取值（不是 0 起算）
STATUS_LABELS = {
    1: "未知状态",
    2: "欠定义",
    3: "完全定义",
    4: "过定义（约束冲突/冗余）",
    5: "无解",
    6: "无效解",
    7: "自动求解已关闭",
}


def status_label(status):
    """把 GetConstrainedStatus 的数字翻译成中文状态。"""
    try:
        code = int(status)
    except Exception:
        return "状态未知(%r)" % (status,)
    return "%s(%d)" % (STATUS_LABELS.get(code, "未知状态"), code)


class SketchNotReady(RuntimeError):
    """草图未达到“可退出”状态。"""

    def __init__(self, message, problems=None, record=None):
        super().__init__(message)
        self.problems = problems or []
        self.record = record or {}


def origin_reference(sketch, tol=TOL):
    """草图与原点发生关系的证据：点@原点 / 线过原点 / 圆心@原点。

    返回 {"hit": bool, "kinds": [...]}；构造中心线（线过原点）同样计入。
    """
    hits = []
    for point in (g(sketch, "GetSketchPoints2") or []):
        try:
            if abs(float(g(point, "X"))) < tol and abs(float(g(point, "Y"))) < tol:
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
        if length2 < tol * tol:
            try:
                center = g(segment, "GetCenterPoint2")
                if center is not None and abs(float(g(center, "X"))) < tol \
                        and abs(float(g(center, "Y"))) < tol:
                    hits.append("circle-center@origin")
                    break
            except Exception:
                pass
            continue
        cross = abs(x1 * y2 - x2 * y1) / (length2 ** 0.5)
        dot = x1 * x2 + y1 * y2
        if cross < TOL_MM and dot <= 0.0:
            hits.append("line-through-origin")
            break

    return {"hit": bool(hits), "kinds": sorted(set(hits))}


DIM_TOL_MM = 0.01      # 尺寸挂接点对齐容差（mm）


def _coord_mm(obj):
    return (float(g(obj, "X")) * 1000.0, float(g(obj, "Y")) * 1000.0)


def _anchor_point_mm(entity):
    """尺寸挂接实体 → 锚点（mm）。点取坐标；线取两端中点。"""
    try:
        return _coord_mm(entity)
    except Exception:
        pass
    try:
        a, b = g(entity, "GetStartPoint2"), g(entity, "GetEndPoint2")
        if a is None or b is None:
            return None
        ax, ay = _coord_mm(a)
        bx, by = _coord_mm(b)
        return ((ax + bx) / 2.0, (ay + by) / 2.0)
    except Exception:
        return None


def _seg_points_mm(seg):
    """草图线段 → 两端点（mm）；圆/弧等退化段返回 None。"""
    try:
        a, b = g(seg, "GetStartPoint2"), g(seg, "GetEndPoint2")
        if a is None or b is None:
            return None
        ax, ay = _coord_mm(a)
        bx, by = _coord_mm(b)
        if abs(ax - bx) < 1e-9 and abs(ay - by) < 1e-9:
            return None
        return ((ax, ay), (bx, by))
    except Exception:
        return None


def sketch_bbox(sketch):
    """草图包围盒（mm）：(xmin, xmax, ymin, ymax)；无点返回 None。"""
    xs, ys = [], []
    for point in (g(sketch, "GetSketchPoints2") or []):
        try:
            x, y = _coord_mm(point)
            xs.append(x)
            ys.append(y)
        except Exception:
            continue
    if not xs:
        return None
    return (min(xs), max(xs), min(ys), max(ys))


def construction_centerline(sketch, through_origin=True, tol=TOL_MM):
    """是否存在过原点的构造中心线（ConstructionGeometry=True 的直线过原点）。"""
    for segment in (g(sketch, "GetSketchSegments") or []):
        try:
            if not bool(g(segment, "ConstructionGeometry")):
                continue
        except Exception:
            continue
        try:
            a, b = g(segment, "GetStartPoint2"), g(segment, "GetEndPoint2")
            x1, y1 = float(g(a, "X")), float(g(a, "Y"))
            x2, y2 = float(g(b, "X")), float(g(b, "Y"))
        except Exception:
            continue
        dx, dy = x2 - x1, y2 - y1
        length2 = dx * dx + dy * dy
        if length2 < tol * tol:
            continue
        if not through_origin:
            return True
        cross = abs(x1 * y2 - x2 * y1) / (length2 ** 0.5)
        dot = x1 * x2 + y1 * y2
        if cross < tol and dot <= 0.0:
            return True
    return False


def sketch_dimensions(sketch):
    """读出草图里的驱动尺寸及其挂接锚点（草图坐标，mm）。"""
    dims = []
    try:
        relations = list(g(g(sketch, "RelationManager"), "GetRelations", 0) or [])
    except Exception:
        return dims
    for relation in relations:
        try:
            display = g(relation, "GetDisplayDimension")
        except Exception:
            display = None
        if display is None:
            continue
        try:
            name = str(g(display, "GetNameForSelection"))
        except Exception:
            name = "?"
        anchors = []
        try:
            for entity in (g(relation, "GetEntities") or []):
                point = _anchor_point_mm(entity)
                if point is not None:
                    anchors.append(point)
        except Exception:
            pass
        driven = None
        try:
            dim = g(display, "GetDimension2", 0)
            driven = (int(g(dim, "DrivenState")) == 1)      # 1=从动（重复尺寸被 SW 自动转从动）
        except Exception:
            pass
        dims.append({"name": name, "anchors": anchors, "driven": driven})
    return dims


def _dim_orientation(anchors, tol=DIM_TOL_MM):
    (x1, y1), (x2, y2) = anchors[0], anchors[1]
    dx, dy = x2 - x1, y2 - y1
    if abs(dy) <= tol and abs(dx) > tol:
        return "H"
    if abs(dx) <= tol and abs(dy) > tol:
        return "V"
    if abs(dx) <= tol and abs(dy) <= tol:
        return "P"
    return "A"


def _is_centered(orientation, anchors, tol=DIM_TOL_MM):
    """该尺寸是否关于原点中心对称（对称件的“尺寸对中心”）。"""
    (x1, y1), (x2, y2) = anchors[0], anchors[1]
    if orientation == "H":
        return abs((x1 + x2) / 2.0) <= tol
    if orientation == "V":
        return abs((y1 + y2) / 2.0) <= tol
    if orientation == "A":
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        dx, dy = x2 - x1, y2 - y1
        length = (dx * dx + dy * dy) ** 0.5
        return length > 0 and abs(mx * dx + my * dy) / length <= tol
    return False


def _key(point):
    return (round(point[0], 2), round(point[1], 2))


def _point_on_segment(point, a, b, tol=DIM_TOL_MM):
    px, py = point
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length = (dx * dx + dy * dy) ** 0.5
    if length < 1e-9:
        return False
    if abs((px - ax) * dy - (py - ay) * dx) / length > tol:
        return False
    return (min(ax, bx) - tol <= px <= max(ax, bx) + tol
            and min(ay, by) - tol <= py <= max(ay, by) + tol)


def analyze_dimensions(sketch, tol=DIM_TOL_MM):
    """尺寸基准与串联检查（判据见 references/12 §9）。

    返回：
      count      驱动尺寸数
      dimensions [{name, anchors, orientation, centered}]
      datum      {kind: center/point/line/none/mixed, label, uniform}
      chained    [{orientation, at_mm, dims}]  —— 串联尺寸链（同方向两段以上首尾相接）
    """
    raw = sketch_dimensions(sketch)
    dims = []
    for item in raw:
        anchors = item["anchors"]
        orientation = _dim_orientation(anchors, tol) if len(anchors) >= 2 else None
        centered = _is_centered(orientation, anchors, tol) if orientation and len(anchors) >= 2 else False
        dims.append({"name": item["name"], "anchors": anchors,
                     "orientation": orientation, "centered": centered,
                     "driven": item.get("driven")})

    # 尺寸过定义/重复：SW 会把多标的尺寸自动转为“从动”（DrivenState=1，灰色）；
    # 同一对图元被标多次则是“重复标注”。两者都说明尺寸标多了，必须删掉多余的。
    driven = sorted(d["name"] for d in dims if d.get("driven"))
    by_keys = {}
    for d in dims:
        if len(d["anchors"]) >= 2:
            by_keys.setdefault(frozenset(_key(p) for p in d["anchors"]), []).append(d["name"])
    duplicates = []
    for keys, names in by_keys.items():
        unique = sorted(set(names))
        if len(unique) < 2:
            continue
        # 斜对两点之间的 H/V 尺寸锚点相同（都是"原点+圆心"），无法仅凭锚点区分是否真重复 → 不判重复
        kk = sorted(keys)
        if len(kk) == 2 and abs(kk[0][0] - kk[1][0]) > DIM_TOL_MM and abs(kk[0][1] - kk[1][1]) > DIM_TOL_MM:
            continue
        duplicates.append({"anchors": [list(k) for k in kk], "dims": unique})

    result = {"count": len(dims), "dimensions": dims,
              "datum": {"kind": "none", "label": "无尺寸", "uniform": None},
              "chained": [], "driven_dimensions": driven,
              "duplicate_dimensions": duplicates}
    if not dims:
        return result

    # 定位尺寸 = 有两个及以上锚点的尺寸；直径/半径等单锚点尺寸是形状尺寸，不参与"基准"判定
    # （2026-12-15：单孔/孔组草图里直径尺寸只有 1 个锚点，按旧逻辑会把基准判成 mixed）
    based = [d for d in dims if len(d["anchors"]) >= 2]
    datum_line = None

    # 1) 中心基准：包络中心在原点 + 全部定位尺寸关于原点对称或从原点引出（对称件）
    def _at_origin(d):
        return any(_key(p) == (0.0, 0.0) for p in d["anchors"])

    bbox = sketch_bbox(sketch)
    bbox_centered = bool(bbox) and abs((bbox[0] + bbox[1]) / 2.0) <= tol \
        and abs((bbox[2] + bbox[3]) / 2.0) <= tol
    if bbox_centered and all(d["centered"] or _at_origin(d) for d in based):
        result["datum"] = {"kind": "center", "label": "中心（原点，对称标注）", "uniform": True}
    else:
        # 2) 点基准：全部定位尺寸共用同一个挂接点（典型：包络角点 / 原点）
        common = None
        if based:
            sets = [set(_key(p) for p in d["anchors"]) for d in based]
            inter = set.intersection(*sets)
            if inter:
                common = sorted(inter)[0]
        if common is not None:
            label = "原点" if _key(common) == (0.0, 0.0) else "点(%g, %g)" % common
            natural = _key(common) == (0.0, 0.0)
            if bbox:
                xmin, xmax, ymin, ymax = bbox
                cx, cy = common
                near_x_l, near_x_r = abs(cx - xmin) <= tol, abs(cx - xmax) <= tol
                near_y_b, near_y_t = abs(cy - ymin) <= tol, abs(cy - ymax) <= tol
                if near_x_l and near_y_b:
                    label, natural = "左下角 (%g, %g)" % common, True
                elif near_x_l and near_y_t:
                    label, natural = "左上角 (%g, %g)" % common, True
                elif near_x_r and near_y_b:
                    label, natural = "右下角 (%g, %g)" % common, True
                elif near_x_r and near_y_t:
                    label, natural = "右上角 (%g, %g)" % common, True
                elif abs(cx - (xmin + xmax) / 2.0) <= tol and near_y_t:
                    label, natural = "上边中点 (%g, %g)" % common, True
            if natural:
                result["datum"] = {"kind": "point", "label": label, "uniform": True,
                                   "at_mm": list(common)}
            common = common if natural else None
        if common is None and result["datum"]["kind"] == "none":
            # 3) 线基准：存在一条草图线段，每个定位尺寸都有锚点落在它上面
            for segment in (g(sketch, "GetSketchSegments") or []):
                ends = _seg_points_mm(segment)
                if ends is None:
                    continue
                if based and all(any(_point_on_segment(p, ends[0], ends[1], tol) for p in d["anchors"])
                                 for d in based):
                    try:
                        name = str(g(segment, "GetName"))
                    except Exception:
                        name = "线段"
                    datum_line = {"name": name, "ends": [list(ends[0]), list(ends[1])]}
                    break
            if datum_line is not None:
                result["datum"] = {"kind": "line", "label": "基准线 %s" % datum_line["name"],
                                   "uniform": True}
            else:
                # 4) 判断不了就如实报 mixed（不硬猜）
                result["datum"] = {"kind": "mixed", "label": "基准不唯一/无法归一", "uniform": False}

    # 串联尺寸链：同方向 ≥2 个尺寸共用非基准锚点（首尾相接、误差累积）
    datum_kind = result["datum"]["kind"]
    datum_key = None
    if datum_kind == "point":
        datum_key = _key(tuple(result["datum"]["at_mm"]))
    line_ends = datum_line["ends"] if datum_kind == "line" else None
    for orientation in ("H", "V", "A"):
        group = [d for d in dims if d["orientation"] == orientation and len(d["anchors"]) >= 2]
        # 同一对锚点的重复标注（完全相同的尺寸）只算一次，避免误判成串联
        seen_sets, unique_group = set(), []
        for d in group:
            keys = frozenset(_key(p) for p in d["anchors"])
            if keys in seen_sets:
                continue
            seen_sets.add(keys)
            unique_group.append(d)
        group = unique_group
        if len(group) < 2:
            continue
        usage = {}
        for d in group:
            for p in d["anchors"]:
                usage.setdefault(_key(p), []).append(d)
        for key, users in usage.items():
            # 斜向尺寸：必须共线才谈得上串联（方向向量叉积≈0）
            if orientation == "A" and len(users) >= 2:
                def _dir(dim, k=key):
                    rest = [p for p in dim["anchors"] if _key(p) != k]
                    if not rest:
                        return (0.0, 0.0)
                    return (rest[0][0] - k[0], rest[0][1] - k[1])
                base = _dir(users[0])
                base_len = (base[0] ** 2 + base[1] ** 2) ** 0.5
                collinear = []
                for dim in users:
                    vx, vy = _dir(dim)
                    vlen = (vx * vx + vy * vy) ** 0.5
                    if base_len < 1e-9 or vlen < 1e-9:
                        continue
                    if abs(base[0] * vy - base[1] * vx) <= 1e-3 * base_len * vlen:
                        collinear.append(dim)
                users = collinear
            unique = sorted(set(d["name"] for d in users))
            if len(unique) < 2:
                continue
            if datum_kind == "point" and key == datum_key:
                continue                                      # 并联：都从同一基准点引出
            if line_ends is not None and _point_on_segment(key, tuple(line_ends[0]),
                                                           tuple(line_ends[1])):
                continue                                      # 并联：都从基准线引出
            if datum_kind == "center" and key == (0.0, 0.0):
                continue                                      # 对称标注里从原点引出的尺寸并联
            result["chained"].append({"orientation": orientation,
                                      "at_mm": [key[0], key[1]],
                                      "dims": unique})
    return result


def check_sketch(sketch, symmetric=None):
    """对给定草图对象做判定，返回记录（不抛错）。"""
    problems = []
    try:
        status = int(g(sketch, "GetConstrainedStatus"))
    except Exception as error:
        return {"ok": False, "status": None, "origin": {"hit": False, "kinds": []},
                "problems": ["读取 GetConstrainedStatus 失败: %s" % error]}
    if status != 3:
        if status == 2:
            problems.append("草图欠定义（status=2，蓝色）——在草图块内补尺寸/关系，把它变黑")
        elif status == 4:
            problems.append("草图过定义（status=4，红色/约束冲突或冗余）——删掉冲突或多余的尺寸/关系；"
                            "不要用 Fix 或从动尺寸掩盖")
        elif status in (5, 6):
            problems.append("草图%s（status=%d）——几何/约束无解或无效，删掉冲突元素后重标" % (
                STATUS_LABELS[status], status))
        elif status == 7:
            problems.append("草图自动求解已关闭（status=7）——恢复自动求解后再检查（临时改动须还原）")
        else:
            problems.append("草图状态异常（%s）——必须为完全定义(3)才能退出" % status_label(status))

    ref = origin_reference(sketch)
    if not ref["hit"]:
        problems.append("草图与原点无任何关系——对称件画中心线过原点；非对称件第一笔起于 (0,0)")
    else:
        kinds = ref["kinds"]
        if symmetric is True:
            ok_sym = ("line-through-origin" in kinds) or ("circle-center@origin" in kinds) \
                     or ("point@origin" in kinds)
            if not ok_sym:
                problems.append("对称件要求：中心线过原点 / 圆心在原点")
        elif symmetric is False and "point@origin" not in kinds:
            problems.append("非对称件要求：包络左下角（顶点）落在原点")

    # 基准唯一 / 尺寸并联 / 过原点构造中心线（2026-12-15 追加）
    has_centerline = construction_centerline(sketch)
    analysis = analyze_dimensions(sketch)
    if symmetric is True and not has_centerline and "circle-center@origin" not in ref["kinds"]:
        problems.append("对称件缺少过原点的构造中心线（草图应有一条中心线/构造线过原点）")
    if analysis["count"] and analysis["datum"]["uniform"] is False:
        problems.append("尺寸基准不唯一（%s）——一张草图只用一个主基准，所有尺寸从该基准并联引出"
                        % analysis["datum"]["label"])
    if analysis["chained"]:
        detail = "；".join("%s向 @(%g,%g): %s" % (c["orientation"], c["at_mm"][0], c["at_mm"][1],
                                                "+".join(c["dims"]))
                          for c in analysis["chained"][:3])
        problems.append("存在串联尺寸链（前一段终点当下一段起点）：%s" % detail)
    if analysis.get("driven_dimensions"):
        problems.append("存在从动/多余尺寸（尺寸标多了，SW 把重复尺寸自动转从动）：%s —— 删掉多余尺寸，只留驱动尺寸"
                        % ", ".join(analysis["driven_dimensions"][:6]))
    if analysis.get("duplicate_dimensions"):
        d0 = analysis["duplicate_dimensions"][0]
        problems.append("重复标注 %d 处（例：%s @(%g,%g)）——同一对图元只标一个驱动尺寸"
                        % (len(analysis["duplicate_dimensions"]),
                           "+".join(d0["dims"]), d0["anchors"][0][0], d0["anchors"][0][1]))

    return {"ok": not problems, "status": status, "status_label": status_label(status),
            "over_defined": status == 4, "origin": ref,
            "datum": analysis["datum"], "chained": analysis["chained"],
            "driven_dimensions": analysis.get("driven_dimensions", []),
            "duplicate_dimensions": analysis.get("duplicate_dimensions", []),
            "construction_centerline": has_centerline, "dimensions": analysis["dimensions"],
            "problems": problems}


def require_defined(model, symmetric=None, label="", raise_on_fail=True):
    """在 with sketch(...) 块内调用：草图必须全定义且与原点相关，否则抛 SketchNotReady。"""
    sketch = None
    try:
        sketch = g(model.SketchManager, "ActiveSketch")
    except Exception:
        sketch = None
    if sketch is None:
        message = "[guard] 当前没有编辑中的草图——本函数必须写在 with sketch(...) 块内"
        if raise_on_fail:
            raise SketchNotReady(message, problems=[message])
        print(message)
        return {"ok": False, "problems": [message]}

    record = check_sketch(sketch, symmetric=symmetric)
    record["label"] = label or "(未命名草图)"
    if record["ok"]:
        print("[guard] OK  %s  status=3  origin=%s" % (record["label"], record["origin"]["kinds"]))
        return record

    message = "[guard] 草图 %s 未通过：%s" % (
        record["label"], "；".join(record["problems"]))
    message += "\n        修复：留在草图编辑态补尺寸/关系 → 再调用 require_defined → 通过才退出草图"
    if raise_on_fail:
        raise SketchNotReady(message, problems=record["problems"], record=record)
    print(message)
    return record


__all__ = ["require_defined", "check_sketch", "origin_reference", "SketchNotReady",
           "analyze_dimensions", "sketch_dimensions", "construction_centerline", "sketch_bbox",
           "status_label", "STATUS_LABELS"]
