# case-012 · 非对称件：包络角点＝原点起笔，尺寸从该角并联引出

> 2026-12-15。对应 `SKILL.md §-1 开工门`、`references/12 §9` 与 `tools/sketch_audit.py` 的
> 新增检查（② 尺寸同一基准 / ③ 串联尺寸链 / ④ 剩余自由度）。

## 1. 规则（非对称件）

| 判据 | 要求 | 机器检查 |
|---|---|---|
| 原点 | 包络**四角之一**（左上/左下/右下/右上，按图纸标注基准选）与原点重合 | `origin_reference` 命中 `point@origin` |
| 中心线 | **不需要**（`construction_centerline` 不强制，记 `centerline_ok=None`） | — |
| 基准 | 一张图一个主基准＝该角点（本例左下角），所有尺寸从它引出 | `datum.kind == "point"`，`label=左下角 (0, 0)` |
| 串联 | 不许"前一段终点当下段起点"（0→120、120→200） | `chained_dimensions == []` |
| 全定义 | `GetConstrainedStatus == 3` | `remaining_dof == 0` |

## 2. 正例 / 反例

| 编号 | 草图 | 结果 | 被哪条判据拦下 |
|---|---|---|---|
| **A 正例** | 矩形 (0,0)～(200,100)，左下角=原点；D1 竖向、D2 水平都从 (0,0) 引出 | ✅ guard OK | — |
| **B 反例** | 同矩形 + 中间构造线 x=120；水平尺寸 0→120 与 120→200 首尾相接 | ❌ guard 拒 | 基准不唯一 + 串联尺寸链 |

## 3. 实测输出（2026-12-15，SolidWorks 2025 SP0）

```
[A 非对称正例 角点矩形 (0,0)~(200,100)]
  datum=point(左下角 (0, 0))  串联链=0  构造中心线=False  全定义=True
[guard] OK  A 非对称角点矩形  status=3  origin=['line-through-origin', 'point@origin']

[B 反例 两水平尺寸串联 (0→120、120→200)]
  datum=mixed(基准不唯一/无法归一)  串联链=1  构造中心线=False  全定义=True
    串联链 H向 @(120,50): D3@草图1 + D4@草图1
    ✗ 尺寸基准不唯一（基准不唯一/无法归一）——一张草图只用一个主基准，所有尺寸从该基准并联引出
    ✗ 存在串联尺寸链（前一段终点当下一段起点）：H向 @(120,50): D3@草图1+D4@草图1
```

`sketch_audit.py` 判定：

```
OK   _asym_ok.SLDPRT          首图原点=True  基准唯一=True  尺寸链=0 自由度0=True
FAIL _asym_bad_chain.SLDPRT   首图原点=True  基准唯一=False 尺寸链=1 自由度0=True
  - _asym_bad_chain.SLDPRT: 尺寸基准不唯一（1 张）: 草图1; 串联尺寸链 1 处（例：草图1 @(120,50): D3@草图1+D4@草图1）
```

## 4. 复现

```bat
cd cases\case-012-非对称件角点起笔
python demo.py
python ..\..\tools\sketch_audit.py . --json audit.json
```

产物：`_asym_ok.SLDPRT` / `_asym_bad_chain.SLDPRT`。

## 5. 要点

1. 非对称件的"基准"是**角点**：正例的两条尺寸 D1/D2 锚点都含 (0,0)（包络左下角），
   所以判 `datum=point 左下角 (0,0)`；若选左上/右下/右上为原点，同一套逻辑判对应角名；
2. 反例里 D3（0→120）与 D4（120→200）同方向、共用中间构造线的中点 (120,50) → 判**串联**；
   正确写法是 120 与 200 **都从 (0,0) 引出**（并联），改一个数不会连累另一个；
3. 斜向（A 向）尺寸只有**共线**时才判串联（叉积≈0 才比较），不同方向的尺寸共用端点不算串联；
4. **坑：`AddDimension2` 会弹「修改」对话框并阻塞脚本**。本 demo 用后台线程
   （`_dismiss_modify_dialog`）检测 SLDWORKS 进程的 `#32770` 窗口并 `PostMessage(WM_COMMAND, IDOK)`
   自动点「确定」。本轮实测弹了 3 次、均被自动关闭；不要在脚本里改用户的 SW 选项来绕过；
5. 完全定义可由 `fully_define_sketch` 兜底，但它是"从原点补尺寸"，补出来的尺寸若不在你想要的
   基准上，应改为手选图元 `Select4` + `AddDimension2` 标在正确基准（并行）上。
