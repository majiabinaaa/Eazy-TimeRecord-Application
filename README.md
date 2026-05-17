# TimeRecord

> A desktop time tracking application built with PySide6. / 基于 PySide6 的桌面端时间记录应用。

[![Version](https://img.shields.io/badge/version-1.0.3-blue)](#)
[![Python](https://img.shields.io/badge/python-3.11+-green.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-orange.svg)](LICENSE)

---

## Screenshots / 截图

| Timer / 计时器 | Timeline / 时间线 | Heatmap / 热力图 |
|:---:|:---:|:---:|
| *Real-time stopwatch with task selector* | *Daily Gantt-style time blocks* | *GitHub-style contribution graph* |

---

## Features / 功能

### Core / 核心功能
- **Task Management / 任务管理** — Create, edit, delete tasks with custom colors and project grouping. / 创建、编辑、删除任务，支持自定义颜色和项目分组。
- **Real-time Stopwatch / 实时计时** — Start/stop timer with live duration display. Select tasks directly from the timer page. / 开始/停止计时，实时显示时长，计时器页面可直接选择任务。
- **System Tray / 系统托盘** — Minimize to tray, continue tracking in background. / 最小化到系统托盘，后台继续计时。
- **Frameless Window / 无边框窗口** — Custom title bar with drag support, window resize via border handles, rounded corners. / 自定义标题栏支持拖拽，边框缩放，圆角窗口。
- **Data Persistence / 数据持久化** — Local SQLite database, configurable storage path with migration support. / 本地 SQLite 数据库，可配置存储路径并支持数据迁移。

### Stats & Visualization / 统计与可视化
- **Donut Chart / 环形图** — Animated donut chart showing daily/weekly/total task distribution with hover tooltips. / 带动画的环形图，展示日/周/总计任务分布，支持悬浮提示。
- **Timeline View / 时间线视图** — Daily Gantt-style colored blocks showing when you worked on each task. Date picker for quick navigation. / 每日甘特图式色块展示各任务工作时间段，支持日期快速跳转。
- **Heatmap Calendar / 热力图日历** — GitHub-style contribution graph. 12-month grid with 5-level green intensity. Click any day to jump to its timeline. / GitHub 风格贡献图，12月网格布局，5级绿色深度，点击任意日期跳转时间线。
- **Export CSV / 导出 CSV** — Export time records by day/week/all to CSV format, Excel-compatible. / 按日/周/全部导出计时记录为 CSV 文件，Excel 可直接打开。

### Productivity / 效率工具
- **Pomodoro Timer / 番茄钟** — Focus/break cycles (25min focus → 5min break → repeat). 4 cycles then long break. Countdown display with cycle dots. / 专注/休息循环，4轮后长休息，倒计时显示配合循环圆点。
- **Mini Float Window / 迷你悬浮窗** — Compact always-on-top window showing current task + live timer. Start/stop from float window. Drag to reposition. / 紧凑置顶小窗显示当前任务和实时计时，可直接在悬浮窗开始/停止计时。
- **Project Management / 项目管理** — Group tasks into projects (Work/Study/Life). Filter and organize. / 将任务归类到项目（工作/学习/生活），方便筛选和组织。
- **Work Notes / 工作笔记** — Optional note prompt when stopping timer. Notes appear in timeline tooltips. / 停止计时时可选记录工作内容，笔记显示在时间线悬浮提示中。

---

## Requirements / 环境要求

| | |
|---|---|
| Python | 3.11+ |
| PySide6 | >= 6.6.0 |
| PyInstaller | >= 6.0.0 *(for building .exe only / 仅用于构建 .exe)* |
| OS | Windows 10/11 |

## Quick Start / 快速开始

```bash
# Install dependencies / 安装依赖
pip install -r requirements.txt

# Run the application / 运行应用
python main.py
```

## Build .exe / 构建可执行文件

```bash
# Launch visual build tool / 启动可视化构建工具
python build.py
```

The build tool lets you choose an output directory and generates a standalone `TimeRecord.exe` that runs on any Windows machine without Python. / 构建工具可选择输出目录，生成独立的 `TimeRecord.exe`，无需 Python 环境即可在任何 Windows 机器上运行。

---

## Project Structure / 项目结构

```
TimeRecord/
├── main.py              # Application entry point / 应用入口
├── build.py             # Visual build tool (PyInstaller GUI) / 可视化构建工具
├── requirements.txt     # Python dependencies / Python 依赖
├── README.md            # This file / 本文件
├── .gitignore
├── app/                 # Modular components / 模块化组件
│   ├── controllers/     # Timer & task controllers / 计时器与任务控制器
│   ├── models/          # Task & Record data models / 任务与记录数据模型
│   ├── views/           # UI panels (timer, task list, stats, etc.) / 界面面板
│   ├── storage/         # Database layer / 数据库层
│   └── styles/          # Theme definitions / 主题定义
└── data/                # Local database (gitignored) / 本地数据库（已忽略）
```

---

## Keyboard Shortcuts / 快捷键

| Shortcut / 快捷键 | Action / 操作 |
|---|---|
| *Coming soon / 即将推出* | |

---

## Changelog / 更新日志

### v1.0.3
- 🔥 Heatmap calendar with 3×4 month grid / 热力图日历（3×4 月份网格）
- 📁 Project management (create/delete/assign) / 项目管理（创建/删除/分配）
- 📝 Work notes on timer stop / 停止计时时的工作笔记
- 🎨 Refined dark theme across all dialogs / 全局弹窗暗色主题优化
- 🪟 Float window start/stop controls / 悬浮窗开始/暂停控制
- 📏 Dynamic heatmap sizing for scroll / 热力图动态尺寸适配滚动

### v1.0.2
- 🕐 Timeline daily view with Gantt blocks / 时间线日视图（甘特图色块）
- 🔧 Window resize hit-test fix (DPI-aware) / 窗口缩放热区修复（DPI 适配）
- 💾 Configurable data directory with migration / 可配置数据目录及迁移

### v1.0.1
- 🏗️ Visual build tool (PyInstaller GUI) / 可视化构建工具
- 📊 Donut chart hover tooltips / 环形图悬浮提示
- 🎯 Task chip on timer page / 计时器页任务芯片
- 🔲 Rounded window corners + title bar polish / 圆角窗口 + 标题栏美化

### v1.0.0
- 🚀 Initial release / 初始版本

---

## License / 许可证

MIT
