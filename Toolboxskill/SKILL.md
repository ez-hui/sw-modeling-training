# Skill：用 COM 驱动 SolidWorks Toolbox 生成标准件

> **使用前提与许可声明（先读）**
>
> - 本技能脚本**仅适用于你本机已安装且合法授权的 SolidWorks（含 Toolbox 标准件库）**；运行前请确认你有权在其上操作。
> - **仅在 SolidWorks 2025 SP0.0（Revision 33.0.0）+ GB 标准件库 + 默认路径 `C:\SOLIDWORKS Data\browser` 验证过**；
>   其它版本、ISO/ANSI 库、Toolbox 装在别处或未安装 Toolbox，可能找不到母版或字段名不同而失败——
>   `masters/*.json` 里的 `master` 路径是默认值，请按本机情况改；没把握就先 `toolbox_gear.py --probe` 看本机母版方程。
> - 本包**不包含** SolidWorks / Toolbox 的母版零件（`*.sldprt`）、数据库或由母版导出的方程/参数原文转储；
>   脚本只把你指定的母版**复制到输出路径**再修改（原件只读，运行前后应核对未变）。
> - 这是**非官方支持的用法**（Toolbox 配置页没有公开 API，脚本改的是副本的方程/尺寸）；按 MIT 许可提供，不附带任何担保。
> - SolidWorks / Toolbox 的商标与版权归 Dassault Systèmes SolidWorks Corporation 所有。

> 适用：想用程序（而非人手点）生成 Toolbox 标准件的人。
> 本轮验证对象：`Ansi Metric / Power Transmission / Gears / spur gear_am.sldprt`（正齿轮）。
> 结论一句话：**Toolbox 的"配置零部件"页面没有 API；但它背后的参数是变量，可以绕过页面直接改。**
>
> **主路径只要 4 个参数：模数 / 齿数 / 压力角 / 面宽 → 直接出齿形。**
> 毂、键槽、孔属于可选附加（默认不做），不影响齿的生成。

## 0. 使用前先问一句：走 Toolbox 还是方程式？

**这是启用本技能的第一个动作，不要替使用者决定。** 因为两条路的齿形精度不同：

| | Toolbox 路线（本技能） | 方程式路线（`../references/10-齿轮方程式.md`） |
|---|---|---|
| 齿形 | 标准件近似：齿侧是圆弧近似（非渐开线，实测齿侧圆柱半径 38.8 mm @分度圆 194） | 真渐开线（B 样条曲面） |
| 出零件图 / 装配 / 干涉 | ✅ 够用 | ✅ 够用 |
| 算公法线 Wk / 跨棒距 | ⚠️ **有偏差**（几丝到 0.1 mm 量级） | ✅ 精确（可对图纸） |
| 啮合运动仿真 | ⚠️ 齿面不严格共轭 | ✅ |
| 生成速度 | 快，约 60 s | 慢，要画齿槽 + 阵列 |
| 改参数重出 | 一行命令 | 改常量重跑 |

**照这个问：**

> 这颗齿轮的用途是什么？
> **A. 出零件图 / 装配占位 / 查干涉** → 走 Toolbox，快，齿形是标准件近似；
> **B. 要算公法线、跨棒距，或做啮合仿真** → 走方程式，真渐开线；
> **C. 图纸给了公法线 Wk 并且要求核对** → 选 B。

问清楚再动手。没问就默认走 B（方程式），因为它是"可验算"的那条。

---

## 0. 先记住三条硬事实

1. **那个页面不能被程序操作。** 它是加载项 `sldtoolboxconfigureaddin.dll` 画的 PropertyManager 页面，
   SW API 不允许外部枚举/填写别的加载项的 PMP 控件。只能人手点，或屏幕自动化（不推荐）。
2. **`SldWorks.Toolbox` 这个 ProgID 不存在**，`GetAddInObject("SldWorks.Toolbox")` 永远返回 None。别再试。
   Toolbox 真正的 COM 类是 `{ED78333F-D5DB-11d4-BD5A-00C04F019809}`(swtoolbox.dll) 和
   `{ED783340-D5DB-11d4-BD5A-00C04F019809}`(swbrowser.dll)，但**都没有 TypeInfo / 无 IDispatch 成员**，不可用。
3. **绝不动库文件。** 只复制一份到工作目录再改；`shutil.copy2` 会连只读属性一起复制，
   复制完必须 `os.chmod(path, stat.S_IWRITE)`，否则 `SaveAs` 只报"错误码 1"。

## 1. 页面字段 → 实际变量（本轮实测）

> 前 4 行是主路径；后面几行是可选项，不做也没关系。

| 页面字段 | 主零件里的东西 | 能不能程序改 |
|---|---|---|
| 模数 | `Module@HoldingSke` | ✅ |
| 齿数 | `Num_teeth` + `TeethCuts` 阵列实例数（两处都要） | ✅ |
| 压力角 | `Ap@HoldingSke` | ✅ |
| 面宽 | `Width@HoldingSke` | ✅ |
| 毂直径 | `Hub_dia@HoldingSke` | ✅ |
| 标称轴直径 | `Bore` → 真正尺寸是 `Diameter@BorSke` | ✅（先删锁定方程） |
| 总长度 | `Overall_len` → `OAL`（被一条 `sgn` limit 方程钳制） | ⚠ 见 §3 |
| 毂样式 | `HubNearOne` / `HubNearBoth` / `HubFar` 的**抑制状态** | ⚠ 见 §3 |
| 键槽 | `Keyway`(Cut) + `Width@KeySke` + `Offset@KeySke` | ⚠ 见 §3 |
| 显示齿 | `Show_teeth`（只影响阵列，不影响光坯） | ✅（用阵列实例数代替更稳） |

参数映射见 `references/10-参数映射.md`（仅字段名/含义/写入方式；**母版方程原文与明细不随包提供**，需要请在本机用 `--probe` 自行核对）。

## 2. 已验证可用的流程

```
1) 复制主零件 → 工作副本（chmod +w）
2) 打开副本
3) 写尺寸型变量：Delete(i) + Add2(i, '"X@HoldingSke" = v', True)
4) 删掉锁死目标的方程：Diameter@BorSke / Num_teeth@TeethCuts
5) 直写尺寸：m.Parameter("Diameter@BorSke").SystemValue = 0.025
6) 阵列：d.AccessSelections(m, VARIANT) → d.TotalInstances = N
        → ft.ModifyDefinition(d, m, VARIANT)     ← 只 Set 不 Modify 等于没改
7) （可选）毂 → 贯穿孔 → 键槽（自建特征，顺序固定，见 §3）
8) 保存 → 关闭 → 重新打开（靠重开触发重建；ForceRebuild3 在这个零件上报 RPC_E_CALL_FAILED）
9) 校验：齿顶半径×齿数、齿根半径×齿数、孔径、毂长、键槽底位置
```

实测（m=2, z=97, α=20, 齿宽15，**不带毂/键槽**）：
`198 × 198 × 15`、**391 面**、`r=99×97 / r=94.5×97 / r=38.8×194`、**61 秒**。

脚本：`scripts/toolbox_gear.py`

```bash
# 只要齿形（最常用）
python toolbox_gear.py --module 2 --teeth 97 --pressure-angle 20 --face-width 15     --out "out/gear.SLDPRT"

# 要完整毛坯再加毂和键槽
python toolbox_gear.py --module 2 --teeth 29 --face-width 15 --bore 25     --hub-dia 42 --overall-len 25 --key-way 8 --key-depth 4 --out "..."
```

## 3. 可选：毂 / 键槽 / 贯通孔（默认不做）

> 这一节只在需要完整毛坯时看。只要齿的话，跳过整节。

Toolbox 自带的三个特征（`HubNearOne`、`Bore`、`Keyway`）**驱动不了**，实测结论：

| 尝试 | 结果 |
|---|---|
| `IFeature::SetSuppression2(1, 0, ...)` | **返回 True 但状态不变**（读回 `IsSuppressed` 仍是 True） |
| `Select2 + EditUnsuppress()` | ✅ 真的解除了（`supp=False`）—— 但只对 `Keyway` 有效 |
| `HubNearOne` 解除后 | 草图画好了、`Length@HubNearOne`=10 也写了，**几何一点不长**（Boss 终止条件驱动不了） |
| Toolbox 的孔 | 自带切除深度按齿宽设置 → **盖不到 15~25 那一段毂，毂是实心的** |

所以最终做法：**齿形用 Toolbox，毂/孔/键槽用我们自己的特征补**，顺序不能换：

```
Toolbox 出齿形（齿数/齿顶/齿根/齿宽）
  → ① 端面画 φ毂外径圆 → 拉伸 (总长 − 齿宽)
  → ② 端面画 φ孔 圆 → 贯穿切除（把毂镗穿）
  → ③ 端面画键槽矩形（宽 8，从轴心到 孔半径+槽深）→ 贯穿切除
```

顺序的理由：孔和键槽都必须在毂**之后**切，否则只切到齿圈那一段。

实测（m=2, z=29, 齿宽15, 毂φ42, 总长25, 孔φ25, 键槽8×4）：
`bbox 62 × 62 × 25`、124 面、圆柱 `r=31×29 / r=26.5×29 / r=21(毂) / r=12.5(孔)`、键槽底 y=16.5。
z=97 同样通过：`198 × 198 × 25`、396 面。

## 3.5 五类 GB 齿轮的映射表

`masters/*.json` + `scripts/toolbox_drive.py`，用法（**注意：母版数据/方程原文不随包分发**，映射表只含字段名；详见 `masters/README.md`；斜齿轮变位补丁 `shift_patches` 已因许可原因移除）：

```bash
python toolbox_drive.py --list
python toolbox_drive.py --part bevel_gb --set module=3 --set teeth=20 --set mating_teeth=12 --out "..."
```

| id | 零件 | 状态 |
|---|---|---|
| `spur_gb` | 圆柱直齿轮 | ✅ 全字段（含毂/孔/键槽） |
| `internal_gb` | 内齿轮 | ✅ 全字段（含毛坯外径 `outer_dia`） |
| `bevel_gb` | 直齿锥齿轮 | ✅ 含齿顶校验（Gleason ha*） |
| `miter_gb` | 等径锥齿轮 | ✅ 含齿顶校验 |
| `helical_gb` | 斜齿轮 | ✅ 含变位（`--set shift=-0.33`） |

锥齿轮出件后**自动验收**（`scripts/toolbox_verify.py`）：大端齿顶圆 da、齿数、节锥角 δ。
公式用主零件的 Gleason 值 `ha*=0.54+0.46(z2/z1)²`，**不是教材的 1.0**（见 `references/20-坑清单.md` 坑 15）。

差异与待修清单见 `references/40-五类齿轮映射.md`。

## 4. 能力边界：Toolbox 的齿不是渐开线

Toolbox 齿侧是**圆弧近似**（实测 z=97 时 r=38.8 mm），97 个齿面全是圆柱面。
所以本技能定位是「**标准结构件快速生成**」——轮毂、键槽、倒角、孔系按标准件来，尺寸可信；
**不是**「精密齿形」。要真渐开线，回 `references/10-齿轮方程式.md` 那条路线。

## 5. 什么时候该用这条路线

| 场景 | 选它？ |
|---|---|
| 装配体里要一堆标准齿轮占位、查干涉 | ✅ 快，尺寸是标准件的 |
| 课程设计要出零件图、要算公法线 | ❌ 齿形不准，用方程式版 |
| 只想要轮毂/键槽的标准结构 | ✅ 但要先补完 §3 |
| 批量出不同齿数的齿轮做对比 | ✅ 脚本循环即可 |

## 6. 相关文件

```
Toolboxskill/
  SKILL.md                      本文件（唯一必读）
  references/10-参数映射.md      字段名映射 + 特征树 + 写入方式（不含母版方程原文）
  references/20-坑清单.md        本轮 8 个坑，含可复现的错误码
  references/30-能力边界.md      已验证 / 未打通 / 齿形精度
  scripts/toolbox_gear.py       参数化生成脚本（含 --probe 模式）
  evidence/                     实测数据与预览图
```

## 7. 安全红线

- 库文件只读：`C:\SOLIDWORKS Data\browser\**` 一次都不写。改完检查 `LastWriteTime` 没变。
- 复制品放工作目录，命名带参数（如 `Toolbox_m2_z97.SLDPRT`），避免和库文件重名。
- 大齿数（z>90）重建会吃内存：本轮 97 齿时 SW 内存 702→322 MB 掉了一次（文档被断开），
  建议 z>80 时先存盘再重建，别连着改多个参数。
