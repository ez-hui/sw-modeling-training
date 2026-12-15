# -*- coding: utf-8 -*-
"""总装配：箱座+箱盖+三轴+齿轮+轴承+挡油环+端盖+键+联轴器+视孔盖，并做干涉检查。"""
import json
import math
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gb import *          # noqa
from sw_session import SolidWorksSession
from sw_assembly import add_component, get_interference_detection

OUT = os.environ.get("GB_OUT", r"out/assembly")
CHG = os.path.join(OUT, "更改零件位")
SRC = os.environ.get("GB_STD", r"out/parts")
A = os.path.join(SRC, "A零件")

COPY = {
    "CS-04_大齿轮2": os.path.join(A, "CS-04_大齿轮2.SLDPRT"),
    "CS-05_大齿轮4": os.path.join(A, "CS-05_大齿轮4.SLDPRT"),
    "CS-11-01_挡油环φ80": os.path.join(A, "CS-11-01_挡油环.SLDPRT"),
    "CS-11-02_挡油环φ85": os.path.join(A, "CS-11-02_挡油环.SLDPRT"),
    "CS-11-03_挡油环φ100": os.path.join(A, "CS-11-03_挡油环.SLDPRT"),
    "CS-12_视孔盖": os.path.join(A, "CS-12_视孔盖.SLDPRT"),
    "轴承6208": os.path.join(SRC, "轴承", "GB╱T 276-2013[深沟球轴承[60000]6208].sldprt"),
    "轴承6209": os.path.join(SRC, "轴承", "GB╱T 276-2013[深沟球轴承[60000]6209].sldprt"),
    "轴承6211": os.path.join(SRC, "轴承", "GB╱T 276-2013[深沟球轴承[60000]6211].sldprt"),
    "键10x8x50": os.path.join(SRC, "A型平键", "高速轴 GB╱T 1096-2003[普通平键 A型键 10×8×50].sldprt"),
    "键14x9x50": os.path.join(SRC, "A型平键", "中间 GB╱T 1096-2003[普通平键 A型键 14×9×50].sldprt"),
    "键18x11x70": os.path.join(SRC, "A型平键", "低速轴GB╱T 1096-2003[普通平键 A型键 18×11×70].sldprt"),
    "键14x9x70": os.path.join(SRC, "A型平键", "低速轴 GB╱T 1096-2003[普通平键 A型键 14×9×70].sldprt"),
    "联轴器LT6": os.path.join(SRC, "联轴器", "GB╱T 4323-2002[基本型弹性套柱销联轴器(LT型)LT6联轴器YA38×60／32×60 GB／T 4323-2017].sldprt"),
    "联轴器LT7": os.path.join(SRC, "联轴器", "GB╱T 4323-2002[基本型弹性套柱销联轴器(LT型)LT7联轴器YA45×84／45×84 GB／T 4323-2017].sldprt"),
}

# 齿轮啮合相位
ALPHA1 = 180.928          # 高速轴：齿轮1 齿槽对准齿轮2 的齿
BACKLASH = 0.08
ALPHA3 = -1.098           # 低速轴+齿轮4
BL3 = 0.25                # 齿轮3-4 侧隙
LOG = []


def copy_parts():
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(CHG, exist_ok=True)
    for name, src in COPY.items():
        if not os.path.exists(src):
            print(f"  [MISS] {name}: {src}", flush=True)
            continue
        dst = os.path.join(OUT, name + ".SLDPRT")
        if os.path.abspath(src) != os.path.abspath(dst):
            shutil.copy2(src, dst)
    print("  复制完成", flush=True)


def rot(axis, deg):
    a = math.radians(deg)
    c, s_ = math.cos(a), math.sin(a)
    if axis == "x":
        return [[1, 0, 0], [0, c, -s_], [0, s_, c]]
    if axis == "y":
        return [[c, 0, s_], [0, 1, 0], [-s_, 0, c]]
    return [[c, -s_, 0], [s_, c, 0], [0, 0, 1]]


def mul(A_, B_):
    return [[sum(A_[i][k] * B_[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def place(asm, comp, Rm, t):
    from win32com.client import VARIANT
    import pythoncom
    # SW 的 ArrayData 旋转块按"行向量"解释，等价于 R^T，这里统一转置
    Rt = [[Rm[j][i] for j in range(3)] for i in range(3)]
    data = [Rt[0][0], Rt[0][1], Rt[0][2],
            Rt[1][0], Rt[1][1], Rt[1][2],
            Rt[2][0], Rt[2][1], Rt[2][2],
            t[0] / 1000.0, t[1] / 1000.0, t[2] / 1000.0, 1.0, 0.0, 0.0, 0.0]
    xf = comp.Transform2
    xf.ArrayData = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, data)
    try:
        ok = bool(comp.SetTransformAndSolve2(xf))
    except Exception:
        ok = False
    return ok


def put(asm, path, Rm, t, label):
    if not os.path.exists(path):
        LOG.append((label, "缺文件"))
        print(f"  [MISS] {label}", flush=True)
        return None
    comp = add_component(asm, path, 0, 0, 0, sw=None)
    if comp is None:
        LOG.append((label, "加组件失败"))
        print(f"  [ERR] {label}", flush=True)
        return None
    ok = place(asm, comp, Rm, t)
    LOG.append((label, "ok" if ok else "定位失败"))
    print(f"  [{'OK ' if ok else 'ERR'}] {label}", flush=True)
    return comp


def key_place(asm, path, label, y_axis, x_c, r_shaft, t1, b_key, h_key, theta=0.0):
    """按包围盒判断键的姿态，放到轴上方键槽内。"""
    if not os.path.exists(path):
        print(f"  [MISS] {label}", flush=True)
        return
    comp = add_component(asm, path, 0, 0, 0, sw=None)
    if comp is None:
        print(f"  [ERR] {label}", flush=True)
        return
    md = g(comp, "GetModelDoc2")
    bx = [float(v) for v in (box_mm(md) or [])]
    dims = [bx[3] - bx[0], bx[4] - bx[1], bx[5] - bx[2]]
    # 长→X，高→Y，宽→Z
    li = dims.index(max(dims))
    rest = [i for i in range(3) if i != li]
    hi = rest[0] if dims[rest[0]] < dims[rest[1]] else rest[1]
    wi = rest[0] if hi == rest[1] else rest[1]
    Rm = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
    for src_i, dst_i in ((li, 0), (hi, 1), (wi, 2)):
        Rm[dst_i][src_i] = 1
    ctr = [(bx[i] + bx[i + 3]) / 2.0 for i in range(3)]
    # 键底面在轴槽底 y = r - t1，键高 h → 中心 y = r - t1 + h/2
    dc = (r_shaft - t1) + h_key / 2.0 - ctr[hi]
    a = math.radians(theta)
    t = [x_c - ctr[li], y_axis + dc * math.cos(a), dc * math.sin(a)]
    t[2] = 0.0 - ctr[wi] * 0.0
    Rtot = mul(rot("x", theta), Rm)
    ok = place(asm, comp, Rtot, (t[0], t[1], t[2]))
    LOG.append((label, "ok" if ok else "定位失败"))
    print(f"  [{'OK ' if ok else 'ERR'}] {label} bbox={[round(d,1) for d in dims]}", flush=True)


def main():
    copy_parts()
    asm_path = os.path.join(OUT, "减速器总装.SLDASM")
    with SolidWorksSession(version=None) as s:
        s.sw.Visible = True
        asm = s.new_assembly()
        P = lambda n: os.path.join(OUT, n + ".SLDPRT")
        I = rot("x", 0)

        # 主机件
        put(asm, P("箱座"), I, (-SHIFT, 0, 0), "箱座")
        put(asm, P("箱盖"), I, (-SHIFT, 0, 0), "箱盖")

        # 轴系
        put(asm, os.path.join(CHG, "CS-01_高速轴.SLDPRT"), rot("x", ALPHA1 + BACKLASH),
            (0, 0, 0), "CS-01 高速轴")
        put(asm, os.path.join(CHG, "CS-02_中间轴.SLDPRT"), I, (0, 125, 0), "CS-02 中间轴")
        put(asm, os.path.join(CHG, "CS-03_低速轴.SLDPRT"), rot("x", ALPHA3 - BL3),
            (0, 260, 0), "CS-03 低速轴")

        # 大齿轮（Z→X）
        Ry = rot("y", 90)
        put(asm, P("CS-04_大齿轮2"), Ry, (14.5, 125, 0), "CS-04 大齿轮2")
        put(asm, P("CS-05_大齿轮4"), mul(rot("x", ALPHA3 - BL3), Ry), (85.0, 260, 0), "CS-05 大齿轮4")

        # 轴承
        for a in AX:
            xl, xr = BRG_L[a["no"]], BRG_R[a["no"]]
            put(asm, P("轴承" + a["code"]), I,
                ((xl[0] + xl[1]) / 2.0, a["y"], 0), f"{a['code']} 左")
            put(asm, P("轴承" + a["code"]), I,
                ((xr[0] + xr[1]) / 2.0, a["y"], 0), f"{a['code']} 右")

        # 挡油环
        ring = {1: "CS-11-01_挡油环φ80", 2: "CS-11-02_挡油环φ85", 3: "CS-11-03_挡油环φ100"}
        for a in AX:
            y = a["y"]
            put(asm, P(ring[a["no"]]), I, (-2.7, y, 0), f"挡油环{a['no']}-左")
            put(asm, P(ring[a["no"]]), rot("y", 180), (174.9, y, 0), f"挡油环{a['no']}-右")

        # 端盖
        Ry90, RyN90 = rot("y", 90), rot("y", -90)
        caps = [
            ("CS-08-01_透盖φ80", 1, -1), ("CS-09-01_闷盖φ80", 1, 1),
            ("CS-09-02_闷盖φ85", 2, -1), ("CS-09-02_闷盖φ85", 2, 1),
            ("CS-09-03_闷盖φ100", 3, -1), ("CS-08-02_透盖φ100", 3, 1),
        ]
        for name, no, side in caps:
            a = AX[no - 1]
            xf = boss_face_x(no, side)
            put(asm, os.path.join(CHG, name + ".SLDPRT"),
                Ry90 if side < 0 else RyN90, (xf, a["y"], 0),
                f"{name} {'左' if side < 0 else '右'}")

        # 键（X 长、Y 高、Z 宽）
        key_place(asm, P("键10x8x50"), "键10x8x50 高速轴-联轴器", 0.0, -73.0, 16.0, 5.0, 10, 8, ALPHA1 + BACKLASH)
        key_place(asm, P("键14x9x50"), "键14x9x50 中间轴-齿轮2", 125.0, 42.0, 25.0, 5.5, 14, 9)
        key_place(asm, P("键18x11x70"), "键18x11x70 低速轴-齿轮4", 260.0, 120.0, 32.5, 7.0, 18, 11, ALPHA3 - BL3)
        key_place(asm, P("键14x9x70"), "键14x9x70 低速轴-联轴器", 260.0, 256.0, 22.5, 5.5, 14, 9, ALPHA3 - BL3)

        # 联轴器
        put(asm, P("联轴器LT6"), rot("x", ALPHA1 + BACKLASH + 71.8), (-116.5, 0, 0), "LT6 联轴器")
        put(asm, P("联轴器LT7"), rot("x", ALPHA3 - BL3 + 71.8), (317.3, 260, 0), "LT7 联轴器")

        # 视孔盖
        put(asm, P("CS-12_视孔盖"), rot("z", 90), (146, 167.5, 142.0), "视孔盖")
        # 油标：头部朝外，轴线 -Y
        put(asm, P("CS-14_杆式油标M16"), rot("z", -90), (40, 399, -90), "杆式油标M16")

        try:
            asm.ForceRebuild3(False)
        except Exception:
            pass
        asm.ViewZoomtofit2()
        print("  保存:", s.save(asm, asm_path), flush=True)

        # 干涉检查
        try:
            rep = get_interference_detection(asm)
            items = rep.get("items") or []
            print(f"\n=== 干涉检查：{len(items)} 处 ===", flush=True)
            for it in items[:40]:
                print("   ", json.dumps(it, ensure_ascii=False)[:300], flush=True)
            with open(os.path.join(OUT, "干涉检查.json"), "w", encoding="utf-8") as fh:
                json.dump(rep, fh, ensure_ascii=False, indent=1)
        except Exception as e:
            print("  干涉检查失败:", repr(e), flush=True)

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "asm_log.json"),
              "w", encoding="utf-8") as fh:
        json.dump(LOG, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
