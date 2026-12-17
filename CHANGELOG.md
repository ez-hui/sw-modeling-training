# CHANGELOG

## v1.0.0 — 2026-12-15

### 新增（入口层）
- `SKILL.md` §-1 **开工门（Preflight Gate）**：任何建模任务的第一动作——先读六要则 → 输出「开工卡」→ 才允许调任何自动化建模 API。
- `SKILL.md` §-2 **设置只读原则**：默认只读；确需修改必须临时改（`settings_guard.guard`）并在结束还原 + 读回校验。
- `SKILL.md` §-3 **无底座引导**：弹窗 + 桌面《如何安装 SolidWorks 自动化技能》（只给链接与步骤，不复制不改写）。
- `description` 增加“任何 SolidWorks 建模/画草图任务开工前必须先读本文件并输出开工卡”。

### 新增（工具）
- `tools/sketch_guard.py`：`require_defined(m, symmetric=True/False, label=)`，在 `with sketch(...)` 块内检查
  `GetConstrainedStatus==3` + 过原点元素；不过抛 `SketchNotReady`。支持 `require_origin` 参数。
- `tools/settings_guard.py`：`snapshot/restore/verify_restored/diff/guard`；覆盖模板路径（8/9/10）与 toggle 111（始终使用默认模板）。
- `tools/install_guide.py`：桌面说明 + 弹窗（tkinter → ctypes MessageBoxW 兜底 → 终端降级）。

### 新增（文档）
- `references/12` §9「落笔三步：判对称 → 选主基准 → 并联标注」+ §9.5「CreateCenterRectangle 自动尺寸不稳定，需 fully_define 兜底」。
- `references/12` / `SKILL.md`：非对称件从“固定左下角”改为**包络四角之一（左上/左下/右下/右上），按图纸标注基准选**；主基准新增“右上”。
- `index.json`：加入 sketch_guard / settings_guard / install_guide 三个工具条目与新 load_policy。
- `训练任务提示词-经验包对外发布.md`：12 节总提示词（待做栏 1～4 / 双实验 / 红线）。

### 验证记录
- `t_guard.py`：对称中心矩形 → OK；偏移/欠定义 → 拒绝；左下角在原点但欠定义 → 拒绝。
- `t_settings.py`：snapshot 4 项 → 改 toggle → diff 检出 → restore 返回 [] → guard 自动还原。
- `demo_box_sketch.py`：箱座首草图（280×511 中心矩形），status=3、2 尺寸、9 关系、fix=0。
- `box_train.py`：底板 280×511×20 → 箱壁 188×431×140 → 凸缘 234×527×12 → 内腔 172×415（切 152），四张草图均过 guard。

### 追加（2026-12-15 08:55）
- 箱座训练版加实体圆角：凸缘四角 R16、箱壁四角 R5、底板四角 R16（`box_fillet.py`，按边长过滤选边）；更正 references/60 过时的“选边接口未打通”说法，并记录 convex_only 只中一半的坑。

### 追加 2（2026-12-15 09:00）
- SKILL.md §0 新增「圆角 / 倒角的做法（按有无图纸分两种）」+ 开工卡加「圆角/倒角」行；index.json 加 fillet_chamfer_rule；references/60 措辞同步。

### 追加 3（2026-12-15 09:07）
- 新增 tools/check_env.py（判级入口 L2/L1/L1.5/L0 + 建议 + --guide/--json/--simulate-no-base）；SKILL.md §-1 第 0 步加判级。
- 修 install_guide.desktop_dir：改用 SHGetKnownFolderPath（兼容中文桌面名与 OneDrive 重定向），不再靠子进程调用取路径（中文桌面名会被解成盘符根目录）
### 追加 4（2026-12-15 09:20）
- 实测 install_guide 全流程（真机、真桌面）：`check_env --simulate-no-base` → L1.5 → 弹窗（ctypes MessageBoxW，标题/正文/是(Y)/否(N) 全部正常）→ 点「否」返回 manual → 桌面生成《如何安装 SolidWorks 自动化技能.txt》（桌面，1513 B，五段齐全、含仓库链接）。
- 修正弹窗文案：点【是】那行不再重复文件名（原来 .txt 会被换行截断）；桌面取不到时回退当前目录已单测通过。

### 追加 5（2026-12-15 09:19）
- install_guide.py 真机人工操作验收：用户点「是(Y)」→ 返回 open → os.startfile 打开桌面说明《如何安装 SolidWorks 自动化技能.txt》（五段齐全）。两分支均通过：否→manual（自动点）、是→open（人工点）。
- install_guide 文案定稿（弹窗不再重复文件名）；tools/check_env.py 判级 L2/L1/L1.5/L0 已随包。

### 追加 6（2026-12-15 09:45 · 待做栏 4 收尾 + 发布件）
- `sketch_guard.py`：新增 `analyze_dimensions()`（基准唯一 / 串联尺寸链 / 中心线 / DOF 记录）、`sketch_dimensions()`、`construction_centerline()`、`sketch_bbox()`；`check_sketch/require_defined` 增查：对称件缺构造中心线、基准 mixed、串联链。
- `sketch_audit.py`：新增 4 项检查（①过原点构造中心线 ②尺寸同一基准 ③串联尺寸链 ④剩余自由度）；输出 `datum_uniform / datum_issues / chained_dimensions / construction_centerline_sketches / centerline_missing / remaining_dof_zero`；退出码仍 0/1。实测：箱座 4/4 通过；负例 _sym_bad_offset（基准 mixed）、_sym_bad_nocenter（centerline_missing）、_asym_bad_chain（chain H@120,50）、欠定义圆矩形（自由度0=False）均被拦。
- 对照案例：`cases/case-011-对称件中心线过原点/`、`cases/case-012-非对称件角点起笔/`（demo.py + README + 5 个 SLDPRT；正例过 guard，反例被拒）；index.json 登记 case-011/012。
- `SKILL.md §-1`：新增「逐特征汇报」格式（[feat N] 全定义/基准/尺寸数/剩余自由度/基准唯一/尺寸链）与硬性禁止（禁止建完再补尺寸、禁止跳过 guard+汇报、禁止把欠定义留给审计）。
- 发布件：新增 `LICENSE`（MIT）+ `NOTICE`（声明不含第三方代码、底座仅引用、依赖许可）；README 增「许可证与来源」；`tools/sw_paths.json` 清空本机绝对路径改占位，实测 `check_env` 仍能自动扫描到 `solidworks-automation//scripts` 并重写缓存。
- 坑清单 K1：`AddDimension2` 会弹「修改」模态框阻塞脚本（demo 用后线程点确定）；K2：四项检查的机器判据。

### 追加 7（2026-12-15 10:15 · 过定义/状态码细化）
- 核实 `GetConstrainedStatus` 真实取值（swConstrainedStatus_e）：1 未知 / 2 欠定义 / 3 完全定义 / 4 过定义 / 5 无解 / 6 无效解 / 7 自动求解关闭（不是 0 起算）。
- `sketch_guard`：状态≠3 按 2/4/5/6/7 分别报错（4=过定义/约束冲突，提示删冲突/冗余、不许 Fix 掩盖）；check 记录增 `status_label`、`over_defined`。
- `sketch_audit`：`under_defined` 改为只含 status=2，新增 `over_defined` / `other_status` / `status_labels`；过定义单独一条 problem；remaining_dof 对 4/5/6/7 记 None（不再误记 >0）。
- 文档纠错：`references/05` 原写“蓝色=过定义/绿色=欠定义”有误，改为 蓝=欠定义、红=过定义、黑=完全定义；`references/12` 原写“过定义 == 2”改为 ==4；`references/20 I2` 换成 1～7 对照表；SKILL.md 第 2 要则补全状态码。
- 测试：测试桩验证 status=4 → check_sketch ok=False 且 problems 指明“过定义”；verdict 对 over_defined 列出单独问题；重复尺寸被 SW 自动设为从动（状态仍 3），故 4/5/6/7 分支用桩验证。

### 追加 8（2026-12-15 10:20 · 尺寸过定义/重复标注专项）
- 新增检测：`analyze_dimensions()` 读 `IDimension.DrivenState`（1=从动，2=驱动）→ `driven_dimensions`；同一对锚点被标多次 → `duplicate_dimensions`。
- `sketch_guard.check_sketch` / `sketch_audit`：从动/重复尺寸单独报问题（“从动/多余尺寸…删掉多余尺寸，只留驱动尺寸”），即使 status==3 也不放行；audit 增字段 `driven_dimensions/duplicate_dimensions/dimension_clean` 与打印 `多余尺寸=N`。
- 实测：矩形 200×100 全定义后再加一个高度尺寸 → SW 自动转从动 D3（status 仍 3）→ guard 拒、audit 判 FAIL（全定义 1/1、多余尺寸=1）；合格件（箱座 4 草图、两个案例正例）误报为 0。
- 文档：SKILL.md 第 2 要则加“同一对图元只标一个驱动尺寸”；references/12 §9.3 加第 5 条；references/20 K3；index criteria 同步。

### 追加 9（2026-12-15 10:40 · 发布前合规清理，面向 GitHub）
- 删除版权/许可风险内容：`Toolboxskill/masters/*.raw.txt`（母版方程原文转储 5 个）、`helical_gb.json` 中取自母版方程的 `shift_patches`（变位补丁）；`cases/case-001.../drawing.jpg`（教材《机械零件图》扫描页）、`cases/case-006-减速箱体/`（第三方渲染图 3 张）；`*.bak` 2 个。
- Toolboxskill/masters 增 README（说明不随包分发母版数据/方程，映射表仅字段名）；references/60 去失效图引用；case-001/004 README 注明原图未分发；Toolbox 示例路径改 `out/`。
- 路径脱敏：全包 58 个文本文件把本机绝对路径（如原工作目录、桌面、SolidWorks 安装路径）替换为 `out/`、`samples/`、`solidworks-automation` 等相对占位；index.json 环境与案例路径同步；examples 的 `X://`、`C://SOLIDWORKS Data` 为通用默认路径保留。
- NOTICE 重写（无第三方代码/Toolbox 数据/非原创图片/隐私/依赖许可/商标）；README 增「发布合规」节；新增 `.gitignore`（忽略 sw_paths.json 真实值、out/、tmp/、缓存、SLDPRT）。

### 追加 10（2026-12-15 10:55 · 选 B：保留 Toolboxskill + 显式使用声明）
- 保留 `Toolboxskill/`（不随包分发母版数据/方程原文）；在 `Toolboxskill/SKILL.md` 顶部、`references/40-Toolbox路线.md` 顶部、`README.md` 发布合规节、`Toolboxskill/masters/README.md` 加：需本机合法授权 SolidWorks（含 Toolbox）；仅在 SW 2025 SP0.0 + GB 库 + 默认 Toolbox 路径验证，其它版本/标准库/路径可能失败；非官方支持用法、MIT 不担保；SolidWorks/Toolbox 商标归 Dassault。
- NOTICE 第 3 条原已有授权声明，保持。README 仍保留「无 Toolbox 数据」说明。

### 追加 11（2026-12-15 11:04 · 可直接发布的干净目录）
- `发布/sw-modeling-training/` 与 `发布/sw-modeling-training-v1.0.zip`：发布版**不含** `tools/sw_paths.json`、`out/`、`tmp/`、`__pycache__/`、`*.pyc`；新增 `tools/sw_paths.example.json` 作示例；首次运行由 `sw_bootstrap` 自动生成 `sw_paths.json`（已实测无该文件时 `check_env`/`sketch_audit` 正常，配置自动重建）。
- README 同步措辞；zip 根为 `sw-modeling-training/`，可直接解压上传 GitHub 或作 Release 附件。

### 追加 12（2026-12-15 11:15 · A 组待做：L0 指令单 / 装后复检 / 提示词包 / 评测模板）
- 新增 `references/90-L0指令单模式.md`：L0 六段指令单（开工卡→特征表→逐步操作→自检清单→常见坑→收尾）+ 最小示例。
- `SKILL.md §-3` 增：安装后重载客户端→重跑 `check_env.py`→L2 才建模；L0 时按 references/90 输出指令单。`check_env.py` 的 L1.5/L0 下一步提示、`install_guide.py` 说明文件第四段（加 `python tools/check_env.py` 复检）与「否→manual」提示同步。
- 新增 `PROMPT_PACK.md`：纯提示词单文件版（环境判定/开工门/六要则/草图规则/状态码/圆角/设置只读/工具/L0/参考索引）。
- 新增 `评测/任务清单.md`（T1 齿轮·T2 阶梯轴·T3 端盖·T4 箱座·T5 非对称支架·T6 装配；实验2 用 T2/T3/T5；统一提示词与机检项、执行流程）、`评测/评分表模板.md`（8 指标定义/盲评/汇总/清单）、`评测/评分表-记录模板.csv`。
- index.json 加 references/90、prompt_pack、evaluation；README 加「新入口」节。L1/sw_min 按用户要求暂不处理。

### 追加 13（2026-12-15 11:25 · B/C 项收尾）
- B6 文档一致：SKILL.md 去掉“约 110 行”过时声明；README 重写（目录结构/15 篇 references/15 个 tools/10 个 cases 已同步）；任务提示词 md 顶部加状态说明并修正篇数。
- B7 index.json：删除外部 CAD 目录的重复 case-006 条目；补齐/修正全部 11 条 case 的 record（校验均存在）；case-005 补 README。
- B8：README 增「已知限制」：旧案例脚本脱敏后仅做语法检查、未逐个在 SW 复跑。
- C10：开工卡增「设置改动声明」行（SKILL/PROMPT_PACK）；settings_guard 默认快照扩到 19 项（模板 8/9/10+53、开关 111/319/210/660/469/520、整数 3/301/44/45/46/47/51/263、浮点 32），并修复 restore/verify 对 custom 快照键的校验；实测 flip toggle 319（连带 interval 3 变 0）→ diff → restore → verify=[] → guard 还原 OK。
- C11：install_guide 新增 `--html`（同目录生成可点仓库/发布页链接的 .html）；`--no-gui --html` 实测生成 2711 B。
- C12：新增 VERSION=1.0.0；CHANGELOG 标题改 v1.0.0（zip 文件名仍 v1.0）。
- C14：过定义 4/5/6/7 仍为测试桩验证（文档已写明限制）。C13 箱座座孔/内腔 R6 属模型演示线，未动（见 README 已知限制/待后续专项）。

### 追加 14（2026-12-15 14:35 · 解决「经验包没被调用」：安装 + 触发 + 激活）
- 根因：经验包不在客户端 skills 目录（本机 `~/.workbuddy/skills` 里没有它），模型技能清单里看不到 → 直接选了 solidworks-automation；
  外加 skills 是模型自选，存在被抢跑概率。
- `SKILL.md`：description 改为触发词密集的「【SolidWorks/SW 建模先读·强制】…必须先加载本技能…未输出开工卡不得调用任何 SolidWorks API」；
  新增「调用顺序（硬门 · 先于 §-1 与一切建模 API）」：声明已加载 → check_env → 开工卡 → 才可调 solidworks-automation；违规即停。
- 新增 `tools/install_skill.py`（复制到 skills 目录，`--target/--list/--dry-run`，跳过 sw_paths.json/缓存）；
  新增 `安装与验收.md`（为什么没调用 / 三步安装 / 四条验收 / 排查表 / 兜底）与 `激活提示词.md`（粘全局指令强制顺序）。
- `PROMPT_PACK.md` 首段加入「已加载声明 + 无开工卡禁止调 API」；README 顶部加「安装」节；index.json 加 activation。
- 本机已装到客户端 skills 目录 `<skills>/sw-modeling-training/`（新会话可见）。

### 追加 15（2026-12-15 14:55 · 技能调用验证 + guard 改进 + 三处同步 + 测试箱座1 按经验包重做）
- **调用验证**：重启客户端后 `Skill sw-modeling-training` 成功加载（来自客户端 skills 目录）；本会话按硬门先声明+开工卡再调 API。
- **三处同步**：新增 `tools/sync_all.py`（源目录 → `%USERPROFILE%/.workbuddy/skills/sw-modeling-training` → <源上级>/发布 + zip，含 md5 校验）；以后每次改动运行它即可保持三处一致。
- **sketch_guard 修复**（为了让偏置孔/半圆凸台能真实通过门槛）：
  1) 基准判定只用定位尺寸（≥2 锚点），直径/半径等单锚点形状尺寸不再干扰基准归类（否则单孔草图 datum=mixed 被误拒）；
  2) 斜对两点的 H/V 尺寸锚点相同，不再误报"重复标注"。
  回归：case-011/012 与 箱座_训练版 结论不变。
- **建模测试（测试箱座1，经验包流程版）**：`redo/box_skill_build.py`，47 特征 / 47 草图：
  主体块 300×616×160 → 外台阶 flip 切 140 → 内腔 190×520×140 → 剖分凸缘 246×616×12 → 回切内腔 →
  实体圆角 底板 R20 / 凸缘 R16 / 箱壁 R10 → 左右各 3 个半圆凸台（R58/61/70，Y=-160/0/+160）+ 座孔 φ80/85/100 深 28/29/31
  + 端盖螺孔 M8 底孔×12 → 两两轴承座之间 M12 过孔 ×4（X=±109, Y=±75.5）→ 剖分面 M12×4 + M10×4 + 销 φ8×2 → 地脚孔 φ17.5×4。
  结果：47/47 全定义、47 次 `[guard] OK`、`sketch_audit` → **OK（0 不合格）**；settings_guard 还原 19 项；外形 300×616×160，体积 5.83 L，109 面。

### 追加 16（2026-12-15 16:45 · 第 7 要则：对称特征草图镜像/阵列优先 + 测试箱座1 v2 实测）
- **用户需求**：对称特征优先用草图内镜像/线性阵列/圆周阵列，减少步骤、简化设计树；特征级镜像/阵列作为「考虑操作」次选。
- **本机实测（探测脚本 `redo/sk_probe*.py`）**：
  - 草图镜像 `ModelDoc2.SketchMirror`（轴 mark=2、实体 mark=1）→ 镜像后仍 status=3、不加尺寸（座端盖 2 孔→1 草图）。
  - 草图线性阵列 `CreateLinearSketchStepAndRepeat`：**先选种子 Select2(False,0)**（不选返回 True 但空操作）；**AngleY=π/2** 才沿 Y；5 个尺寸显示开关全 False + `fully_define_sketch` 补关系 → status=3；开 True 会重复/过定义。
  - 草图圆周阵列 `CreateCircularSketchStepAndRepeat`：中心 = 种子 + R·(cos ArcAngle, sin ArcAngle)（勿选中心点，负角返回 False）；三尺寸开关全 False + FD → status=3（2×180° 对角销孔、4×90° 均验证）。
  - 特征镜像 `InsertMirrorFeature2`：官方 mark=特征 1/基准面 2；底座 `sw_part.mirror_feature` 的 mark=4/1 实测返回 None（失败）→ 改用 `tools/sw_symmetry.feature_mirror`。
- **新增/修改**：`SKILL.md` §0 改为「建模七要则」并加第 7 要则（顺序表+硬性要求+API 坑+实测样例）；新增 `references/13-对称特征镜像与阵列.md`、`tools/sw_symmetry.py`；`PROMPT_PACK.md`/`README.md`/`index.json` 同步（load_policy 七要则、symmetry_pattern_rule、references/13、tools/sw_symmetry、decision）。
- **测试箱座1 v2（`redo/box_skill_build_v2.py`，178.7 s）**：47 特征/47 草图 → **20 条特征记录 / 19 草图**（右端 3 座 9 特征一次特征镜像 + 3 个草图镜像端盖 2 孔 + 4 组 2×2 草图线性阵列 + 1 组对角草图圆周阵列）；设计树节点 126→**68**（草图 47→19、实体特征 47→19+1 特征镜像、基准面 9→6）；设计树节点 126→**68**（草图 47→19、实体特征 47→19+1 特征镜像、基准面 9→6）；体积 **5,832,139.41 mm³**、**109 面**、bbox 300×616×160 与 v1 **完全一致**；镜像增量 +37851 = 源侧 +37851；`sketch_audit` 19/19、0 问题、退出码 0；settings_guard 还原 19 项；旧 47 特征模型备份 `redo/backup_测试箱座1_47feat.SLDPRT`。

### 追加 17（2026-12-15 16:35 · 删除遗留销孔 + 过定义专项复核 + 从头重建 v3）
- **用户指出**：截图红圈的两个多余孔（旧训练箱体遗留、本身无用途）要改掉；镜像/阵列注意别过定义；从头到尾重建。
- **定位**：红圈两孔 = 定位销孔 φ8 @(-64,-292) 与 (64,292)（对角、关于原点中心对称，旧训练箱体遗留，本零件无箱盖/销配合）→ 删除该草图+切除特征整条（不是跳实例）。
- **过定义专项**：构建脚本 `_finish()` 增加硬复核——每张草图 `status==3` 且 `driven_dimensions/duplicate_dimensions` 为空，日志逐张打印 `[过定义复核] … status=3，driven=0，duplicate=0，过定义=否`（v3 共 18 次全否）；阵列草图维持「尺寸显示开关全 False + fully_define_sketch 补关系」；`sketch_audit` 报 over_defined=0 / 多余尺寸=0。
- **v3 从头重建（`redo/box_skill_build_v2.py`，69.0 s）**：草图 47→**18**、实体特征 47→**18 + 1 特征镜像**（+3 圆角）、设计树节点 126→**66**；bbox 300×616×160；体积 **5,833,345.78 mm³**（较 v1 +1206.37 = 补回 2 个 φ8 孔）、面数 **107**；18 次 `[guard] OK`；`sketch_audit` **18/18、0 问题、退出码 0**；settings_guard 还原 19 项；截图与模型已更新（`模型\测试箱座1.SLDPRT`、`.png`、`_端视.png`）。
- **经验包更新**：`SKILL.md` 第7要则增加「先确认源特征本身有功能依据（镜像/阵列会放大错误；多余特征删源特征，对称不是保留理由）」并更新 v3 实测数据；`references/13` §7 改 v3 三列对比 + 新增 §8「先确认源特征本身有用」；`index.json`（precheck/evidence/pitfalls/decision）、`PROMPT_PACK.md`、`README.md` 同步；三处 sync_all 校验差异 0。

### 追加 18（2026-12-15 16:55 · 倾斜基准面与斜凸台（油标尺凸台类）能力验证）
- **需求**：验证能否通过「基准轴+基准面夹角」或倾斜基准面来做斜着伸出的凸台（油标尺/油尺凸台，也叫油标尺座），供以后类似倾斜特征使用。
- **实测（`redo/sk_probe_tilt.py`）**：基座块 100×80×50 → 基准轴（前视∩上视，`InsertAxis2(True)`）→ 倾斜基准面（选基准面 mark 0 + 基准轴 mark 1，`InsertRefPlane(16, radians(30), 4, 0,0,0)`，法向 (0,-0.5,0.866)）→ 斜面上凸台 φ24×15（+5986 mm³）→ 同轴斜孔 φ8×15（−754 mm³）；3 张草图全定义、3 次 guard OK、`sketch_audit` 3/3 0 问题退出码 0。附演示件 `out_demo/倾斜基准面凸台演示.SLDPRT` 与截图。另验证偏置面（上视 +20）→ 交线轴（过 y=20）→ 30° 斜面的定位链路。
- **新增**：`tools/sw_datum.py`（`offset_ref_plane / make_ref_axis / angled_ref_plane / plane_frame_mm`）；`references/14-倾斜基准面与斜凸台.md`（油标尺凸台命名、两种建法、草图/拉伸要点、位姿核对、验收清单、实测记录）。
- **同步修改**：`SKILL.md` §0 增「倾斜基准面 / 斜凸台」小节 + §5 参考表；`PROMPT_PACK.md` §4 增倾斜基准面条目；`README.md` 篇数 17 篇/19 个 py；`index.json` 加 references/14、tools/sw_datum、tilt_datum_rule、decision；三处 sync_all 校验差异 0。

### 追加 19（2026-12-15 17:05 · 测试箱座1 v4：补齐剩余特征（加强筋/回油沟/油标尺斜凸台+斜孔/放油孔））
- **需求**：把箱体剩下特征搞定（用户看有没有问题）。
- **v4 新增（`redo/box_skill_build_v4.py`，267.7 s）**：
  1) 加强筋 6×（3 座 × 左右外壁，7×12×140；种子草图 + 草图镜像 + 线性阵列 1×3 → 1 草图 1 特征，体积 +68473）；
  2) 回油沟 2×（剖分面 Y=±(260..263)、X±95、深 2，朝腔内开通；草图镜像 → 1 特征，体积 −2280）；
  3) 油标尺斜凸台 φ30×12 + 斜孔 φ16 深28（短壁 Y=+268、X=0、Z=-55，30° 倾斜基准面：腔底面偏置85→z=-55 面 + 上视偏置268→y=268 面 → 交线基准轴 → 基准面+轴+30° → 沿法向偏12得端面；体积 +7191 / −4078）；
  4) 放油孔 φ16.5 @(X=-45,Z=-122) 短壁深30（体积 −1711）。
- **结果**：23 草图（23/23 全定义）、23 次 `[guard] OK`、23 次过定义复核全否（driven=0/duplicate=0）；`sketch_audit` 23/23、0 问题、退出码 0；设计树节点 81（草图23、实体特征 1+22、圆角3、镜像1、基准面10、轴1）；体积 **5,900,941.7 mm³**、**170 面**、bbox 300×616×160；settings_guard 还原 19 项；截图与模型已更新（`模型\测试箱座1.SLDPRT`、`.png`、`_端视.png`，另存多视图于 `shots_testbox1_v4`）。
- **修复**：`tools/sw_symmetry.py::sketch_mirror` 被镜像实体选择改为全部 `Select2(True, 1)`（此前首个实体 append=False 会清掉中心线选择，导致镜像静默失效）；`references/13` §2 补坑、§0 第7要则补一句；`references/14` 增 §6 实装案例；同步三处。

### 追加 20（2026-12-15 17:55 · 测试箱座1 v5：油标尺斜凸台/放油孔移中部 + 斜实体建模/箱体经验包更新）
- **用户要求**：位置一般在中部，尺寸由我定；更新经验包 skill（提高斜实体建模）；减速器箱体类参考也要更新。
- **模型 v5（`redo/box_skill_build_v5.py`，243.5 s）**：油标尺斜凸台移至短端壁中部 X=0、Z=-70（30° 外倾，φ30×12，斜孔 φ16 深 28）；放油孔移至中线 X=0、Z=-122（φ16.5 深 30）；加强筋 6×（草图镜像+线性阵列 +68473）、回油沟 2×（草图镜像 −2280）不变。结果：23 草图全定义、23 次 `[guard] OK`、`[过定义复核]` 全否、`sketch_audit` 23/23 0 问题退出码 0；设计树 81 节点、体积 5,900,941.1 mm³、170 面、bbox 300×616×160、单实体；截图与模型更新；v4 备份 `redo/backup_测试箱座1_v4_23feat.SLDPRT`。
- **斜实体建模增强**：`references/14` 重写补 §1 位置经验（壁中部/放油孔底中线）、§2.2 箱壁定位套路（腔底面偏置+上视偏置→交线轴→夹角面→法向偏置端面/局部坐标换算）、§3 壁厚/孔深设计公式（`d_boss ≤ H+(T−R_b·sinα)/cosα`、`d_hole ≥ H+(T+R_h·sinα)/cosα`；T=8、α=30°、R_b=15→d_boss≤12.58 取12；R_h=8→d_hole≥25.86 取28）、§4 单实体/不穿腔验收、§6 改为 v5 实装；清理重复 §6。
- **减速器箱体参考更新**：`references/60-箱体类零件.md` 新增 §10「完整箱座特征清单与建模顺序（v5）」：12 步推荐顺序、完整参数表（含加强筋/回油沟/油标尺斜凸台+斜孔/放油孔）、防过定义与镜像/阵列规则、遗留孔删除教训、验收数据。
- **同步**：`SKILL.md` §0 倾斜基准面补 v5 实装+公式+references/60 §10；`index.json` tilt_datum_rule 增 position/formula/verify/evidence 与 decision；CHANGELOG 去重并追加本条；三处 sync_all 校验差异 0。

### 追加 21（2026-12-15 18:30 · 加强筋贯穿座孔返工 v7 + 斜凸台成形到实体 + 新增几何体检双审计）
- **用户指出两个硬伤**：① 加强筋做成前视面矩形沿 Z 全高盲拉（Z 0→−140），7mm 宽竖筋直接贯穿 3 个轴承座并填死半圆座孔；草图和 sketch_audit 全绿却没检出；② 油标尺斜凸台盲拉 12，没有用「成形到一个实体（UpToBody）」，背面半悬空/楔形。
- **加强筋修正（v6→v7）**：每座两侧各 1 条，只做到座凸台底缘：顶面 `Z=-(R-5)`（压入凸台环 5mm、不穿座孔），高 145−R=87/84/75；每座 1 草图 1 特征（草图镜像）+ `extrude_boss(..., start_offset=mm(-(R-5)), depth=mm(145-R))`；体积 +13782/+13278/+11765（共 +38824，原错误 +68473）。
- **斜凸台改 UpToBody=7**：选草图 mark0 + `SelectByID2(body.Name,"SOLIDBODY",...,True,1,EV(),0)` + `FeatureExtrusion3(True,False,True,7,0,0,0,...,Merge=True,UseFeatScope=False,UseAutoSelect=True,T0=0)` → 成功，+8510 mm³、+2 面、端面到箱壁自然收口、单实体；斜孔 φ16 深 28 → −4278；放油孔 −1711。
- **新增 `tools/geometry_audit.py`（几何体检，第二道审计）**：实体数=1 + `--clear-ray` 射线贯通（`SelectByRay`，命中=FAIL）+ 体积/bbox/面数；实测 v5 坏模型 3/3 座孔射线命中 FAIL、v7 3/3 不命中 PASS。交付前改为 sketch_audit + geometry_audit 双闸门。
- **v7 完整重建（`redo/box_skill_build_v7.py`，239.5 s）**：25 草图全定义、25 次 `[guard] OK`、过定义复核全否；`sketch_audit` 25/25 0 问题退出码 0；`geometry_audit` PASS；设计树 85 节点（草图 25、实体 1+24、圆角 3、镜像 1、基准面 10、轴 1）；体积 5,872,411.7 mm³、139 面、bbox 300×616×160、单实体；截图/模型更新；备份 `backup_测试箱座1_v6_ribfix_blindboss.SLDPRT`、`backup_测试箱座1_v5_badribs.SLDPRT`。
- **经验包更新**：SKILL 第 5 要则升级为双闸门+几何体检小节/红线；`references/14` 增 UpToBody 写法与 v7 案例；`references/60 §10` 改加强筋止于凸台底缘、斜凸台 UpToBody、v7 验收数据与返工教训；`references/20` 新增 K4 坑；README（tools 20 个 py）、PROMPT_PACK、index（tools/geometry_audit、tilt_datum_rule、decision）、CHANGELOG 同步；三处 sync_all 差异 0。

### 追加 22（2026-12-15 19:20 · v8 重建确认 UpToBody + 防漏检方案（几何功能体检 v2 网格采样 + 构建内自检））
- **用户指出**：斜台不是给定深度盲拉，而是「成形到实体（UpToBody）」；另要求对加强筋贯穿座孔的漏检提出方案，避免以后大问题检测不出。核对：v8 前最新模型 `凸台-拉伸9` 已是 UpToBody（+8510 mm³），用户截图打开的是 v6 备份（给定深度 12mm，+7191）。
- **v8 从头重建（`redo/box_skill_build_v8.py`，280.3 s）**：特征顺序同 v7，斜凸台 `FeatureExtrusion3(...,T1=7,...,Merge=True,UseAutoSelect=True)`（草图 mark0 + SOLIDBODY mark1），+8510 mm³；保存前新增 `functional_self_check(测试箱座1.audit.json)`：网格三角 4354、空气被堵 0、固体点缺 0，通过后再保存；25 草图全定义、25 次 guard OK、过定义全否、`sketch_audit` 25/25 0 问题退出码 0；体积 5,872,411.7 mm³、139 面、bbox 300×616×160、单实体；截图/模型更新，自检日志 `redo_box_v8_run.log`。
- **防漏检方案落地**：
  1) 每步特征预期体积解析断言（加强筋 2×12×7×(140−R)，v5 错筋 +68473 vs 预期 +38824 当场失败）；
  2) 保存前几何自检（不通过不保存；脚本内建）；
  3) `tools/geometry_audit.py` 升级 v2：`IFace2.GetTessTriangles(True)` 取面三角网格 → Python 射线奇偶法点内外判定，支持旁挂 `<零件>.audit.json`：`air_cylinders`（座孔/螺孔/地脚孔/油标斜孔/放油孔）、`air_boxes`（内腔）、`solid_points`（加强筋/凸台环/楔形收口/壁板）、`expect`（实体数/面数/体积/bbox）；保留旧 `--clear-ray/--hit-ray`。
  4) 实测对照：v5 坏模型 FAIL（3 座孔空气圆柱各 8/140 点实心，楔形收口点为空，空气被堵 24、固体缺 1、面 170≠139）；v8 PASS（1485 空气点被堵 0、8 固体点缺 0）。规格文件 `模型/测试箱座1.audit.json`（21 空气圆柱 + 1 空气盒 + 8 固体点）。
- **经验包更新**：新增 `references/15-几何功能体检与防漏检.md`；`SKILL.md` 第5要则改为“草图审计 + 几何功能体检 + 构建内自检”三闸门并加倾斜基准面 v8 实装/版本说明；`references/14` §3/§6、`references/20` K4、`references/60` §10 更新为 v8 + 网格体检；`README`（references 18 篇）、`PROMPT_PACK`、`index.json`（references/15、tools/geometry_audit、anti_miss_rule、tilt_datum_rule、decision）同步；三处 sync_all 校验差异 0。

### 追加 23（2026-12-15 20:30 · 三件特征类型练习 + 八要则第8条：拉伸/切除终止类型选型）
- **用户任务**：① 加强斜凸台/倾斜基准面，练各种形状斜凸台；② 学其他拉伸凸台类型；③ 学其他切除类型；建模放 `模型`，箱体旧件放 `模型\箱体`，更新全部经验包。
- **模型交付（`模型\`）**：
  - `练习01_斜基准面与多种斜凸台.SLDPRT`（7 草图全过 guard）：30° 斜面（基准面+轴+夹角，轴=Z30∩Y70）上圆形φ20/方形20×20/腰形36×16/六边形R10，45° 侧壁（轴=X110∩Z30）圆形φ20+同轴斜孔φ12深22；全部端面外偏 H14 → UpToBody 收口；体积 1,866,480.9、29 面、bbox [-110,-70,0,127,87.1,60]；体积 +4401/+5600/+2944/+3637/+4387/−2488。
  - `练习02_拉伸凸台终止类型.SLDPRT`（11 草图）：Blind25/UpToNext/UpToSurface/UpToSelection/OffsetFromSurface10/UpToBody/MidPlane20/双向12+10；dv +1256.6/+2010.6/+2010.6/+2010.6/+1508.0/+2010.6/+603.2/+703.7；体积 204,113.98、26 面、bbox z -2..56。
  - `练习03_拉伸切除终止类型.SLDPRT`（12 草图）：Blind6/ThroughAll/ThroughNext/UpToSurface/UpToSelection/OffsetFromSurface6留底2/UpToBody/ThroughAllBoth/MidPlane12；dv -301.6/-804.2/-402.1/-402.1/-402.1/-703.7/-402.1/-804.2/-301.6；体积 187,476.11、25 面。
  - 箱体旧件确认在 `模型\箱体`（测试箱座1 v8、箱座_草图/训练版、下箱体等；模型根目录已无散落箱体件）。
- **实测坑/知识**：草图 mark0+目标面/基准面/实体 mark1；Dir=True 反向；MidPlane D1=总深度；ThroughAllBoth 必须 sd=False T1=1 T2=1（单向 T1=9 只切一侧）；`offset_ref_plane` 负偏距静默失效；UpToVertex(3)/UpToSelection(10) 选实体顶点本机 SW2025 返回 None/被忽略（改参考基准面/OffsetFromSurface）；单实体切除 UpToBody 只停第一面；OffsetReverse1=False 向草图、True 远离；倾斜面圆心在局部轴线 u=0 时 guard 判基准不唯一（移离轴线解决）；`sketch_slot`/`sketch_polygon` 可直接全定义（手拼六边形/腰形 under-defined）。
- **新增/修改**：新增 `tools/sw_extrude.py`（extrude_boss_ex/extrude_cut_ex/target_face_ray/target_plane/target_body/END_CONDITIONS）；新增 `references/16-拉伸类型与斜凸台练习.md`（三件实测表、选型速查、代码模板、坑、Checklist）；`SKILL.md` 升「建模八要则」并加第8要则+§5 参考行+倾斜基准面链接；`PROMPT_PACK.md` 加第8条；`README.md`（references 19 篇、tools 21 个、八要则）；`references/14` 加延伸、`references/20` 新增 K5、`references/60` 加终止类型提示；`index.json`（load_policy 八要则、references/16、tools/sw_extrude、extrude_types_rule、decision）同步；CHANGELOG 本条；三处 sync_all 校验差异 0。

### 追加 24（2026-12-15 20:35 · 油路孔 ThroughNext 专项 + 终止类型决策卡/recommend_end_condition）
- **用户反馈**：经验包不会运用拉伸/切除类型；油塞孔要么平直打孔、要么斜凸台盲拉给定深度，经常做错；要求给出提升方向并更新 skill。
- **新增练习04** `模型\练习04_油路孔_ThroughNext.SLDPRT`（`redo/build_demo4.py`）：外箱 200×140×60 + 内腔 184×124×44；30° 斜凸台 φ30 UpToBody +9902 → 斜油孔 φ16 **ThroughNext** −4672（自动穿凸台+壁止于内壁，网格轴点 4～32mm 全空、远壁 solid）；直壁油塞孔 φ16.5 **ThroughNext** −1711（只穿 8mm 壁）；5 草图全定义、`sketch_audit` 5/5、15 面、679,615.36 mm³、13/13 网格点；预览 png + `模型\特征类型练习说明.md` §5。
- **经验包增强**：
  1) `tools/sw_extrude.py` 新增 `recommend_end_condition(kind, situation)` 场景→终止类型速查（boss: angled_wall/to_body/to_next/to_face/to_plane/offset_from/symmetric/two_sides/fixed_depth；cut: oil_port/through_cavity_wall/through_all/both_from_mid/leave_floor/stop_at_face/symmetric/blind_in_solid），返回 end/why/verify；
  2) 强制 **`[终止类型决策]` 行**：每个凸台/切除创建前写 特征/场景/选用/目标/为什么不用 Blind（若选 Blind）/校验；选 Blind 必须给不能到面/到体/到下一面的原因与深度依据；
  3) **油路孔专项规则**：穿壁入腔（油标尺孔/油塞孔/放油孔/回油孔/座孔/过孔）首选 `through_next`（自动止于内壁面、整圈切穿、不用盲深拍数），through_all 用于贯穿多层，through_all_both 内部面向两侧，真正盲孔才 blind+标准深度；油路/功能孔必须进 `.audit.json` 的 `air_cylinders` 并过保存前自检+geometry_audit；
  4) `references/16` 新增 §8 油路孔专项/练习04 实测/决策表；`SKILL.md` 第8要则补油路孔专项与决策卡；`PROMPT_PACK.md` 同步；`index.json` extrude_types_rule 增 oil_port_rule/decision_gate/evidence、tools.sw_extrude usage、decision；三处 sync_all 同步。

### 追加 25（2026-12-15 21:20 · 发布前对比实验：仅底座 vs 经验包+底座 + Toolbox 验证）
- **底座版本**：本机 solidworks-automation **v2.2.0**，GitHub 最新 Release v2.2.0（2026-11-22）一致，无需升级。
- **对比实验（`对比实验\\`）**：A=仅底座 v2.2.0（`sw_part` + `fully_define_sketch`，无经验包规则/审计）；B=经验包+底座（开工门/guard/八要则/双审计）。齿轮与箱座同参数、同机、同 Python 脚本。
  - 齿轮：A `sw_gear.py` pilot → 1 草图 1016 段弦线（0 约束/0 尺寸，status=2）、1018 面、31,697 mm³、无毂/键槽/倒角、sketch_audit 0% FAIL；B 方程式路线 → 58 个 B 样条渐开线齿面、243 面、39,664.92 mm³、`verify_v2` **20/20**（草图 3/5 全定义，案例以 B-rep 核验为准）；**B Toolbox 路线 → `Toolboxskill/toolbox_gear.py` 成功驱动 `spur gear_am.sldprt`**（Module/Num_teeth/Ap/Width/Hub_dia 写入+删 4 锁定方程+阵列29+自建毂/孔/键槽）→ 124 面、38,386.83 mm³、`toolbox_verify` da=62.0 PASS、键槽底 16.5、齿侧 R11.6 圆弧×58（近似，不用于公法线）。
  - 箱座：A 28 草图全定义但 `sketch_audit` **FAIL**（6 张对称草图缺过原点构造中心线）＋ `geometry_audit` **FAIL**（油标尺孔只切壁层 8mm、凸台外 12mm 未钻穿，空气圆柱 11/30 点实心；无圆角；水平凸台盲拉；84 节点/128 面/5,895,545.33）；B v9（v8 基础 + 油标尺孔/放油孔改 ThroughNext）25 草图 25/25 **PASS**、`geometry_audit` **PASS**（单实体 139 面、5,872,411.7 mm³、4354 三角、1485 空气点被堵 0、8 固体点缺 0）、3 圆角、30° 斜凸台 UpToBody(+8510)、斜孔 ThroughNext(-4278)、放油孔 ThroughNext(-1711)、settings 还原 19 项、85 节点；构建 246.1s（A 172.2s）。
  - 模型/截图分类：`对比实验\\仅调用SolidWorks Automation\\`、`对比实验\\调用经验包+SolidWorks Automation\\`（各含 `截图\\`）；报告 `对比实验\\对比报告.md`、`对比数据.json`；脚本 `对比实验\\脚本\\`（build_A_gear.py / build_A_housing.py / build_B_housing_v9.py / collect_stats.py / shot_compare.py / logs+json）。
- **经验包更新**：`评测/发布前对比实验.md`、`评测/发布前对比实验数据.json`；`index.json` 增 evaluation.pre_release_comparison 与 decision；`README.md` 评测清单更新；三处 sync_all 同步、重建 zip。

### 追加 26（2026-12-15 22:00 · 扩展对比第二轮 3 组两两建模：端盖 / 斜油路块 / 对称多孔板）
- **背景**：用户要求再做几个建模两两对比，突出经验包卖点。扩展对比放 `对比实验\\扩展对比\\01-端盖 / 02-斜油路块 / 03-对称多孔板`，每组各有 `仅调用SolidWorks Automation` 与 `调用经验包+SolidWorks Automation`（含模型、json、audit.json、`截图\\`）。
- **01 端盖**（法兰 φ140×10 + 止口 φ100×12 + 中心孔 φ50 + 4×φ9 PCD120）：A 4 草图全定义（底座 fully_define）但 `sketch_audit` FAIL（草图4 缺过原点中心线）；B 种子+两次草图镜像+ThroughAll/ThroughNext，sketch_audit OK 4/4；几何两者完全相同（10 面、202,444.23 mm³、空气 90 被堵 0、固体 8 缺 0）。
- **02 斜油路块**（120×100×60 小油箱，短壁中部 30° 斜凸台+φ16 油孔）：A 无倾斜基准面封装 → 水平凸台 φ30×12 盲拉(+8482)+水平孔 φ16×28(-4021)，bbox Y=62；B 30° 斜基准面（腔底面偏置 Z=-24 ∩ Y=50 → 轴 → 夹角，法向 dot=1.0000）+ 凸台 UpToBody(+8483) + 斜孔 ThroughNext(-4270)，bbox Y=67.89；A 对 B 规格 `geometry_audit` FAIL（bbox Y 62 vs 67.89；30°斜孔轴线 2/35 点实心；斜凸台环侧点缺失），B PASS（空气 95 被堵 0、固体 3 缺 0）。
- **03 对称多孔板**（180×140×16 + φ50 + 4×φ11 @(±65,±45)）：A 4 圆同草图 + 盲深 16，`sketch_audit` FAIL（草图3 缺中心线）；B 过原点十字中心线 + 种子 + 草图线性阵列 2×2 + ThroughAll/ThroughNext，OK 3/3；几何完全一致（11 面、365,701.95 mm³、空气 105 被堵 0、固体 8 缺 0）。
- **更新**：`对比报告.md` 增 §7 扩展对比；`对比数据.json` 增 extended_rounds；`评测/发布前对比实验.md`、`评测/发布前对比实验数据.json` 同步；`index.json` evaluation/decision；`CHANGELOG` 本条；三处 sync_all 校验差异 0。

### 追加 27（2026-12-15 22:15 · 发布前合规复查与清理）
- **背景**：用户要求检查是否存在侵权，随后准备发布到 GitHub。复查发现两类需清理内容：
  1) `Toolboxskill/references/10-参数映射.md` 仍逐条列出 Toolbox 母版方程原文（输入区/派生区 71 条），`40-五类齿轮映射.md` 含母版方程补丁/推导片段，`20/30` 文档与 `SKILL.md`、脚本注释、evidence 中有少量母版派生量表达式（孔深类、齿侧圆弧半径类表达式）——与 NOTICE「不转录母版数据/方程」声明不一致；
  2) 部分文本残留本机路径/用户名（CHANGELOG 历史条、index.json artifacts、评测报告、sync_all/install_skill/安装与验收示例）。
- **已清理**：
  - 重写 `Toolboxskill/references/10-参数映射.md` 为「字段名 → 页面字段 → 含义 → 写入方式 + 锁定项行为 + 特征树」；不转载母版方程原文/数值表；需要核对请用本机 `--probe`；
  - `40-五类齿轮映射.md` 去掉母版方程代码块/补丁，改为行为结论 + 实测数值（保留 Gleason/验收关系说明）；`20/30`、`Toolboxskill/SKILL.md`、`toolbox_gear.py`、`toolbox_drive.py`、`toolbox_verify.py`、`case-003`、`evidence/实测数据.md` 同步去掉母版表达式式表述；
  - 清理本机绝对路径/用户名：CHANGELOG、index.json、评测报告、`tools/sync_all.py`（默认路径改为相对/环境变量）、`tools/install_skill.py`、`安装与验收.md`；`tools/sw_paths.json` 仍为运行时缓存（.gitignore 已忽略、发布包不含）；
  - `NOTICE` / `README` 合规声明同步更新（含「references 不再转录母版方程」与 sw_paths 说明）。
- **复查**：全包文本（发布 zip 144 文件）无本机用户名/本机绝对路径；无母版方程列表/补丁；无第三方图片（仅 2 张自有 SolidWorks 模型截图 + 5 个自有演示 SLDPRT）；无第三方代码（仅运行时调用可选的 MIT 底座 solidworks-automation，NOTICE 已署名其 MIT 与仓库链接）。三处 sync_all 同步并重建 zip。

### 追加 28（2026-12-15 22:35 · GitHub 开源发布准备：README 卖点 + 设备登录发布）
- 用户要求发布到 GitHub（开源），并突出经验包卖点。
- README 顶部新增「开源 · MIT」标识与「为什么值得装（卖点）」：双审计（草图 + 几何功能体检）、A/B 同参数对比拦截的真实翻车（箱座/斜油路块/端盖/对称多孔板/齿轮/Toolbox）、强制流程、难特征现成套路（倾斜基准面/终止类型/对称阵列）、中文机械设计领域包。
- 发布流程：GitHub 公开仓库 https://github.com/ez-hui/sw-modeling-training （`main` 分支，Public，MIT，Copyright (c) 2026 ez-hui）；`发布/sw-modeling-training` = git 工作副本；zip 与源/C盘技能同步。

### 追加 29（2026-12-16 14:40 · v1.0.1 按外部用户反馈加固 L1.5 环境硬阻断与审计红线）
- **反馈来源**：外部用户《规范执行问题复盘(1).md》（2026-12-16，二级减速器装配修复）：`check_env.py` 判 L1.5 后未按 §-3 弹窗+引导+停止，直接用 win32com 底层 COM 完成装配修复；`sketch_audit.py` 因缺底座抛 RuntimeError，只用口头「自建数值校验替代」；事后补 `install_guide.py --no-gui`（仍无弹窗）；交付文档把「草图审计未执行」写成备注而非置顶限制。
- **根因**：旧 §-3 触发只写「L0，或 L1 但用户想用现成能力」，未明含 L1.5；check_env 只给「下一步」没给「⛔ 禁止开工」；install_guide 可随意 --no-gui；审计脚本缺底座抛裸 RuntimeError；交付文档无置顶限制要求。
- **修改**：
  1) `SKILL.md`：调用顺序硬门/§-1 第 0 步明确「L2/L1 才可开工；L1.5/L0 禁止开工（含 raw win32com/COM）」；重写 §-3 触发含 L1.5，新增**阻断卡**模板（判级/已执行/阻断原因/禁止事项/请用户选择/当前状态）；开工卡表增加「环境判级 L2」行；第 5 要则加红线「审计未执行=交付未完成，禁止自建校验替代，限制项必须置顶」；description 补 L1.5 阻断；
  2) `tools/check_env.py`：L1.5/L0 输出「结论：⛔ 禁止开工」+ 强制四步动作（install_guide 弹窗 → 阻断卡 → 停止），退出码仍 1；
  3) `tools/install_guide.py`：单独 `--no-gui` 直接拒绝（退出码 2）；新增 `--test-only` 仅测试用；弹窗文案加「判到 L2 前不得建模」；结束打印停止提示；
  4) `tools/sketch_audit.py` / `tools/geometry_audit.py`：缺底座/导入失败时打印处理步骤并退出码 2（不再抛裸 RuntimeError）；`tools/sw_bootstrap.py` 报错补 SKILL §-3 提示；
  5) `PROMPT_PACK.md` 判级表/阻断卡/命令同步（去掉 `[--no-gui]` 推荐，加 geometry_audit）；`README.md` 强制流程与已知限制补充；`安装与验收.md` 排查表增加 L1.5 行；`references/20-坑清单.md` 新增 **K6**（本次反馈全记录与对策）；
  6) `index.json` 新增 `env_gate_rule` 与 decision，`updated=2026-12-16`；本节 CHANGELOG。
- **实测**：`check_env.py --simulate-no-base` → L1.5 + ⛔ 禁止开工（exit 1）；`install_guide.py --no-gui` → 拒绝（exit 2）；`install_guide.py --no-gui --test-only` → 正常；临时目录模拟无底座运行 `sketch_audit.py` → 打印处理步骤（exit 2）；`py_compile` 全过。

### 追加 30（2026-12-16 19:45 · v1.0.2：减速器箱体标准特征固化清单 + 交付门禁 delivery_gate + 不可降级条款）
- **背景**：外部用户反馈另一执行者用本包做 127 组件二级减速器总装，草图全定义率 0%（总结第八节自认）却把「验收结果 ✓」写成交付。实测复核其 zip：`01_箱座` 16 草图 0 全定义（0%）、`02_箱盖` 11/0（0%）、`03_输入轴` 8/2（25%），合计 35 草图 2 全定义（6%），3 件全部 FAIL；无开工卡/逐草图 guard/`[feat N]`/双审计；典型坐标画法（草图1 status=2、dims=0、relations=4）。
- **v1.0.2 加固**：
  1) 新增 `references/17-减速器箱体标准特征固化清单.md`：箱座 **D01～D16**、箱盖 **C01～C11** 强制编号/级别/要求/验证；标准建模顺序；经验参数（δ=0.025a+3 等）；实测样例（测试箱座1 v8）；验收硬门；箱体任务开工卡必须附「箱体特征确认表」（逐条 有/无+依据+关键参数，必做项不得漏）；
  2) 新增 `templates/reducer_housing_checklist.json`（与 ref17 ID 对应的机器可读清单/顺序/验收项）；
  3) 新增 `tools/delivery_gate.py`：串联 `sketch_audit` + `geometry_audit`，要求每个零件旁挂 `<零件>.audit.json`（缺规格直接 FAIL），两者 PASS 且退出码 0 才允许宣布完成；实测合格 `测试箱座1.SLDPRT` → PASS（0）；反馈 `01_箱座.SLDPRT` → FAIL（1：sketch_audit exit 1 + 缺体检规格）；
  4) **不可降级条款**写入 SKILL 顶部/第 5 要则/PROMPT_PACK/README：大任务（整机/百件）不得用坐标画法跳过全定义/双审计；未过双审计 = 未完成，最终回复必须置顶【未完成】并停止，禁止用「几何精度不受影响/后续补约束/不影响装配」当交付；大任务按零件/批次拆分，每批过 `delivery_gate.py`；
  5) `references/20-坑清单.md` 新增 **K7**（127 组件降级交付实录 + 实测数字 + 对策）；`references/60 §10` 指向 ref17；`README.md` 目录树更新（references 20 篇、tools 22 个、templates/）；`index.json` 增 ref17/tools.delivery_gate/housing_feature_rule/anti_downgrade_rule/decision；
  6) VERSION → **1.0.2**；三处 sync_all 差异 0；GitHub main + Release v1.0.2 + zip 资产。
- **教训**：光有「规则写在文档里」挡不住大任务降级；必须把箱体特征做成编号清单（漏项可见）+ 交付门禁脚本（失败可见）+ 失败即停话术（不能把失败写成交付）。

### 追加 31（2026-12-16 20:05 · v1.0.3：输出克制条款，针对混元 HY4 Flash 等推理模型）
- **背景**：用户反馈调用本包时，混元 HY4 Flash 等推理模型在思考/运行中会说很多字——把内部核对当正文「说出来」，逐条念特征、复述条款。根因分两层：① 思考被显示 = 推理模型 reasoning 通道 + 客户端展示（skill 管不了，关显示在客户端）；② 「说好多特征」= 本包是检查表流程（SKILL L64/L67 逐特征 `[feat N]`、L115 箱体确认表 D01～D16/C01～C11、L515 `[终止类型决策]`），模型在推理里逐条对账。
- **修改**：
  1) `SKILL.md` 新增 **§-0 输出克制条款**（置于 §0 八要则之前）：内部推理只做「核对→决定」，不得复述条款原文/逐条重念确认表/一次性罗列全部特征；对外只允许 5 种固定块（一句加载声明、开工卡含确认表只出一次、每特征一行 `[feat N]` + 每凸台切除前一行 `[终止类型决策]`、交付总结或阻断卡、用户明确要求的讲解）；禁止思维过程自述、条款原文、废弃方案、坐标/参数试错进入对外文本；确认表后续只写编号状态（`D05 已建`）；`[feat N]` 一行不能少但每行不能多写。适用模型列表加混元（Hunyuan）；硬门第 4 条与 L67 逐特征汇报处加「单行、不附解释/推导（见 §-0）」。
  2) `PROMPT_PACK.md` 新增 **§2B 输出克制条款**（同内容压缩版）；执行循环 ⑦ 注明单行不附解释。
  3) `references/17` §0 第 4 条加：确认表只在开工卡出现一次，后续只写编号状态，推理模型不得逐条重念整张表。
  4) `README.md` 强制流程节新增「输出克制（混元等推理模型）」一段；`index.json` 新增 `output_restraint_rule` 与 decision。
- **边界**：reasoning 通道是否显示由模型/客户端决定（想完全看不到需在客户端关闭思考展示）；本条款约束的是模型对外输出与「推理里不复述清单」；审计留痕（逐特征行、确认表、双审计）一条不砍。
- **实测**：条款落位核对（SKILL §-0 在 §0 前、PROMPT_PACK §2B、ref17、README、index.json 键存在）；`py_compile` 无脚本改动；三处 sync 差异 0。

### 追加 32（2026-12-16 20:45 · v1.0.4：首次安装安全风险提示说明（只加声明 / description 中性化，不改包结构））
- **背景**：用户反馈别人首次安装本 skill 时客户端提示「安装风险 / 需手动确认」；用户选择「只加声明不改包」。
- **原因**：WorkBuddy 对上传/导入 Skill 先做安全检测（非高风险自动继续安装、高风险始终须手动确认）。本包命中项：60 个 .py（tools 22 + cases 35 + Toolboxskill 3，147 文件中占四成）+ 系统操作（win32com COM、`winreg` 读注册表、`ctypes` MessageBoxW 弹窗 + `os.startfile`、`subprocess`、`shutil`/`os.remove`、`Get/SetUserPreference`）+ description 的「【…强制】必须先加载」措辞 + 外部 URL；已复检包内无 `eval/exec/base64/socket/urllib/requests` 调用。
- **修改（不改包结构）**：
  1) `README.md` 顶部新增 **「安全与权限声明（安装前请读）」**：操作/脚本/用途对照表、不做什么、为什么弹风险提示、可选脚本不自动运行；
  2) `NOTICE` 新增第 7 条「安全与权限声明（安装风险提示说明）」；
  3) `SKILL.md` frontmatter description **中性化**：「【SolidWorks/SW 建模先读·强制】只要用户要求…必须先加载本技能」→「SolidWorks/SW 建模前建议先加载本技能：适用于…」；结尾「不得/禁止」→「不应/应先…」（正文流程与审计条款不变）；
  4) `index.json` 增 `security_notice` 与 decision；VERSION → **1.0.4**。
- **未改**：发布包文件结构 / 脚本清单不变（用户选择）；三处 sync_all 差异 0；GitHub main + Release v1.0.4。

### 追加 33（2026-12-16 21:55 · V1.0.0 正式发布：特征选型红线重写 + feature_audit 并入交付门禁 + 箱体防丑/齿轮轴-轴段/多零件配套）
- **版本说明**：按用户要求，对外统一为 **V1.0.0**；此前内部迭代 v1.0.1～v1.0.4 不再单独发布（旧 Release 删除），GitHub 仅保留本 V1.0.0 正式 Release。
- **背景（用户反馈坏例）**：别人用本包做的 `rebuild_v2_减速器总装_完整.zip` 远差于本地：箱座加强筋三角、轴承座像外贴马鞍、箱盖被「两侧对称 300mm 切除」切出大洞、齿轮（轴分开型）无中心孔/键槽悬在轴旁、轴段不做、无审计就交付。
- **实测复核（SW 打开坏/好件读特征树）**：
  - 坏 `01_箱座`：16 草图 0 全定义、0 尺寸；15 拉伸 = 11 个 MidPlane（9 凸台+2 切除）+ 4 个双向贯穿；无审计 JSON。
  - 坏 `02_箱盖`：11 草图 0 全定义、2 实体；11 拉伸 = 6 MidPlane 凸台 + 3 MidPlane 切除（含 300mm）+ 2 双向贯穿；方块盒非弧形。
  - 坏 `03/04/05` 轴：8/7/9 草图各仅 2 张键槽草图全定义，轴段草图 0 尺寸。
  - 黄金 `测试箱座1.SLDPRT`：25/25 全定义、83 尺寸、24 Blind + 1 UpToBody、无 MidPlane、单实体。好例 `箱座` 33/35、`箱盖`（弧形拱顶）27/29、`高速轴` 2/3（仍有少量欠定义，也需返工）。
  - 结论：不是「审计没用」，是坏执行者没跑审计且旧审计查不到「特征选型滥用/多实体/齿轮缺孔/轴段缺段」。
- **修改**：
  1) **第 8 要则重写**（SKILL + PROMPT_PACK + README）：默认给定深度 `Blind`（单侧）→ 贴壁/曲面才 `UpToBody`/`UpToSurface`；对称件做一边 Blind 再镜像；MidPlane 仅必要时单个中心凸台、**禁止 MidPlane 切除**；`ThroughAll` 仅贯穿通孔、`ThroughNext` 仅油路穿壁；**禁止 `through_all_both` 当默认**；线性/圆周阵列只按机械设计等距组。`sw_extrude._RECOMMEND` 的 symmetric 改 `blind`（新增 center_boss→midplane），docstring 加选型红线；ref16 顶部加「能力清单≠默认用法」警告。
  2) **新增 `tools/feature_audit.py`**（并入 `delivery_gate.py` 三闸门）：判 MidPlane 切除=0、MidPlane 凸台≤2、双向贯穿=0、非 Blind 占比≤50%（拉伸≥4）、单实体、草图 100% 全定义、0 尺寸草图=0。实测：`测试箱座1` PASS；坏 `01_箱座` FAIL（0/16、MidPlane 切除 2、双向贯穿 4、非 Blind 100%）；`02_箱盖` FAIL（0/11、2 实体、MidPlane 切除 3、双向贯穿 2）；`03_输入轴` FAIL（2/8、0 尺寸 6 张）；`delivery_gate.py 测试箱座1` PASS、坏 `01_箱座` FAIL。
  3) **箱体防丑红线**（ref17 新增 §0.5 G01～G06 + 改 D04/D10/C01）：箱盖弧形拱顶（禁方块盒）、加强筋矩形直筋（禁三角/楔形）、轴承座与箱壁一体（R_b=R孔+2.5～3.5δ、内端不凸入内腔、禁马鞍块）、无功能孔禁止、特征选型红线、黄金样例；`templates/reducer_housing_checklist.json` 同步条目名/红线/验证。
  4) **新增 `references/18-多零件配合与特征选型红线.md`**：坏例实测表；特征选型红线表；箱体外形摘要；**齿轮轴分开型**（齿轮必须有轴孔+键槽+轮毂，轴有对应键槽+轴向定位，键独立零件；交付 `[配合对]` 表）；**轴段表**逐段建模不得省段；多零件逐件过三闸门才下一件。
  5) **§-0 输出克制** 增第 6 条：多零件输出更省、单件未过 `delivery_gate.py` 不得开始下一件。
  6) `references/20` 新增 **K8**；`index.json` 增 `feature_selection_rule` / `gear_shaft_pair_rule` / `tools.feature_audit`、更新 `extrude_types_rule` / `housing_feature_rule` / `tools.delivery_gate` / ref18 / decision；README 目录/三闸门/选型红线；VERSION → **1.0.0**（正式）。


### 追加 34（2026-12-17 · V1.0.1：装配干涉闸门 + 力学可靠性闸门 + 非对称箱盖 + 键型选型 + 禁止无谓重建）
- **背景**：二级减速器整机测试（a=160/160，齿轮与轴分开，输出 `D:/桌面/文档/学习/训练skill文件提升`）暴露：① 旧对称箱盖与齿轮4 干涉 6 处 ≈15,600 mm³，三闸门未跑装配干涉；② 无力学/失效校核（齿轮1 轮缘 5.0mm、键槽底 1.2mm）；③ 键只有 A 型长方体、无选型说明；④ 修局部时批量重建齿轮/箱盖、`build_cover.py` 先删原件导致失败后原件丢失。
- **新增**：`tools/assembly_audit.py`（干涉按零件对汇总，>100 mm³ FAIL）；`tools/mechanics_audit.py`（轮缘/键槽底/齿根/接触/键/轴键槽/轴承 L10h，30/30 PASS）；`references/19-力学可靠性与装配干涉审计.md`；`delivery_gate.py` 增 `--asm` / `--mechanics`；SKILL 第 9 要则“增量修改优先（禁止无谓重建）”，第 5 要则扩为五道闸门；README/PROMPT_PACK 同步；ref17 G01/C01 改非对称相切双弧、新增 G07/G08；ref20 新增 K9/K10；模板 JSON 同步。
- **模型修正**：箱盖仅改一件——按齿轮包络非对称相切双弧（内腔脊点 y=80,z=150，右弧 R≈189.6/左 R≈509.6；外轮廓脊点 z=158，右 R≈197.1/左 R≈507.8；视孔凸台 z=148→165），19 特征全定义，装配干涉复核；齿轮3/4 补相位重建；其余零件不动。
- **坑记录**：双弧只端点重合时 `fully_define_sketch` 留 1 DOF（status=2）；须保存 `Create3PointArc` 返回对象并 `Select4` 两弧 + `SketchAddConstraints("sgTANGENT")` 后置全定义。VERSION → 1.0.1。
- **复核**：`assembly_audit.py` 对重建后的总装 **PASS（零件对 0、超阈值 0）**——箱盖-齿轮4 干涉 0，齿轮啮合按 `gear_gap` 多边形模型标定相位（d1=-0.5021°、d3=3.7045°；大齿轮 1.5458°/4.6035°）后齿面重叠归零；`mechanics_audit.py` 30/30 PASS。

### 追加 35（2026-12-17 · V1.0.1 补充：视孔凸台（C07）低矮圆角台规范）
- **背景**：用户给参考 `作品\3.二级直齿圆柱齿轮减速器\箱盖 - 副本.SLDPRT`，指出二级斜齿箱盖的视孔盖区域很怪；要求只改箱盖。
- **参考件做法**：凸台 160×108×4（低矮薄台）+ 圆角/倒角 + 开口 130×80 圆角矩形 + 4×M6 螺纹孔；顶盖 160×108×4 圆角薄板。
- **修正（只改箱盖）**：原凸台 120×90×20 直角方块（离脊线 y=140 有 50 mm，低侧露出 16.7 mm）→ **132×102 低矮圆角台**（z190→202.5，高出拱顶 4.0～8.0 mm，四竖角 Fillet R10）、中心移到 **y=130** 贴脊线；开口 **86×56** 四竖角 Fillet R8；4×M6（φ5 深10）@(±50,±35) 同视孔盖孔；总装仅移动视孔盖实例到 (226.5,130,202.5)（视孔盖零件未改，其余 22 件未动）。箱盖：48 草图/50 特征、111 面、3,320,656.8 mm³。
- **复测**：feature_audit PASS（48/48、48 Blind、单实体）；geometry_audit PASS（空气堵 0/295、固体缺 0/5）；assembly_audit PASS（仅齿轮啮合 13.4/1.4 mm³）；sketch_audit 48/48 全定义（既有 草图6/9 中心线项未变）。
- **经验固化**：`references/17` C07 改写；`references/19` 新增 **§4B 视孔凸台**（高度/位置/平面圆角/开口圆角/螺孔/选边按角点坐标/圆角体积符号）；`index.json` 增 `sight_boss_rule` 与 decision。踩坑：`select_edges({"axis":"z","min/max_length"})` 会混入外形 8.0 mm 竖边；开口内角圆角体积是 +（圆角矩形孔面积更小）。`README` 同步补「窥视孔凸台低矮圆角台（C07）」红线。

### 追加 36（2026-12-17 · V1.0.1 整修：Markdown 波浪号转全角，修复 GitHub 删除线渲染）
- **现象**：GitHub 上 README / Release 正文里 `4~6 mm`、`D01~D16`、`R10~R14`、`3~8 mm` 等被渲染成**删除线**（ASCII `~` 被当成 ~~删除线~~ 分隔符配对），用户以为数据出错。
- **修正**：全包 `.md` 文件（50 篇，33 篇含 `~`）把**代码段/代码块之外**的 ASCII `~` 改为全角 `～`（范围 `4～6`、编号 `D01～D16`），近似值 `~15 600` 改 `≈15 600`；行内代码 `~/.workbuddy/skills` 路径保持原样；复核：代码外剩余 ASCII `~` = 0，无乱码。
- 同步修 GitHub Release v1.0.1 / v1.0.0 正文同类波浪号；`sync_all` 三处（152 文件）重新同步。
