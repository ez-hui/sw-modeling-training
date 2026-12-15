# -*- coding: utf-8 -*-
"""case-012 对照案例：非对称件（包络角点＝原点起笔，尺寸从该角并联引出）。

正例 A：矩形 (0,0)~(200,100)，左下角=原点 → 尺寸 D1/D2 都从同一角点引出 → datum=左下角(0,0) → guard OK
反例 B：同矩形 + 中间构造线 x=120，两个水平尺寸首尾相接（0→120、120→200）→ 基准不唯一 + 串联尺寸链 → guard 拒

注意：AddDimension2 会弹「修改」对话框阻塞脚本，本脚本用后台线程自动点「确定」
（不要在脚本里改用户设置；若对话框不出现，线程会自行退出）。

运行（SolidWorks 开着）：
    python demo.py
产物：_asym_ok.SLDPRT / _asym_bad_chain.SLDPRT（同目录）
"""
import ctypes
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools"))

from sw_bootstrap import ensure_sw_path  # noqa: E402
ensure_sw_path()

from sw_connect import get_com_member as g  # noqa: E402


def mm(v):
    return float(v) / 1000.0          # 毫米 → 米
from sw_part import sketch, extrude_boss  # noqa: E402
from sw_connect import create_empty_dispatch_variant as EV  # noqa: E402
from sw_session import SolidWorksSession  # noqa: E402
from sw_sketch_quality import inspect_sketch, fully_define_sketch  # noqa: E402
from sketch_guard import (  # noqa: E402
    require_defined, check_sketch, analyze_dimensions, construction_centerline,
)


def ensure_defined(m):
    rec = inspect_sketch(g(m.SketchManager, "ActiveSketch"))
    if rec["constrained_status"] != 3:
        fully_define_sketch(m)


def report(m, label, symmetric):
    sk = g(m.SketchManager, "ActiveSketch")
    an = analyze_dimensions(sk)
    rec = check_sketch(sk, symmetric=symmetric)
    print("[%s]" % label)
    print("  datum=%s(%s)  串联链=%d  构造中心线=%s  全定义=%s" % (
        an["datum"]["kind"], an["datum"]["label"], len(an["chained"]),
        construction_centerline(sk), rec["status"] == 3))
    for c in an["chained"]:
        print("    串联链 %s向 @(%g,%g): %s" % (
            c["orientation"], c["at_mm"][0], c["at_mm"][1], " + ".join(c["dims"])))
    for p in rec["problems"]:
        print("    ✗", p)
    return rec


def _dismiss_modify_dialog(stop, seen):
    """后台盯「修改」对话框（AddDimension2 弹出），PostMessage 点确定。"""
    try:
        import win32con
        import win32gui
        import win32process
        import psutil
    except Exception:
        return
    pids = [p.pid for p in psutil.process_iter() if p.name().lower() == "sldworks.exe"]
    while not stop.is_set():
        def _cb(h, _):
            try:
                _, pid = win32process.GetWindowThreadProcessId(h)
            except Exception:
                return True
            if pid in pids and win32gui.IsWindowVisible(h) \
                    and win32gui.GetClassName(h) == "#32770" \
                    and win32gui.GetWindowText(h) in ("修改", "Modify"):
                seen.append(win32gui.GetWindowText(h))
                ctypes.windll.user32.PostMessageW(h, win32con.WM_COMMAND, 1, 0)
            return True
        try:
            win32gui.EnumWindows(_cb, None)
        except Exception:
            return
        time.sleep(0.08)


def main():
    with SolidWorksSession(version=None, max_documents=40) as s:
        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(str(g(doc, "GetTitle")))
            except Exception:
                pass

        # ---------- 正例 A：角点矩形，左下角=原点 ----------
        m = s.new_part()
        with sketch(m, "前视基准面") as sk:
            m.SketchManager.CreateCornerRectangle(0.0, 0.0, 0.0, mm(200.0), mm(100.0), 0.0)
            ensure_defined(m)
            report(m, "A 非对称正例 角点矩形 (0,0)~(200,100)", False)
            require_defined(m, symmetric=False, label="A 非对称角点矩形")
        extrude_boss(m, sk, mm(10.0))
        s.save(m, os.path.join(HERE, "_asym_ok.SLDPRT"))

        # ---------- 反例 B：两个水平尺寸串联（0→120、120→200） ----------
        m = s.new_part()
        with sketch(m, "前视基准面") as sk:
            m.SketchManager.CreateCornerRectangle(0.0, 0.0, 0.0, mm(200.0), mm(100.0), 0.0)
            sm = m.SketchManager
            sm.AddToDB = True
            seg = sm.CreateLine(mm(120.0), 0.0, 0.0, mm(120.0), mm(100.0), 0.0)
            try:
                seg.ConstructionGeometry = True
            except Exception:
                pass
            sm.AddToDB = False

            def segs():
                return list(g(g(m.SketchManager, "ActiveSketch"), "GetSketchSegments") or [])

            def select(idxs):
                m.ClearSelection2(True)
                sl = segs()
                for k, i in enumerate(idxs):
                    sl[i].Select4(k > 0, EV())

            stop, seen = threading.Event(), []
            watcher = threading.Thread(target=_dismiss_modify_dialog, args=(stop, seen), daemon=True)
            watcher.start()
            try:
                select([1, 4])                    # 左边线 + 中间构造线
                m.AddDimension2(mm(60.0), mm(-20.0), 0.0)
                select([4, 3])                    # 中间构造线 + 右边线
                m.AddDimension2(mm(160.0), mm(-20.0), 0.0)
            finally:
                stop.set()
                watcher.join(timeout=3)
                m.ClearSelection2(True)
            print("  (AddDimension2 修改对话框: %s)" % (seen or "未出现"))
            report(m, "B 反例 两水平尺寸串联 (0→120、120→200)", False)
            require_defined(m, symmetric=False, label="B 串联尺寸链", raise_on_fail=False)
        s.save(m, os.path.join(HERE, "_asym_bad_chain.SLDPRT"))

        for doc in list(g(s.sw, "GetDocuments") or []):
            try:
                s.sw.CloseDoc(str(g(doc, "GetTitle")))
            except Exception:
                pass
    print("done")


if __name__ == "__main__":
    main()
