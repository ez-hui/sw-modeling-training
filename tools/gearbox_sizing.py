"""减速器箱体尺寸推算（按功能推导，不抄样本）

输入：齿轮、轴、轴承参数
输出：壁厚/法兰/地脚/轴承座/内腔/油池/螺栓/销 一整套尺寸表

用法：
    python gearbox_sizing.py            # 跑内置示例（ZLY112 量级）
    from gearbox_sizing import size_gearbox
    size = size_gearbox(a=112, gear_tip_r=[...], bearings=[...], shaft_d=[...])
"""
import json
import math

# GB/T 5782 六角头螺栓常用规格（粗牙）
BOLT_STD = [6, 8, 10, 12, 16, 20, 24, 30, 36]


def round_bolt(d):
    """向标准螺栓规格圆整（就近取大）。"""
    for s in BOLT_STD:
        if d <= s:
            return s
    return BOLT_STD[-1]


def size_gearbox(a_mm, gear_tip_r, bearings, shaft_d=None,
                 clearance=12.0, oil_extra=25.0, multi_stage=True):
    """推算箱体主要尺寸。

    a_mm        最大中心距（mm），壁厚和螺栓由它定
    gear_tip_r  各齿轮齿顶圆半径列表（用于定内腔包络与油池）
    bearings    [{"D":外径, "B":宽度, "name":"6208"}, ...]
    shaft_d     各轴直径列表（可选，用于校核轴承座宽度）
    clearance   齿轮到内腔壁的间隙（单级 10~15）
    oil_extra   油池底在大齿轮最低点以下的额外深度
    """
    delta = max(0.025 * a_mm + 3.0, 8.0)          # 箱座壁厚
    delta1 = max(0.02 * a_mm + 3.0, 8.0)          # 箱盖壁厚
    flange = 1.5 * delta                          # 分型面法兰厚
    foot = 2.5 * delta                            # 地脚凸缘厚

    df = round_bolt(0.036 * a_mm + 12.0)          # 地脚螺栓
    d1 = round_bolt(0.75 * df)                    # 轴承旁螺栓
    d2 = round_bolt(max(0.5 * df, 8))             # 箱盖箱座螺栓
    d3 = round_bolt(max(0.4 * df, 6))             # 端盖螺钉
    d4 = round_bolt(max(0.3 * df, 6))             # 视孔盖螺钉
    pin = round(0.75 * d2)                        # 定位销（圆锥销取标准相近值）

    R = max(gear_tip_r)
    # 内腔：宽度方向 = 2*(R + clearance)，高度方向 = 齿轮上方 + 下方油池
    cavity_w = 2 * (R + clearance)
    cavity_h_above = R + clearance
    oil_depth = 2 * (max(0.0, 2.0))               # 大齿轮浸油 1~2 齿高（齿高按 2·m 估）
    cavity_h_below = R + oil_extra                 # 油池底到轴心的距离
    pond_depth = cavity_h_below - R                # 齿顶最低点到箱底的油层厚度

    # 轴承座
    seat = []
    for b in bearings:
        D, B = b["D"], b["B"]
        D2 = D + 5.5 * d3
        width = B + 20 + 8 + 3                     # 轴承 + 端盖 + 挡油 + 余量（经验）
        seat.append({"bearing": b.get("name", ""), "D": D, "D2": round(D2, 1),
                     "seat_width": round(width, 1),
                     "boss_wall": round((D2 - D) / 2, 1)})

    # 螺栓数量（分型面）：按周长估，间距 150~200
    perimeter = 2 * (2 * R + 2 * clearance) + 2 * (cavity_h_above + cavity_h_below)
    n_bolt = max(4, int(math.ceil(perimeter / 180.0)))
    if n_bolt % 2:
        n_bolt += 1
    n_foot = 4

    out = {
        "输入": {"中心距 a": a_mm, "最大齿顶半径": R, "轴承数": len(bearings)},
        "壁厚": {"箱座 δ": round(delta, 1), "箱盖 δ1": round(delta1, 1),
                 "分型面法兰": round(flange, 1), "地脚凸缘": round(foot, 1)},
        "内腔": {"宽(垂直轴剖面的横向)": round(cavity_w, 1),
                 "轴心以上高": round(cavity_h_above, 1),
                 "轴心以下深": round(cavity_h_below, 1),
                 "油池深(齿顶最低点到箱底)": round(pond_depth, 1),
                 "齿轮间隙": clearance},
        "轴承座": seat,
        "螺栓": {"地脚 df": f"M{df}", "轴承旁 d1": f"M{d1}", "箱盖箱座 d2": f"M{d2}",
                 "端盖 d3": f"M{d3}", "视孔盖 d4": f"M{d4}", "定位销 d": f"φ{pin}"},
        "数量": {"分型面螺栓": n_bolt, "地脚螺栓": n_foot, "定位销": 2},
        "提示": [
            "分型面必须通过所有轴中心线",
            "内腔宽度按最大齿轮齿顶圆 + 间隙，多级时逐级校核",
            "油面高度 = 大齿轮浸油 1~2 个齿高，油标中心与之齐平",
            "壁厚取整到 1mm，同一铸件尽量等壁厚",
        ],
    }
    return out


def _demo():
    # ZLY112 量级示例（中心距 112，三级），仅演示输出格式
    data = size_gearbox(
        a_mm=112,
        gear_tip_r=[95.0, 130.0, 160.0],
        bearings=[{"D": 80, "B": 18, "name": "6208"},
                  {"D": 90, "B": 20, "name": "6210"},
                  {"D": 110, "B": 22, "name": "6212"}],
    )
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    _demo()
