# case-011 · 对称件：中心线过原点、从原点起笔、尺寸对中心

> 2026-12-15。对应 `SKILL.md §-1 开工门`、`references/12 §9` 与 `tools/sketch_audit.py` 的
> 新增检查（① 过原点构造中心线 / ② 尺寸同一基准 / ③ 串联尺寸链 / ④ 剩余自由度）。

## 1. 规则（对称件）

| 判据 | 要求 | 机器检查 |
|---|---|---|
| 原点 | 图形几何中心 = 原点 | `origin_reference` 命中；`bbox_center_at_origin` |
| 中心线 | 有一条**过原点的构造中心线**（中心矩形自带的构造对角线也算） | `construction_centerline=True` |
| 基准 | 一张图一个主基准＝中心（原点），尺寸对中心对称标注 | `analyze_dimensions.datum.kind == "center"` |
| 串联 | 不得出现同方向首尾相接的尺寸链 | `chained_dimensions == []` |
| 全定义 | `GetConstrainedStatus == 3`（剩余自由度 0） | `remaining_dof == 0` |

## 2. 正例 / 反例

| 编号 | 草图 | 结果 | 被哪条判据拦下 |
|---|---|---|---|
| **A 正例** | `CreateCenterRectangle(0,0,0,100,50,0)` → 200×100，中心=原点 | ✅ guard OK | — |
| **B 反例** | 矩形整体偏移到 (40,30)~(240,130) | ❌ guard 拒 | 原点无关 + 缺中心线 + 基准不唯一 |
| **C 反例** | 对称矩形 (-100,-50)~(100,50) 但**没画过原点中心线** | ❌ guard 拒 | 原点无关 + 缺构造中心线 |

## 3. 实测输出（2026-12-15，SolidWorks 2025 SP0）

```
[A 对称正例 中心矩形 200×100]
  datum=center(中心（原点，对称标注）)  串联链=0  构造中心线=True  全定义=True
    D1@草图1 [(-100.0, -50.0), (-100.0, 50.0)] V·对中心
    D2@草图1 [(-100.0, -50.0), (100.0, -50.0)] H·对中心
[guard] OK  A 对称中心矩形  status=3  origin=['line-through-origin', 'point@origin']

[B 反例 偏移矩形 (40,30)~(240,130)]
  datum=mixed(基准不唯一/无法归一)  串联链=0  构造中心线=False  全定义=True
    ✗ 草图与原点无任何关系——对称件画中心线过原点；非对称件第一笔起于 (0,0)
    ✗ 对称件缺少过原点的构造中心线（草图应有一条中心线/构造线过原点）
    ✗ 尺寸基准不唯一（基准不唯一/无法归一）——一张草图只用一个主基准，所有尺寸从该基准并联引出

[C 反例 对称矩形但无中心线 (-100,-50)~(100,50)]
  datum=center(中心（原点，对称标注）)  串联链=0  构造中心线=False  全定义=True
    ✗ 草图与原点无任何关系——对称件画中心线过原点；非对称件第一笔起于 (0,0)
    ✗ 对称件缺少过原点的构造中心线（草图应有一条中心线/构造线过原点）
```

`sketch_audit.py` 对三个零件的判定：

```
FAIL _sym_bad_nocenter.SLDPRT  首图原点=False 基准唯一=True  尺寸链=0 自由度0=True
FAIL _sym_bad_offset.SLDPRT    首图原点=False 基准唯一=False 尺寸链=0 自由度0=True
OK   _sym_ok.SLDPRT            首图原点=True  基准唯一=True  尺寸链=0 自由度0=True
```

## 4. 复现

```bat
cd cases\case-011-对称件中心线过原点
python demo.py
python ..\..\tools\sketch_audit.py . --json audit.json
```

产物：`_sym_ok.SLDPRT` / `_sym_bad_offset.SLDPRT` / `_sym_bad_nocenter.SLDPRT`。

## 5. 要点

1. **对称件才允许中心放原点**；放中心的前提是"有中心线过原点"——C 反例就是
   "几何对、但原点只是个坐标点，没有基准元素"，仍判不合格；
2. `CreateCenterRectangle` 会自动生成 2 条过原点的构造对角线，满足 ①；
   用 `CreateCornerRectangle` 从对称角点画就不会有中心线，必须自己补一条构造线过原点；
3. 基准判定优先"中心"（包络中心在原点且尺寸对中心）→ 再看"共用同一角点"→ 再看"共用一条基准线"；
   都不是就判 `mixed`，不硬猜；
4. `CreateCenterRectangle` 的"自动带尺寸"不稳定（本次会话初画 status=2、尺寸 2），
   块内仍要 `if status != 3: fully_define_sketch(m)` 兜底再 `require_defined`。
