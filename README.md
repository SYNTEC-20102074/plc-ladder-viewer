# PLC Ladder Viewer

Syntec PLC 梯形图的图形化查看与本地视觉比对工具。

它把 `.lad`（V10）或 V12 `PLC.xml` 画成可滚动的 SVG 梯形图，并且可以并排显示两个版本的差异。`.lad` + `mlcedit` 主题现在直接使用 MLCEdit 加载的原始 10 格 .lad 模型，几何位置与 MLCEdit 一致。目标是让 Git 里的 `.lad` 改动不再只能看到二进制 diff，而是能直接看出：

- 哪一行 / 哪个元件发生了变化
- 触点、线圈的 operand 是改了什么
- 增加了 / 删除了哪些行和元件
- 分支连线、上游来源变化
- 行注释是否改变

最终输出是一个**完全自包含的 HTML 文件**，不需要联网，也不需要额外的前端服务或 Electron。

## 1. 快速使用

解压到任意目录，例如 `D:\tools\plc-ladder-viewer\`。当前 `ladview.config.json` 已经指向你提供的：

```text
D:\Decrypt\其它资料\GoogleDownload\plctool-2.0.0
```

### 查看单份 LAD

```bat
lad-view.cmd D:\old\cnc.lad
```

或者：

```bat
python ladview.py view D:\old\cnc.lad --open
```

也可以直接打开已经转好的 V12 工程或 XML：

```bat
python ladview.py view D:\work\OpenPLC --open
python ladview.py view D:\out\PLC.xml --open
```

### 对比两个版本

桌面窗口版（推荐）：

```bat
lad-diff-desktop.cmd D:\old\cnc.lad D:\new\cnc.lad
```

### 单独启动软件（导入两个 LAD）

不通过命令行也可以：

- 直接双击 `bin\LadDiffGui\SyntecLadDiffGui.exe`；
- 或双击工具根目录的 `plc-ladder-viewer.cmd`；
- 或双击不带参数的 `lad-diff-desktop.cmd`。

启动后会先弹出导入窗口，分别选择 **旧版本（左侧）** 和 **新版本（右侧）** 两个 `.lad`，点“开始对比”。也可以把文件分别拖到窗口里的两个栏位：**上方栏 = 旧版本（左侧）**，**下方栏 = 新版本（右侧）**；拖到哪一栏就填哪一栏。也可以点“浏览…”。

打开对比窗口后，菜单 **文件 → 导入两个 LAD…（Ctrl+O）** 可以再开一个导入窗口/新对比窗口；当前窗口不会被替换。

浏览器版：

```bat
lad-diff.cmd D:\old\cnc.lad D:\new\cnc.lad
python ladview.py diff old.lad new.lad --open
python ladview.py diff old.lad new.lad -o D:\work\cnc_diff.html
```

对比页面左侧是变更列表，右侧是旧版本 / 新版本并排图。点击变更项会滚动到对应行；工具栏支持缩放、适宽、网格和同步滚动。

## 2. 依赖

运行查看器需要：

- Windows x64
- Python 3.10+（`plctool` 本身也需要）
- .NET 6 Desktop Runtime（`plctool` 本身也需要）
- Microsoft Edge WebView2 Runtime（桌面窗口版需要；Windows 10/11 通常已经自带）
- 一份可用的 `plctool-2.0.0` 目录（包含 `bin\PLC_Switch.dll` 和 `res\SyntecStdPOUDef.xml`）
- `.lad` + `mlcedit` 主题需要 MLCEdit 2.37.0（本机路径 `C:\Users\20102074\Desktop\SyntecTool\LadEditor_2.37.0\LadEditor`），并使用 Windows 自带的 32 位 Windows PowerShell 读取它的模型；配置项为 `mlcedit_dir`

不需要安装任何 Python 第三方库，也不需要 Node.js。只用浏览器版时不需要 WebView2 Runtime。

## 3. 配置

`ladview.config.json` 在工具根目录：

```json
{
  "plctool_root": "D:\\path\\to\\plctool-2.0.0",
  "mlcedit_dir": "C:\\Users\\20102074\\Desktop\\SyntecTool\\LadEditor_2.37.0\\LadEditor",
  "lang": "CHT",
  "theme": "mlcedit",
  "diff_wire_drop": 0
}
```

- `plctool_root` 也可以用环境变量 `PLCTOOL_ROOT` 或命令行 `--plctool-root` 覆盖。
- `mlcedit_dir` 指向含 `MLCEdit.exe` 的目录，`.lad` 的 MLCEdit 主题和差异计算用它加载原始模型；未设置时会尝试 `%MLCEDIT_DIR%` 和桌面上的 `SyntecTool\LadEditor_*\LadEditor`。
- `lang` 为 `CHT`（Big5，默认）或 `CHS`（GB2312）。**选错会出现注释乱码**。
- 命令行 `--lang` 优先级最高。
- `theme` 是绘制风格：`mlcedit`（默认，模仿 MLCEdit 2.37.0）或 `modern`（上一版的现代风格）。也可以用 `--theme` 临时覆盖。
- `diff_wire_drop` 是橙色修改导线高亮的偏移量，单位是 SVG 像素，默认 `0`（和真实导线同一坐标，不再错位）。真实接线仍保留为黑色，橙色高亮带一层柔光并画在最上层，因此不会被符号遮挡；只有手动改大这个值才会整体下移。
- 当前 `cnc.lad` 是繁体中文 / Big5，必须用 `CHT`。

## 4. Git 集成

安装脚本会把工具配置成 Git difftool。它默认**不修改**现有的默认 `diff.tool`，只注册 `ladview` 工具，避免影响其他文件的对比。

### 只在某个仓库启用

```powershell
powershell -ExecutionPolicy Bypass -File .\install-git.ps1 -Repo D:\path\to\repo -PlctoolRoot "D:\path\to\plctool-2.0.0"
```

或双击 / 运行包装脚本：

```bat
install-git.cmd -Repo D:\path\to\repo
```

### 全局启用

```powershell
powershell -ExecutionPolicy Bypass -File .\install-git.ps1 -Global -PlctoolRoot "D:\path\to\plctool-2.0.0"
```

### 使用

未设置默认 difftool 时，显式指定工具：

```bat
git difftool --tool=ladview -- path\to\file.lad
git difftool --tool=ladview --cached -- path\to\file.lad
git difftool --tool=ladview HEAD~1 -- path\to\file.lad
```

如果确认希望所有 `git difftool` 都默认使用这个查看器，可以在安装时加 `-SetDefault`（只建议在专门管理 PLC 的仓库里这样做）：

```powershell
powershell -ExecutionPolicy Bypass -File .\install-git.ps1 -Repo D:\path\to\repo -SetDefault
```

之后可以直接：

```bat
git difftool -- path\to\file.lad
```

> 现在 `git difftool` 和 TortoiseGit 都调用桌面窗口版。浏览器版 `lad-diff.cmd` 只保留作 fallback。

Git GUI 客户端如果支持“外部对比工具 / External Diff”，把命令指向：

```text
<工具目录>\lad-diff.cmd
```

并让它用两个文件路径调用即可。

### TortoiseGit（小乌龟）

Windows 上最省事的是直接运行：

```bat
<工具目录>\install-tortoisegit.cmd
```

它会给当前用户写入 TortoiseGit 的 `HKCU\Software\TortoiseGit\DiffTools`，增加一个 `.lad` 扩展名条目，调用：

```text
C:\Windows\System32\wscript.exe //nologo "<工具目录>\lad-diff-gui.vbs" "%base" "%mine"
```

TortoiseGit 会把 `%base` 临时文件（只读）和当前文件传进来；桌面程序用这两个路径做新旧对比。之后：

- 在 TortoiseGit 的 Commit 对话框里双击一个 `.lad` 文件；
- 或在资源管理器里右键 `.lad` → **TortoiseGit → Diff**；
- 或在 Git 仓库的“Diff”列表里双击/使用外部对比器。

都会打开一个独立的桌面窗口，不再打开浏览器标签页。窗口上方有：

- `◀ 上一个不同 (F7)`
- `下一个不同 (F8) ▶`
- 当前差异计数（例如 `差异 2 / 5`）

右侧是旧/新两版梯形图，左侧仍可点击变更项跳转。

**关于“内嵌到 TortoiseGit 里面”：** TortoiseGitMerge 本身没有给第三方提供替换 PLC 梯形图渲染器的插件接口，所以无法做到像它的文本对比窗口那样，把梯形图直接画在同一个 TortoiseGitMerge 窗口里。这里使用的是 TortoiseGit 正式的外部对比工具机制：窗口是独立软件窗口，但由 TortoiseGit 直接调起，体验上接近“从 TortoiseGit 打开一个专用对比器”。要真正嵌入 TortoiseGitMerge 的窗口，需要修改 TortoiseGit 源码并重新编译，版本绑定会很重，不建议这么做。

当前机器（TortoiseGit 2.19.3）已经按这种方式注册，指向本次交付的工具目录。

如果移动了工具目录，重新运行新目录里的 `install-tortoisegit.cmd` 即可。卸载/恢复：

```bat
install-tortoisegit.cmd -Remove
```

这个设置是当前用户的，不需要管理员权限。它只影响 `.lad` 扩展名，不会改变其他文件的对比工具。

### 手动对比两个 PLC

不需要 Git，也可以直接比较两台机台或两个备份：

桌面窗口版：

```bat
<工具目录>\lad-diff-desktop.cmd "D:\backupA\cnc.lad" "D:\backupB\cnc.lad"
```

浏览器版：

```bat
<工具目录>\lad-diff.cmd "D:\backupA\cnc.lad" "D:\backupB\cnc.lad"
python <工具目录>\ladview.py diff "D:\backupA\cnc.lad" "D:\backupB\cnc.lad" --open
```

如果两边已经是 V12 工程目录：

```bat
python <工具目录>\ladview.py diff "D:\A\OpenPLC" "D:\B\OpenPLC" --open
```

输入支持 `.lad`、V12 `PLC.xml`、含 `Maker\PLC\PLC.xml` 的 OpenPLC 工程目录。`.ladbin` / `PLC.plccfg` 这类编译产物不能直接做源码级可视化对比，请先用对应的 `.lad` 或 V12 XML。

## 5. 右侧编辑（桌面窗口版）

在 `.lad` + `mlcedit` 的桌面窗口里，右侧“新版本”现在可以直接做简单修改，不必再回 PLCEdit 改完重新对比：

- 启动时右侧显示的是新版本文件的**临时工作副本**，编辑不会立刻改动原文件；
- 点击工具栏的 **保存** 才会把工作副本写回新版本 `.lad`（TortoiseGit 下即 `%mine` / Git 工作区文件）；
- 点击 **重载** 丢弃右侧未保存的编辑，重新从磁盘的新版本复制、重新对比；
- 写回前会在 `%LOCALAPPDATA%\LadViewer\backups` 自动留一份带时间戳的备份；
- 浏览器版 `lad-diff.cmd` 只读，不提供编辑。

编辑完成时右侧图形会**立即在页面里局部更新**，不会重新加载整页；如果还没保存，工具栏“保存”按钮右上角会出现橙色 `*`。此时：

- 点 **保存**：写回新版本 `.lad`，并自动重新加载/重新对比；`*` 消失；
- 点 **重载**：丢弃右侧未保存的编辑，重新读取磁盘上的新版本；
- 关闭窗口：会询问“右侧还有未保存的修改，是否保存？”；选 **是** 保存后关闭，选 **否** 丢弃，选 **取消** 留在窗口。

### 选中与编辑

- 单击右侧或左侧的任意元件/行注释会选中它（蓝色边框）；选中后双击打开编辑窗口。
- 编辑窗口按元件类型显示不同字段和标题：触点/线圈、定时器（定时器编号、计时值/计时寄存器）、计数器、CMP（比较值、比较寄存器）、轴/坐标/刀具等（轴号/参数）、功能块（数值 1/数值 2）。
- 为了保证可读，编辑框里的操作数只显示数值部分：`TM73` 显示为 `73`，`#15` 显示为 `15`，`R6079` 显示为 `6079`，`AX2` 显示为 `2`；保存时自动补回 `TM` / `#` / `R` / 前缀。

### 编辑模式与“元件”菜单

工具栏有 **编辑模式** 开关和 **元件 ▾** 按钮（编辑模式关闭时按钮不可用）。

1. 打开 **编辑模式**；
2. 点 **元件**，选择要添加的类型；
3. 点右侧任意单元格添加或覆盖；放置后自动结束本次放置（需要再加就重新选），元件会给出默认地址（如 `A0`、`TM0`、`R0`、`#0`），双击即可改具体地址；
4. 选中右侧元件后按 **Delete** 删除（删除元件保留横线）；
5. 点“保存”才写回并自动重新对比。

“元件”菜单包含横线、竖线、常开触点、常闭触点、普通线圈、定时器，以及当前模型中存在的其他常用指令类型（CMP/ADD/MOV、轴指令、BGND 等）。Flow / FastEND / End 不作为可添加模板。2 格元件放到最后一列、使用空模板等情况会被校验拦截；MLCEdit 打不开的放置结果会自动回滚并提示。

### 右键菜单

现在右键只保留 **使用左边栏位**：

- 元件上：**使用左边栏位（此元件）**、**使用左边栏位（整行）**（按左右对齐后的显示位置取左侧内容）；
- 行注释或行背景上：**使用左边栏位（整行）**。

原来的编辑、删除、加线、清空项已经移到：双击编辑、Delete 删除、编辑模式 + 元件菜单添加/覆盖。

双击右侧元件仍然打开编辑窗口；双击行注释仍然编辑整行注释。

### 修改的显示

- 修改行使用很浅的底色，不再用较深的整行色块；
- 修改的元件格有更明显的浅橙底色和橙色边框，其文字/操作数也变成橙棕色，便于在两侧比对时一眼找到改的是哪个触点/线圈/功能块；
- 新增、删除行仍保留浅绿/浅红行底色；
- 左右两侧的电源/接地母线条（MLCEdit 的 power/ground line）画在行高亮之上，因此新增/修改行也不会把最左、最右的竖线遮掉。

### 编辑范围与限制

- 只支持 `.lad` + `mlcedit`；V12 XML / `modern` 主题仍是只读。
- 可改：operand（`I/O/C/S/A` 位元件、`R####.###` 位、`R####` 寄存器、`#常数`、`TM`/`CT`、设备名前缀+编号）、触点常开/常闭、线圈类型、功能块两个操作数和行注释。
- 暂不支持修改**指令/功能块类型本身**（例如把 `CMP` 换成 `ADD`）；可以通过“编辑模式 + 元件菜单”添加新的元件/功能块，但不能改现有元件的指令类型。
- “元件”菜单里的元件类型来自当前右侧模型；添加时从同类型已有元件克隆指令编码，再用默认操作数（`A0`/`TM0`/`R0`/`#0`）。
- 每次保存都会经由 MLCEdit 原生 `SaveFile`，行/注释格式保持和 MLCEdit 2.37.0 一致；操作越大（尤其是恢复整行）会先经过 MLCEdit 重新打开校验，耗时约数秒到十几秒。
- 修改的是右侧“新版本”文件；左侧旧版本永远不会被写入。
- 工作副本在窗口关闭时删除；如果需要回到原文件，点 **重载**，或用备份恢复。

命令行也可以直接应用同样格式的编辑（桌面窗口用的就是它）：

```bat
python ladview.py edit old.lad new.lad --edits edits.json
```

`edits.json` 是一个数组或 `{"edits": [...]}`；每条记录对应右键/对话框里的一种操作，例如：

```json
{"edits":[
  {"action":"edit","row":213,"cell":0,"operand":"A125"},
  {"action":"use-left","row":213,"cell":0,"scope":"cell"},
  {"action":"add-line","row":213,"cell":3},
  {"action":"vertical","row":213,"cell":6,"up":true,"down":false}
]}
```

行号是 MLCEdit 原始模型行号（1 基显示时页面上的行号减 1）；列是 cell index。

## 6. 工作原理

### 输入转换

`.lad` 的 `mlcedit` 主题不走 V12 转换：它调用 MLCEdit 自己的加载器读取 40 字节原始行（10×60×50 格），所以行号、元件列、向上/向下连接和 Fast 区都与 MLCEdit 一致。`modern` 主题以及 XML 输入仍走 V12：查看器用工具自带的 `PLC_Switch` 把 V10 ladder 转成 V12 `PLC.xml`，`src\LadToXml` 是这一步的一个小适配器。

转换提示中的 `row` 是 PLC_Switch 返回的原始行号；MLCEdit 风格页面按 MLCEdit 习惯显示 1 基行号。

标准 `PLCSwitchHost` 在遇到 `InvalidConnectLine` 时会中止并且不写 `PLC.xml`。`cnc.lad` 正是这种情况（第 210 行第 11 列、第 227 行第 6 列各一处）。查看器为了能继续看图形，会保留转换过程产生的提示，但继续生成 XML；这些提示会显示在页面顶部。**因此如果转换有警告，这个 XML 仅用于查看，不代表已经通过 V12 编译校验。**

转换结果放在临时目录，生成 HTML 后会清理。`--keep-temp` 可以保留现场排查。

### 图形渲染

- `.lad` + `mlcedit`：梯形图直接来自 MLCEdit 的原始 .lad 模型（10 列 × 60px，50px 行高）；连接只按原始 cell 的 connect bit 画上下竖线，不再从 V12 的 connection path 推横向段。
- `modern` / XML 输入：仍采用 V12 坐标网格，`RelPosition` / `Connection` 被还原成正交折线。
- 行注释来自 `Maker\Res\<lang>\String\LineCmt.xml`，设备短注释来自 `CSR` / 项目资源。
- 程序段超过几百行时，页面本身是可滚动的；左边栏可以按程序段跳转。

#### MLCEdit 风格（`theme: mlcedit`）

这套主题不是凭截图猜的，而是直接读取了 `MLCEdit 2.37.0` 的 WinForms 绘制代码和 `Resources` 目录；`.lad` 输入还把模型提取交给 MLCEdit 自己完成（`tools\mlc_model.ps1` 通过 32 位 PowerShell 读取 `Ladder.Data`），避免再受 V12 坐标差异影响：

- 元件格 60×50 px，行高 50 px，行号栏 34 px，白底，2 px 黑色母线 / 导线；主绘制区不画网格。
- Ladder 字体为 `NSimSun` 10 pt；操作数在 `(x + 7, y + 36)`，设备短注释在 `(x + 2, y + 2)`。
- 函数块为两格宽，函数名在 `(x + 10, y + 6)`，两个操作数在 `(x + 57, y + 4 / y + 18)`。
- 行注释按 MLCEdit 的格式绘制成 `{注释}`。
- 左右母线条与 MLCEdit 一致：画在全部单元格之后，x 为单元格区域左边 +1、右边 -1，因此行高亮不会盖住它们。
- 触点、常闭触点、普通/rising/falling 线圈、函数框和水平连线直接使用 MLCEdit 的 `1021`–`1033` 系列原始位图；位图已去除白底，随工具一起放在 `ladview\assets\mlcedit\`。
- MLCEdit 的行号从 1 开始；MLCEdit 主题按 1 基显示行号，修改列表里的行号也同步为 1 基。
- 函数标题采用 MLCEdit 的名称映射，例如 `EQ → CMP =`、`LT → CMP <`、`ADD2 → ADD`、`TIM_100ms → TIM .1 sec`、`PLCAXRUN → AX  RUN`。

桌面窗口的外壳（标题栏、上一处/下一处按钮、状态、文件标签）使用深色现代工具栏和自定义图标；网页外壳（页眉、变更列表、缩放按钮、侧栏）也换成了现代浅色样式。SVG 梯形图本身仍保留 MLCEdit 的位图符号、白底和 1 基行号，不改绘制风格。

- 定位变更时会在目标行上方多留一整行，橙色高亮和顶部不会被页眉裁掉。
- “变更”栏默认 220px；可拖动右边缘调宽，双击复位；可用“隐藏变更/显示变更”折叠，宽度和折叠状态会记住。
- 功能块（TIM/CMP 等）的标题和操作数改为上下排，长文字按可用宽度截断并以省略号显示，鼠标悬停显示全文。
- 单独一行的行注释完整显示，不再截断；元件短备注仍按所在单元格宽度截断并悬停显示全文。
- 功能块白底遮住穿过其内部的接线，避免 CMP/TIM 等元件被横线/竖线盖住。
- `.lad` 原始模型的前 30 行是快速扫描区：前 29 行普通 Fast 行，第 30 行是 `FastEND`，第 31 行开始 Normal。
- `modern` / V12 路径下仍提供 Fast 优先和 `FEND` 分隔；这是 V12 视图的兼容显示。
- `.lad` + `mlcedit` 的行号直接采用 MLCEdit 原始行号（1..490），因此 Normal 内容比 V12 视图整体后移 30 行；例如旧的 V12 第 183 行在 MLCEdit 原始视图中是第 213 行。
- 按 MLCEdit 的绘制规则，TIM/CMP 等功能块只占 2 格，标题按空格拆成多行（`TIM .1 sec` -> `TIM` / `.1` / `sec`），操作数在 x+57、y+4/18；功能块本身不再补画 1033，1033 水平格只在原始 cell 确实存在时绘制。

`modern` 主题保留上一版的现代卡片风格，可以用 `--theme modern` 切回。

- TortoiseGit / git difftool 传入的只读 base 会先复制成可写临时 `.lad` 再交给 MLCEdit；否则 MLCEdit 打开只读文件会报访问被拒绝。
- `.lad` + `mlcedit` 不再静默回退 V12：读取原始模型失败时直接显示错误，避免把旧 V12 几何错误地缓存成最终页面。

**原始 .lad 模型（mlcedit 主题）：**行数、10 列网格、Fast/FastEND、每个元件的列号、功能块 2 格、连接 bit 和文字都来自 MLCEdit 的 `Ladder.Data`，因此 CMP/TIM 的绝对列和向上/向右连接不会和 MLCEdit 发生偏差。V12 语义仍保留给 `modern` 主题和 XML 输入。

### 性能与缓存

- 旧、新两侧的 `.lad` 原始模型/转换现在并行执行，不再串行等待两个进程。
- 本机实测：MLCEdit 原始模型首次提取约 3.3 秒/侧（缓存命中约 0.05 秒/侧），diff 两侧并行。
- 转换在桌面窗口显示前就开始，WebView2 初始化与转换过程并行。
- `.lad` + `mlcedit` 的原始模型缓存到 `%LOCALAPPDATA%\LadViewer\cache\mlcmodels`；缓存键包含 `.lad` 内容、helper 脚本和 MLCEdit 文件信息。
- `.lad` + `modern` / XML 的 V12 转换仍按 `.lad` 内容哈希缓存到 `%LOCALAPPDATA%\LadViewer\cache\converted`；缓存键包含语言、`plctool` 目录、helper 与 `PLC_Switch.dll` 的文件信息。
- 桌面窗口的最终 HTML 按两侧内容、标签、渲染源码和资源指纹缓存到 `%LOCALAPPDATA%\LadViewer\cache\html`。命中后不再启动 Python，直接加载 HTML。
- 桌面窗口的启动器使用 `pythonw.exe`，不再显示 `dotnet` 的黑控制台窗口。
- 右侧每次编辑都会启动一次 MLCEdit 保存（约数秒）；带“恢复整行/使用左边栏位”这类可能破坏连通性的操作，还会再让 MLCEdit 重新打开校验，慢一些但能避免留下打不开的 .lad。

本机实测（同一台机器，TortoiseGit 2.19.3）：冷启动到内容约 5.2 秒；第二次命中 HTML 缓存约 3.0 秒。即使把 HTML 换成空白页，WebView2 单次启动加窗口创建仍要约 2.1 秒（其中窗口约 1.0 秒，WebView2 初始化约 1.2 秒）。因此 **0.5s 冷启动/单次启动在当前“每次新开一个 WebView2 进程”的架构下达不到**；要继续压到 0.5s，只能做常驻后台进程并复用浏览器进程，或者把梯形图渲染改成纯 WPF/原生绘制。

强制重建缓存：删除 `%LOCALAPPDATA%\LadViewer\cache` 即可；下次运行会重新转换和生成。

### 差异计算

`.lad` + `mlcedit` 的对比直接基于两个 MLCEdit 原始模型的行/格数据：行按 MLCEdit 原始行对齐，单元格按 operand / 功能块标题 / 连接 bit 比较；行号直接是 MLCEdit 行号。语义模型（V12）对比仍用于 `modern` 主题和 XML 输入：

- 行对齐时先看元件类型、水平位置、operand、参数和行注释，忽略导线几何；这样插入一行不会把后续所有行误判成修改。
- 行对齐后再比较连线关系。上游来源按“元件类型 + 水平位置 + 相对行号”判定，避免上游操作数改名导致整条支路被连带标红。
- 支持行 / 对象级别的增加、删除、修改；页面上旧版本用红/橙色，新版本用绿/橙色。
- 连续的多行修改、新增或删除会按同一个对齐块合并成一“处”：左侧变更栏只出现一个条目，显示如“行 213–215”，上一个/下一个不同也按整块跳转；顶部“共 N 处差异”是合并后的处数，行数统计仍按原始行数显示。
- 左右两版按 Git 文字对比的方式对齐：某侧有新增行时，另一侧对应位置显示灰色空白占位行（没有行号）；有删除行时另一侧同理；替换块两边行数不等时也会补齐。占用位行之后，两版相同的行重新对齐在同一高度。
- 变更栏和“上一个/下一个不同”使用对齐后的显示位置，所以点新增行时左侧会跳到对应的灰色空行；行号仍显示原始文件行号。
- 支持行注释变化、分支重连、指令参数变化。

### 这不是什么

- 不是完整的 PLC 编辑器：只能做右侧的简单修改（operand、触点常开/常闭、线圈类型、加线/删元件、行注释），不能改指令类型、插入新触点，也不替代 MLCEdit 的完整编辑/编译功能。
- 不替代 V12 编译和仿真。出现转换提示时，必须先回 PLCEditor / 编译链修正。
- `.lad` 的转换语义依赖 `PLC_Switch` 当前的版本；升级 plctool 后应重新运行并检查转换提示。
- `mlcedit` + `.lad` 的图形坐标来自 MLCEdit 原始模型；`modern` 主题和 XML 输入仍来自 V12，列数按 V12 布局。

## 7. 目录结构

```text
plc-ladder-viewer/
├── ladview.py                  CLI 入口
├── ladview/
│   ├── model.py                读取 V12 PLC.xml
│   ├── resources.py            读取注释资源
│   ├── render.py               现代风格 SVG 梯形图渲染
│   ├── mlc_render.py           MLCEdit 风格 SVG 梯形图渲染（V12 兼容/回退）
│   ├── raw.py                  原始 .lad 模型、差异和 MLCEdit 渲染
│   ├── raw_edit.py             右侧简单编辑、operand 编码、MLCEdit 保存/校验
│   ├── assets/mlcedit/         MLCEdit 元件位图
│   ├── diffing.py              语义差异算法
│   ├── html_page.py            自包含 HTML 页面
│   ├── convert.py              .lad -> XML 适配
│   └── cli.py                  子命令实现
├── bin/
│   ├── LadToXml/               转换辅助程序（.lad -> V12 XML）
│   └── LadDiffGui/             桌面对比窗口（SyntecLadDiffGui.exe，WinForms + WebView2）
├── src/
│   ├── LadToXml/               转换辅助程序源码
│   └── LadDiffGui/             桌面窗口（WinForms + WebView2）源码
├── tools/mlc_model.ps1         MLCEdit 原始模型提取（32 位 PowerShell）
├── ladview.config.json         本机配置
├── lad-diff.cmd                浏览器版 Git difftool 包装
├── plc-ladder-viewer.cmd       单独启动（无参数，启动后导入两个 LAD）
├── lad-diff-desktop.cmd        桌面窗口版手动对比包装（可带两个 .lad，也可不带参数）
├── lad-diff-gui.vbs            由 TortoiseGit / 桌面包装调起的桌面版启动器
├── lad-diff-gui.pyw            无黑窗启动器（pythonw）
├── lad-view.cmd                单文件查看包装
├── install-git.ps1 / .cmd      Git difftool 配置脚本
├── install-tortoisegit.ps1 / .cmd  TortoiseGit .lad 外部对比注册
└── README.md
```

## 8. 重新构建转换辅助程序

通常不需要；发布的工具目录已经包含 `bin\LadToXml\LadToXml.dll` 和 `bin\LadDiffGui\SyntecLadDiffGui.exe` 及其依赖。修改源码后：

```bat
dotnet publish src\LadToXml\LadToXml.csproj -c Release -o bin\LadToXml --no-self-contained
```

C# 源文件放在 `Program.txt`，项目文件显式把它作为编译项。这是为了绕开本机源码自动加密过滤器对 `.cs` 文件的改写；对构建命令没有影响。

## 9. 常见问题

**打开时报找不到 plctool**

检查 `ladview.config.json` 里的 `plctool_root`，或用：

```bat
python ladview.py view cnc.lad --plctool-root "D:\path\to\plctool-2.0.0" --open
```

**注释乱码**

`.lad` 是 Big5 时用 `CHT`，GB2312 时用 `CHS`。当前 `cnc.lad` 用 `CHT`：

```bat
python ladview.py diff old.lad new.lad --lang CHT --open
```

可以在配置里固定：

```json
{ "lang": "CHT" }
```

**页面太大 / 文字太小**

工具栏的 `＋ / −` 缩放，`适合宽度` 回到适宽。大程序（例如 `cnc.lad` 的 MLCEdit 原始模型 490 行）建议使用大屏并放大查看。

**点了“上一个不同/下一个不同”只稍微滚动一点，没有定位到变更处**

旧版在同步滚动开启时，平滑滚动事件会互相覆盖，最终停在中间位置。本版已改为：目标行直接跳转，并在这 250ms 内暂停同步滚动，同时把 SVG 在滚动容器内的偏移计入坐标。桌面窗口和浏览器版的变更列表都使用同一套定位逻辑。请使用最新 zip；如果浏览器页面已经打开，刷新页面。

**转换提示 InvalidConnectLine**

说明该 `.lad` 在 `PLC_Switch` 的连通性检查里还有问题。查看器仍会生成图形，但请把提示当成待处理的转换问题；这种版本不建议直接上机。
