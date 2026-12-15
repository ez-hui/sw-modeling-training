# masters/（映射表）

本目录的 `*.json` 是**自行整理的字段映射**（字段名 → 含义 / 写入方式），用来驱动
`scripts/toolbox_drive.py` 修改本机 SolidWorks Toolbox 母版零件的参数；它**不包含**
Toolbox 母版文件本身，也不包含从母版里导出的方程/参数原文转储。

- 母版零件（`master` 字段指向的 `.sldprt`）来自你自己电脑上已授权的 SolidWorks 安装
  （默认 `C:/SOLIDWORKS Data/browser/...`），本包不分发。
- 早期做过若干 `*.raw.txt` 方程转储与斜齿轮变位公式补丁（`shift_patches`），属于从
  Toolbox 母版数据直接摘录的内容，**已在发布前删除**（许可原因）；如你需要，请在自己机器上
  用 SolidWorks 打开母版后自行核对/导出。
- 没有 `masters/*.json` 时，`toolbox_gear.py --probe` 仍可用于探测你本机的 Am 制母版方程；
  GB 制 5 类齿轮的映射如缺失，请按 `../references/40-五类齿轮映射.md` 的说明自行补齐。

使用前提：本机需有合法授权的 SolidWorks（含 Toolbox）；仅在 SW 2025 SP0.0 + GB 库验证，其他版本/标准库可能字段名不同。

许可：本目录映射表为原创整理，MIT（见包根 LICENSE）。SolidWorks / Toolbox 是 Dassault
Systèmes SolidWorks Corporation 的商标与版权产品，本包不包含其任何数据文件。
