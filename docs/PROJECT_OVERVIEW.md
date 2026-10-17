# 双影奇境双键鼠项目总览

整理日期：2026-09-27。本文按当前源码、构建报告和本目录实测日志整理；历史研究文档描述的是各阶段当时的结论，以本文和最新实测记录判断当前状态。

项目已经从可行性研究推进到可运行的本地双键鼠工具：不用手柄即可加入第二位玩家，并通过两套物理键鼠分别控制角色。现阶段支持已有实测覆盖的普通玩法；二维特殊瞄准、长时间运行和多环境兼容尚未验收，不能据此认定全关卡完成。

后续更新：用户反馈 GUI“测试基本没问题”，已记录为基本使用正向人工反馈；Python 工具关键故障保护已同步，见 [同步记录](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PYTHON_TOOLS_REVIEW.md)。

最初整理时仅分析了 20:27 GUI 日志与文档。后续已建立本地 Git 基线，并增加 Build.cmd 统一构建、验证和打包流程；工程化更新重新构建并离线测试，运行逻辑未修改，也未启动游戏。当前构建方法见 [BUILD.md](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/BUILD.md)。

## 一、已经完成的工作

| 阶段 | 实际完成内容 | 形成的结果 |
|---|---|---|
| 旧项目分析 | 研究双人成行的 Raw Input、分设备队列、原生视口副本、类型恢复、对象生命周期和菜单辅助 | 明确可移植的 Windows 输入框架与必须重做的游戏适配 |
| 新游戏逆向与档案 | 分析零售 EXE、脚本、绑定缓存、虚表、原生函数、结构偏移、异常展开与身份系统 | 固定精确版本的地址／签名档案 |
| 离线对照验证 | 使用 Capstone 反汇编、Unicorn 执行有限原生指令，比较视口路径和组件直调路径 | 37 组对照、210 项检查支持选择组件直调方案 |
| 原生输入实现 | FKey 构造与引用所有权、键／轴输入、输入类型、队列、Tick 前投递与 Tick 后清理 | 独立适配器与整合宿主 DLL |
| Windows 接管 | 设备路径绑定、窗口子类化、Raw Input 注册与恢复、原生重新注册拦截 | 两套物理键鼠可独立进入游戏组件 |
| 纯键鼠菜单闭环 | 原生身份取得／激活、必要时登录及载入档案、加入、选角与准备 | 不再需要实体或虚拟手柄建立 P2 |
| 实测排错 | 修复误认为 LobbyOwner 必须已入席的前提，增加运行时对象诊断 | 18:07 实测通过无手柄加入及普通双键鼠控制 |
| 测试工具 | 中文向导、通过操作识别设备、结果问卷、JSONL 日志、命令行入口 | 可重复采集实机证据 |
| GUI | WinForms 单 EXE、内嵌原生工具、Steam 启动、连接、加入、准备、继续／停止／结束 | 普通使用无需 Python，默认不限时 |
| 代码审查 | 修复日志／会话故障挡住清理、超时辅助进程、重复轮询、计时遗漏、解包竞争等 | 当前 GUI 99 项离线检查通过，修复后的发布 EXE 已生成 |

原项目只是参考输入。构建引用本项目目录下的代码；没有改写双人成行源码或双影奇境的安装文件。

## 二、当前证据到什么程度

### 人工玩法验收：18:07 测试向导

[原始人工结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/logs/20260927-180736-wizard-1790503656961417900/results.json) 中 6 项通过、1 项失败、1 项未测：

- 通过：无手柄 P2 加入、Mio / Zoe 准备及进入关卡、仅 P1 操作、仅 P2 操作、同时输入独立且松开无粘键、F8 后重新开始。
- 失败：切后台返回后 P2 不自动恢复，需向导 6 继续；这是现有停止／手动恢复策略造成的体验问题，原人工结果保持失败。
- 未测：设备拔出。

718 条事件、223 次状态采样、5 次 start 成功。包数最大值 P1=8564、P2=4596。包数只能证明输入到达，角色行为正确依赖人工观察。

### GUI 主流程：20:27 新增日志

本次检查发现 [20:27 GUI 日志](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/logs/20260927-202739-gui-40bacad7c86740e0a350ba559cefa23d/events.jsonl)，已保存为 [结构化分析](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/gui_live_20260927_202739.json)。

| 项目 | 日志证据 |
|---|---|
| 按操作识别四设备 | 4 次 device_identification，随后保存设备 |
| 连接／安装 | 第 12 行 install=success |
| 加入 P2 | 第 35 行 join=success |
| 双角色准备 | 第 199 行 ready=success |
| 开始与恢复 | 第 276、410、460 行 start=success，回读 state=3 |
| 结束会话 | 第 509 行 detach=success，最终 state=5、error=0 |
| 双设备输入 | 最大累计包数 P1=1088、P2=887 |
| 自动切前台 | 加入、准备和 3 次开始各有先 false、后 true 的前台确认 |
| 剩余小问题 | 第 505 行结束时前台查找报“需要唯一的游戏主窗口”，随后结束回读仍成功 |

共 521 条事件、161 次状态采样、168 次控制器调用，无非零控制器返回码。此日志没有人工结果问卷，不能替代新一轮角色行为与全流程验收。它只记录原生资源 bundle=9fe2d5d2f0e1335a，没有 GUI 自身 EXE 哈希，无法仅凭日志精确证明是哪一次 GUI 修订版。

因此，当前结论应为：**原生普通玩法已有人工通过证据，GUI 主流程已有运行成功证据，最新 GUI 各故障修复有离线回归证据。**

## 三、总体实现逻辑

项目分为“管理与命令”“游戏内输入”两条通路。GUI 不参与每个键鼠事件的实时传输。

~~~mermaid
flowchart TB
    GUI["WinForms GUI / Python 测试向导"] --> PROBE["sf_input_probe：枚举与按操作识别设备"]
    PROBE --> CONFIG["设备路径配置"]
    GUI --> CTRL["sf_control：校验进程并调用宿主导出"]
    CONFIG --> CTRL
    CTRL --> HOST["游戏进程内 sf_runtime.dll"]
    HOST --> MENU["游戏窗口线程：原生身份 / 加入 / 准备"]
    DEV["两套物理键鼠"] --> RAW["Raw Input：按 hDevice 区分 P1 / P2"]
    RAW --> QUEUE["各自队列：按键边沿、鼠标位移、代次"]
    QUEUE --> BEFORE["目标角色组件 Tick 前投递"]
    BEFORE --> NATIVE["原生 Key / Axis 更新函数"]
    NATIVE --> TICK["游戏原始组件 Tick"]
    TICK --> GAME["游戏动作、轴、镜头与能力"]
    TICK --> AFTER["Tick 后确认清理与类型恢复"]
    HOST -. 状态回读 .-> CTRL
~~~

这使输入保持游戏自己的键鼠语义：鼠标是相对位移与采样数，键盘是按下／松开事件，动作映射、灵敏度、滤波与能力消费继续由游戏处理。它没有安装虚拟手柄，也没有把所有鼠标输入转换为摇杆。

与双人成行的差异：

| 部分 | 双人成行参考方案 | 本项目 |
|---|---|---|
| Windows 输入 | Raw Input、分设备队列与窗口恢复 | 移植通用机制并适配新游戏注册行为 |
| 游戏输入入口 | 私有视口函数副本、重定位和桥接目标路由 | 直接调用目标玩家原生输入组件 |
| 菜单加入 | 辅助游戏脚本及对应启动参数 | 游戏原生菜单／身份函数，普通 Steam 启动 |
| 角色与对象 | Cody / May 相关类型、偏移 | Mio / Zoe 对象链与新版本地址档案 |
| 生命周期 | 弱对象证据、代次、停止／恢复 | 复用原则，重新实现对象表解析与约束 |
| GUI | 操作分组、设备管理、异步状态 | WinForms 新实现，使用本项目控制协议 |

新游戏的视口函数带不同的异常处理元数据，原样复制旧视口克隆生成器不能成立。选用组件直调减少了复杂函数复制和展开表重定位的需求，但必须自己补上身份、对象、菜单、输入类型和帧时机检查；这些已成为宿主的核心职责。

## 四、具体技术方案

### 1. 识别设备与保存绑定

[设备探针](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/input_probe.cpp) 在自身进程枚举 Raw Input 设备，通过实际活动确认设备，而不是按设备列表序号猜测两位玩家。

识别顺序为 P1 键盘 → P1 鼠标 → P2 键盘 → P2 鼠标，每步 6 秒。键盘要求按下并松开 W 至少两次；鼠标要求至少 4 个非零相对位移样本，累计距离达到 60。多台设备同时满足条件就拒绝选择，已分配设备不能重复分配。

配置保存为 config/devices.json；安装所需二进制为 devices.bin：8 字节头部加 4 × 2048 字节 UTF-16 路径槽，总计 8200 字节。实际运行时再把稳定路径解析为当前 hDevice，并检查类型、唯一性与在线状态。一次游戏会话不支持热换绑定。

### 2. 控制器如何进入游戏

[sf_control](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/runtime_control.cpp) 是短生命周期 Windows x64 程序，每个 GUI 命令启动一次：

1. 验证 SplitFiction.exe 名称、完整 SHA-256、x64 架构、存活状态，并持有目标进程句柄。
2. 使用按 PID 命名的互斥锁串行控制操作。
3. install 时，如尚未加载宿主，则把 DLL 绝对路径写入目标进程，用远程线程调用目标进程的 LoadLibraryW。
4. 从目标内存实际解析 SFH_* 导出地址，写入配置或状态缓冲区，执行相应导出并回读结果。

install 只安装观察与调度能力；start 才会接管键鼠。每条命令的 accepted=1 只是接受请求，GUI 根据后续状态和菜单验证标志判断成功。

这属于进程内原生适配，不是游戏自带公开 Mod API。磁盘安装文件未改写，运行时仍会安装虚表／IAT 跳板和窗口回调。

### 3. 不用手柄如何让 P2 加入

[NativeMenu](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/menu_native.hpp) 从对象表寻找有效 GameInstance，核对 World、Lobby、Online、Profile 和身份对象，然后 [MenuWorkflow](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/menu_workflow.hpp) 在游戏窗口线程逐步执行：

~~~text
本地加入页
→ 确认已有主玩家；空大厅则先加入准备好的 owner
→ 取得设备编号 1 对应的不同本地身份
→ 原生输入身份激活
→ 必要时登录、载入档案，等待完成
→ 原生 Join
→ 回读两位不同成员，确认参与状态
→ menu_joined_verified

选角页
→ 核对同一大厅及同一组成员
→ 按现有规则选择 Mio / Zoe
→ 设置准备，逐次回读
→ menu_both_ready_verified
~~~

每次服务最多发出一个原生变更，后续状态确认后再推进。通过游戏线程消息 Hook 和定时消息驱动，因此菜单无角色组件 Tick 时仍能工作。前台不满足就等待，最多约 60 秒。

关键修复是区分 LobbyOwner 与“当前已入席玩家”。owner 可以控制大厅但不占任一席位；18:07 和 20:27 的 ready 回读均为 members=2、owner_seated=0。不能把 owner 必须在成员列表作为加入前提。

此路径沿用零售运行时的原生身份提供器。已观察到 online_vt=0xe72b9e0、identity_vt=0xe6803d0、getter=0xb2cacb0；不能把早期仅执行过的 DevTCP 离线回放当成本轮实际提供器。真实登录、档案等服务需要时仍由游戏处理。

### 4. 两套键鼠如何真正分开

[DualCapture](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/dual_capture.hpp) 在接管时为游戏窗口注册 Raw Input 键盘和鼠标，使用 RIDEV_NOLEGACY 抑制同一输入经普通键鼠消息再次进入游戏，防止重复投递或 P2 输入又流向 P1。

窗口子类过程接收 WM_INPUT，根据 hDevice 将事件投到 P1 或 P2 队列。未绑定设备不会被当作任一玩家的输入。

游戏自身在输入模式变化时可能重新注册鼠标。[RawRegistrationGuard](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/raw_registration_guard.hpp) 只拦截游戏 EXE 的 RegisterRawInputDevices IAT 项，在接管期间暂存受支持的原生注册意图，恢复时应用最后意图。恢复过程会比对当前所有者，避免覆盖其他模块的注册。

### 5. 输入队列和帧时序

[InputQueue / Session](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/input_core.hpp) 维护两套独立状态：

- 物理扫描码、左右修饰键、引用计数，用于去重和准确释放。
- 有界事件队列；溢出或异常数据触发停止。
- 鼠标 X/Y 相邻样本合并，保留采样数与按键顺序，Y 轴按游戏约定处理。
- 同一键的按下与松开不会在同一消费帧抵消；滚轮保留数字脉冲与轴值。
- generation 使旧会话事件失效；每角色每引擎帧只消费一次。

[宿主](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/runtime_module.cpp) 修改输入组件的 Tick 虚表槽：目标角色原始 Tick 前调用原生 Key / Axis 更新函数，原始 Tick 恰好执行一次，然后做清理确认。其他组件照常走原 Tick。

启动前要求两位角色在至少两个完整引擎帧中稳定出现、窗口和 Tick 同线程、游戏在前台、非暂停、四设备在线、全部按键释放、消息队列无旧输入、原生动作和滤波残余为中立。

### 6. 原生对象、FKey 与输入类型

[NativeAdapter](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/native_adapter.cpp) 为目标组件构造游戏自身的 24 字节 FKey，处理引用计数和参数所有权。按下时缓存对应 FKey，松开时使用相同键身份；不把原生函数的“未绑定”返回值误判为投递故障。

两位角色的输入类型在接管期间设置为 Keyboard，并保留原始 Tick 的同步机制。停止后恢复保存的 current 与倒计时，不把旧 synchronized 确认字节强行写回，避免抑制必要的类型恢复同步。

[ObjectRegistry](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/object_registry.hpp) 以 address、对象索引、serial 验证 UObject 身份；[HostTopology](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/src/host_topology.hpp) 核对 World → GameInstance → Lobby → 玩家／身份／输入组件和视口关联。

这里的“租约”是校验记录，不是阻止 GC 的强引用。组件真正退休时可跳过对旧地址的复位；Unknown 不是销毁证明，会保留待清理状态。真实 GC、换章、重生等组合仍需专项实测。

### 7. 停止、暂停和撤销为什么分开

~~~text
0 未附加 → 1 观察／已停止 → 2 等待开始 → 3 运行
                                  停止／失焦／故障 ↓
                                   4 清理 → 1
                                 结束会话 ↓
                                      5
异常可能进入 6；仍需保留清理能力
~~~

停止首先断开队列投递。窗口线程约 50ms 的服务可先恢复系统输入，即使暂停时组件没有 Tick；原生 Reset 与动作历史确认仍等原始 Tick 恢复。连续两个不同帧中立后再恢复类型，避免粘键。

结束会话还会撤销窗口 Hook、Tick 槽和注册拦截。已发布的机器码跳板带调用计数和 Windows unwind 信息；撤销后晚到的缓存调用转向原函数。宿主 DLL 和已发布跳板保留至游戏退出，所以“结束会话”不等于 DLL 被卸载，同一游戏进程结束后需重启再安装。

F8、Esc、Tab、Win、反引号及失焦等会先停止当前接管。2026-10-17 后，死亡／重生／特殊 UI 等同一 Lobby 身份下的瞬态门禁停机，以及切回游戏前台，都可在完整安全检查通过后自动恢复；F8/Esc 和显式停止需按 F9 或点击“开始／继续”，输入硬故障拒绝 F9。新版需实机验证。

### 8. GUI 与打包

[GUI 代码](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/MainForm.cs) 使用 C# 5 / WinForms / .NET Framework，编译为 x64 EXE。内嵌 sf_runtime.dll、sf_control.exe、sf_input_probe.exe，首次解包至 runtime/gui-资源版本，核对哈希后使用。

主流程提供活动识别设备、Steam app 2001120 启动、连接、加入、准备、开始／继续、停止、结束、手动刷新和日志。普通游玩不限时，可选计时测试。点击加入／准备／开始时尝试切前台，轮询不抢焦点。

GUI 用串行异步操作避免重叠控制，以数字 state 为主要状态，原始 detail 保留诊断。会话按 PID 与进程开始时间保存：配置改变、结果未知或记录损坏时禁止激活，保留清理能力。日志写入失败不会挡住停止；辅助进程超时会被终止，但游戏内已提交调用仍可能存在，因此不盲目重试。

## 五、代码目录与阅读顺序

截至本次盘点：src 25 个文件，tests 13 个 C++ 测试文件，gui 5 个 C# 文件，tools 40 个 Python 脚本及 1 个 PowerShell 启动器。合计约 8,000 行相关代码，含研究与测试脚本；不是最终运行时代码规模。

~~~text
split_fiction_dual_kbm_feasibility/
├─ Start-Dual-KBM.cmd                 日常 GUI 入口
├─ Start-Live-Test.cmd                交互式测试向导入口
├─ dist/SplitFictionDualKbm.exe        发布给使用者的单 EXE
├─ gui/                              C# 界面、进程控制、设备选择、GUI 测试
├─ src/                              C++ 原生输入、宿主、控制器、设备探针
├─ generated/retail_profile.hpp       当前精确游戏版本的 RVA／签名档案
├─ tests/                            C++ 队列、宿主、窗口、菜单等回归
├─ tools/                            构建、研究、回放、验证和命令行工具
├─ config/                           本机设备 JSON 与二进制绑定
├─ runtime/gui-*/                     GUI 解包的工具和会话记录
├─ patches/independent_2d_aim/         未编译、未部署的二维瞄准候选补丁
├─ docs/                             技术与使用文档；部分是历史记录
├─ reports/                          JSON 证据、反汇编、预览、审查前快照
├─ logs/                             实机事件与人工验收结果
├─ build/                            编译中间文件、原生 EXE/DLL、离线测试副本
└─ requirements.txt                  Capstone、Unicorn 版本锁定
~~~

| 建议顺序 | 文件／模块 | 重点 |
|---|---|---|
| 1 | gui/MainForm.cs、Core.cs、Native.cs、Devices.cs | 用户流程、命令和状态、进程身份、设备识别 |
| 2 | src/runtime_api.h、runtime_control.cpp | 控制协议与跨进程调用 |
| 3 | src/runtime_module.cpp | 连接、菜单服务、Tick、启动和清理总调度 |
| 4 | src/input_core.hpp、native_adapter.cpp | 两套队列、帧边沿、FKey、原生 Key/Axis、类型恢复 |
| 5 | src/host_topology.hpp、object_registry.hpp | 找到谁、何时可输入、对象是否仍有效 |
| 6 | src/dual_capture.hpp、raw_registration_guard.hpp、tick_gate.cpp | Win32 捕获、注册所有权与 Hook 生命周期 |
| 7 | src/menu_native.hpp、menu_workflow.hpp、menu_hook.hpp | 无手柄身份与菜单状态机 |
| 8 | tests/、gui/Tests.cs | 实现保证及故障回归 |
| 9 | tools/compare_pipeline.py、replay_*.py、reports/ | 技术选择的离线证据和限制 |

src/adapter_api.h 与 adapter_exports.cpp 组成早期可独立加载的 sf_adapter.dll，要求外部宿主提供回调。当前 GUI 使用的是整合后的 sf_runtime.dll，不同时加载两个适配器。

tools 的职责分组：

- audit_*、locate_*、profile_*、explore_*、inspect_rva.py：静态分析与候选定位。
- replay_*、compare_pipeline.py：有限原生指令回放与链路对照。
- generate_adapter_profile.py：检查 EXE 后生成编译档案。
- build_native.py、build_gui.py：构建和针对性回归。
- live_test_wizard.py：中文实测向导及人工结果。
- validate_live.py、write_bindings.py：低层命令与设备包工具。
- verify_reports.py：文件哈希、报告一致性与本地文档链接检查。

## 六、构建与验证现状

| 验证层 | 当前结果 | 覆盖范围 |
|---|---|---|
| 原生 C++ 回归 | 489 项 | 队列、适配、对象表、窗口接管、Hook、宿主、菜单、识别、特殊场景与回前台自动恢复、无 Tick 失焦记录、身份变化拒绝、恢复期间菜单互斥、F8 取消、硬故障拒绝 F9 及 F9 按下／松开隔离；含真实 Win32 测试窗口 |
| GUI 回归 | 99 项 | 状态解析、自动恢复提示、会话恢复、故障注入、超时、计时、并发与解包 |
| 视口／直调对照 | 37 组、210 项 | Unicorn 中的输入处理与 Tick 发布；对象、映射等环境是合成的 |
| 控制器／向导 | 19 项／见最新 wizard_checks.json | 帮助、拒绝路径、设备格式及工具流程 |
| 菜单回放 | 19 项 | 有限原生身份／成员操作；DevTCP 与桩边界见原报告 |
| 人工实测 | 6 通过、1 失败、1 未测 | 18:07 用户已填写的普通玩法 |
| GUI 日志实测 | 主流程成功 | 20:27 的连接、加入、准备、3 次开始、结束回读 |
| 文件与报告校验 | 本轮重新执行 | 哈希和报告一致性，不是新增玩法测试 |

这些数量来自不同层次，不能相加后称作“几百个关卡都通过”。

原生构建使用 MSVC C++17、x64、/W4 /WX、静态 CRT；GUI 使用系统 Framework csc，并开启警告视为错误。研究用 Python 3、Capstone 5.0.7、Unicorn 2.1.4；GUI 使用者不需要 Python。

当前统一入口为 Build.cmd all，环境要求及 check／verify 用法见 BUILD.md。以下是仍保留的历史下层脚本调用方式；不包含统一流程的暂存隔离与完整打包校验：

~~~powershell
.\.venv\Scripts\python.exe tools\build_native.py
.\.venv\Scripts\python.exe tools\build_gui.py
~~~

build_native.py 会重新生成地址档案并重编原生文件。只有变更原生源码或版本适配时才需要执行；打包 GUI 可使用已通过实测且哈希匹配的原生二进制。本次整理没有重建这些二进制。

本目录目前没有独立 .git 仓库，.gitignore 只覆盖早期开发产物；发布归档、版本号、自动化回归和目录清理策略尚未形成。一个字面名称为 %SystemDrive% 的目录含 Windows 缓存数据库，来源未核实，不属于产品组成部分，本次未删除。

## 七、待完善点与推荐顺序

[详细待完善清单](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_BACKLOG.md) 按证据、影响和验收条件列出了事项。优先做三件事：

1. 为已能运行的 GUI 补人工验收：拔插、暂停、窗口切换、重生／换章、退出、重新连接及长时间运行。
2. 补实机诊断：GUI 构建身份、真实运行模式、前台窗口候选及停止原因；改善结束时不必要的切前台错误，并评估轮询开销。
3. 先验证会启用二维约束瞄准的具体玩法；普通右键瞄准沿用现有按键／鼠标轴投递，不因此要求专门补丁。只有确认共享光标或能力互斥影响两位玩家时，再评估专项适配、脚本加载／编译和会话开关，详见待完善清单 B1。

自动恢复已实现但仍需死亡／Boss 与前后台实机验收；角色互换、其他游戏版本与设备种类随后按使用需求推进。当前需要的是扩大明确的支持范围与完成验收，而不是再次从零证明两套键鼠能否进入游戏。
