# 《双影奇境》双键鼠可行性研究

**当前结论：纯双键鼠无手柄加入、双角色准备和普通玩法已有用户实测。2026-10-17 长时间日志确认死亡／Boss 特殊场景会触发旧版安全停机；当前源码已增加同一会话的受限自动恢复、回到游戏前台自动恢复和游戏内 F9 继续，已完成离线回归，仍需用新版 GUI 实机验证。特殊二维瞄准是否需要额外适配未定。**

本目录包含分析资料、原生输入适配、设备活动识别、测试向导及 WinForms GUI。原生菜单路径使用普通 Steam 启动，无需额外脚本或特殊启动参数。游戏和双人成行参考文件未修改。

最新证据：[2026-09-27 18:07 实测结果与 GUI 审查](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_RESULTS_20260927_180736.md)。本轮 6 项人工通过，窗口切换 1 项失败，拔插 1 项未测；保留原始人工结果。此前加入失败的历史排查见 [第一轮](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_JOIN_DIAGNOSIS_20260927.md) 与 [owner 修复](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_JOIN_OWNER_FIX_20260927.md)。

## 项目整理与当前状态

- [项目总览：已完成工作、实现逻辑、技术方案、目录与验证](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)
- [待完善清单：证据、优先级、建议与验收条件](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_BACKLOG.md)
- [20:27 GUI 实机日志分析](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/gui_live_20260927_202739.json)：四设备识别、连接、加入、准备、3 次开始、结束均有运行证据；未附人工玩法问卷，日志未标识 GUI 自身修订版。

用户后续反馈 GUI“测试基本没问题”；[Python 工具故障保护同步](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PYTHON_TOOLS_REVIEW.md) 已完成，向导与 CLI 共用持久化会话和恢复逻辑。

## 构建与源码管理

本目录已建立本地 Git 仓库。统一入口 [Build.cmd](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/Build.cmd) 支持 `check`（环境检查）、`all`（完整构建、测试、验证、打包）和 `verify`（校验最近成功产物，不重跑测试）。默认执行 `all`。

完整步骤见 [BUILD.md](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/BUILD.md)。新流程在独立暂存目录运行，成功后更新日常 EXE 与带清单的便携 ZIP；历史日志、设备配置和旧研究报告保留在本机并排除在 Git 和发布包之外。

## 图形界面

双击 [Start-Dual-KBM.cmd](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/Start-Dual-KBM.cmd) 或 [SplitFictionDualKbm.exe](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/dist/SplitFictionDualKbm.exe)。首次从旧向导切换时先重启游戏；依次识别设备、Steam 启动、连接、加入 P2、选角准备、关卡开始。普通游玩不限时。

本轮已完成 [GUI Code Review 与修复](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/GUI_CODE_REVIEW_20260927.md)；当前 GUI 99 项离线检查通过。

详见 [GUI 使用说明](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/GUI_GUIDE.md)。EXE 内嵌现有已实测原生工具，终端用户不需要 Python。20:27 GUI 日志已确认加入、准备、开始和结束主流程，并记录前台切换成功；专项故障场景、长时间运行和人工玩法验收仍待补齐。

## 实机测试

双击 [Start-Live-Test.cmd](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/Start-Live-Test.cmd)，按中文菜单完成设备检查、无手柄 P2 加入、选角、玩法测试及恢复。

具体步骤见 [测试向导说明](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/TEST_WIZARD.md)。向导自动识别进程并保存状态、错误和人工测试结果；打开入口本身不安装宿主。

## 阅读入口

- [纯双键鼠实测入口：设备配置、加入 P2、双角色准备、玩法接管与撤销](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_VALIDATION.md)

- [第二轮开发与 Code Review：游戏内宿主、控制器、问题修复与验证边界](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/DEVELOPMENT_REVIEW.md)

- [历史开发进展：DLL、设备探针、生命周期与验证结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/DEVELOPMENT.md)

- [早期第 1、2 步离线执行结果（37 组对照、210 项检查）](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/OFFLINE_RESULTS.md)

- [两条输入路线的验证方案：对照方法、具体用例与通过条件](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/VALIDATION_PLAN.md)

- [完整可行性报告：旧方案原理、复用矩阵、风险与验收](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/FEASIBILITY.md)
- [原生实现笔记：RVA、虚表、事件结构、身份与异常展开](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/NATIVE_MAP.md)
- [57 项原生指令隔离回放结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_replay.json)
- [最终文件与报告校验](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/verification.json)

## 输入与范围

- 新游戏：[Split Fiction 安装目录](<E:/SteamLibrary/steamapps/common/Split Fiction/>)
- 旧源码：[it_takes_two_local_play](D:/AI/codex_workspace/it_takes_two_local_play/README.md)
- 参考提交：3530d02399cb72945230819733535b378e13d3b5。
- 当前 EXE SHA-256：b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1。
- 研究日期：2026-09-26。

离线分析工具使用 PE 文件映射和 Unicorn 合成内存。实机工具仅在用户明确点击连接及后续操作时进入游戏进程；本轮实机结果来自用户运行的测试向导。

## 产物

| 目录／文件 | 作用 |
|---|---|
| docs/FEASIBILITY.md | 技术原理、架构复用和功能可行性 |
| docs/NATIVE_MAP.md | 可追溯的原生结构笔记 |
| tools/audit_static.py | PE 导入／异常表／文件哈希、缓存字符串提取 |
| tools/audit_sources.py | 原项目与游戏源码哈希、摘录和限定搜索 |
| tools/locate_native.py | 字符串／IAT 交叉引用候选 |
| tools/profile_native.py | 具名反汇编、虚表、相对引用与 unwind 档案 |
| tools/annotate_registration.py | 输入／在线注册函数引用注释 |
| tools/inspect_rva.py | 按指定 RVA 检查指令或指针表 |
| tools/replay_pipeline.py、tools/compare_pipeline.py | 真实容器、Tick、原生读取与 R/D 对照 |
| tools/replay_native.py | 有限原生指令的隔离回放 |
| tools/verify_reports.py | 指纹、报告一致性、脚本语法与文档链接校验 |
| reports/ | JSON 证据、具名反汇编和探索记录 |

数字命名的反汇编可能是探索窗口或函数片段。不要把它们直接作为完整函数边界，正式依据见 NATIVE_MAP。

## 复现环境

本次实际使用 Python 3.12.14、Capstone 5.0.7、Unicorn 2.1.4。Python 来自已有研究环境，仅借用解释器和已安装库；分析脚本、报告和生成文件都位于这个新目录，不依赖旧实验目录的代码。

从干净环境复现时，在新目录创建独立虚拟环境即可。下列 PowerShell 命令用于 Windows Python 环境准备，要求已安装 Python 3.12 x64 和 py launcher：

~~~powershell
Set-Location -LiteralPath 'D:\AI\codex_workspace\split_fiction_dual_kbm_feasibility'
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

在 Git Bash 中执行分析命令：

~~~bash
cd /d/AI/codex_workspace/split_fiction_dual_kbm_feasibility
./.venv/Scripts/python.exe tools/audit_static.py
./.venv/Scripts/python.exe tools/audit_sources.py
./.venv/Scripts/python.exe tools/locate_native.py > reports/xrefs-console.txt
./.venv/Scripts/python.exe tools/profile_native.py
./.venv/Scripts/python.exe tools/annotate_registration.py
./.venv/Scripts/python.exe tools/replay_native.py
./.venv/Scripts/python.exe tools/compare_pipeline.py
./.venv/Scripts/python.exe tools/verify_reports.py
~~~

默认游戏目录已指向本机安装位置。其他位置可先在 Git Bash 设置：

~~~bash
export SPLIT_FICTION_GAME_ROOT='E:/SteamLibrary/steamapps/common/Split Fiction'
~~~

audit_static.py 也支持 --game-root，但后续工具统一读取 SPLIT_FICTION_GAME_ROOT。地址档案和回放绑定当前精确构建；回放遇到不同 EXE 哈希会停止，不能只改路径后在其他版本上直接使用。

工具用于当前可信本地安装文件的研究，没有按恶意 PE 或任意损坏文件设计通用解析防护。全量定位工具输出较多，因此示例把候选清单控制台输出保存在本目录。

## 当前进展

新增离线对照已执行真实集合插入、去重/扩容、输入 Tick、动作/轴/二维向量发布和原生读取 helper，37 组对照、210 项检查通过。执行边界和未覆盖项详见最新结果报告。以下 57 项是早期局部回放，保留作历史基线。

## 如何理解早期“57 项通过”

两份合成组件的轴累计、采样、修饰键和输入类型可以独立维护。轴／身份／类型测试没有替换辅助调用；修饰键测试替换了一处内部待处理键容器写入，明确记录了 16 次桩调用。

早期 57 项局部回放当时未覆盖真实对象创建、完整动作映射与帧发布、内存扩容、最后引用析构、Windows 异常展开、真实设备接入、菜单加入和游戏关卡。后续原型与本轮实测已新增菜单和普通玩法证据；早期回放本身的覆盖范围仍保持原定义。
