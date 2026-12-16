# -*- coding: utf-8 -*-
"""环境判级入口（check_env）：L2 / L1 / L1.5 / L0 四档，并给出下一步。

用法：
    python tools/check_env.py                  # 只判级 + 打印建议
    python tools/check_env.py --guide          # 无底座时直接调用 install_guide
    python tools/check_env.py --json           # 机器可读
    python tools/check_env.py --simulate-no-base  # 演示/测试：假装底座不存在

四档：
    L2   有底座（solidworks-automation）        → 直接按 §-1 开工门建模
    L1   无底座，但有自研 tools/sw_min          → 用 sw_min 建模
    L1.5 有 SW+Python 但无底座                   → ⛔ 禁止开工：必须 install_guide 弹窗引导 + 停止
    L0   连 SW / Python 都没有                   → ⛔ 禁止开工：指令单模式（输出步骤，不自动建模）

返回码：0 = 可直接建模（L2/L1）；1 = 禁止开工（L1.5/L0：必须按 SKILL §-3 弹窗引导并输出阻断卡）
"""
from __future__ import annotations

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def has_sw():
    """SolidWorks 是否可被 COM 调用（查注册表 ProgID，不起进程）。"""
    try:
        import winreg
    except Exception:
        return False
    for view in (0, getattr(winreg, "KEY_WOW64_64KEY", 0)):
        try:
            key = winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "SldWorks.Application", 0,
                                 winreg.KEY_READ | view)
            winreg.CloseKey(key)
            return True
        except OSError:
            continue
    return False


def has_pywin32():
    try:
        import win32com.client  # noqa: F401
        return True
    except Exception:
        return False


def find_base_scripts():
    """找底座 scripts 目录（复用 sw_bootstrap 的查找顺序）。"""
    try:
        from sw_bootstrap import find_scripts
        return find_scripts()
    except Exception:
        return None


def has_sw_min():
    return os.path.isdir(os.path.join(HERE, "sw_min"))


def detect(simulate_no_base=False):
    sw = has_sw()
    pywin = has_pywin32()
    base = None if simulate_no_base else find_base_scripts()
    swmin = has_sw_min()

    if not sw or not pywin:
        tier = "L0"
    elif base:
        tier = "L2"
    elif swmin:
        tier = "L1"
    else:
        tier = "L1.5"

    return {
        "solidworks": sw,
        "python": "%s.%s" % (sys.version_info.major, sys.version_info.minor),
        "pywin32": pywin,
        "base_skill": base,
        "sw_min": swmin,
        "tier": tier,
    }


def advice(r):
    t = r["tier"]
    if t == "L2":
        return ["直接建模：按 SKILL.md §-1 开工门（先出开工卡）→ 用底座 API 建模"]
    if t == "L1":
        return ["用自研 tools/sw_min 建模（按 §-1 开工门）"]
    if t == "L1.5":
        return ["⛔ 禁止开工（不是灰色地带）：不输出开工卡、不调用任何 SW API / 自写 win32com / COM；禁止用自建校验替代审计",
                "必须立即运行：python tools/install_guide.py —— 弹窗（不要加 --no-gui）+ 桌面生成安装说明",
                "然后停止：按 SKILL.md §-3 输出阻断卡，等用户决定装底座或改用 L0 指令单",
                "装完：重新加载客户端 → 重跑 python tools/check_env.py → 判 L2 后才按 SKILL.md §-1 开工卡建模"]
    return ["⛔ 禁止开工：缺少 SolidWorks 或 pywin32 → 走 L0 指令单模式（按 references/90-L0指令单模式.md 输出，不调用 API）",
            "（需要自动建模：装 SolidWorks + Python + pywin32，再重跑本脚本）"]


def render(r):
    def mark(b):
        return "OK " if b else "-- "

    lines = ["[check_env] 环境检查",
             "  %s SolidWorks 可启动      %s" % (mark(r["solidworks"]), r["solidworks"]),
             "  %s Python                %s" % (mark(True), r["python"]),
             "  %s pywin32                %s" % (mark(r["pywin32"]), r["pywin32"]),
             "  %s 底座 skill（scripts）   %s" % (mark(bool(r["base_skill"])), r["base_skill"] or "未找到"),
             "  %s 自研 sw_min            %s" % (mark(r["sw_min"]), r["sw_min"]),
             "",
             "判定：%s" % r["tier"]]
    if r["tier"] in ("L1.5", "L0"):
        lines.append("结论：⛔ %s 禁止开工 —— 不出开工卡、不调用任何 SW API（含 raw win32com/COM），必须按 SKILL §-3 处理。" % r["tier"])
    for line in advice(r):
        lines.append("下一步：%s" % line)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--guide", action="store_true", help="无底座（L1.5）时直接调 install_guide")
    ap.add_argument("--simulate-no-base", action="store_true")
    args = ap.parse_args(argv)

    r = detect(args.simulate_no_base)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print(render(r))

    if args.guide and r["tier"] == "L1.5":
        import install_guide
        install_guide.main([])
    return 0 if r["tier"] in ("L2", "L1") else 1


if __name__ == "__main__":
    raise SystemExit(main())
