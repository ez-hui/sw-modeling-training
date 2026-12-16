"""路径自举 —— 换机器、换目录、换 AI 都能自己找到驱动脚本。

用法（训练包里的脚本已经在用）：

    from sw_bootstrap import ensure_sw_path
    ensure_sw_path()                    # 之后 import sw_connect / sw_part ...

查找顺序（命中即停）：
  1. 环境变量 SW_SKILL_SCRIPTS（指向 solidworks-automation\\scripts）
  2. 同目录的 sw_paths.json（第一次找到后自动写，之后直接读）
  3. 从本文件逐级向上，每层找 solidworks-automation/scripts，再向下扫两级
  4. %USERPROFILE%\\.workbuddy\\skills\\solidworks-automation\\scripts

找不到就报错并列出试过的位置，不静默失败。
"""
from __future__ import annotations

import json
import os
import sys

ENV_VAR = "SW_SKILL_SCRIPTS"
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "sw_paths.json")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}


def _ok(p):
    return bool(p) and os.path.isdir(p) and os.path.exists(os.path.join(p, "sw_connect.py"))


def _load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            p = json.load(f).get("scripts")
        return p if _ok(p) else None
    except Exception:
        return None


def _save_config(scripts):
    try:
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump({"scripts": scripts}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _scan(base, depth=2):
    if depth < 0:
        return
    try:
        entries = [e for e in os.listdir(base) if e not in SKIP_DIRS]
    except OSError:
        return
    for name in entries:
        p = os.path.join(base, name)
        if not os.path.isdir(p):
            continue
        if name.lower() == "solidworks-automation":
            cand = os.path.join(p, "scripts")
            if _ok(cand):
                yield cand
        elif depth:
            yield from _scan(p, depth - 1)


def find_scripts():
    env = os.environ.get(ENV_VAR)
    if _ok(env):
        _save_config(env)
        return env

    cfg = _load_config()
    if cfg:
        return cfg

    cur = HERE
    for _ in range(6):
        direct = os.path.join(cur, "solidworks-automation", "scripts")
        if _ok(direct):
            _save_config(direct)
            return direct
        for cand in _scan(cur):
            _save_config(cand)
            return cand
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent

    home = os.path.expandvars(r"%USERPROFILE%\.workbuddy\skills\solidworks-automation\scripts")
    if _ok(home):
        _save_config(home)
        return home
    return None


def ensure_sw_path(verbose=False):
    scripts = find_scripts()
    if scripts is None:
        raise RuntimeError(
            "找不到 solidworks-automation/scripts。已按顺序试过：\n"
            f"  1. 环境变量 {ENV_VAR}（当前：{os.environ.get(ENV_VAR) or '未设置'}）\n"
            f"  2. 配置文件 {CONFIG}\n"
            "  3. 从脚本目录向上 6 层、每层向下扫 2 层\n"
            "  4. %USERPROFILE%\\.workbuddy\\skills\\solidworks-automation\\scripts\n"
            "解决：把 solidworks-automation 文件夹放到训练包旁边（同级），或设环境变量：\n"
            f'  set {ENV_VAR}=<你的路径>\\solidworks-automation\\scripts\n'
            "规范（SKILL §-3）：缺底座=L1.5，禁止开工（不得用 raw COM 硬做/不得用自建校验替代审计）；\n"
            "先运行 python tools\\install_guide.py（必须弹窗，不要加 --no-gui）→ 装好后重跑 check_env.py 判 L2。"
        )
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    if verbose:
        print(f"[sw_bootstrap] 驱动脚本目录：{scripts}")
    return scripts


def main():
    ensure_sw_path(verbose=True)
    import sw_locate
    sw_locate.main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
