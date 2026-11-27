# PyQt6 本地台历（PyQt6 Local Calendar）

纯本地、离线优先的 Windows 台历程序：月视图日程、灵感便签墙、桌面悬浮窗、系统托盘常驻，数据全部保存为可直接阅读和手改的 Markdown 文件。

当前版本：1.1

**Assisted by DeepSeek V4.1 Flash.**

- 界面：PyQt6
- 存储：本地 `.md` 文件（无数据库、无云同步）
- 目标平台：Windows（托盘与开机自启按 Windows 实现，其余代码尽量跨平台）

---

## 1. 功能概览

- **月历主窗口**：7 列月历网格、今日高亮、按日查看日程；日期数字固定在每格左上角，日程带完成勾选，点击条目展开编辑层。
- **灵感墙**：自适应 4 列网格，超过一屏时可纵向滚动；每条灵感包含标题与可换行正文，支持关键词搜索、今日/近 3 天/近 7 天/指定日期筛选、归档隐藏与显示。
- **灵感编辑**：固定 750×450 展开层，标题 + 多行正文 + 图片区；支持换行输入、图片选择/移除、归档标记。
- **桌面悬浮窗**：400×300、无边框、置于所有窗口下方、可拖动、记忆位置；左侧今日日程（可勾选），右侧最新灵感；日程可内联新增，灵感用“有新想法”按钮新建。
- **系统托盘**：显示/隐藏主窗口、显示悬浮窗、设置、退出；关闭主窗口只隐藏，托盘退出才结束进程。
- **开机自启**：写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`，设置页开关状态从注册表反读。
- **主题**：9 套配色，支持实时切换并持久化；悬浮窗不透明度 30%–100% 可调。
- **打包**：支持 PyInstaller onedir 窗口程序；构建产物不纳入版本控制。

---

## 2. 目录结构

```text
calender/
├── main.py                  # 程序入口
├── app_controller.py        # 窗口、托盘、主题、设置的装配与生命周期
├── config.py                # QSettings、数据根目录解析
├── data_manager.py          # 双路径 Markdown 数据层（解析/原地增删改/原子写/图片附件）
├── main_window.py           # 主窗口、月历网格、日程列表与日程编辑层
├── inspiration_wall.py      # 灵感墙、4×4 网格、日期筛选、灵感编辑层
├── floating_window.py       # 400×300 悬浮窗、日程输入、灵感滑出面板、最新灵感截断
├── settings_dialog.py       # 设置页（主题、悬浮窗不透明度、数据目录、开机自启）
├── system_manager.py        # Windows 注册表自启、系统托盘
├── themes.py                # 9 套主题与 QSS 生成（含日历弹窗样式）
├── ui_utils.py              # 列表换行委托、日程条目差异化委托
├── smoke_test.py            # 离屏冒烟测试（177 项）
├── requirements.txt         # Python 依赖与版本
├── .gitignore               # 版本控制忽略规则
└── README.md                # 本文件
```

---

## 3. 环境与运行

### 3.1 版本基线

- Python：3.15.2
- PyQt6：6.12.0
- PyInstaller：6.22.3（仅打包时需要）

依赖版本统一记录在 `requirements.txt` 中，可复现安装。

### 3.2 安装依赖并从源码运行

建议在独立的虚拟环境中安装依赖；激活该环境后执行：

```powershell
python -m pip install -r requirements.txt
python main.py
```

启动后默认**只显示悬浮窗**，主窗口通过托盘或悬浮窗内容跳转打开。

### 3.3 重新创建环境（可选）

```powershell
python -m venv <venv>
<venv>\Scripts\python.exe -m pip install -r requirements.txt
```

网络较慢时可使用镜像：

```powershell
python -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

`requirements.txt` 中的 `PyInstaller` 仅在打包时需要；如果只运行源码，安装 `PyQt6` 即可。

---

## 4. 测试

冒烟测试使用 Qt `offscreen` 平台，无需显示器：

```powershell
python smoke_test.py
```

当前预期结果：

```text
SMOKE OK：177 项检查全部通过
```

测试覆盖：

- 数据文件落盘位置、日程完成勾选、灵感 title/content 代码块、原地更新、原子写、图片引用；
- 日程/灵感分流、归档字段、按标题/正文搜索、日期筛选；
- 主窗口月历、日程编辑层、日期左上角绘制、日程按时间排序；
- 灵感墙 4 列网格、超过 16 条滚动、全卡片浮出动画、配色去重与分隔线；
- 悬浮窗窗口标志、尺寸、背景、透明度、栏目标题跳转、日程勾选、灵感滑出面板；
- 主题切换、日历弹窗样式、托盘退出、几何持久化。

修改功能后请同步补充 `smoke_test.py` 的断言，再运行一次。

---

## 5. 数据格式

### 5.1 数据根目录解析顺序

1. 环境变量 `PYQT6CAL_DATA_ROOT`
2. `QSettings` 中的 `data/root`
3. 默认：`%USERPROFILE%\PyQt6LocalCalendar`

目录结构：

```text
<data_root>/
├── schedules/
│   └── 2026-11-12.md
└── inspirations/
    ├── 2026-11-12.md
    └── images/
        └── 2026-11-12-090000-a1b2c3.png
```

### 5.2 日程文件

```markdown
## 2026-11-28-schedules
---
- [ ] 09:00 开会
- [x] 18:00 下班
```

- 文件按 `YYYY-MM-DD.md` 命名，一天一个文件；
- 标题后缀 `-schedules` 表示日程文件；
- 每条日程必须带完成勾选：`- [ ]` 未完成，`- [x]` 已完成；
- 时间可写 `HH:MM`，也可不写；
- 勾选完成或编辑时只替换目标行，保留用户手写的其它行；
- 旧版 `## YYYY-MM-DD` + `- HH:MM 内容` 仍可读取，写回时自动补上勾选框。

### 5.3 灵感文件

````markdown
## 2026-11-18-inspirations
---
```
title: 手冲咖啡心得
content:
    采用四六法能冲煮出稳定好喝的咖啡
```
---
```
title: 新想法
content:
    游戏设计/心理动机：
    1. 底色是自卑的，陷入内耗却想着不断变强
    2. 渴望于他人的连接，会因为他人的肯定而高兴
```
````

- 标题后缀 `-inspirations` 表示灵感文件；
- 每条灵感是一个围栏代码块，字段为 `title` 和 `content`；
- `content:` 下面的缩进行就是正文，保留换行、空行和缩进（固定去掉 4 个前导空格）；
- 不写 `title` 或留空时，默认标题为 `新想法`；
- 可选字段：`image: images/...` 保存图片引用，`archived: true` 表示归档；
- 图片复制到 `inspirations/images/`，条目里记录 `image:` 字段；
- 旧版 `- 灵感正文` 写法仍可读取，编辑时迁移成代码块；
- 写盘使用临时文件 + `os.replace()` 原子替换。

> 删除灵感条目时不会自动删除其图片文件，避免误删共用图片；需要时可手工清理 `inspirations/images/`。

---

## 6. 模块职责

| 文件                    | 职责                                                                               |
| ----------------------- | ---------------------------------------------------------------------------------- |
| `main.py`             | 创建 `QApplication`，启动 `AppController`                                      |
| `app_controller.py`   | 组装 DataManager、主窗口、悬浮窗、托盘、设置页；主题/透明度/数据目录切换；退出流程 |
| `config.py`           | QSettings 组织名、数据根目录、默认目录                                             |
| `data_manager.py`     | 路径映射、日程勾选、灵感代码块解析、增删改、归档、图片附件、原子写；不依赖 Qt，可单独测试 |
| `main_window.py`      | 主窗口、月历、日程列表/完成勾选/编辑层、Tab 切换与动画触发                        |
| `inspiration_wall.py` | 灵感墙网格、筛选、归档开关、标题 + 多行正文卡片、新建/编辑层                     |
| `floating_window.py`  | 悬浮窗布局、日程输入/勾选、栏目标题跳转、灵感滑出面板、位置记忆、长文本截断      |
| `settings_dialog.py`  | 外观/悬浮窗/启动/数据目录设置                                                      |
| `system_manager.py`   | 注册表自启、托盘菜单与图标                                                         |
| `themes.py`           | `Theme` 数据类、9 套主题、主窗口/悬浮窗/日历 QSS                                 |
| `ui_utils.py`         | 换行委托、日程完成勾选绘制、`ScheduleListWidget` 勾选交互                         |

---

## 7. 界面与交互约定

### 7.1 主窗口

- 月历网格固定 7 列，周一为第一天；日期数字统一绘制在每格左上角；
- 右侧只显示**日程**，没有日程/灵感切换；
- 日程列表为 `NoSelection`，没有蓝色焦点框；每条左侧有完成勾选框，点击方框即写回 `[x]` / `[ ]`；
- 日程按时间升序展示；没有时间的日程排在有时间的之后，并保持加入文件的先后顺序；
- 点击条目打开 `ScheduleEditor`（完成勾选、时间、正文、保存/取消/删除），不自动全选正文；
- 月历格摘要用 `✓` / `○` 区分完成状态；
- 从悬浮窗跳转定位时，通过委托绘制 2.5 秒临时高亮，不使用选中态；
- 关闭窗口只隐藏到托盘。

### 7.2 灵感墙

- 4 列自适应网格，卡片尺寸随视口缩放；超过 4 行时纵向滚动，不再隐藏旧灵感；
- 全部卡片同时以透明度 0→1 浮出，动画 0.4 秒（不超过 0.5 秒）；
- 卡片显示 `title` + 多行 `content`，正文保留换行；标题 14px、正文 13px，title 与 content 之间有浅色分隔线；
- 卡片颜色按 4×4 模板分配，相邻、同行、同列不重复；
- 点击卡片打开编辑层但不自动全选正文；标题与正文可分别编辑；
- 右下角“有新想法”按钮打开新建灵感编辑层（标题 / 多行正文 / 图片）；
- 日期筛选与搜索框相互独立：选日期会清空搜索；输入搜索会退出日期筛选；
- “显示归档”是筛选行最右侧复选框，默认不勾选；
- 编辑层固定 750×450，包含标题栏、多行正文 `QTextEdit` 与图片区；编辑层挂在主窗口上居中；
- 卡片文字颜色按背景亮度自适应（深/白），保证明艳底色上的可读性。

### 7.3 悬浮窗

- 固定 400×300，无边框、`WindowStaysOnBottomHint`、`Tool`，可拖动并记忆位置；
- `WA_ShowWithoutActivating`：显示时不抢焦点，点击后可输入；
- 置底是“压在普通窗口下面、只留在桌面层”：Windows 点击激活时仍可能把窗口抬起，因此激活后再用 `SetWindowPos(HWND_BOTTOM)` 压回；
- 位置保存 `float/pos_x`、`float/pos_y` 两个显式坐标，而不是 `saveGeometry()`：拖动结束时窗口管理器的 `normalGeometry()` 可能还停在上一帧，重启会读到旧位置；旧版 `float/geometry` 仍作为迁移兜底；
- 内层 `QFrame#floatSurface` 绘制实体背景与 8px 圆角；不透明度用 `QGraphicsOpacityEffect`，不要改回顶层 `setWindowOpacity`；
- 左侧 6 成日程（带完成勾选），右侧 4 成最新灵感；日程有内联输入框，灵感输入改为“有新想法”按钮；
- “日程”和“最新灵感”栏目标题可点击，悬停时轻微发亮，点击分别打开月历和灵感墙；
- 点击“有新想法”后，在浮窗下方滑出新建面板（标题、多行正文、图片），保存后立即写入 md；
- 最新灵感卡显示 `title` + 多行正文；标题区压缩，正文占更大垂直比例；title 与 content 之间有浅色分隔线；点击卡片跳转灵感墙；
- 点击日程/灵感始终跳转主窗口，即使输入框里有选中文字；点击/失去焦点会取消输入框的文字选定，但不清空内容；
- 最新灵感正文超过 166 字符会截断并追加 `......`，tooltip 保留标题与全文；
- 日程条目整行最多 14 个字符（时间/归档前缀计入），超出用 `...` 截断，tooltip 保留正文。

### 7.4 托盘与退出

- 关闭主窗口 = 隐藏，进程继续运行；
- 托盘菜单：显示主窗口 / 隐藏主窗口 / 显示悬浮窗 / 设置 / 退出；
- `QSystemTrayIcon.setContextMenu()` 不接管 `QMenu` 所有权，菜单必须保存在 `TrayController.menu`，否则“退出”会失效；
- 托盘退出会保存几何、隐藏窗口与托盘、调用 `QApplication.quit()`；
- 只有托盘退出才真正结束进程。

---

## 8. 开机自启

- 只写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`；
- 值名固定：`PyQt6LocalCalendar`；
- 开发态命令：`"<python.exe>" "<main.py>" --autostart`；
- 打包态命令：`"<PyQt6LocalCalendar.exe>" --autostart`；
- 设置页勾选状态从注册表反读；写入失败会回滚勾选并提示；
- 托盘菜单不再重复提供该开关。

---

## 9. 主题与样式

可用主题：

1. 远海蓝
2. 松林绿
3. 暖砂棕
4. 赤陶砂
5. 橄榄砂
6. 樱粉
7. 夜墨
8. 午夜蓝墨
9. 石墨夜墨

- 主题保存在 `QSettings ui/theme`；
- QSS 由 `themes.main_qss()`、`float_qss()`、`calendar_qss()` 生成；
- `QCalendarWidget` 需要单独设样式，见 `InspirationWall._style_calendar()`；
- 灵感卡配色在 `Theme.card_colors`，卡片文字颜色按背景亮度计算；
- 日程列彩色竖条在 `ScheduleItemDelegate._ACCENTS`。

---

## 10. 打包

当前交付使用 **onedir + windowed**，避免 onefile 启动器解压临时目录的兼容问题：

```powershell
pyinstaller --noconfirm --onedir --windowed `
  --name PyQt6LocalCalendar `
  main.py
```

注意事项：

- onedir 产物是一个包含 exe 与依赖目录的整体，分发时要整个目录一起拷贝，不能只取 exe；
- 打包只分析 `main.py` 的导入链，测试、文档和本地配置不会自动进入产物；
- 不要用 `--add-data` 把整个项目目录塞进去；
- 当前环境验证过 onedir；onefile 在受限沙箱中会报 `Failed to create parent directory structure`，普通 Windows 环境可另行尝试；
- exe 未签名，首次运行可能出现 SmartScreen“未知发布者”提示；
- 构建产物与缓存不纳入版本控制，忽略规则以根目录 `.gitignore` 为准。

---

## 11. 开发约定

1. **数据层优先**：新增/修改条目前先确认 `DataManager` 的行定位、灵感块范围与原子写逻辑。
2. **不要整文件重排**：日程按行、灵感按 `line_no..end_line` 代码块替换，保留用户手写的空行、注释和排版。
3. **日程完成状态写在条目里**：`- [ ]` / `- [x]` 是唯一来源，界面勾选后必须调用 `set_done()` 落盘。
4. **灵感不要写时间**：`DataManager` 对 `inspiration` 强制 `when=None`；旧时间前缀只在读取时剥离。
5. **主窗口日程列表保持不可选中**：定位用委托临时高亮，不要恢复 `setCurrentItem`/选中态；完成勾选由 `ScheduleListWidget` 单独处理。
6. **悬浮窗不要用系统弹窗做录入**：置底窗在弹窗后面会看不到；一律内联输入或在主窗口编辑层编辑。
7. **托盘菜单要保活**：`QMenu` 必须保存引用。
8. **主题相关颜色走 `themes.py`**：不要在界面里硬编码新的颜色；日历弹窗必须应用 `calendar_qss()`。
9. **新增行为要加冒烟断言**：修改后运行 `smoke_test.py`，当前基线为 177 项。
10. **打包前先跑测试**，再清理上一次的构建产物。
11. **不要提交虚拟环境、构建产物、缓存与本地配置目录**；具体忽略规则见根目录 `.gitignore`。

---

## 12. 已知限制

- 灵感较多时通过纵向滚动查看，不再限制为 16 条；卡片本身仍保持固定高度。
- 灵感卡正文过长时会被卡片高度裁切，完整内容见 tooltip 或展开编辑器。
- 归档灵感默认隐藏；开启“显示归档”后才参与展示。
- 灵感编辑层固定 750×450，主窗口高度低于约 780px 时底部可能超出可视区域。
- 删除灵感条目不会自动清理图片附件。
- 仅面向 Windows 优先实现；托盘与开机自启在其他平台不可用。
- 无云同步、无账号、无数据库；数据备份由用户自行负责。
- 没有单实例互斥：重复启动会打开多个窗口/托盘图标。

---

## 13. 常见问题

**Q：关闭主窗口后进程还在？**
A：这是预期行为。关闭 = 隐藏到托盘；请从托盘菜单选择“退出”。

**Q：托盘“退出”没反应？**
A：检查 `TrayController.menu` 是否仍持有 `QMenu` 引用。菜单被垃圾回收会导致所有托盘菜单项失效。

**Q：悬浮窗背景透明/滑杆无效？**
A：确认使用 `QFrame#floatSurface` + `WA_StyledBackground`，并用 `QGraphicsOpacityEffect` 控制透明度；不要只依赖顶层 `setWindowOpacity`。

**Q：日程列表又出现蓝色选中框？**
A：检查是否设置了 `SelectionMode.NoSelection`、`NoFocus`，以及委托中是否清除了 `State_HasFocus`。

**Q：灵感日期在彩色卡片上看不清？**
A：必须使用 `_readable_text_color(background)` 的自适应文字色，不要固定用主题 `subtext`。

**Q：打包后 exe 打不开？**
A：确认 onedir 的依赖目录与 exe 一起分发；查看是否被杀毒软件拦截；先用源码 `python main.py` 验证程序正常。

---

## 14. 后续可做

- 单实例互斥（QLocalServer/QLocalSocket）；
- 图片附件回收与清理；
- 数据导出/导入、整目录备份；
- 灵感全文搜索高亮、标签；
- 日程提醒/通知；
- 键盘快捷键与无障碍支持；
- 自动更新或版本迁移。
