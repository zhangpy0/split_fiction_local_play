# split_fiction_local_play

《双影奇境》（*Split Fiction*）单实例原生双键鼠本地游玩管理器 / Local dual keyboard & mouse manager for *Split Fiction* on a single Windows PC.

> 姊妹项目 / Related project: [it_takes_two_local_play](https://github.com/zhangpy0/it_takes_two_local_play)（《双人成行》本地双键鼠）

---

## 简介 / Overview

无需手柄、无需双开，在一台 Windows 电脑上使用**两套独立的键盘和鼠标**同时游玩《双影奇境》本地双人模式。

Play *Split Fiction* local co-op on a single Windows PC using **two independent keyboard + mouse sets**, with no controllers or second game instance required.

- 基于 Windows Raw Input 按物理设备分离 P1 / P2 输入，独立队列与状态机避免串键和粘键。
- 内置 WinForms 图形界面（`SplitFictionDualKbm.exe`），内嵌原生工具，终端用户**无需安装 Python**。
- 普通 Steam 启动，**不修改游戏安装文件**，也不需要特殊启动参数。

## 当前状态与兼容版本 / Status & Compatibility

| 项目 | 状态 |
| --- | --- |
| 适配游戏版本 | Steam 版 `SplitFiction.exe` SHA-256: `b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1` |
| 纯双键鼠无手柄加入 / 选角准备 / 普通玩法 | ✅ 已有用户实测通过 |
| GUI 主流程（识别、连接、加入、准备、开始、结束） | ✅ 已有运行日志证据 |
| 死亡 / Boss 等瞬时状态受限自动恢复 & 游戏内 `F9` 继续 | ⚠️ 2026-10-17 源码已实现并通过离线回归，待新版 GUI 实机验证 |
| 特殊二维瞄准场景 | ❓ 是否需要额外适配仍待确认 |
| 实时设备拔插 | ❓ 待专项实机验证 |

> ⚠️ 地址档案与原生回放绑定上述精确 EXE 哈希。游戏更新导致哈希变化时，工具会主动拒绝运行／构建，避免误操作。

## 界面预览 / Screenshots

| 主界面 | 设备识别 | 运行中 |
| :---: | :---: | :---: |
| ![主界面](docs/images/gui-main.png) | ![设备识别](docs/images/gui-devices.png) | ![运行中](docs/images/gui-running.png) |

## 快速开始（普通用户）

1. 前往本仓库 **GitHub Releases** 页面，下载最新的 `SplitFictionDualKbm-<build_id>.zip`（不要直接下载源码 ZIP）。
2. 解压到任意短路径英文目录（可选：对照 Release 页面提供的 SHA-256 和包内 `manifest.json` 校验完整性）。
3. 双击 `SplitFictionDualKbm.exe`（或仓库中的 `Start-Dual-KBM.cmd`）。
4. 按界面步骤依次完成：
   1. **识别设备**：分别为 P1 / P2 绑定各自的物理键盘和鼠标。
   2. **启动游戏**：通过普通 Steam 方式启动《双影奇境》。
   3. **连接 → 加入 P2 → 选角准备 → 关卡开始**。
5. 游戏内常用控制：
   - 停止接管：按 `F8`（或切回 GUI 停止）
   - 恢复接管：回到游戏前台自动恢复，或在游戏内按 `F9` 继续
   - 退出与清理：正常退出游戏即可恢复默认状态

详细操作见 [GUI 使用说明](docs/GUI_GUIDE.md)。

## 安全与免责声明 / Disclaimer

- 本项目仅面向**正版 Steam 本地同屏双人游玩**，不修改游戏磁盘文件，不包含游戏二进制或受版权保护的资源。
- 工具需要进入游戏进程挂钩输入组件以区分两套键鼠，**部分杀毒软件可能产生误报**；如介意，请先审查源码并自行从源码构建。
- Release 构建清单 `manifest.json` 中会如实标注 `live_gameplay_tested=false`（代表自动化构建打包通过，不等同于本次新二进制已完成人工实机验收）。

## 从源码构建（开发者）

构建环境要求：Windows x64、Python 3.12 x64（勿启用 `-O` / `PYTHONOPTIMIZE`）、Visual Studio C++ x64 Build Tools & Windows SDK、.NET Framework x64 `csc.exe`、以及对应版本的本机游戏 `SplitFiction.exe`。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Build.cmd check
.\Build.cmd all
```

工具会自动按以下顺序查找游戏安装目录：
1. 命令行参数 `--game-root`（或 `--game`）
2. 环境变量 `SPLIT_FICTION_GAME_ROOT`
3. Steam 注册表与 `libraryfolders.vdf` 中的库目录
4. 常见盘符默认路径提示

完整构建、验证、打包及失败回退说明见 [BUILD.md](docs/BUILD.md)，发布流程见 [RELEASE.md](docs/RELEASE.md)。

### 命令行实测向导（可选）

```powershell
.\Start-Live-Test.cmd
```

详见 [测试向导说明](docs/TEST_WIZARD.md) 和 [实机验证入口](docs/LIVE_VALIDATION.md)。

## 文档导航 / Documentation

- **核心文档**
  - [项目总览（架构、实现逻辑、验证边界）](docs/PROJECT_OVERVIEW.md)
  - [GUI 使用说明](docs/GUI_GUIDE.md)
  - [构建、验证与打包](docs/BUILD.md)
  - [GitHub Releases 发布指南](docs/RELEASE.md)
  - [原生结构映射（RVA、虚表、事件结构、身份）](docs/NATIVE_MAP.md)
  - [待完善清单](docs/PROJECT_BACKLOG.md)
- **研究与历史记录**
  - [可行性研究报告](docs/FEASIBILITY.md)
  - [离线对照结果](docs/OFFLINE_RESULTS.md)
  - [两条输入路线验证方案](docs/VALIDATION_PLAN.md)
  - [第一轮开发记录](docs/DEVELOPMENT.md) / [第二轮开发与审查](docs/DEVELOPMENT_REVIEW.md)
  - [GUI 代码审查（2026-09-27）](docs/GUI_CODE_REVIEW_20260927.md)
  - [2026-09-27 实测结果](docs/LIVE_RESULTS_20260927_180736.md)
  - [加入失败排查](docs/LIVE_JOIN_DIAGNOSIS_20260927.md) / [Owner 修复](docs/LIVE_JOIN_OWNER_FIX_20260927.md)
  - [2026-10-17 恢复逻辑诊断](docs/LIVE_RESUME_DIAGNOSIS_20261017.md)
  - [Python 工具故障保护同步](docs/PYTHON_TOOLS_REVIEW.md)

## 目录结构 / Layout

| 目录 / 文件 | 说明 |
| --- | --- |
| `src/` | C++ 原生输入适配、Raw Input 捕获、宿主模块与控制端 |
| `gui/` | C# WinForms 图形界面（嵌入原生工具） |
| `tools/` | 构建流水线、静态分析、回放校验与实测向导脚本 |
| `tests/` | C++ 离线单元与集成检查 |
| `generated/` | 从精确版本游戏 EXE 生成的适配头文件 |
| `patches/` | 独立二维瞄准相关的原型与差异记录 |
| `docs/` | 使用、构建、架构与历史排查文档 |
| `Build.cmd` | 统一构建 / 检查 / 验证 / 打包入口 |
| `Start-Dual-KBM.cmd` | 启动 GUI 入口 |
| `Start-Live-Test.cmd` | 启动命令行实测向导 |

## 许可证 / License

开源前请按需要添加根目录 `LICENSE` 文件（例如 MIT 或 GPL-3.0）。
