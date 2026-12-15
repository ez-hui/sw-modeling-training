# -*- coding: utf-8 -*-
"""把经验包安装进客户端的 skills 目录（让技能进入模型可见的技能清单）。

为什么要装：skill 只有在客户端的 skills 目录里（<skills>/<name>/SKILL.md）才会被列出、
才会被模型自动加载。放在普通工作目录里，模型"看不见"。

用法：
    python tools/install_skill.py                 # 自动选一个已存在的用户级 skills 目录
    python tools/install_skill.py --target "<目标 skills 目录>"
    python tools/install_skill.py --list          # 只看候选目录与是否已安装
    python tools/install_skill.py --dry-run       # 只打印将要做的事

装完：重启/重新加载客户端 → 新开会话问「用 SolidWorks 建一个 100×60×20 的长方体」
→ 第一句应有「已加载 sw-modeling-training」+ 开工卡（详见 安装与验收.md）。
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)                 # .../sw-modeling-training
NAME = "sw-modeling-training"

SKIP_DIRS = {"__pycache__", "out", "tmp", ".git"}
SKIP_FILES = {"sw_paths.json"}


def candidates():
    home = os.path.expanduser("~")
    return [
        os.environ.get("SW_TRAINING_SKILLS_DIR") or "",
        os.path.join(home, ".workbuddy", "skills"),
        os.path.join(home, ".openclaw", "skills"),
        os.path.join(home, ".agents", "skills"),
    ]


def pick_skills_dir():
    """优先选已存在的 skills 目录；都不存在则落到 ~/.workbuddy/skills（创建）。"""
    for c in candidates():
        if c and os.path.isdir(c):
            return c
    return os.path.join(os.path.expanduser("~"), ".workbuddy", "skills")


def installed_at(skills_dir):
    return os.path.isfile(os.path.join(skills_dir, NAME, "SKILL.md"))


def copy_skill(dest_root, dry=False):
    dest = os.path.join(dest_root, NAME)
    if os.path.realpath(dest) == os.path.realpath(PKG):
        print("[install] 目标就是当前目录，无需复制：%s" % dest)
        return dest
    n = 0
    if not dry:
        os.makedirs(dest, exist_ok=True)
    for dp, dirs, files in os.walk(PKG):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(dp, PKG)
        out_dir = dest if rel == "." else os.path.join(dest, rel)
        if not dry:
            os.makedirs(out_dir, exist_ok=True)
        for f in files:
            if f.endswith(".pyc") or f in SKIP_FILES:
                continue
            src = os.path.join(dp, f)
            if dry:
                print("  would copy", os.path.relpath(src, PKG))
            else:
                shutil.copy2(src, os.path.join(out_dir, f))
            n += 1
    print("[install] %s %s -> %s（%d 个文件）" % ("演练" if dry else "已复制", NAME, dest, n))
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description="把 sw-modeling-training 安装到客户端 skills 目录")
    ap.add_argument("--target", default="", help="skills 根目录（会把本包复制成 <target>/sw-modeling-training）")
    ap.add_argument("--list", action="store_true", help="列出候选 skills 目录与是否已安装")
    ap.add_argument("--dry-run", action="store_true", help="只打印，不复制")
    args = ap.parse_args(argv)

    if args.list:
        for c in candidates():
            if not c:
                continue
            print("%-52s %s %s" % (c, "存在" if os.path.isdir(c) else "不存在",
                                    "已装该技能" if installed_at(c) else ""))
        return 0

    skills_dir = args.target or pick_skills_dir()
    print("[install] 源包 :", PKG)
    print("[install] 目标 :", skills_dir)
    dest = copy_skill(skills_dir, dry=args.dry_run)
    if args.dry_run:
        return 0
    if not installed_at(skills_dir):
        print("[install] !! 失败：没找到 %s" % os.path.join(dest, "SKILL.md"))
        return 1
    print("")
    print("[install] 下一步：")
    print("  1) 重启 / 重新加载客户端，确认技能列表里出现 %s" % NAME)
    print("  2) 把 激活提示词.md 里的句子粘贴到 全局指令/自定义指令/记忆")
    print("  3) 新会话测试：用 SolidWorks 建一个 100×60×20 的长方体")
    print("     → 第一句必须是「已加载 sw-modeling-training」+ 开工卡；否则看 安装与验收.md 的排查表")
    return 0


if __name__ == "__main__":
    sys.exit(main())
