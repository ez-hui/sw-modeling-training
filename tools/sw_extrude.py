# -*- coding: utf-8 -*-
"""拉伸凸台 / 拉伸切除的“完整终止类型”封装（2026-12-15 实测新增）。

背景：
    底座 sw_part.extrude_boss / extrude_cut 只覆盖「给定深度」和「完全贯穿」。
    本工具把 SolidWorks 实测可用的终止类型统一封装，按场景选用：
        blind(0) / through_all(1) / through_next(2) / up_to_surface(4旧) /
        offset_from_surface(5) / midplane(6) / up_to_body(7) /
        up_to_selection(10新) / up_to_next(11)
    以及双向拉伸（sd=False + T1/T2 + D1/D2）、两侧完全贯穿（sd=False, T1=1, T2=1）。

⚠ 选型红线（2026-12-16 外部坏例后重定，见 SKILL 第 8 要则 / references/18）：
    1) 默认用给定深度 blind(0)（单侧）；贴合壁/曲面/斜凸台才用 up_to_body(7) / up_to_surface(4)；
    2) 对称件：只做一边（blind），再用特征镜像；**midplane(6) 禁止用于切除**；
       midplane 仅允许「按设计就以基准面为中心的单个凸台/立筋」；
    3) through_all(1) 仅用于明确贯穿整件的通孔/通槽；through_next(2) 仅用于油标尺孔/油塞孔/放油孔等穿壁入腔；
       不要把 sd=False + T1=1 + T2=1（through_all_both）当默认（会两侧乱切，坏例 4+2 处）；
    4) 线性/圆周阵列只用于机械设计明确的等距组（螺栓组/PCD），并核对数量/间距/起始位置。

实测要点（本机 SOLIDWORKS 2025 SP0 + pywin32 late binding）：
    · 草图选择：SelectByID2(sketch, "SKETCH", ..., mark=0)；
    · 终止参考（面/基准面/实体）：在草图之后追加选择，**mark=1**（SelectByRay 的 Mark 参数或 SelectByID2）；
    · 自定义终止条件必须用 IFeatureManager.FeatureExtrusion3 / FeatureCut4（不要只在旧包装上传 depth）；
    · D1 对 swEndCondMidPlane 是**总深度**（两侧各 D1/2）；双向拉伸时 T2/D2 方向与 T1 相反；
    · OffsetFromSurface：D1 是偏移量；OffsetReverse1=False = 向草图方向偏，True = 远离草图方向偏；
    · 切除默认方向与草图法向相反；Dir=True 反转方向（本机从 z=0 前面切向 +Z 需 Dir=True）；
    · 完全贯穿-两者：本机实测用 sd=False + T1=1 + T2=1（或 T1=9 + T2=9, sd=False）才双面全贯穿；
      单向 sd=True + T1=9 只切一侧（勿用）；
    · UpToBody=7：先选草图 mark0，再 SelectByID2(body.Name, "SOLIDBODY", ..., True, 1, ...)；
      单实体时切除的 UpToBody 停在实体第一面（不是穿透所有），多实体目标才体现“到那一个实体”；
    · ⚠ UpToVertex(3) 和 UpToSelection(10) 选实体顶点：本机 2025 实测 Feature 返回 None / 被忽略（T1=3 用顶点选择后
      特征创建失败；T1=10 选顶点 None；选面/基准面正常）。需要“到某高度”时改用：
        参考基准面（偏置到目标高度） + UpToSelection(10)/UpToSurface(4)，或 OffsetFromSurface(5)，或直接盲拉+尺寸校验。
    · 参考平面选择：SelectByID2(plane_name, "PLANE", ..., append=True, mark=1)；基准面/实体面都可作目标。

用法示例：
    from sw_extrude import (extrude_boss_ex, extrude_cut_ex,
                            target_face_ray, target_plane, target_body)
    # 斜凸台收口到箱壁（推荐；替代盲拉）
    extrude_boss_ex(m, sk, "up_to_body", direction=True, target=target_body())
    # 拉伸到下一面/指定面
    extrude_boss_ex(m, sk, "up_to_next", direction=False)
    extrude_boss_ex(m, sk, "up_to_surface", direction=False,
                    target=target_face_ray(-15, -30, 30, 0, 0, 1))
    # 离指定面 10mm（向草图方向）
    extrude_boss_ex(m, sk, "offset_from_surface", depth_mm=10.0, direction=False,
                    target=target_plane("基准面1"))   # 或 target_face_ray(...)
    # 两侧对称（总深20）、双向不同深度
    extrude_boss_ex(m, sk, "midplane", depth_mm=20.0, direction=False)
    extrude_boss_ex(m, sk, "blind", depth_mm=12.0, direction=False,
                    sd=False, end2="blind", depth2_mm=10.0)
    # 切除：完全贯穿 / 成形到下一面 / 离指定面6mm（反向远离草图）
    extrude_cut_ex(m, sk, "through_all", direction=True)
    extrude_cut_ex(m, sk, "through_next", direction=True)
    extrude_cut_ex(m, sk, "offset_from_surface", depth_mm=6.0, direction=True,
                   target=target_face_ray(-20, 0, 30, 0, 0, 1), offset_reverse1=True)
    # 从内部基准面双向完全贯穿
    extrude_cut_ex(m, sk_mid, "through_all_both")

返回 IFeature（失败抛 RuntimeError，避免静默返回 None 后继续建错）。
"""
from __future__ import annotations

# 惰性绑定底座模块：纯函数 recommend_end_condition 不依赖 SolidWorks 环境即可 import；
# 真正创建特征/执行目标选择时才把 sw_bootstrap/sw_connect 绑进来。
mm = None
g = None
EV = None


def _bind():
    global mm, g, EV
    if mm is not None:
        return
    try:
        from sw_bootstrap import ensure_sw_path
        ensure_sw_path()
    except ImportError:
        pass
    from sw_connect import mm as _mm, get_com_member as _g, create_empty_dispatch_variant as _EV
    mm, g, EV = _mm, _g, _EV

END_CONDITIONS = {
    "blind": 0,                 # swEndCondBlind
    "through_all": 1,           # swEndCondThroughAll
    "through_next": 2,          # swEndCondThroughNext
    "up_to_vertex": 3,          # 旧；本机 API 选顶点失败，勿用
    "up_to_surface": 4,         # 旧但实测可用（面/基准面 mark=1）
    "offset_from_surface": 5,   # D1=偏移量；OffsetReverse1 控制方向
    "midplane": 6,              # D1=总深度（两侧各半）
    "up_to_body": 7,            # 草图 mark0 + SOLIDBODY mark1
    "through_all_both": 9,      # 单向 T1=9 不双面；用 sd=False T1/T2=1/1
    "up_to_selection": 10,      # 新；面/基准面 mark=1（顶点本机失败）
    "up_to_next": 11,           # 到下一面（无需目标）
}

_RECOMMEND = {
    ("boss", "angled_wall"): ("up_to_body", "斜壁/曲面/多实体收口；端面外偏 H 后向壁拉伸，不盲拉", "草图 mark0 + SOLIDBODY mark1；楔形区/根部 solid_points + 体积增量"),
    ("boss", "to_body"): ("up_to_body", "直接到所选实体表面", "target_body()；体积 / 单实体"),
    ("boss", "to_next"): ("up_to_next", "自动到下一张完整截住轮廓的面", "无目标；体积/高度核对"),
    ("boss", "to_face"): ("up_to_surface", "到指定面（射线选面，mark=1）", "target_face_ray(...)；体积"),
    ("boss", "to_plane"): ("up_to_selection", "到基准面/所选参考（mark=1）", "target_plane(...)；体积"),
    ("boss", "offset_from"): ("offset_from_surface", "离指定面 D1（向草图 OffsetReverse1=False / 远离 True）", "目标面/基准面；体积核对偏移方向"),
    ("boss", "symmetric"): ("blind", "对称件：先做一侧（Blind，D1=图纸深度），再用镜像特征做对侧；不要用 MidPlane 两侧拉", "单侧体积/bbox 正确；镜像后关于基准面对称"),
    ("boss", "center_boss"): ("midplane", "仅当单个凸台/立筋按设计就以基准面为中心对称（如中央立筋）；D1=总深度", "D1 传总深度；bbox/两侧实体点"),
    ("boss", "two_sides"): ("blind", "双向不同深：sd=False + end2/depth2", "方向2 与方向1 相反；两侧实体点/bbox"),
    ("boss", "fixed_depth"): ("blind", "无参考几何/加强筋等定长：可用，但需给设计依据", "预期体积断言"),
    ("cut", "oil_port"): ("through_next", "油标尺孔/油塞孔/放油孔：轮廓整圈在壁内、后方是空腔 → 自动切穿当前壁层、止于内壁面，不用猜盲深", "air_cylinders 沿孔轴全空 + 背面壁 solid_point + 体积≈孔截面×壁层厚度"),
    ("cut", "through_cavity_wall"): ("through_next", "穿壁入腔（单层壁/凸台+壁）首选；不要给固定盲深拍数", "air_cylinders 全空 + 相邻壁/远壁 solid_point"),
    ("cut", "through_all"): ("through_all", "仅通孔/通槽：单侧贯穿整件（不用 T1=T2=1）", "air 贯通 + 体积=各层厚度之和"),
    ("cut", "both_from_mid"): ("through_all_both", "⚠ 默认禁止：仅图纸明确要求从中间向两侧同轴贯穿时用（sd=False, T1=1, T2=1）；优先单侧 ThroughAll + 镜像", "air_cylinders 两侧都空 + 体积"),
    ("cut", "leave_floor"): ("offset_from_surface", "留底面厚度 t：从目标面远离草图偏 t（OffsetReverse1=True）", "z=... solid/air 点：留底厚度处实、孔内空"),
    ("cut", "stop_at_face"): ("up_to_surface", "止于指定面/基准面（或 up_to_selection 选基准面）", "target_face_ray / target_plane；体积/底面点"),
    ("cut", "symmetric"): ("blind", "对称件切除：只切一侧（Blind，D1=图纸深度），再镜像切除；禁止 MidPlane 切两侧（会把箱盖切穿）", "单侧 air_cylinders/air_boxes + 镜像后两侧对称"),
    ("cut", "blind_in_solid"): ("blind", "真正的盲孔（螺纹底孔/定位销盲孔/油道盲段）：必须给深度公式/标准底孔深", "孔底 solid_point + 孔内 air_cylinder；禁止对穿壁孔用盲深拍数"),
}


def recommend_end_condition(kind, situation):
    """场景 → 终止类型建议（"什么情况用什么"的可执行速查；纯 Python，不连 SW）。

    kind: "boss" | "cut"
    situation:
      boss: angled_wall / to_body / to_next / to_face / to_plane / offset_from /
            symmetric / two_sides / fixed_depth
      cut : oil_port / through_cavity_wall / through_all / both_from_mid /
            leave_floor / stop_at_face / symmetric / blind_in_solid
    返回 dict(end, why, verify)；未收录场景抛 ValueError（提示可用场景）。
    """
    key = (str(kind).strip().lower(), str(situation).strip().lower())
    if key not in _RECOMMEND:
        avail = sorted("%s.%s" % k for k in _RECOMMEND)
        raise ValueError("未收录场景 %s.%s；可用: %s" % (key[0], key[1], ", ".join(avail)))
    end, why, verify = _RECOMMEND[key]
    return {"end": end, "why": why, "verify": verify}


__all__ = [
    "END_CONDITIONS", "extrude_boss_ex", "extrude_cut_ex", "recommend_end_condition",
    "target_face_ray", "target_plane", "target_body", "target_vertex",
]


# ------------------------------------------------------------------ 目标选择器
def target_face_ray(x_mm, y_mm, z_mm, dx, dy, dz, mark=1):
    """按射线选面作终止参考（射线起点/方向 mm；命中的第一个面，append mark=1）。"""
    def _select(model):
        return bool(model.Extension.SelectByRay(
            mm(x_mm), mm(y_mm), mm(z_mm), float(dx), float(dy), float(dz),
            mm(0.05), 2, True, mark, 0))
    return _select


def target_plane(plane_name, mark=1):
    """按名称选基准面作终止参考（append mark=1）。"""
    def _select(model):
        return bool(model.Extension.SelectByID2(
            str(plane_name), "PLANE", 0, 0, 0, True, mark, EV(), 0))
    return _select


def target_body(mark=1, body=None):
    """选实体（SOLIDBODY，append mark=1）；默认取当前第一个实体。"""
    def _select(model):
        b = body or ((model.GetBodies2(0, False) or []) or [None])[0]
        if b is None:
            return False
        return bool(model.Extension.SelectByID2(
            str(g(b, "Name")), "SOLIDBODY", 0, 0, 0, True, mark, EV(), 0))
    return _select


def target_vertex(x_mm, y_mm, z_mm, mark=1):
    """选实体顶点（用于记录/实验；⚠ 本机 2025 的 UpToVertex/UpToSelection 顶点目标建特征失败）。"""
    def _select(model):
        return bool(model.Extension.SelectByID2(
            "", "VERTEX", mm(x_mm), mm(y_mm), mm(z_mm), True, mark, EV(), 0))
    return _select


# ------------------------------------------------------------------ 内部
def _end_code(end):
    if isinstance(end, int):
        return int(end)
    key = str(end).strip().lower()
    if key not in END_CONDITIONS:
        raise ValueError("未知终止类型: %r（可选: %s）" % (end, ", ".join(END_CONDITIONS)))
    return END_CONDITIONS[key]


def _select_sketch(model, sketch):
    model.ClearSelection2(True)
    name = str(sketch)
    if not model.Extension.SelectByID2(name, "SKETCH", 0, 0, 0, False, 0, EV(), 0):
        raise RuntimeError("草图选择失败: %s" % name)


def _apply_target(model, target):
    if target is None:
        return
    ok = target(model)
    if ok is False:
        raise RuntimeError("终止条件目标选择失败（面/基准面/实体未命中）")


# ------------------------------------------------------------------ 凸台拉伸
def extrude_boss_ex(model, sketch, end, depth_mm=0.0, direction=False, target=None,
                    start_offset_mm=0.0, merge=True, sd=True,
                    end2="blind", depth2_mm=0.0,
                    offset_reverse1=False, offset_reverse2=False,
                    translate_surface1=False, translate_surface2=False):
    """拉伸凸台（任意终止类型）。

    参数:
        sketch: 草图名或 SketchSelectionRef（str() 可转名字）
        end: 终止类型名（END_CONDITIONS）或枚举值；"through_all_both" 自动按双向全贯穿处理
        depth_mm: D1（mm）；OffsetFromSurface 时为偏移量；MidPlane 时为总深度；其余按需
        direction: True=反转默认方向（凸台默认沿草图法向；与 sw_part.extrude_boss 一致）
        target: 终止参考选择器（target_face_ray/target_plane/target_body/自定义 lambda(model)->bool）
        start_offset_mm: T0=swStartOffset 的起点偏移；负值反向（与 sw_part 相同）
        sd: True 单侧；False 双向（此时 end2/depth2_mm 生效，方向2 与方向1 相反）
    """
    _bind()
    key = str(end).strip().lower() if isinstance(end, str) else None
    if key == "through_all_both":
        sd = False
        t1, t2 = 1, 1
        d1 = d2 = 0.0
        target = None
    else:
        t1 = _end_code(end)
        t2 = _end_code(end2) if not sd else 0
        d1 = float(depth_mm or 0.0)
        d2 = float(depth2_mm or 0.0)
    _select_sketch(model, sketch)
    _apply_target(model, target)
    t0 = 3 if abs(start_offset_mm) > 1e-9 else 0
    f = model.FeatureManager.FeatureExtrusion3(
        bool(sd), False, bool(direction), t1, t2, mm(d1), mm(d2),
        False, False, False, False, 0.0, 0.0,
        bool(offset_reverse1), bool(offset_reverse2),
        bool(translate_surface1), bool(translate_surface2),
        bool(merge), False, True, t0,
        mm(abs(start_offset_mm)), bool(start_offset_mm < 0),
    )
    model.ClearSelection2(True)
    if f is None:
        raise RuntimeError("拉伸凸台创建失败: end=%s depth=%s" % (end, depth_mm))
    return f


# ------------------------------------------------------------------ 切除拉伸
def extrude_cut_ex(model, sketch, end, depth_mm=0.0, direction=True, target=None,
                   flip=False, sd=True, end2="blind", depth2_mm=0.0,
                   offset_reverse1=False, offset_reverse2=False,
                   translate_surface1=False, translate_surface2=False):
    """拉伸切除（任意终止类型）。

    direction: True=反转默认方向（切除默认与草图法向相反；前面 z=0 切向 +Z 取 True）
    end="through_all_both": 自动 sd=False, T1=1, T2=1（实测可靠的双向完全贯穿）
    """
    _bind()
    key = str(end).strip().lower() if isinstance(end, str) else None
    if key == "through_all_both":
        sd = False
        t1, t2 = 1, 1
        d1 = d2 = 0.0
        target = None
    else:
        t1 = _end_code(end)
        t2 = _end_code(end2) if not sd else 0
        d1 = float(depth_mm or 0.0)
        d2 = float(depth2_mm or 0.0)
    _select_sketch(model, sketch)
    _apply_target(model, target)
    f = model.FeatureManager.FeatureCut4(
        bool(sd), bool(flip), bool(direction), t1, t2, mm(d1), mm(d2),
        False, False, False, False, 0.0, 0.0,
        bool(offset_reverse1), bool(offset_reverse2),
        bool(translate_surface1), bool(translate_surface2),
        False, True, True, False, False,
        False, 0, 0, False, False,
    )
    model.ClearSelection2(True)
    if f is None:
        raise RuntimeError("拉伸切除创建失败: end=%s depth=%s" % (end, depth_mm))
    return f
