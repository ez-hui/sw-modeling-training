# case-003：模板（SolidWorks Toolbox 标准件）画法 —— 本机不可自动化，已按约定放弃

- **结论**：Toolbox 标准件齿轮**无法通过 API 正确改参数**，这条路在本机走不通，
  按你给的约定（"假如 sw 零件库打不开或无法更改零件数据就放弃"）放弃出模型。
- **证据**：`evidence/build_template_report.json` + `evidence/preview_template/`
- **原件**：`C:\SOLIDWORKS Data\browser\Ansi Metric\Power Transmission\Gears\spur gear_am.sldprt`（242 KB，**全程只读，未做任何修改**）

## 一、试过什么

| 步骤 | 结果 |
|---|---|
| 复制标准件到 `重新训练\模板.SLDPRT`（只动副本） | ✅ 成功；原库文件 md5/时间戳未变 |
| 从副本里读出参数入口 | ✅ 找到 `Module@HoldingSke`、`Num_teeth@HoldingSke`、`Ap@HoldingSke`、`Width@HoldingSke`、`Hub_dia@HoldingSke`、`Overall_len@HoldingSke`、`Bore@HoldingSke`、`Width@KeySke`、`Show_teeth@HoldingSke`、`OAL@HoldingSke`、`Backlash@HoldingSke` 等 |
| 改写这些方程式（Delete + Add，文本已落盘） | ⚠️ 文本改成功、重建后**几何完全不变** |
| 打开被抑制的轮毂/键槽/齿根圆角（`SetSuppression2(1,0,"")`） | ✅ 状态变成"未抑制"，但几何仍不变 |
| 用退回条 `FeatureManager.EditRollback(1, ToothCut)` 在光坯上倒角 | ❌ `类型不匹配`（本机 COM 封送不接受该参数组合） |

实测数据：不管怎么改，模型始终是 **12 齿、总长 15 mm、齿顶 r=31**，
`Show_teeth`/`OAL` 的方程文本已经是 29 / 25，重建后不生效。

## 二、根因

标准件零件里有一个 **`Configuration Table` 设计表特征**（`GetDesignTable()` 能取到对象），
Toolbox 的"生成零件"流程是靠**设计表 + 加载项**改配置的，设计表的值**覆盖**方程式。
所以：

1. 直接改方程式 → 被设计表覆盖 → 几何不动；
2. Toolbox 的加载项没有暴露 COM 接口：`swApp.GetAddInObject("SldWorks.Toolbox")` 与
   `"SldWorks.ToolboxUtility"` 都返回 `None`，无法调用"生成零件"。

## 三、要出这个模型，正确的做法（人工 2 分钟）

1. 打开 SolidWorks → 右侧任务窗格 **Toolbox** → `Ansi Metric` → `Power Transmission` →
   `Gears` → 右键 `Spur Gear` → **生成零件 / Create Part**；
2. 参数：模数 2、齿数 29、压力角 20°、面宽 15、轮毂直径 42、总长 25、孔径 25、
   键槽宽 8、侧隙 0；
3. 生成后按你 Word 里的做法：把特征树退回到切齿之前 → 在 φ62 上倒 **C2** → 退回末尾 →
   再加 R3（齿圈端面×轮毂）与齿根 R0.5；
4. 另存为 `out/case-002\模板.SLDPRT`。

> 我这边可以接着做第 3 步：你把 Toolbox 生成的齿轮存好告诉我，我 3 分钟内把 C2/R3/R0.5 加上并核验。

## 四、库文件安全确认

- 全程 `shutil.copy2` 先复制到自己的目录，只对副本 `os.chmod` 去只读、只对副本 SaveAs；
- 主零件只以 `read_only=True` 打开过；
- 没有调用过任何写 Toolbox 数据库的接口，`C:\SOLIDWORKS Data` 下文件未改动。
