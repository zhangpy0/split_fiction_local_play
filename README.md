# split_fiction_local_play

《双影奇境》（*Split Fiction*）单实例原生双键鼠本地游玩管理器  
Local dual keyboard & mouse manager for *Split Fiction* on a single Windows PC.

[![Release](https://img.shields.io/github/v/release/zhangpy0/split_fiction_local_play)](https://github.com/zhangpy0/split_fiction_local_play/releases/latest)
[![Build and Release](https://github.com/zhangpy0/split_fiction_local_play/actions/workflows/release.yml/badge.svg)](https://github.com/zhangpy0/split_fiction_local_play/actions/workflows/release.yml)

> 姊妹项目 / Related project: [it_takes_two_local_play](https://github.com/zhangpy0/it_takes_two_local_play)（《双人成行》本地双键鼠）

---

## 简介 / Overview

无需手柄、无需双开，在一台 Windows 电脑上使用**两套独立的键盘和鼠标**同时游玩《双影奇境》本地双人模式。

Play *Split Fiction* local co-op on a single Windows PC using **two independent keyboard + mouse sets**, with no controllers or second game instance required.

- **物理设备隔离**：基于 Windows Raw Input 分离 P1 / P2 输入，独立队列与状态机，避免串键和粘键。
- **开箱即用**：内置 WinForms 图形界面（`SplitFictionDualKbm.exe`），已内嵌原生工具，玩家**无需安装 Python**。
- **无侵入启动**：通过普通 Steam 启动游戏，**不修改游戏安装文件**，也无需特殊启动参数。

## 兼容版本与支持状态 / Compatibility & Status

| 项目 | 状态 |
| --- | :---: |
| 适配游戏版本 | Steam 版 `SplitFiction.exe`（SHA-256: `b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1`） |
| 纯双键鼠无手柄加入 / 选角准备 / 普通玩法 | ✅ 已实测通过 |
| GUI 主流程（识别、连接、加入、准备、开始、结束） | ✅ 已实测通过 |
| 死亡 / Boss 等瞬时状态自动恢复 & 游戏内 `F9` 继续 | ✅ 已实测通过 |
| 特殊二维瞄准场景 | ✅ 已实测通过 |

> 地址档案绑定上述精确的 `SplitFiction.exe` SHA-256；若后续游戏更新导致版本变化，运行时签名校验会拒绝挂钩以避免异常。

## 界面预览 / Screenshots

| 主界面 | 设备识别 | 运行中 |
| :---: | :---: | :---: |
| ![主界面](docs/images/gui-main.png) | ![设备识别](docs/images/gui-devices.png) | ![运行中](docs/images/gui-running.png) |

## 快速开始 / Quick Start

1. 前往 [Releases](https://github.com/zhangpy0/split_fiction_local_play/releases/latest) 下载最新的 `SplitFictionDualKbm-*.zip`（**不要**下载源码 Source code ZIP）。
2. 解压到任意短路径英文目录（可选：使用同页面的 `.sha256` 和 `manifest.json` 校验文件完整性）。
3. 双击 `SplitFictionDualKbm.exe` 启动管理器（源码目录也提供 `Start-Dual-KBM.cmd`）。
4. 按界面引导依次操作：
   1. **识别设备**：分别为 P1、P2 绑定各自的物理键盘和鼠标。
   2. **启动游戏**：正常通过 Steam 启动《双影奇境》。
   3. **连接 → 加入 P2 → 选角准备 → 关卡开始**。
5. 游戏内快捷键：
   - `F8`：停止双键鼠接管
   - `F9`：游戏内继续 / 恢复接管（切回游戏前台也会自动恢复）
   - 正常退出游戏即可清理恢复默认状态

完整操作步骤见 [GUI 使用说明](docs/GUI_GUIDE.md)。

## 从源码构建 / Build from Source

环境要求：Windows x64、Python 3.12 x64（勿启用 `-O` / `PYTHONOPTIMIZE`）、Visual Studio C++ x64 Build Tools & Windows SDK、.NET Framework x64 `csc.exe`。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Build.cmd check
.\Build.cmd all
```

- 常规构建直接使用仓库内已生成的 `generated/retail_profile.hpp`，**无需本机安装游戏即可完成编译、离线测试与打包**。
- 推送 `v*` 标签（或手动触发 Actions）会通过 [GitHub Actions 工作流](.github/workflows/release.yml) 自动构建并发布 Release。
- 若后续需要适配新版本游戏 EXE，可运行 `tools/generate_adapter_profile.py` 重新提取地址与签名（支持通过 `SPLIT_FICTION_GAME_ROOT` 指定路径，也会自动探测 Steam 库目录）。

详见 [BUILD.md](docs/BUILD.md) 和 [RELEASE.md](docs/RELEASE.md)。

### 命令行实测向导（可选）

```powershell
.\Start-Live-Test.cmd
```

详见 [测试向导说明](docs/TEST_WIZARD.md) 与 [实机验证入口](docs/LIVE_VALIDATION.md)。

## 免责声明 / Disclaimer

- 本项目仅面向**正版 Steam 本地同屏双人游玩**，不修改游戏磁盘文件。
- 因工具需要进入游戏进程处理双键鼠输入，**部分杀毒软件可能产生误报**；如介意，可核对 Release 校验和或自行从源码构建。

## 文档导航 / Documentation

| 类别 | 文档 |
| --- | --- |
| 核心 | [项目总览](docs/PROJECT_OVERVIEW.md) · [GUI 使用说明](docs/GUI_GUIDE.md) · [构建与打包](docs/BUILD.md) · [Release 发布指南](docs/RELEASE.md) · [原生结构映射](docs/NATIVE_MAP.md) · [待完善清单](docs/PROJECT_BACKLOG.md) |
| 研究与记录 | [可行性研究](docs/FEASIBILITY.md) · [离线对照结果](docs/OFFLINE_RESULTS.md) · [验证方案](docs/VALIDATION_PLAN.md) · [开发记录（一）](docs/DEVELOPMENT.md) · [开发与审查（二）](docs/DEVELOPMENT_REVIEW.md) · [GUI 代码审查](docs/GUI_CODE_REVIEW_20260927.md) · [实测记录](docs/LIVE_RESULTS_20260927_180736.md) · [加入排查](docs/LIVE_JOIN_DIAGNOSIS_20260927.md) · [Owner 修复](docs/LIVE_JOIN_OWNER_FIX_20260927.md) · [恢复逻辑诊断](docs/LIVE_RESUME_DIAGNOSIS_20261017.md) · [Python 工具审查](docs/PYTHON_TOOLS_REVIEW.md) |

## 目录结构 / Layout

| 目录 / 文件 | 说明 |
| --- | --- |
| `src/` | C++ 原生输入适配、Raw Input 捕获、宿主模块与控制端 |
| `gui/` | C# WinForms 图形界面（内嵌原生工具） |
| `tools/` | 构建流水线、静态分析、地址档案生成与实测向导脚本 |
| `tests/` | C++ 离线单元与集成测试 |
| `generated/` | 精确版本游戏 EXE 对应的适配头文件 |
| `patches/` | 独立二维瞄准相关的原型与差异记录 |
| `docs/` | 使用、构建、架构与历史排查文档 |
| `.github/workflows/` | GitHub Actions 自动构建与 Release 工作流 |
| `Build.cmd` | 统一构建 / 检查 / 验证 / 打包入口 |
| `Start-Dual-KBM.cmd` | 启动 GUI 入口 |
| `Start-Live-Test.cmd` | 启动命令行实测向导 |
