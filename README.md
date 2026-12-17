# sw-modeling-training · SolidWorks 建模经验包

> **开源 · MIT License** ｜ 给 AI 与人的 SolidWorks 建模「流程护栏 + 质量审计 + 中文机械设计经验」  
> 仓库：https://github.com/ez-hui/sw-modeling-training ｜ 可自由使用、修改、再分发（保留版权与许可声明）；欢迎 Issue / PR。

给 AI（以及人）用的 SolidWorks 建模实战经验：**规则 + 检查脚本 + 案例**。
纯 Markdown / JSON / Python，语言中立：DSH / Kimi / GPT / Codex / Claude 读到的是同一套结论。
本包不提供 SolidWorks API（可选底座 `solidworks-automation` 由用户自行安装，见 `NOTICE`）。

## 安全与权限声明（安装前请读）

本技能是**本地离线**的 SolidWorks 建模经验包：**不联网、不主动发起网络请求、不收集/上传数据、不读取账号/密钥/浏览器信息、不含 `eval/exec/base64` 或混淆代码**。安装或运行包内脚本时，会按建模任务需要在本机做以下操作（全部明文开源，可逐行审阅）：

| 操作 | 所在脚本 | 用途 |
|---|---|---|
| `win32com` COM 调用 SolidWorks | 建模驱动脚本、`tools/`、`Toolboxskill/scripts/` | 你要求建模时建草图 / 拉伸 / 切除 / 工程图等 |
| 读注册表 `HKEY_CLASSES_ROOT\SldWorks.Application` | `tools/check_env.py` | 判断 SolidWorks 是否安装（环境判级 L2 / L1.5 / L0） |
| 弹窗 + 桌面写说明 + `os.startfile` | `tools/install_guide.py` | 缺底座时提示安装方法（无 GUI 改为终端打印；**禁止自动静默安装**） |
| `subprocess` 调 Python 子脚本 | `tools/delivery_gate.py`、`tools/install_guide.py` | 串联三闸门（草图+特征选型+几何）+装配干涉+力学 / 调用安装引导 |
| 复制 / 删除文件 | `tools/sync_all.py`、`tools/install_skill.py` 及构建脚本 | 仅在包自身目录 / `~/.workbuddy/skills` / 工作目录内同步与清理脚本自己的临时 JSON |
| 读写 SolidWorks 用户设置（`Get/SetUserPreference`） | `tools/settings_guard.py` | 建模期间临时改设置，结束**还原并回读校验** |
| 写工作目录（模型 `.SLDPRT`、审计 JSON、截图） | 各建模 / 审计脚本 | 保存你要求的模型与审计结果 |

- **不做什么**：不执行 `eval/exec` 动态代码、不发起网络请求、不收集凭证、不写系统配置/开机项、不删除用户目录文件（`os.remove` 只删脚本自己生成的临时 JSON）。
- **为什么客户端会弹「安装风险 / 需手动确认」**：这是 WorkBuddy 对「含可执行脚本 + 系统操作」技能的统一安全检测（非高风险自动安装、高风险须手动确认）。本包触发项即上表（COM、注册表读取、弹窗、子进程、文件复制删除等），均为 SolidWorks 本地自动化建模所需；来源 MIT 开源（`LICENSE` / `NOTICE`），可按上表逐项核对源码后再确认安装。
- 可选脚本（`cases/` 案例、`tools/build_housing_*` 训练、`sync_all.py` / `install_skill.py` 维护）只在**手动调用**时运行，正常建模不会自动执行它们。

## 为什么值得装

`solidworks-automation` 提供「手」：COM 封装、基础草图/拉伸/切除/导出。
本包提供「规矩、检查工具和减速器设计经验」——让建出来的模型**能自证合格**，而不只是「看起来建出来了」。

### 1. 五道闸门：草图全定义 + 特征选型 + 几何体检 + 装配干涉 + 力学可靠性

- **草图审计 `sketch_audit.py`**：全定义（`GetConstrainedStatus == 3`）、原点基准、对称件过原点中心线、尺寸链不串联、过定义 / 重复尺寸 / 从动尺寸、基准唯一性；
- **特征选型审计 `feature_audit.py`**（2026-12-16 新增）：查拉伸/切除终止类型滥用（**MidPlane 切除=0、双向贯穿=0、非 Blind 占比≤50%**）、单实体、草图 100% 全定义、0 尺寸草图；坏例 `rebuild_v2` 全件 MidPlane + 双向贯穿 + 0% 草图按此直接 **FAIL**；
- **几何功能体检 `geometry_audit.py`**：取面三角网格做点内外采样（射线奇偶法），检查每个功能孔轴线/内腔**必须是空气**、加强筋/凸台收口**必须是实体**、单实体、体积/bbox/面数在规格内；支持盲孔、斜孔、内腔（无限射线做不到）；
- **装配干涉审计 `assembly_audit.py`**（2026-12-17 新增）：调 SolidWorks 干涉检查按零件对汇总，任何零件对 > 100 mm³ 判 FAIL——实测旧对称箱盖与齿轮4 干涉 ~15 600 mm³ 被抓出；必须回改模型后重跑；
- **力学可靠性审计 `mechanics_audit.py`**（2026-12-17 新增）：先算后建，校核轮缘 ≥2.5m、键槽底剩余轮缘 ≥1.5m、齿根弯曲、齿面接触、键挤压/剪切（A/B/C 型 l_eff）、轴键槽危险截面、轴承 L10h≥目标小时；实测 30/30 PASS（修前轮缘 5mm/键槽底 1.2mm FAIL）；
- 五道闸门退出码都为 0 才允许交付；构建脚本保存前还会跑同一套自检，不通过不保存。

### 2. 已拦住的真实翻车（A/B 同机同参数对比）

| 对比件 | 仅 `solidworks-automation` v2.2.0 | 本包 + `solidworks-automation` |
|---|---|---|
| 减速器箱座 300×616×160 | 草图 28/28 全定义，但几何体检 **FAIL**：油标尺孔只切穿 8mm 壁、凸台外伸 12mm 段没钻穿（11/30 采样点实心）；无圆角、水平凸台盲拉 | **双审计 PASS**：139 面 / 5,872,411.7 mm³；30° 倾斜基准面 + UpToBody 斜凸台 + ThroughNext 斜孔/放油孔；25 草图全过、减少设计树复杂度（采用镜像及阵列还原特征）、提高设置斜基准面能力、过定义 0、设置守卫还原 19 项 |
| 斜油路块 | 无倾斜基准面封装 → 退化为**水平凸台 + 直孔**，几何体检 **FAIL**（bbox、斜孔轴线、凸台环侧点） | 30° 斜凸台 UpToBody + 斜孔 ThroughNext，几何体检 **PASS** |
| 端盖 / 对称多孔板 | 几何一致，但 `sketch_audit` **FAIL**（对称孔组缺过原点构造中心线） | `sketch_audit` **PASS** 4/4、3/3；草图镜像/线性阵列写法可复核 |
| 齿轮 m2/z29 | 弦线折线 1016 段、0 约束、无毂/键槽/倒角；`sketch_audit` 0% **FAIL** | 常用方程式路线：58 个 B 样条真渐开线齿面，`verify_v2` 20/20；Toolbox 路线：成功驱动 GB 标准件（124 面，da=62 PASS） |

### 3. 强制流程：把「碰运气」变成「走流程」

声明已加载 → `check_env` 判级 → **环境不是 L2/L1 → 阻断卡 + 停止**（§-3：跑 `install_guide.py` 必须弹窗，禁止 `--no-gui`、禁止用 raw COM 硬做、禁止用自建校验替代审计）→ L2 才输出开工卡 → 逐草图 `sketch_guard.require_defined` → 逐特征 `[feat N]` 汇报 → 过定义复核 → `settings_guard` 设置只读（19 项快照/还原/回读）→ 保存前几何自检 → 三闸门（sketch_audit + feature_audit + geometry_audit）→ 整机加跑装配干涉 + 力学审计 → 截图目检。

**不可降级 + 箱体固化**：大任务（整机/百件）不得用绝对坐标画草图跳过全定义；未过闸门 = 未完成，最终回复必须置顶【未完成】。箱体任务必须按 `references/17` 输出「箱体特征确认表」（箱座 D01~D16 / 箱盖 C01~C11），并按外形红线做：**箱盖弧形拱顶按齿轮包络非对称（大齿轮侧更高/更鼓，间隙≥3~8mm，禁左右同半径对称弧）、加强筋矩形直筋（禁三角肋）、轴承座与壁一体、无功能孔禁止、窥视孔凸台低矮圆角台（C07：拱顶最高区居中、顶面高拱顶 4~6mm 露出 4~8mm、比盖板每边大 4~8mm、四竖角 R10~R14、开口圆角矩形 R8~R10，禁 15~20mm 高直角方块，详见 `references/19` §4B）**；交付前跑 `tools\delivery_gate.py`（整机带 `--asm 总装.SLDASM --mechanics 设计参数_力学.json`）串联五道闸门（全 PASS + 退出码 0 才可宣布完成）。

**特征选型红线（2026-12-16 重写）**：默认给定深度 `Blind`（单侧）；斜凸台/贴壁才 `UpToBody`/`UpToSurface`；对称件做一边 Blind 再镜像，**禁止 MidPlane（两侧对称）做切除**、禁止整件 MidPlane/双向贯穿；`ThroughAll` 只贯穿通孔、`ThroughNext` 只油路穿壁；线性/圆周阵列仅按机械设计等距组。坏例实测：`rebuild_v2` 箱座 16 草图 0 全定义/0 尺寸、11 个 MidPlane + 4 个双向贯穿；箱盖 300mm 两侧对称切除把盖切出大洞 → `feature_audit` 直接 FAIL。多零件配套（齿轮轴分开型：齿轮必须有轴孔+键槽；轴段按轴段表逐段）→ `references/18`。

**力学/干涉/键型/增量修改（2026-12-17 追加）**：① 先算后建（`mechanics_audit.py`），失效模式 = 齿根折断/齿面点蚀胶合/轮缘断裂/键槽切穿/键剪断挤压/轴疲劳/轴承点蚀/干涉顶死；② 装配必跑 `assembly_audit.py`（>100 mm³ 回改模型，禁止脚注交付）；③ 键型不止 A 型平键：A 圆头（最常用固定联接）/ B 方头（盲孔端装拆）/ C 单圆头（轴端）/ 半圆键（轻载自位）/ 楔键（单向+轴向固定）/ 导向平键（滑移）/ 花键（大扭矩）；交付写 `[键型]` 行；④ **增量修改优先**：局部问题只改受影响件，其余已验收件不重跑不重建，先备份/临时文件再替换，用户说没问题的部分不动（详见 `references/19`）。

**输出克制（混元等推理模型）**：对外只允许 5 种固定块——一句加载声明、开工卡（含确认表，只出一次）、每特征一行 `[feat N]`、交付总结/阻断卡、用户要求的讲解。禁止把思维过程、条款原文、废弃方案、参数试错写进回复；推理中只核对不复述特征清单/条款（见 SKILL §-0）。该报的 `[feat N]` 一行不能少，但每行不能多写。

### 4. 难特征有现成套路（不是「只会给定深度」）

- **倾斜基准面**：基准面 + 基准轴 + 夹角（`tools/sw_datum.py`）+ 位姿法向核对；
- **拉伸/切除终止类型**：`UpToBody`（斜凸台/曲面收口）、`ThroughNext`（油标尺孔/油塞孔/放油孔穿壁入腔，自动止于内壁）、`UpToSurface`、`OffsetFromSurface`、`MidPlane`、`ThroughAll`、`ThroughAllBoth`（`tools/sw_extrude.py`，含场景决策 `recommend_end_condition`）；
- **对称特征**：草图镜像/线性阵列/圆周阵列优先，特征镜像次选（`tools/sw_symmetry.py`，含实测 mark 坑）；
- 每个凸台/切除前强制写 `[终止类型决策]` 行，选 Blind 必须说明为什么不能到面/到体/到下一面，并给深度依据。

### 5. 机械课程设计领域包（减速器课程设计向）

齿轮 / 斜齿轮 / 轴 / 端盖 / 法兰 / 箱座 / 箱体：完整参数表与建模顺序、图纸校验、设计原则、20 条坑清单、装配组织、L0 指令单；齿轮必须方程式画渐开线，禁止打点。

## 安装（先做这一步，否则模型看不到这个技能）

1. 把整个 `sw-modeling-training` 文件夹放进客户端的 skills 目录：
   - WorkBuddy：`%USERPROFILE%\.workbuddy\skills\sw-modeling-training\`
   - 其它客户端：`.openclaw/skills/`、`.agents/skills/` 或项目级 `.workbuddy/skills/`
   - 或者运行 `python tools/install_skill.py`（自动复制到探测到的 skills 目录）
2. 重启 / 重新加载客户端，确认技能列表里出现 **sw-modeling-training**；
3. 把 `激活提示词.md` 的句子粘到客户端的「全局指令 / 自定义指令 / 记忆」。

**验收（1 条就够）**：新开一个会话，问「用 SolidWorks 建一个 100×60×20 的长方体」——
回复第一句必须是「已加载 sw-modeling-training」+ 开工卡；没有开工卡 = 没生效。
完整三步/四条验收/排查表见 **`安装与验收.md`**。不支持 skills 的客户端用 `PROMPT_PACK.md`。

## 怎么用（3 步）

1. 读 `SKILL.md`（唯一必读，按节跳读：§-3~§0 是硬规则）；
2. 按 `index.json` 的 `task` 取 1 篇 `references/` 或 1 个 `cases/`，不要一次读完；
3. 交付前跑 `python tools/sketch_audit.py <输出目录>` 与 `python tools/geometry_audit.py <零件>`（自动读取旁挂 `<零件>.audit.json` 做网格空气/固体采样；两者退出码都为 0 才放行）。

**不支持 skills 目录的客户端**：把 `PROMPT_PACK.md` 整段粘进 system prompt 即可（单文件压缩版）。

## 目录结构

```
sw-modeling-training/
├─ SKILL.md / PROMPT_PACK.md / index.json / README.md
├─ 安装与验收.md / 激活提示词.md
├─ LICENSE / NOTICE / VERSION / CHANGELOG.md / .gitignore
├─ 移植说明.md
├─ references/（22 篇）
│   ├─ 00-图纸校验.md、05-设计原则.md、10-齿轮方程式.md、12-草图原点基准与全定义.md、13-对称特征镜像与阵列.md、14-倾斜基准面与斜凸台.md、15-几何功能体检与防漏检.md、16-拉伸类型与斜凸台练习.md、17-减速器箱体标准特征固化清单.md、18-多零件配合与特征选型红线.md、19-力学可靠性与装配干涉审计.md
│   ├─ 20-坑清单.md、30-通用顺序.md、40-Toolbox路线.md、50-斜齿轮.md
│   ├─ 60-箱体类零件.md、62-箱体实例剖析.md、70-减速器型式与设计.md、75-箱体细节与校核.md
│   └─ 80-轴的结构设计.md、85-装配组织.md、90-L0指令单模式.md
├─ templates/（reducer_housing_checklist.json —— 箱体标准特征固化清单模板）
├─ tools/（25 个 py）
│   ├─ check_env.py        环境判级（L2/L1.5/L0）
│   ├─ sw_symmetry.py      对称特征：草图镜像/线性阵列/圆周阵列 + 特征镜像（第 7 要则）
│   ├─ sw_datum.py         倾斜基准面：偏置面/两基准面交线轴/斜面（基准面+轴+夹角）/位姿核对
│   ├─ sw_extrude.py       拉伸凸台/切除全终止类型：UpToBody/UpToNext/UpToSurface/Offset/MidPlane/ThroughAll/ThroughNext/ThroughAllBoth + 目标选择器
│   ├─ sketch_guard.py     草图守卫：全定义/过原点/基准唯一/无串联/无过定义/无重复尺寸
│   ├─ sketch_audit.py     草图审计：全定义/基准/尺寸链/过定义逐件扫描 + JSON
│   ├─ geometry_audit.py   几何功能体检 v2：面三角网格点内外采样（air_cylinders/air_boxes/solid_points）+ 射线 + 体积/bbox/面数（草图审计的补充）
│   ├─ feature_audit.py    特征选型审计：MidPlane 切除=0、双向贯穿=0、非 Blind≤50%、单实体、草图全定义（第 8 要则）
│   ├─ delivery_gate.py    交付门禁：串联 sketch_audit + feature_audit + geometry_audit（要求旁挂 .audit.json）+ 可选 --asm 装配干涉 / --mechanics 力学；全 PASS+退出码 0 才可宣布完成
│   ├─ assembly_audit.py   装配干涉审计：干涉检查按零件对汇总，>100 mm³ FAIL；整机交付必跑
│   ├─ mechanics_audit.py  力学可靠性审计：轮缘/键槽底/齿根/接触/键/轴键槽/轴承 L10h；先算后建
│   ├─ settings_guard.py   设置只读守卫（默认 19 项快照→还原→回读校验）
│   ├─ install_guide.py    无底座引导：弹窗 + 桌面说明 txt（--html 可选）
│   ├─ install_skill.py    把经验包装进客户端 skills 目录（让技能被模型看见）
│   ├─ sw_bootstrap.py     底座路径自举（sw_paths.json 运行时生成；示例见 sw_paths.example.json）
│   ├─ inspect_sw_part.py / drawing_measure.py / gearbox_sizing.py
│   └─ build_housing_min.py / build_housing_v4~v8.py（早期箱体训练迭代，留作记录）
├─ cases/（10 个）
│   ├─ case-004 齿轮方程式 v2（交付版）、case-002 v1、case-001 打点反例
│   ├─ case-003 Toolbox 模板路线、case-005 斜齿轮（直齿版）、case-008 斜齿轮螺旋面
│   ├─ case-009 二级减速器整机、case-010 草图全定义审计（翻车复盘）
│   └─ case-011 对称件（中心线过原点）、case-012 非对称件（角点起笔）对照案例
├─ Toolboxskill/（Toolbox 标准件路线：脚本/映射字段/证据；使用前提见其 SKILL.md 顶部）
├─ 评测/（任务清单.md、评分表模板.md、评分表-记录模板.csv —— A/B 验证用；发布前对比实验.md / 数据.json）
└─ 训练任务提示词-经验包对外发布.md（最初的任务书，保留作验收依据）
```

## 九要则（详见 `SKILL.md §0`）

1. **图纸优先**：一切尺寸来自图纸/给定数据，矛盾就停下反馈，不自行编数。
2. **尺寸必须定义**：草图 `GetConstrainedStatus == 3`（黑）；不许欠定义(2)/过定义(4)/Fix 冒充；重复尺寸会被 SW 自动转从动，也要删。
3. **从原点起笔**：对称件中心线过原点、从原点起笔、尺寸对中心；非对称件包络四角之一＝原点起笔、尺寸从该角并联引出。
4. **无图纸时按数据 + 设计原则**（参数表 → 尺寸链 → 强度/刚度/工艺/装配）。
5. **交付前过闸门**：`sketch_audit.py` 全绿（基准唯一、无串联链、无过定义/重复尺寸）**且** `geometry_audit.py` 全绿（单实体；网格空气点被堵=0、固体点缺=0；体积/bbox/面数在规格内）；构建脚本保存前还需跑同一套自检。
6. **基准面与孔位**：同组特征端面共面；孔满足边距/对称/避圆角。
7. **对称特征先草图镜像/阵列**：草图内镜像/线性阵列/圆周阵列最优先（同一草图解决就不新增特征）；跨端面/跨体才用特征镜像/特征阵列（考虑操作）。先确认源特征本身有用（多余特征会被对称复制）；镜像/阵列后不得过定义，仍要全定义、核对孔位与体积、过 audit。配套 `tools/sw_symmetry.py` + `references/13-对称特征镜像与阵列.md`。
8. **拉伸/切除默认给定深度（Blind），少用其他类型（2026-12-16 重写）**：普通凸台/切除一律 `Blind`（单侧）；贴合壁/曲面/止口才 `UpToBody`/`UpToSurface`；对称件做一边 Blind 再镜像；**MidPlane 仅必要时单个中心凸台，禁止用于切除**；`ThroughAll` 仅贯穿通孔、`ThroughNext` 仅油路穿壁；禁止把双向全贯穿当默认；阵列只按机械设计等距组。配套 `tools/sw_extrude.py`、`references/16-拉伸类型与斜凸台练习.md`、`references/18-多零件配合与特征选型红线.md`。
9. **增量修改优先（禁止无谓重建，2026-12-17 追加）**：用户只指出局部问题时，只修改/重建受影响的那一件或特征；其余已验收件不重跑、不重建；先备份或写临时文件、成功再替换（禁止先删原件）；用户认为没问题的部分保持不动；全局参数联动或明确要求才整机重建，并先说明重跑/复用清单；禁止拿旧案例脚本复刻。配套 `references/19` §6。

## 三条硬规则

1. **齿轮用方程式画渐开线**，禁止打点离散；
2. **不要模板化**：每个特征能指回数据一行字；
3. **π 写 `pi`、尺寸写参数公式**，不写死小数常量。

## 已知限制

- **L1（自研 `sw_min`）未实现**：`check_env` 会显示 `-- 自研 sw_min False`；无底座时 **L1.5 必须阻断**（弹窗引导 + 桌面说明 + 停止，禁止 raw COM 硬做），或由用户选择 L0（指令单）。
- **L1.5/L0 硬阻断（2026-12-16 按用户反馈加固）**：`check_env` 明确打印「⛔ 禁止开工」；`install_guide --no-gui` 单独使用会被拒绝（仅 `--no-gui --test-only` 供自动化测试）；`sketch_audit` / `geometry_audit` 缺底座时直接退出码 2 并给出处理步骤，不再抛裸 `RuntimeError`。
- **Toolboxskill**：需本机合法授权的 SolidWorks（含 Toolbox）；仅在 SW 2025 SP0.0 + GB 库验证，其它版本/标准库/路径可能失败（见其 SKILL.md 顶部声明）。
- **旧案例脚本**（case-001~010、`tools/build_housing_v*`）：训练过程记录，已脱敏并通过 `py_compile` 语法检查，**未逐个在 SolidWorks 复跑**；默认输出 `out/...`，多数需底座，按需自行调整。
- 过定义状态 4/5/6/7 的分支用测试桩验证（SW 把重复尺寸自动转从动、状态仍为 3，不易用 API 造真红色过定义）。

## 新入口

- **纯提示词版**：`PROMPT_PACK.md`
- **L0 指令单模板**：`references/90-L0指令单模式.md`
- **A/B 评测**：`评测/任务清单.md`、`评测/评分表模板.md`、`评测/评分表-记录模板.csv`；**发布前对比实验**：`评测/发布前对比实验.md`（仅 solidworks-automation v2.2.0 vs 经验包+底座：齿轮/箱座/Toolbox + 扩展 3 组：端盖/斜油路块/对称多孔板，2026-12-15）
- **装后复检**：重载客户端 → 重跑 `check_env.py` → L2 才按 `SKILL.md §-1` 自动建模

## 许可证与来源

- 本包：**MIT License**（`LICENSE` / `NOTICE`），版本见 `VERSION`。
- 分发物**不包含任何第三方代码**；`solidworks-automation` 仅作为可选底座由用户自行安装（MIT），
  本包只给出来源、链接与安装步骤。
- 运行依赖：Python 3.10+、`pywin32`；`psutil`/`Pillow` 仅个别 demo/可选；SolidWorks 本体与 API 归 Dassault Systèmes 所有。

## 发布合规（GitHub 发布前已做的清理）

- **无第三方代码**：底座只引用不打包；运行失败不影响规则/检查工具。
- **Toolboxskill**：保留，但明确「需合法授权 SolidWorks（含 Toolbox）；仅 SW 2025 SP0.0 + GB 库验证；不随包提供母版数据」。
- **无 Toolbox 数据**：不含母版 `*.sldprt` / 数据库 / 方程原文转储；`masters/` 只留字段名映射；`Toolboxskill/references/` 也只保留字段名/写入方式/行为结论/实测数据，不再转录母版方程原文（母版方程请在用户本机 `--probe` 自查）。
- **无教材/第三方图片**：case-001 教材扫描页、case-006 第三方渲染图已移除；只留自拟参数表与脚本。
- **已脱敏**：本机绝对路径/用户名已清理（发布包文本复检通过）；`tools/sw_paths.json` 不随包分发
  （首次运行自动生成；示例 `tools/sw_paths.example.json`；`.gitignore` 已忽略）。
- 注意：`SW_SKILL_SCRIPTS` 环境变量可覆盖底座路径；`tools/sw_paths.json` 是运行时缓存，别提交。
