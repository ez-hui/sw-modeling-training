# -*- coding: utf-8 -*-
"""对称特征的镜像/阵列助手（经验包「第 7 要则」配套，2026-12-15 本机实测）。

优先级（第 7 要则）：
    1) 先草图内：镜像 > 线性阵列 > 圆周阵列（同一草图能解决就不新增特征）
    2) 再实体/特征级：特征镜像 > 线性阵列 > 圆周阵列（跨端面/跨体时才用，算「考虑操作」）

本机实测（SOLIDWORKS + Python COM，2026-12-15）要点：
  * 草图镜像：ModelDoc2.SketchMirror；中心线（构造线）mark=2，被镜像实体 mark=1；
    镜像后草图仍 status=3（新增的是对称关系，不加尺寸）。
  * 草图线性/圆周阵列：调用前必须 Select2(False, 0) 选中种子，否则 API 返回 True 但空操作。
    尺寸显示开关全部传 False，创建后草图会 status=2，再调 fully_define_sketch(model) 补关系
    → status=3（不会多出重复/过定义尺寸；开 True 时实测出现过重复/过定义 status=4）。
  * 线性阵列 AngleX=0、AngleY=π/2（方向 2 才沿 Y；AngleY=0 会把两方向都叠在 X 上）。
  * 圆周阵列旋转中心不显式传参：中心 = 种子圆心 + R·(cos ArcAngle, sin ArcAngle)；
    不要额外把「中心点」选进去；ArcAngle 用 [0, 2π) 正角（负角实测返回 False）。
    绕指定中心 (cx,cy) 的换算见 circular_center_params()。
  * 特征镜像 InsertMirrorFeature2：特征 mark=1，镜像基准面 mark=2（底座 sw_part.mirror_feature
    用 mark=4/1，实测返回 None，请用本模块 feature_mirror）。

所有函数都要求当前处于相应状态（草图镜像/阵列：ActiveSketch 编辑态；特征镜像：零件文档）。
"""
from __future__ import annotations

import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:                                  # 经验包自带引导器（存在则用，统一 SW 路径）
    from sw_bootstrap import ensure_sw_path  # noqa: E402

    ensure_sw_path()
except Exception:
    pass

try:
    from sw_connect import mm, get_com_member as g, create_empty_dispatch_variant as EV  # noqa: E402
except Exception:                     # 没有底座时保持可导入（仅函数体调用时才需要 COM）
    def mm(value_mm):
        return float(value_mm) / 1000.0

    def g(obj, name, *args):
        member = getattr(obj, name)
        return member(*args) if callable(member) else member

    def EV():
        return None


def sketch_circle_centers_mm(sketch):
    """当前草图里所有圆（闭合段）的圆心坐标 [(x_mm, y_mm), ...]，用于阵列/镜像后的孔位核对。"""
    out = []
    for seg in (g(sketch, "GetSketchSegments") or []):
        try:
            a, b = g(seg, "GetStartPoint2"), g(seg, "GetEndPoint2")
            x1, y1 = float(g(a, "X")) * 1000.0, float(g(a, "Y")) * 1000.0
            x2, y2 = float(g(b, "X")) * 1000.0, float(g(b, "Y")) * 1000.0
            if abs(x1 - x2) < 1e-6 and abs(y1 - y2) < 1e-6:
                center = g(seg, "GetCenterPoint2")
                if center is not None:
                    out.append((round(float(g(center, "X")) * 1000.0, 2),
                                round(float(g(center, "Y")) * 1000.0, 2)))
        except Exception:
            continue
    return sorted(out)


def sketch_mirror(model, axis_entity, seed_entities):
    """草图内镜像：axis_entity 为构造中心线（或中心线），seed_entities 为要镜像的草图实体。"""
    seeds = list(seed_entities)
    if not seeds:
        raise ValueError("草图镜像至少需要一个被镜像实体")
    model.ClearSelection2(True)
    if not bool(axis_entity.Select2(False, 2)):
        raise RuntimeError("草图镜像：镜像轴选择失败（mark=2）")
    for entity in seeds:
        # 轴已选（mark=2），被镜像实体全部用 append=True，否则首个实体会清掉轴选择
        if not bool(entity.Select2(True, 1)):
            raise RuntimeError("草图镜像：被镜像实体选择失败（mark=1）")
    model.SketchMirror()
    model.ClearSelection2(True)


def sketch_linear_pattern(model, seed_entities, num_x, num_y, spacing_x_mm, spacing_y_mm,
                          angle_x=0.0, angle_y=math.pi / 2.0):
    """草图线性阵列（2D 矩形阵列）：数量含种子；方向 2 默认 90°（沿 Y）。

    调用后若 GetConstrainedStatus != 3，按经验包流程在草图内补 fully_define_sketch(model)。
    """
    seeds = list(seed_entities)
    if not seeds:
        raise ValueError("草图线性阵列至少需要一个种子实体")
    if int(num_x) < 1 or int(num_y) < 1:
        raise ValueError("阵列数量必须 >= 1（含种子）")
    model.ClearSelection2(True)
    for index, entity in enumerate(seeds):
        if not bool(entity.Select2(index > 0, 0)):
            raise RuntimeError("草图线性阵列：种子选择失败（Select2 mark=0）")
    ok = model.SketchManager.CreateLinearSketchStepAndRepeat(
        int(num_x), int(num_y), mm(spacing_x_mm), mm(spacing_y_mm),
        float(angle_x), float(angle_y), "", False, False, False, False, False)
    model.ClearSelection2(True)
    if not ok:
        raise RuntimeError("草图线性阵列创建失败（CreateLinearSketchStepAndRepeat=False）")


def circular_center_params(seed_xy_mm, center_xy_mm):
    """绕指定中心做草图圆周阵列：返回 (ArcRadius_mm, ArcAngle_rad)。

    CreateCircularSketchStepAndRepeat 没有中心参数，实测中心 = 种子 + R·(cos arc, sin arc)，
    因此 R = |种子→中心|，arc = atan2(cy-sy, cx-sx)（取 [0, 2π) 正角）。
    """
    sx, sy = float(seed_xy_mm[0]), float(seed_xy_mm[1])
    cx, cy = float(center_xy_mm[0]), float(center_xy_mm[1])
    dx, dy = cx - sx, cy - sy
    radius = math.hypot(dx, dy)
    if radius < 1e-9:
        raise ValueError("种子点不能与阵列中心重合")
    angle = math.atan2(dy, dx) % (2.0 * math.pi)
    return radius, angle


def sketch_circular_pattern(model, seed_entities, radius_mm, arc_angle_rad, count, spacing_rad,
                            rotate=True):
    """草图圆周阵列（中心由 radius/arc_angle 推得，换算用 circular_center_params）。

    count 含种子；spacing_rad 为相邻实例夹角；调用后同样按流程 fully_define_sketch 补全定义。
    """
    seeds = list(seed_entities)
    if not seeds:
        raise ValueError("草图圆周阵列至少需要一个种子实体")
    if int(count) < 2:
        raise ValueError("圆周阵列实例数必须 >= 2（含种子）")
    if not (0.0 <= float(arc_angle_rad) < 2.0 * math.pi + 1e-9):
        raise ValueError("arc_angle_rad 用 [0, 2π) 正角（负角实测返回 False）")
    model.ClearSelection2(True)
    for index, entity in enumerate(seeds):
        if not bool(entity.Select2(index > 0, 0)):
            raise RuntimeError("草图圆周阵列：种子选择失败（Select2 mark=0）")
    ok = model.SketchManager.CreateCircularSketchStepAndRepeat(
        mm(radius_mm), float(arc_angle_rad), int(count), float(spacing_rad),
        bool(rotate), "", False, False, False)
    model.ClearSelection2(True)
    if not ok:
        raise RuntimeError("草图圆周阵列创建失败（CreateCircularSketchStepAndRepeat=False）")


def feature_mirror(model, feature_names, plane_name="右视基准面"):
    """特征级镜像（跨端面/跨体的对称用；算「考虑操作」）。

    官方选择标记：要镜像的特征 mark=1，镜像基准面 mark=2。
    返回新建的镜像特征；失败抛异常。
    """
    names = [str(n) for n in feature_names]
    if not names:
        raise ValueError("特征镜像至少需要一个源特征")
    model.ClearSelection2(True)
    for name in names:
        if not bool(model.Extension.SelectByID2(name, "BODYFEATURE", 0, 0, 0, True, 1, EV(), 0)):
            model.ClearSelection2(True)
            raise RuntimeError("特征镜像：源特征选择失败: %s" % name)
    plane_ok = bool(model.Extension.SelectByID2(plane_name, "PLANE", 0, 0, 0, True, 2, EV(), 0))
    if not plane_ok and plane_name == "右视基准面":
        plane_ok = bool(model.Extension.SelectByID2("Right Plane", "PLANE", 0, 0, 0, True, 2, EV(), 0))
    if not plane_ok:
        model.ClearSelection2(True)
        raise RuntimeError("特征镜像：基准面选择失败: %s" % plane_name)
    feature = model.FeatureManager.InsertMirrorFeature2(False, False, False, False, 0)
    model.ClearSelection2(True)
    if feature is None:
        raise RuntimeError("特征镜像创建失败（InsertMirrorFeature2 返回 None）")
    return feature


__all__ = ["sketch_circle_centers_mm", "sketch_mirror", "sketch_linear_pattern",
           "circular_center_params", "sketch_circular_pattern", "feature_mirror"]
