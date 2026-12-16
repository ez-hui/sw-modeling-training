# -*- coding: utf-8 -*-
"""无底座引导（待做栏 1 的执行端）：弹窗 + 桌面《如何安装 SolidWorks 自动化技能》。

触发：本机没有任何 SolidWorks 自动化能力（L0，或 L1 但用户想用现成能力）。
行为（按客户端能力降级）：
  1) 有 GUI → 弹信息窗口（标题 + 说明 + 【查看安装方法】【先用指令单模式】两个按钮）
  2) 无论有无 GUI → 在桌面生成 txt 说明（只写 5 段：是什么 / 从哪下 / 怎么装 / 怎么验 / 许可证）
  3) 桌面写入失败 → 回退当前目录，并打印绝对路径
合规：只给名称、用途、原始仓库链接与步骤；不复制对方正文，不打包、不镜像。

用法：
    python tools/install_guide.py                 # 正常：弹窗（若可行）+ 写桌面
    python tools/install_guide.py --out <目录>     # 指定输出目录（测试用）
    python tools/install_guide.py --html         # 同时生成可点链接的 .html 版说明
    python tools/install_guide.py --no-gui --test-only   # 仅自动化测试：无弹窗；单独 --no-gui 会被拒绝（退出码 2）

⚠ 规范：L1.5/L0 必须弹窗引导并停止（SKILL §-3）；禁止用 --no-gui 绕过弹窗、禁止引导后继续建模。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

REPO = "https://github.com/wzyn20051216/solidworks-automation-skill"
RELEASE = REPO + "/releases"
VERSION = "v2.2.0"

FILENAME = "如何安装 SolidWorks 自动化技能.txt"

BODY = """如何安装 SolidWorks 自动化技能
================================

一、它是什么
SolidWorks 自动化技能（solidworks-automation）是一个 AI Skill + 工具包，
让 Codex / Claude / Cursor 等 Agent 能通过自然语言驱动真实的 SolidWorks
（零件、孔槽、装配、工程图、导出与复核）。本经验包（建模要则 / 检查器 / 案例）
是最上层的规则，需要它作为“底座”才能自动建模。

二、从哪下载
原始仓库：{repo}
发布页  ：{release}
当前版本：{version}
（只从上面的官方仓库与 Releases 下载；不要用来路不明的转载包）

三、怎么装（三步）
1. 打开 Releases，下载 skill 压缩包（zip）。
2. 解压到客户端的 skills 目录，例如：
     ~/.openclaw/skills/solidworks-automation/
   或 ~/.agents/skills/solidworks-automation/
3. 重启或重新加载客户端（让技能被识别）。

四、装完怎么验证
1. 在技能目录里运行自检：python scripts/sw_preflight.py
2. 再让 Agent 建一个 20×20×10 的方块：能建出来并保存，即算可用。
3. 重新加载客户端，回到经验包目录重跑：python tools/check_env.py
   —— 判定为 L2 才按 SKILL.md §-1 开工门自动建模；仍为 L1.5/L0 则按
   references/90-L0指令单模式.md 走指令单模式（手工照做）。

五、许可证与来源
MIT License — Copyright (c) 2026 SolidWorks Automation Skill Contributors
本经验包不包含该技能的任何代码，仅提供出处与安装指引。
""".format(repo=REPO, release=RELEASE, version=VERSION)


def desktop_dir():
    """取真实桌面路径（兼容 OneDrive 重定向、中文“桌面”）；失败返回 None。

    主用 ctypes SHGetKnownFolderPath（Unicode，无子进程）；失败退回环境变量。
    """
    try:
        import ctypes
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                        ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]

        u = uuid.UUID("{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}")   # FOLDERID_Desktop
        fid = GUID(u.time_low, u.time_mid, u.time_hi_version,
                   (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        buf = ctypes.c_wchar_p()
        res = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(fid), 0, None, ctypes.byref(buf))
        if res == 0 and buf.value:
            path = buf.value
            try:
                ctypes.windll.ole32.CoTaskMemFree(buf)
            except Exception:
                pass
            if os.path.isdir(path):
                return path
    except Exception:
        pass

    for env in ("USERPROFILE", "HOME"):
        base = os.environ.get(env)
        if not base:
            continue
        for name in ("Desktop", "桌面"):
            cand = os.path.join(base, name)
            if os.path.isdir(cand):
                return cand
    return None


def write_guide(target_dir):
    """写说明文件；返回实际路径（失败时回退当前目录）。"""
    text = BODY
    candidates = [d for d in (target_dir, desktop_dir(), os.getcwd()) if d]
    for d in candidates:
        try:
            os.makedirs(d, exist_ok=True)
            path = os.path.join(d, FILENAME)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            return path
        except Exception:
            continue
    return None


def write_guide_html(txt_path):
    """在 txt 同目录生成可点链接的 HTML 版说明；返回路径或 None。"""
    if not txt_path:
        return None
    try:
        import html as _html
        folder = os.path.dirname(os.path.abspath(txt_path))
        out = os.path.join(folder, os.path.splitext(os.path.basename(txt_path))[0] + ".html")
        body = _html.escape(BODY)
        repo_h = _html.escape(REPO, quote=True)
        rel_h = _html.escape(RELEASE, quote=True)
        css = ("body{font-family:'Microsoft YaHei',sans-serif;max-width:860px;margin:24px auto;"
               "padding:0 16px;line-height:1.65;color:#222}h1{font-size:22px}"
               "pre{white-space:pre-wrap;background:#f6f8fa;padding:16px;border-radius:8px;"
               "font-family:Consolas,'Microsoft YaHei',monospace;font-size:14px}"
               "a{color:#0969da}")
        page = ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                "<title>如何安装 SolidWorks 自动化技能</title>"
                "<style>" + css + "</style></head><body>"
                "<h1>如何安装 SolidWorks 自动化技能</h1>"
                "<p>原始仓库：<a href='" + repo_h + "' target='_blank'>" + repo_h + "</a><br>"
                "发布页（Releases）：<a href='" + rel_h + "' target='_blank'>" + rel_h + "</a></p>"
                "<pre>" + body + "</pre>"
                "<p>本说明由开源经验包 sw-modeling-training（MIT）生成；solidworks-automation 为第三方 MIT 项目，"
                "本包不包含其代码。</p></body></html>")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(page)
        return out
    except Exception:
        return None


def popup(text_path):
    """有 GUI 时弹信息窗口；返回 'open' / 'manual' / None（弹窗不可用）。

    先试 tkinter（有则用），没有则用 Windows 自带 MessageBoxW（ctypes，不依赖 tkinter）。
    """
    title = "检测到未安装 SolidWorks 自动化技能"
    msg = ("本经验包是规则层，需要底座（SolidWorks 自动化技能）才能自动建模。\n"
           "安装完成并重跑 check_env 判到 L2 之前，Agent 不得开始建模。\n\n"
           "· 点【是】：查看安装说明（已写到桌面，见下方路径）\n"
           "· 点【否】：先用「指令单模式」（我输出逐步建模指令，不自动建模）\n\n"
           "说明文件：%s" % (text_path or "（写入失败）"))
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        ans = messagebox.askyesno(title, msg)
        root.destroy()
        return "open" if ans else "manual"
    except Exception:
        pass
    try:
        import ctypes
        MB_YESNO, MB_ICONQUESTION = 0x4, 0x20
        res = ctypes.windll.user32.MessageBoxW(0, msg, title, MB_YESNO | MB_ICONQUESTION)
        if res == 6:      # IDYES
            return "open"
        if res == 7:      # IDNO
            return "manual"
    except Exception:
        pass
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-gui", action="store_true", help="不弹窗（仅测试；必须同时加 --test-only）")
    ap.add_argument("--test-only", action="store_true", help="确认仅用于自动化测试（配合 --no-gui）")
    ap.add_argument("--out", default="", help="指定输出目录（缺省：桌面）")
    ap.add_argument("--html", action="store_true", help="同时在同目录生成可点链接的 .html 版说明")
    args = ap.parse_args(argv)

    if args.no_gui and not args.test_only:
        print("[guide] 拒绝：按 SKILL §-3，L1.5/L0 引导必须弹窗；禁止用 --no-gui 绕过。")
        print("[guide] 请直接运行：python tools/install_guide.py")
        print("[guide] （--no-gui 仅限自动化测试，且必须同时加 --test-only）")
        return 2

    path = write_guide(args.out or None)
    print("[guide] 说明文件:", path or "写入失败")
    if args.html:
        hp = write_guide_html(path)
        print("[guide] HTML 版:", hp or "生成失败")

    mode = None
    if not args.no_gui:
        mode = popup(path)
        print("[guide] 弹窗结果:", mode or "不可用（无 GUI / 被拒绝）")

    if mode is None or args.no_gui:
        print("-" * 60)
        print(BODY)

    if mode == "manual":
        print("[guide] 已选指令单模式：按 references/90-L0指令单模式.md 输出建模指令单（L0）")

    if mode == "open":
        try:
            os.startfile(path)  # noqa: S606 — 打开 txt 给用户看
        except Exception:
            pass
    print("[guide] 按 §-3：引导完成 → 输出阻断卡并停止；判到 L2 前禁止调用任何 SW API / raw COM 建模。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
