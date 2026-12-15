# -*- coding: utf-8 -*-
"""设置守卫（Settings Guard）：改 SolidWorks 设置只能是“临时改”，结束必须还原。

为什么要有它：
    自动化脚本常见的做法是“为了建得出来，先把用户设置改掉”——例如底座里的
    `ensure_default_templates()` 会改 3 个默认模板路径、并把“始终使用默认模板”开关打开。
    改完不还原，用户下次新建零件就变成别人的模板；单位/图像质量/自动保存同理。
    本模块提供“快照 →（临时改）→ 还原 → 回读校验”的最小闭环。

用法 A（推荐，自动包住整段建模）：
    from settings_guard import guard
    with guard(sw):            # 退出（含异常）自动回写并校验
        ... 建模 ...

用法 B（手工两步）：
    snap = snapshot(sw)
    try:
        ... 建模 ...
    finally:
        bad = restore(sw, snap)      # 回写 + 回读校验，返回仍未还原的项
        if bad:
            raise RuntimeError("设置未还原: %s" % bad)

用法 C（只查不改）：
    verify_restored(sw, snap) == []  →  True 表示与快照一致

守卫范围（默认快照，约 19 项，全部只读校验、可回写）：
    字符串：8/9/10 默认模板；53 自动保存目录
    开关  ：111 始终用默认模板；319 自动保存；210/660 图像质量相关；
            469 添加从动尺寸；520 输入尺寸时才建尺寸
    整数  ：3/301 自动保存间隔/模式；44/45/46 图像质量；47/51 线性/角度单位；263 单位制
    浮点  ：32 图像质量着色偏差
    —— 快捷键/工具栏/手势/注册表/插件加载项不通过本 API 管，仍然“只读禁止改”。
       其它设置如需纳入，用 snapshot(custom=[{"t":{id:name}}]) 扩展（restore/verify 自动按快照键校验）。
"""
from __future__ import annotations

from contextlib import contextmanager

STRING_KEYS = {
    8: "swDefaultTemplatePart",
    9: "swDefaultTemplateAssembly",
    10: "swDefaultTemplateDrawing",
    53: "swAutoSaveDirectory",
}
TOGGLE_KEYS = {
    111: "swAlwaysUseDefaultTemplates",
    319: "swAutoSaveEnable",
    210: "swImageQualityUseHighQualityEdgeSize",
    660: "swLargeAsmModeImageQualityPerfomance",
    469: "swAddDrivenDimensions",
    520: "swSketchCreateDimensionOnlyWhenEntered",
}
INT_KEYS = {
    3: "swAutoSaveInterval",
    301: "swAutoSaveIntervalMode",
    44: "swImageQualityShaded",
    45: "swImageQualityWireframe",
    46: "swImageQualityWireframeValue",
    47: "swUnitsLinear",
    51: "swUnitsAngular",
    263: "swUnitSystem",
}
DOUBLE_KEYS = {
    32: "swImageQualityShadedDeviation",
}


def _collect_keys(custom=None):
    """默认受管键 + custom（[{"s":{..},"t":{..},"i":{..},"d":{..}}]）合并。"""
    keys = {"s": dict(STRING_KEYS), "t": dict(TOGGLE_KEYS),
            "i": dict(INT_KEYS), "d": dict(DOUBLE_KEYS)}
    for group in (custom or []):
        if isinstance(group, dict):
            for kind in "stid":
                keys[kind].update(group.get(kind) or {})
    return keys


def _keys_from_snap(snap):
    return {kind: {k: str(k) for k in (snap.get(kind) or {})} for kind in "stid"}


def _read(sw, keys):
    snap = {"s": {}, "t": {}, "i": {}, "d": {}}
    for k in keys["s"]:
        try:
            snap["s"][k] = str(sw.GetUserPreferenceStringValue(k) or "")
        except Exception:
            snap["s"][k] = None
    for k in keys["t"]:
        try:
            snap["t"][k] = bool(sw.GetUserPreferenceToggle(k))
        except Exception:
            snap["t"][k] = None
    for k in keys["i"]:
        try:
            snap["i"][k] = int(sw.GetUserPreferenceIntegerValue(k))
        except Exception:
            snap["i"][k] = None
    for k in keys["d"]:
        try:
            snap["d"][k] = float(sw.GetUserPreferenceDoubleValue(k))
        except Exception:
            snap["d"][k] = None
    return snap


def snapshot(sw, custom=None):
    """任务开始前调用：抓取受管设置的当前值（默认约 19 项，custom 可扩展）。"""
    return _read(sw, _collect_keys(custom))


def _apply(sw, snap):
    for k, v in snap.get("s", {}).items():
        if v is not None:
            try:
                sw.SetUserPreferenceStringValue(k, v)
            except Exception:
                pass
    for k, v in snap.get("t", {}).items():
        if v is not None:
            try:
                sw.SetUserPreferenceToggle(k, bool(v))
            except Exception:
                pass
    for k, v in snap.get("i", {}).items():
        if v is not None:
            try:
                sw.SetUserPreferenceIntegerValue(k, int(v))
            except Exception:
                pass
    for k, v in snap.get("d", {}).items():
        if v is not None:
            try:
                sw.SetUserPreferenceDoubleValue(k, float(v))
            except Exception:
                pass


def diff(a, b):
    """比较两份快照，返回 [(kind, key, 旧值, 新值)]。"""
    out = []
    for kind in ("s", "t", "i", "d"):
        for k, va in a.get(kind, {}).items():
            vb = b.get(kind, {}).get(k)
            if va != vb:
                out.append((kind, k, va, vb))
    return out


def restore(sw, snap):
    """回写快照并回读校验；返回仍未还原的项（空列表 = 已还原）。"""
    _apply(sw, snap)
    return diff(snap, _read(sw, _keys_from_snap(snap)))


def verify_restored(sw, snap):
    """只读校验：当前值是否与快照一致（含 snapshot(custom=…) 抓到的项）。"""
    return diff(snap, _read(sw, _keys_from_snap(snap)))


@contextmanager
def guard(sw, label=""):
    """上下文管理器：进入快照，退出（含异常）还原并校验。"""
    snap = snapshot(sw)
    try:
        yield snap
    finally:
        bad = restore(sw, snap)
        if bad:
            message = "[settings] 设置未还原: %s" % (bad,)
            print(message)
            raise RuntimeError(message)
        print("[settings] OK  已还原（%d 项）%s" % (
            sum(len(v) for v in snap.values()), (" · " + label) if label else ""))


__all__ = ["snapshot", "restore", "verify_restored", "diff", "guard",
           "STRING_KEYS", "TOGGLE_KEYS", "INT_KEYS", "DOUBLE_KEYS"]
