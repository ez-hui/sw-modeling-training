# -*- coding: utf-8 -*-
"""三处同步（一条命令）：E 盘源包 → C 盘已安装 skills 目录 → E 盘发布目录 + zip。

用户约定（2026-12-15）：每次改动经验包后，「C 盘 skills 目录」「E 盘源目录」「E 盘发布包」
必须同时是最新的。改完东西就运行：

    python tools\\sync_all.py

默认路径：
    源      本包目录（或 --src / SW_TRAINING_SRC）
    已安装  %USERPROFILE%/.workbuddy/skills/sw-modeling-training
    发布    <源目录上级>/发布/sw-modeling-training（+ sw-modeling-training-v1.0.zip）

可选项：--src/--install/--publish/--no-install/--no-publish/--check（只校验不复制）。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
NAME = "sw-modeling-training"

SKIP_DIRS = {"__pycache__", "out", "tmp", ".git"}
SKIP_FILES = {"sw_paths.json"}


def pick_src(arg):
    cands = [arg, os.environ.get("SW_TRAINING_SRC"), PKG]
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "SKILL.md")):
            return os.path.abspath(c)
    raise SystemExit("找不到源包（SKILL.md）：%r" % arg)


def copy_tree(src, dst, dry=False):
    n = 0
    if not dry:
        os.makedirs(dst, exist_ok=True)
    for dp, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        rel = os.path.relpath(dp, src)
        out_dir = dst if rel == "." else os.path.join(dst, rel)
        if not dry:
            os.makedirs(out_dir, exist_ok=True)
        for f in files:
            if f.endswith(".pyc") or f in SKIP_FILES:
                continue
            s = os.path.join(dp, f)
            if dry:
                print("   would copy", os.path.relpath(s, src))
            else:
                shutil.copy2(s, os.path.join(out_dir, f))
            n += 1
    return n


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def rebuild_publish(src, publish_root):
    """原位覆盖 + 只清理源目录已不存在的散文件/空目录（避免整目录批量删除）；zip 先写 .tmp 再原子替换。"""
    stage = os.path.join(publish_root, NAME)
    os.makedirs(stage, exist_ok=True)
    n = copy_tree(src, stage)
    # 清理多余文件/空目录时跳过 .git / __pycache__ 等（发布目录可能是 git 工作副本）
    for dp, dirs, files in os.walk(stage, topdown=True):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            full = os.path.join(dp, f)
            rel = os.path.relpath(full, stage)
            if not os.path.isfile(os.path.join(src, rel)):
                os.remove(full)
    for dp, dirs, files in os.walk(stage, topdown=False):
        for d in dirs:
            if d in SKIP_DIRS:
                continue
            full = os.path.join(dp, d)
            rel = os.path.relpath(full, stage)
            if not os.path.isdir(os.path.join(src, rel)):
                try:
                    os.rmdir(full)
                except OSError:
                    pass
    zpath = os.path.join(publish_root, NAME + "-v1.0.zip")
    ztmp = zpath + ".tmp"
    with zipfile.ZipFile(ztmp, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, dirs, fs in os.walk(stage):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in fs:
                if f.endswith(".pyc") or f in SKIP_FILES:
                    continue
                full = os.path.join(dp, f)
                z.write(full, os.path.relpath(full, publish_root).replace(os.sep, "/"))
    os.replace(ztmp, zpath)
    return stage, zpath, n


def diff_dirs(a, b):
    """返回不一致的文件相对路径列表（a 为基准）。"""
    bad = []
    for dp, dirs, fs in os.walk(a):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in fs:
            if f.endswith(".pyc") or f in SKIP_FILES:
                continue
            rel = os.path.relpath(os.path.join(dp, f), a)
            ob = os.path.join(b, rel)
            if not os.path.isfile(ob) or md5(os.path.join(dp, f)) != md5(ob):
                bad.append(rel)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description="同步 源包 → C盘skills → E盘发布包")
    ap.add_argument("--src", default="")
    ap.add_argument("--install", default=os.path.join(os.path.expanduser("~"), ".workbuddy", "skills", NAME))
    ap.add_argument("--publish", default="")
    ap.add_argument("--no-install", action="store_true")
    ap.add_argument("--no-publish", action="store_true")
    ap.add_argument("--check", action="store_true", help="只校验各处是否一致，不复制")
    args = ap.parse_args(argv)

    src = pick_src(args.src)
    parent = os.path.dirname(src)
    publish_root = args.publish or os.path.join(parent, "发布")
    print("[sync] 源    :", src)
    print("[sync] 已安装:", args.install)
    print("[sync] 发布  :", publish_root)

    if args.check:
        bad_i = diff_dirs(src, args.install) if os.path.isdir(args.install) else ["<未安装>"]
        bad_p = diff_dirs(src, os.path.join(publish_root, NAME)) if os.path.isdir(publish_root) else ["<无发布>"]
        print("[sync] C盘技能 vs 源 差异:", len(bad_i), bad_i[:8])
        print("[sync] E盘发布 vs 源 差异:", len(bad_p), bad_p[:8])
        return 0 if not bad_i and not bad_p else 1

    if not args.no_install:
        os.makedirs(args.install, exist_ok=True)
        n = copy_tree(src, args.install)
        print("[sync] 已同步 C盘技能（%d 个文件）" % n)

    if not args.no_publish and os.path.isdir(parent):
        stage, zpath, n = rebuild_publish(src, publish_root)
        print("[sync] 已重建发布目录（%d 个文件）+ zip：%s（%d 字节）" % (n, zpath, os.path.getsize(zpath)))
    else:
        print("[sync] 跳过发布重建")

    # 校验
    bad_i = diff_dirs(src, args.install) if not args.no_install else []
    bad_p = diff_dirs(src, os.path.join(publish_root, NAME)) if not args.no_publish else []
    print("[sync] 校验：C盘差异=%d  E盘发布差异=%d" % (len(bad_i), len(bad_p)))
    return 0 if not bad_i and not bad_p else 1


if __name__ == "__main__":
    sys.exit(main())
