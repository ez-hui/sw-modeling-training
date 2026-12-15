# 40 · Toolbox 标准件路线：能做什么、不能做什么

> **使用限制**：Toolbox 路线需本机有**合法授权的 SolidWorks（含 Toolbox）**；仅在 SW 2025 SP0.0 + GB 库验证，
> 不同版本/标准库/安装路径可能失败；本包不包含任何 Toolbox 母版数据或方程原文（详见 `Toolboxskill/SKILL.md` 顶部声明与 `NOTICE`）。

> **结论修正（2026-12-03）**：本文原判断"纯 API 改不了"是**错的**。
> 真实原因是当时用 `Add` 写方程没生效（该方法返回 False 且静默失败），
> 不是设计表挡住了。正确做法见 `../Toolboxskill/SKILL.md`：复制主零件 → 按名字
> `Delete + Add2` 写尺寸 → 删锁定方程 → 直写孔径 → 阵列 `ModifyDefinition`
> → 存 → 关 → 重开。已实测生成 m=2 / z=97 / 孔φ25 的零件（391 面）。
>
> 本文以下内容保留为**失败过程记录**与**特征清单**，结论以 Toolboxskill 为准。

## 1. 库文件在哪

```
C:\SOLIDWORKS Data\browser\Ansi Metric\Power Transmission\Gears\spur gear_am.sldprt
```

- 只读打开、复制副本再改，**绝不修改库文件本身**（否则 Toolbox 会找不到文件、整机标准件失效）。
- 主零件里有 `Configuration Table`（设计表），几何由设计表驱动。

## 2. 为什么 API 改不动

实测（2026-11，SW2025）：

| 尝试 | 结果 |
|---|---|
| 改方程式 `Module / Num_teeth / Show_teeth / OAL / Bore / Width` 后重建 | 文本写进去了，几何**一点不变**（仍 12 齿、总长 15） |
| `GetAddInObject("SldWorks.Toolbox")` | 返回 None，加载项**没有 COM 入口** |
| `GetDesignTable` | 可读到设计表对象，但改单元格需要 Excel 交互，且会回写库 |
| `FeatureManager.EditRollback`（想退回特征树插倒角） | 本机报"类型不匹配" |

根因（修正后）：
- 方程式那一条：`IEquationMgr::Add` 在本机返回 False 且**不写入**，看起来"文本写进去了"是误读；
  正确写法是 `Delete + Add2`（返回 0 也可能成功，以读回为准）。
- 设计表不是根因：主零件只有 `Default` / `PreviewCfg` 两个配置，几何由母版内部方程驱动（方程明细本包不转载）。
- Toolbox 的 UI 层确实没有暴露 IDispatch —— 这点判断仍然成立（见 Toolboxskill 坑 2）。

## 3. 能用的做法（人工 2 分钟）

1. SW 右侧任务窗格 → Toolbox → Ansi Metric → Power Transmission → Gears → Spur Gear，右键"生成零件"；
2. 填：模数 2 / 齿数 29 / 面宽 15 / 轮毂直径 42 / 总长 25 / 孔径 25 / 键槽 8 / 侧隙 0；
3. 另存为工作目录（不要覆盖库文件）。

生成后可直接量参数、抄特征，但**齿形是 R11.6 圆弧近似，不是渐开线**：
实测 186 个面里 0 个 B 样条曲面，58 个齿面全是圆柱面（r=11.6）。
所以：**结构照它，齿形不要照它**。

## 4. 从标准件学到的特征清单（本包已采纳）

```
Base-Revolve → 倒角1(C2, 切齿前) → ToothCut → TeethCuts(29)
→ HubNearOne → Bore → Keyway(矩形越过孔心) → 倒角2(C2, 孔口) → 圆角1(R3)
抑制不用：Breaks / RootFillets / HubNearBoth / HubFar
```

对应到方程式版的特征树（10 个特征，无多余）：

```
光坯_φ62x15 → 轮毂_φ42x10 → 倒角1(齿顶C2) → 齿槽切除 → 基准轴1
→ 齿槽阵列_29 → 内孔_φ25H7 → 键槽_8x3.3 → 倒角2(孔口C2) → 圆角1(R3)
```

## 5. 判断：什么时候放弃模板路线

- 需要"改一个参数自动出图"→ **可以**，见 `../Toolboxskill/scripts/toolbox_drive.py`
  （五类 GB 齿轮已验证；毂/贯穿孔/键槽改用自建特征补齐，见 `../Toolboxskill/references/30-能力边界.md`）；
- 需要"齿形精确渐开线"→ 必须走方程式路线，Toolbox 的圆弧近似过不了公法线检查；
- 使用者要求"不许改库文件"→ 更不能碰设计表，直接放弃 API 改参。
