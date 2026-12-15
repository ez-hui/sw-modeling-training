# -*- coding: utf-8 -*-
"""倾斜基准面 / 斜凸台助手（2026-12-15 本机 SOLIDWORKS 实测）。

用途：油标尺（油尺/油标）凸台这类「斜着长出来」的特征，先建倾斜基准面，再在其上
画草图（草图平面 = 斜面），凸台沿斜面法向拉出、孔也沿斜面法向切除。

实测要点（SOLIDWORKS + Python COM）：
  * InsertRefPlane 约束编号：8=距离，16=夹角，4=重合（Coincident）。
  * 倾斜基准面（基准面 + 基准轴 + 夹角）：
        基准面 mark=0，基准轴 mark=1（append），
        FeatureManager.InsertRefPlane(16, radians(angle), 4, 0, 0, 0)
    返回的基准面过基准轴、与基准面成 angle（绕基准轴旋转）。
  * 基准轴：选两个基准面（都 mark=0，append）→ ModelDoc2.InsertAxis2(True) →
    在特征树里找新增的 RefAxis 特征名（返回 bool，不是特征对象）。
    轴的位置可用偏置基准面控制（InsertRefPlane(8, mm(dis), 0,0,0,0) 得到偏置面）。
  * 基准面位姿：feature.GetSpecificFeature2() → Transform.ArrayData；
    [0:9] 为旋转矩阵（行 0/1/2 = 局部 X/Y/Z 轴，实测行主序），[9:12] 为原点平移（米）。
  * 草图在斜面上仍按第 2/3 要则：画过原点构造线 + fully_define_sketch →
    status=3；用 require_defined(symmetric=None) 通过；extrude_boss / extrude_cut
    的方向用体积增减判断（direction True/False 试一次）。
"""
from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from sw_bootstrap import ensure_sw_path  # noqa: E402
    ensure_sw_path()
except Exception:
    pass

try:
    from sw_connect import mm, get_com_member as g, create_empty_dispatch_variant as EV  # noqa: E402
except Exception:
    def mm(value_mm):
        return float(value_mm) / 1000.0

    def g(obj, name, *args):
        member = getattr(obj, name)
        return member(*args) if callable(member) else member

    def EV():
        return None


def _feature_names(model):
    return [str(g(f, "Name")) for f in (g(model.FeatureManager, "GetFeatures", False) or [])]


def offset_ref_plane(model, base_plane="前视基准面", distance_mm=10.0):
    """偏置基准面（距离约束=8）；返回 IFeature。负偏距在部分版本失效，尽量用正偏距+换基准面。"""
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2(base_plane, "PLANE", 0, 0, 0, False, 0, EV(), 0):
        raise RuntimeError("偏置基准面：基准面选择失败: %s" % base_plane)
    feature = model.FeatureManager.InsertRefPlane(8, mm(distance_mm), 0, 0.0, 0, 0.0)
    model.ClearSelection2(True)
    if feature is None:
        raise RuntimeError("偏置基准面创建失败: %s d=%s" % (base_plane, distance_mm))
    return feature


def make_ref_axis(model, plane_a, plane_b):
    """两基准面交线生成基准轴；返回新增基准轴的名字（RefAxis 特征）。"""
    before = set(_feature_names(model))
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2(plane_a, "PLANE", 0, 0, 0, False, 0, EV(), 0):
        raise RuntimeError("基准轴：平面选择失败: %s" % plane_a)
    if not model.Extension.SelectByID2(plane_b, "PLANE", 0, 0, 0, True, 0, EV(), 0):
        model.ClearSelection2(True)
        raise RuntimeError("基准轴：平面选择失败: %s" % plane_b)
    ok = model.InsertAxis2(True)
    model.ClearSelection2(True)
    if not ok:
        raise RuntimeError("基准轴创建失败（InsertAxis2=False）")
    for feature in (g(model.FeatureManager, "GetFeatures", False) or []):
        name = str(g(feature, "Name"))
        if name not in before and str(g(feature, "GetTypeName2")) == "RefAxis":
            return name
    raise RuntimeError("基准轴已生成但未在特征树找到 RefAxis 名称")


def angled_ref_plane(model, base_plane, axis_name, angle_deg):
    """倾斜基准面：过 axis_name，与 base_plane 成 angle_deg（度）；返回 IFeature。

    对应 UI「基准面 + 基准轴 + 夹角」；轴的位置决定斜面位置（先做偏置轴再调用本函数）。
    """
    model.ClearSelection2(True)
    if not model.Extension.SelectByID2(base_plane, "PLANE", 0, 0, 0, False, 0, EV(), 0):
        raise RuntimeError("倾斜基准面：基准面选择失败: %s" % base_plane)
    if not model.Extension.SelectByID2(axis_name, "AXIS", 0, 0, 0, True, 1, EV(), 0):
        model.ClearSelection2(True)
        raise RuntimeError("倾斜基准面：基准轴选择失败: %s" % axis_name)
    feature = model.FeatureManager.InsertRefPlane(
        16, math.radians(float(angle_deg)), 4, 0.0, 0, 0.0)
    model.ClearSelection2(True)
    if feature is None:
        raise RuntimeError("倾斜基准面创建失败: %s / %s / %s°" % (base_plane, axis_name, angle_deg))
    return feature


def plane_frame_mm(feature):
    """基准面位姿（mm）：origin_mm、局部 X/Y/Z 轴（Z=法向）。用于核对倾角/过轴位置。"""
    pl = g(feature, "GetSpecificFeature2")
    arr = [float(v) for v in (g(g(pl, "Transform"), "ArrayData") or [])]
    if len(arr) < 12:
        raise RuntimeError("无法读取基准面 Transform.ArrayData")
    rot = arr[:9]
    # 实测 ArrayData 前 9 项按行存放三个基向量：行0=X轴, 行1=Y轴, 行2=Z轴(法向)
    return {
        "origin_mm": [round(arr[9] * 1000.0, 3), round(arr[10] * 1000.0, 3),
                      round(arr[11] * 1000.0, 3)],
        "x_axis": [round(rot[0], 6), round(rot[1], 6), round(rot[2], 6)],
        "y_axis": [round(rot[3], 6), round(rot[4], 6), round(rot[5], 6)],
        "z_normal": [round(rot[6], 6), round(rot[7], 6), round(rot[8], 6)],
    }


__all__ = ["offset_ref_plane", "make_ref_axis", "angled_ref_plane", "plane_frame_mm"]
