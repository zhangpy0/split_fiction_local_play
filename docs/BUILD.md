# 构建、验证与打包

统一入口是根目录 `Build.cmd`，也可直接运行 `tools/pipeline.py`。默认 `all` 会在全新的暂存目录完成构建和测试，通过后更新 `dist/SplitFictionDualKbm.exe` 并生成独立 ZIP。整个流程不启动游戏、不注入游戏、不改游戏安装文件；控制器检查会短暂枚举和识别真实输入设备。

## 环境准备

- Windows x64，Python 3.12 x64；不能使用 `-O` 或设置 `PYTHONOPTIMIZE`，部分现有回放使用 Python assert。
- Visual Studio C++ x64 Build Tools、Windows SDK；用 vswhere 查找安装。
- .NET Framework x64 编译器：`%WINDIR%/Microsoft.NET/Framework64/v4.0.30319/csc.exe`。
- 本机已适配版本的游戏 EXE，SHA-256 必须是 `b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1`。
- 工作区路径应较短；构建前会估算 Framework GUI 测试的最长路径，超过预算时要求缩短检出路径。暂存目录使用短 ID 减少嵌套长度。

在项目目录用 PowerShell 准备依赖：

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\Build.cmd check
~~~

`requirements.txt` 固定 Capstone 和 Unicorn 版本。构建记录会保存 Python、MSVC、Windows SDK、编译器哈希以及游戏 EXE 哈希。工具链版本目前是记录并核验可用性，尚未强制所有机器使用同一套 MSVC/SDK，也不宣称二进制逐字节可复现。

如果 Python 安装在其他位置，可在 PowerShell 指定：

~~~powershell
$env:SF_BUILD_PYTHON = 'C:\path\to\python.exe'
.\Build.cmd check
~~~

新入口不会隐式借用其他项目的虚拟环境。旧测试向导的历史查找方式仍保留。

## 日常命令

~~~powershell
# 完整构建、重新运行测试、验证、打包；不传 all 也相同
.\Build.cmd all

# 指定游戏安装位置
.\Build.cmd all --game-root 'E:\SteamLibrary\steamapps\common\Split Fiction'

# 校验最近一次成功产物与当前源码，没有重新执行测试
.\Build.cmd verify
~~~

也可用 Git Bash 运行 `./.venv/Scripts/python.exe tools/pipeline.py all`。`check` 仅检查前置条件；`verify` 依赖本工作区最近一次成功构建，不接受源码变更后的旧产物。需要验证改动时用 `all`。

## 完整流程

1. 检查依赖、工具链、精确游戏版本，并取得本工作区构建锁。
2. 记录 Git 提交与工作区是否有修改，复制源码白名单并计算哈希。未提交修改可以构建，发布清单明确记录 dirty 和实际源码哈希。
3. 在 `build/pipeline/<短ID>/w` 中运行发布流程自身测试、C++ 构建及测试、原生指令回放、队列时序回放、控制器和 Python 向导测试、GUI 构建及独立目录测试。
4. `verify_build.py` 核对本次新生成的测试结果、源码和二进制哈希、GUI 内嵌资源。无需历史研究报告、旧项目或用户实测日志。
5. 再次确认原工作区源码没有变化，创建并回读 ZIP 校验内容，然后发布。

每一步输出写入该运行目录的 `step-logs`，失败立即停止后续步骤。原生编译使用 `/W4 /WX`，GUI 使用 `/warn:4 /warnaserror+`。下层脚本保留各自用途；日常交付应使用统一入口，直接调用旧 `build_gui.py` 不具备统一入口的暂存隔离。

## 产物与失败行为

- `dist/SplitFictionDualKbm.exe`：通过检查后原子替换的日常入口。
- `dist/SplitFictionDualKbm-<运行编号>.zip`：只含 EXE、便携使用说明、manifest.json，不携带设备绑定或日志。
- `manifest.json`：记录构建编号、Git 提交/dirty、源码及 EXE 哈希、工具链、支持的游戏、原生包标识与测试计数。当前未把构建编号写入 GUI 界面或 gui_opened 事件。
- `build/pipeline/<短ID>/status.json`：该次构建状态、完整运行编号及完成步骤。
- `reports/pipeline_latest.json`：仅在完整成功后更新，指向最近成功运行。

编译或测试失败不会覆盖现有发布 EXE。发布时先复制已验证的 ZIP，再原子替换 EXE；若 EXE 正在运行或文件被锁定，旧 EXE 保留，本次返回失败，可能留下已验证 ZIP。关闭占用程序后重新运行即可。程序不主动关闭用户 GUI 或游戏。

暂存构建、旧 ZIP 和日志不会自动删除，可据实际需要保留。原有根目录 `build/`、`reports/` 中的历史证据不被本流程改写；新的回放和构建报告在本次暂存目录中。

## 两种验证的边界

`verify_build.py` 服务当前交付：检查本次从源码生成的产物和离线测试。`verify_reports.py` 保留研究用途：依赖本机旧项目、游戏脚本、历史日志和历史报告，不能作为干净克隆的构建入口。历史报告可能对应旧脚本或旧 EXE，不应自动改写成新二进制已获实测通过。

打包通过不等于本次新二进制已完成实机验收；发布清单明确记录 `live_gameplay_tested=false`。既有用户实测记录继续按原来的版本和范围保留。GitHub Releases 上传与校验说明见 [RELEASE.md](RELEASE.md)。

## Git 范围

源码、生成的适配头文件、文档、构建工具及尚未部署的候选补丁进入本地仓库。`config/`、`logs/`、`runtime/`、`build/`、`dist/`、`reports/`、虚拟环境和 `%SystemDrive%/` 缓存均忽略，已有文件保留在原位置。

换行规则由 `.gitattributes` 固定：一般文本 LF，CMD/PowerShell 为 CRLF。本地提交沿用已有 Git 身份，没有配置远程仓库或上传。历史文档中的本机绝对路径用于当前工作区阅读，干净克隆中的完整构建不依赖这些链接。
