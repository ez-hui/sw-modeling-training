# -*- coding: utf-8 -*-
"""几何功能体检（草图审计的补充，2026-12-15 追加；2026-12-15 升级网格体积采样）。

为什么需要它：
    sketch_audit / sketch_guard 只检查“草图是否全定义/基准/尺寸链”，**看不见几何功能错误**。
    本机实例：测试箱座加强筋做成全高矩形柱，沿 Z 贯穿了轴承座与座孔——草图全定义、audit 全绿，
    但三个半圆座孔被加强筋填死；用户截图一眼看出，审计没查出来。几何体检直接量最终实体：

    1) 面网格体积采样（新增，主检查）：
       用 IFace2.GetTessTriangles 取整颗实体的三角网格（~4300 面，约 4s），
       在 Python 里做点-在-实体内判定（射线奇偶），支持：
         · --spec 里的 air_cylinders：功能孔 / 座孔 / 油道轴线圆柱体积，内部必须全是空气；
           沿轴向多站点 + 截面网格（中心/±70% 半径）采样 → 细筋填孔也能抓到（v5 坏模型 3 座孔各 8/140 点失败）；
         · air_boxes：内腔等长方体区域必须全空；
         · solid_points：加强筋/凸台/壁板/斜凸台楔形收口处必须为实体（v5 盲拉盲孔在此失败）。
    2) 命名射线贯通（保留，SelectByRay，快）：
       --clear-ray 期望整条射线无任何面命中（通孔/贯通开口）；
       --hit-ray   期望射线命中实体（缺失特征会失败）。
    3) 实体数（默认=1）、面数、体积、bbox 与期望/上一版对照。

为什么用网格采样而不是只看射线：
    布尔射线只回答“整条无限射线有没有命中”，对**盲孔**（油标尺孔斜插进腔、放油孔入腔）
    和**有限空腔**（内腔不能有料侵入）无法判断；网格采样可以判断空间中任意点的实/空。

用法：
    # 1) 推荐：旁挂 <零件>.audit.json 规格（可自动发现），一次跑全部功能检查
    python tools/geometry_audit.py "模型/测试箱座1.SLDPRT" --json out/geo.json

    # 2) 显式指定规格
    python tools/geometry_audit.py "模型/测试箱座1.SLDPRT" --spec "模型/测试箱座1.audit.json"

    # 3) 兼容旧用法：直接给射线
    python tools/geometry_audit.py "模型/测试箱座1.SLDPRT" \
        --clear-ray "座1孔轴,-300,-160,-20,1,0,0" \
        --hit-ray "底板,0,0,200,0,0,-1" --json out/geo.json

规格 JSON 字段（见 references/13/14/60 示例）：
{
  "expect": {"bodies":1,"faces":139,"faces_tol":4,"volume_mm3":5872411.7,"volume_tol_pct":0.5,
             "bbox_mm":[-150,-308,-160,150,308,0],"bbox_tol_mm":0.5},
  "air_cylinders": [{"label":"座1 轴承孔","p0":[-135,-160,-12],"axis":[1,0,0],
                     "length":270,"radius":24,"step":10,"fracs":[-0.7,0,0.7]}],
  "air_boxes": [{"label":"内腔","min":[-88,-252,-132],"max":[88,252,-6],"step":30}],
  "solid_points": [{"label":"座1 加强筋","p":[107,-160,-100]}]
}
· air_cylinders radius 是“采样圆柱”半径（建议取真实孔半径的 0.55~0.65 倍，确保采样点离孔壁有余量）；
  fracs 是截面网格相对半径的比例；中心点 (0,0) 默认包含（细筋/薄板堵中心也会被抓）。
· 退出码：0 全过；1 有失败；2 参数/环境错误。

本机实测（2026-12-15，测试箱座1）：
  v7/v8（修正加强筋 + 油标凸台 UpToBody）：air 点 0 失败、solid 点全中、单实体 139 面 5,872,411.7 mm³ → PASS；
  v5（加强筋全高贯穿座孔 + 油标凸台盲拉 12）：3 个座孔 air 圆柱各 8/140 点实心 + 楔形收口点为空 → FAIL。
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

try:
    from sw_bootstrap import ensure_sw_path  # noqa: E402
    ensure_sw_path()
    from sw_connect import mm, get_com_member as g  # noqa: E402
except (ImportError, RuntimeError) as _exc:
    print("[geometry_audit] ⛔ 环境不满足，无法体检：%s" % _exc)
    print("[geometry_audit] 处理：运行 python tools\\install_guide.py（必须弹窗，不要加 --no-gui）→ 装好底座 → "
          "重跑 check_env.py 判 L2 → 再重跑本体检。")
    print("[geometry_audit] 红线：缺环境时禁止用自建校验替代审计，禁止交付已建模型（SKILL §-3 / 第 5 要则）。")
    raise SystemExit(2)


# ---------------------------------------------------------------- 基础统计
def _volume_mm3(model):
    total = 0.0
    for body in (model.GetBodies2(0, False) or []):
        props = [float(v) for v in (g(body, "GetMassProperties", 7800.0) or [])]
        if len(props) >= 4:
            total += props[3]
    return round(total * 1e9, 2)


def _bbox_mm(model):
    boxes = []
    for body in (model.GetBodies2(0, False) or []):
        arr = [float(v) * 1000.0 for v in (g(body, "GetBodyBox") or [])]
        if len(arr) >= 6:
            boxes.append(arr)
    if not boxes:
        return None
    return ([round(min(b[i] for b in boxes), 2) for i in range(3)]
            + [round(max(b[i + 3] for b in boxes), 2) for i in range(3)])


def _face_count(model):
    return sum(len(g(b, "GetFaces") or []) for b in (model.GetBodies2(0, False) or []))


# ---------------------------------------------------------------- 三角网格 / 点内外
def _load_triangles(model):
    """IFace2.GetTessTriangles 批量取三角网格（mm），返回 (N,3,3) ndarray。"""
    import numpy as np
    chunks = []
    for body in (model.GetBodies2(0, False) or []):
        for face in (g(body, "GetFaces") or []):
            arr = face.GetTessTriangles(True)
            if not arr:
                continue
            a = np.asarray(arr, dtype=float) * 1000.0
            if a.size % 9 == 0:
                chunks.append(a.reshape(-1, 3, 3))
    if not chunks:
        raise RuntimeError("无法取得实体三角网格（GetTessTriangles 为空）")
    return np.concatenate(chunks, axis=0)


def _points_inside(points, tris, direction=(0.37139067, 0.55708601, 0.74278135)):
    """射线奇偶法判断点是否在实体内（单实体闭合网格）。返回 bool ndarray。"""
    import numpy as np
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    v0 = tris[:, 0]
    e1 = tris[:, 1] - v0
    e2 = tris[:, 2] - v0
    h = np.cross(d, e2)
    a = np.einsum("ij,ij->i", e1, h)
    ok = np.abs(a) > 1e-12
    inv = np.zeros_like(a)
    inv[ok] = 1.0 / a[ok]
    out = []
    for p in points:
        s = np.asarray(p, dtype=float) - v0
        u = inv * np.einsum("ij,ij->i", s, h)
        q = np.cross(s, e1)
        v = inv * (q @ d)
        t = inv * np.einsum("ij,ij->i", e2, q)
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-7)
        out.append(bool(int(hit.sum()) % 2))
    return np.asarray(out, dtype=bool)


def _cyl_points(spec):
    import numpy as np
    p0 = np.asarray(spec["p0"], dtype=float)
    ax = np.asarray(spec["axis"], dtype=float)
    ax = ax / np.linalg.norm(ax)
    ref = np.array([0.0, 0.0, 1.0]) if abs(ax[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(ax, ref)
    e1 = e1 / np.linalg.norm(e1)
    e2 = np.cross(ax, e1)
    length = float(spec["length"])
    rad = float(spec["radius"])
    step = float(spec.get("step", 8.0))
    nt = max(2, int(round(length / step)) + 1)
    fracs = spec.get("fracs", [-0.7, 0.0, 0.7])
    pts = []
    for t in np.linspace(0.0, length, nt):
        base = p0 + ax * t
        for fa in fracs:
            for fb in fracs:
                if fa * fa + fb * fb <= 0.85 * 0.85:
                    pts.append(base + e1 * (fa * rad) + e2 * (fb * rad))
    return np.asarray(pts, dtype=float)


def _box_points(spec):
    import numpy as np
    mn = np.asarray(spec["min"], dtype=float)
    mx = np.asarray(spec["max"], dtype=float)
    step = float(spec.get("step", 25.0))
    ns = [max(2, int(round((mx[i] - mn[i]) / step)) + 1) for i in range(3)]
    xs = np.linspace(mn[0], mx[0], ns[0])
    ys = np.linspace(mn[1], mx[1], ns[1])
    zs = np.linspace(mn[2], mx[2], ns[2])
    return np.asarray([[x, y, z] for x in xs for y in ys for z in zs], dtype=float)


# ---------------------------------------------------------------- 射线（保留兼容）
def parse_ray(text):
    parts = [p.strip() for p in str(text).split(",")]
    if len(parts) != 7:
        raise ValueError("射线格式应为 label,x,y,z,dx,dy,dz（mm）: %r" % (text,))
    label = parts[0]
    values = [float(v) for v in parts[1:]]
    return {"label": label, "x": values[0], "y": values[1], "z": values[2],
            "dx": values[3], "dy": values[4], "dz": values[5]}


def ray_hits(model, ray, tol_mm=0.05):
    """从起点沿方向打一条无限射线，命中任何面返回 True。"""
    model.ClearSelection2(True)
    try:
        hit = bool(model.Extension.SelectByRay(
            mm(ray["x"]), mm(ray["y"]), mm(ray["z"]),
            float(ray["dx"]), float(ray["dy"]), float(ray["dz"]),
            mm(tol_mm), 2, False, 0, 0))
    finally:
        model.ClearSelection2(True)
    return hit


def _check_expect(info, expect, problems):
    if not expect:
        return
    if "bodies" in expect and info["bodies"] != int(expect["bodies"]):
        problems.append("实体数=%d，期望=%d（有空碎实体/未合并）" % (info["bodies"], int(expect["bodies"])))
    if "faces" in expect:
        tol = int(expect.get("faces_tol", 0))
        if abs(info["faces"] - int(expect["faces"])) > tol:
            problems.append("面数=%d，期望=%d±%d" % (info["faces"], int(expect["faces"]), tol))
    if "volume_mm3" in expect:
        v = info["volume_mm3"]
        if "volume_tol_mm3" in expect:
            tol = float(expect["volume_tol_mm3"])
        else:
            tol = abs(float(expect["volume_mm3"])) * float(expect.get("volume_tol_pct", 1.0)) / 100.0
        if abs(v - float(expect["volume_mm3"])) > tol:
            problems.append("体积=%.1f，期望=%.1f±%.1f" % (v, float(expect["volume_mm3"]), tol))
    if "bbox_mm" in expect:
        tol = float(expect.get("bbox_tol_mm", 0.5))
        got = info["bbox_mm"] or []
        exp = [float(x) for x in expect["bbox_mm"]]
        if len(got) != 6 or any(abs(got[i] - exp[i]) > tol for i in range(6)):
            problems.append("bbox=%s，期望=%s±%.2f" % (got, exp, tol))


def audit_part(session, path, clear_rays=(), hit_rays=(), expect_bodies=1,
               spec=None, use_mesh=True):
    spec = spec or {}
    expect = spec.get("expect") or {}
    if "bodies" in expect:
        expect_bodies = int(expect["bodies"])
    model = session.open(path, read_only=True)
    problems = []
    try:
        bodies = len(model.GetBodies2(0, False) or [])
        info = {
            "part": os.path.basename(path),
            "bodies": bodies,
            "faces": _face_count(model),
            "volume_mm3": _volume_mm3(model),
            "bbox_mm": _bbox_mm(model),
        }
        if expect_bodies is not None and bodies != expect_bodies:
            problems.append("实体数=%d，期望=%d（有空碎实体/未合并）" % (bodies, expect_bodies))
        _check_expect(info, expect, problems)

        # ---- 1) 命名射线 ----
        rays = []
        for ray in clear_rays:
            hit = ray_hits(model, ray)
            rays.append({"label": ray["label"], "expect": "clear", "hit": hit})
            if hit:
                problems.append("贯通射线被挡: %s @(%.1f,%.1f,%.1f) dir(%.2f,%.2f,%.2f)"
                                % (ray["label"], ray["x"], ray["y"], ray["z"],
                                   ray["dx"], ray["dy"], ray["dz"]))
        for ray in hit_rays:
            hit = ray_hits(model, ray)
            rays.append({"label": ray["label"], "expect": "hit", "hit": hit})
            if not hit:
                problems.append("期望命中实体的射线无命中: %s @(%.1f,%.1f,%.1f)"
                                % (ray["label"], ray["x"], ray["y"], ray["z"]))
        info["rays"] = rays

        # ---- 2) 网格体积采样 ----
        air_cyl = spec.get("air_cylinders") or []
        air_boxes = spec.get("air_boxes") or []
        solid_pts = spec.get("solid_points") or []
        mesh_info = {"triangles": 0, "air_cylinders": [], "air_boxes": [], "solid_points": []}
        if use_mesh and (air_cyl or air_boxes or solid_pts):
            tris = _load_triangles(model)
            mesh_info["triangles"] = int(tris.shape[0])
            for c in air_cyl:
                pts = _cyl_points(c)
                inside = _points_inside(pts, tris)
                bad = int(inside.sum())
                rec = {"label": c["label"], "points": int(len(pts)), "blocked": bad}
                if bad:
                    examples = [tuple(round(float(v), 2) for v in p) for p in pts[inside][:3]]
                    rec["examples"] = examples
                    problems.append("空气圆柱内有实体: %s（%d/%d 点，例 %s）"
                                    % (c["label"], bad, len(pts), examples))
                mesh_info["air_cylinders"].append(rec)
            for b in air_boxes:
                pts = _box_points(b)
                inside = _points_inside(pts, tris)
                bad = int(inside.sum())
                rec = {"label": b["label"], "points": int(len(pts)), "blocked": bad}
                if bad:
                    examples = [tuple(round(float(v), 2) for v in p) for p in pts[inside][:3]]
                    rec["examples"] = examples
                    problems.append("空气区域内有实体: %s（%d/%d 点，例 %s）"
                                    % (b["label"], bad, len(pts), examples))
                mesh_info["air_boxes"].append(rec)
            if solid_pts:
                names = [q["label"] for q in solid_pts]
                pts = [q["p"] for q in solid_pts]
                inside = _points_inside(pts, tris)
                for nm, p, ok in zip(names, pts, inside):
                    mesh_info["solid_points"].append({"label": nm, "p": p, "inside": bool(ok)})
                    if not ok:
                        problems.append("期望实体点却为空: %s @%s" % (nm, p))
        info["mesh"] = mesh_info
        info["problems"] = problems
        info["status"] = "pass" if not problems else "fail"
        return info
    finally:
        try:
            session.sw.CloseDoc(model.GetTitle())
        except Exception:
            pass


def _find_sidecar_spec(path):
    base = os.path.splitext(path)[0]
    for cand in (base + ".audit.json",):
        if os.path.isfile(cand):
            return cand
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="几何功能体检：网格体积采样（空气/实体点）+ 射线贯通 + 实体数/体积/bbox/面数")
    parser.add_argument("paths", nargs="+", help="零件 .SLDPRT 文件")
    parser.add_argument("--clear-ray", action="append", default=[],
                        help="期望不命中的射线 label,x,y,z,dx,dy,dz (mm)")
    parser.add_argument("--hit-ray", action="append", default=[],
                        help="期望命中的射线 label,x,y,z,dx,dy,dz (mm)")
    parser.add_argument("--spec", default="", help="体检规格 JSON；缺省自动找 <零件>.audit.json")
    parser.add_argument("--expect-bodies", type=int, default=1, help="期望实体数（默认 1 单实体）")
    parser.add_argument("--no-mesh", action="store_true", help="跳过网格体积采样（只做射线）")
    parser.add_argument("--json", dest="json_out", default="", help="结果写入 JSON")
    args = parser.parse_args(argv)

    clear_rays = [parse_ray(t) for t in args.clear_ray]
    hit_rays = [parse_ray(t) for t in args.hit_ray]
    fixed_spec = None
    if args.spec:
        with open(args.spec, "r", encoding="utf-8") as fh:
            fixed_spec = json.load(fh)

    from sw_session import SolidWorksSession  # noqa: E402
    results = []
    with SolidWorksSession(version=None, max_documents=50) as session:
        for path in args.paths:
            if not os.path.isfile(path):
                raise SystemExit("路径不存在: %s" % path)
            spec = fixed_spec
            if spec is None:
                sp = _find_sidecar_spec(path)
                if sp:
                    with open(sp, "r", encoding="utf-8") as fh:
                        spec = json.load(fh)
                    print("使用规格: %s" % sp)
            results.append(audit_part(session, path, clear_rays, hit_rays,
                                      args.expect_bodies, spec, use_mesh=not args.no_mesh))

    ok = True
    for r in results:
        flag = "OK  " if r["status"] == "pass" else "FAIL"
        cnt_clear = sum(1 for x in r["rays"] if x["expect"] == "clear")
        cnt_hit = sum(1 for x in r["rays"] if x["expect"] == "clear" and x["hit"])
        m = r.get("mesh") or {}
        n_air = sum(x["points"] for x in (m.get("air_cylinders") or []) + (m.get("air_boxes") or []))
        n_bad = sum(x["blocked"] for x in (m.get("air_cylinders") or []) + (m.get("air_boxes") or []))
        n_solid = len(m.get("solid_points") or [])
        n_solid_bad = sum(1 for x in (m.get("solid_points") or []) if not x["inside"])
        print("%s %-28s 实体=%d 面=%d 体积=%.1f bbox=%s | 射线贯通=%d/%d | 网格三角=%d 空气点=%d 被堵=%d 固体点=%d(缺%d)%s" % (
            flag, r["part"], r["bodies"], r["faces"], r["volume_mm3"], r["bbox_mm"],
            cnt_clear - cnt_hit, cnt_clear, m.get("triangles", 0), n_air, n_bad,
            n_solid, n_solid_bad,
            ("｜" + "；".join(r["problems"])) if r["problems"] else ""))
        if r["status"] != "pass":
            ok = False
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump({"results": results}, fh, ensure_ascii=False, indent=1)
        print("结果已写入 %s" % args.json_out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
