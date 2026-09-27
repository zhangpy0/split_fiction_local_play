# 第二轮开发与 Code Review

> 历史阶段文档：下文保留当时的结论与测试边界。当前原生普通玩法已有人工通过证据，GUI 主流程已有运行回读；最新状态与剩余工作见 [项目总览](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)。

**后续更新：已新增纯双键鼠原生菜单命令、完整流程测试与实测工具，见 [实机验证说明](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_VALIDATION.md)。下文保留第二轮历史结果。**

日期：2026-09-27。范围：补齐游戏内宿主、Tick、窗口 Raw Input、显式控制器；实现后进行代码审查并修复。所有源文件、补丁和二进制均在本研究目录。未启动游戏、未连接游戏进程、未注入或部署到游戏安装目录。

## 本轮交付

- **build/sf_runtime.dll**：宿主与原生输入适配器合并。安装阶段验证完整 EXE SHA256、原生入口签名与 Tick 原值；随后观察 Tick，通过组件→World→GI→Lobby 找到两名玩家和身份，获取 serial 租约。
- **build/sf_control.exe**：显式 install/start/stop/detach/status 控制器；无参数和 --help 只显示帮助。它不会启动游戏。此轮只运行了帮助和无效参数拒绝测试，未执行 --live。
- **src/dual_capture.hpp**：移植并接入 Raw Input 窗口接管、四设备路径绑定、NOLEGACY、注册所有权检查、旧注册／最后原生注册意图恢复、残留消息排空。
- **src/tick_gate.cpp**：可撤销 Tick 槽跳板，保持原函数每次调用一次，带 in-flight 计数、Windows unwind 表、撤销后缓存指针回退。跳板发布后保留至进程退出。
- **src/host_topology.hpp**：新游戏对象发现、serial 校验、完整两玩家帧观察、真实帧计数回绕、玩法／暂停／视口门禁、中立状态检查。
- **tools/write_bindings.py**：由四个显式设备路径生成设备包，顺序 keyboard0、mouse0、keyboard1、mouse1。

宿主保留 DLL 的一个引用直至进程退出，Detach 表示停止输入、撤销窗口接管和 Hook，不表示 DLL 从地址空间卸载。已经发布的跳板也不释放，避免晚到的缓存虚函数指针跳到无效地址。需要替换 DLL 版本时重启游戏。

## 新确认的版本差异

| 条件 | 当前 EXE 实现 |
|---|---|
| 组件缓存 World | component +0xE8 |
| World 的 GameInstance | world +0x1D8 |
| LobbyState / Network | lobby +0x50 / +0x51；Gameplay=4、Local=0 |
| 暂停查询 | GI +0x368 > 0 |
| 真实 FrameNumber | global RVA 0x0F52B0B8，32 位 |
| LocalPlayers | GI +0x38 |
| LocalPlayer→ViewportClient | +0x78 |
| ViewportConsole | viewport +0x40 |
| 视口 GameInstance | viewport +0x80，原生 viewport key 使用 interface+0x58 |
| 特殊 UI 状态 | GI +0x3BD 非零时拒绝开始 |
| 平滑残余速度 | component +0x338 / +0x33C；+0x340/+0x344 是配置，不应要求清零 |

帧号／暂停与视口字段由实际指令、反射字段偏移和枚举记录交叉核验。宿主中保守拒绝存在 UConsole 对象的场景；尚未验证它的完整状态机，不会把“对象存在”误当成“控制台关闭”。

## 宿主行为

Install 只安装观察用 Tick／注册跳板，不接管设备。Start 请求有效期 15 秒，等待两名玩家在至少两个完整引擎帧中出现、前台窗口／窗口线程与 Tick 线程一致、四设备存在、系统按键松开、消息队列空、原生组件中立，随后开始窗口接管和会话。

原生输入交付仅在目标组件原始 Tick 前运行。每个键每个消费帧最多一个边沿，鼠标相邻 X/Y 合并且不会被批次容量拆开。Stop、焦点丢失、设备移除、UI 保留键或场景门禁失败会停止。Esc/F8、Tab、Windows 键及反引号在原型接管期间用于停止，不作为菜单输入；停止完成后再按一次交给正常游戏路由。

游戏暂停后组件可能停止 Tick。窗口线程 50ms 定时服务可先撤销 Raw Input 接管，恢复正常窗口操作；它不伪造 Tick，也不在定时器中执行原生 Reset。原生动作历史与类型清理待组件 Tick 恢复后继续，状态保持 cleaning。若对象真正被替换，按对象表证据退休；Unknown 保留待清理状态。

类型恢复只恢复 current 与计时，不覆盖引擎当前 synchronized 确认值。原始 Tick 可以继续发出恢复旧类型的同步请求。原生回放已验证“请求是否产生”，实际反射 RPC、网络确认与 UI 提示仍需实机验证。

## Code Review 发现与修复

这是在实现后的人工代码审查与定向回归，不是独立外部审计。以下问题都已在本轮修复：

| 严重性 | 问题与后果 | 修复／验证 |
|---|---|---|
| 高 | 恢复两个类型字节会伪造旧类型已同步，抑制恢复 RPC | 仅恢复 current/计时；原始 Tick 回放对比正确请求 [2] 与故障请求 [] |
| 高 | 暂停后无组件 Tick，Stop 可能无法恢复窗口输入 | 窗口定时服务先恢复注册／子类过程；原生清理等待 Tick；真实隐藏窗口测试 |
| 高 | 身份 inactive／控制权变化被当成生命周期无效，阻止旧输入复位 | 输入许可移到 ready，life 只核验对象及关联；inactive identity 清理回归 |
| 高 | 活对象仍存在但已从当前玩家／视口列表移除，旧租约可能继续收输入 | 每次 gameplay 校验重新核对 World/GI、角色列表、成员和本地视口关联；活对象换表回归 |
| 高 | 已加载 DLL 与磁盘 DLL 不同，控制器计算的导出偏移可能错误 | 从目标内存解析实际导出表，拒绝越界／转发导出；与真实 GetProcAddress 对照 |
| 高 | 原生回调重入控制接口可能再次获取同一 mutex | 控制接口拒绝 inside_tick 重入；原始 Tick 在命令锁外执行 |
| 中 | 连续 Start 覆盖未处理 Stop；过期 Start 延迟接管 | 命令锁存，停止优先，15 秒有效期；命令顺序及到期测试 |
| 中 | 平滑配置误当速度，清理永远无法中立 | 改为检查 +338/+33C；非零配置仍可中立的回归 |
| 中 | 同一角色重复出现在两个 Lobby member 条目 | 双角色唯一性校验；数组乱序与错误成员测试 |
| 中 | Tick 异常残留 inside_tick，后续回调永久跳过 | RAII 重入标志；异常路径进入停止 |
| 中 | 进程退出时静态对象析构可能使用已关闭的游戏分配器 | 原生所有权显式在游戏线程释放，进程退出不运行这些原生析构 |
| 中 | 一帧 128 事件边界可能分开鼠标 X/Y | 成对容量判断；127 键边沿+XY 回归 |
| 中 | 两玩家数组容量被误限为 2，零售 TArray 的预留容量可能更大 | 允许有限预留容量但 Num 必须为 2；容量为 4 的对象发现回归 |
| 中 | 初始化未验证 EXE 前固定绑定；错误输入与编码不一致 | 验证后配置；设备包编码与 C++ 解析规则统一 |

最终 C++ 回归共 **218 项通过**；新增宿主地址档案 17 项、类型恢复原生回放 2 项、控制器离线检查 9 项通过。实际回归总数见 [构建报告](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_build.json)。源文件与二进制哈希由报告固定。

## 验证与限制

本轮执行了原生 C++ 编译（MSVC x64、/W4 /WX）、隐藏测试窗口的真实 Win32 子类化与 Raw Input 注册／恢复、真实跳板机器码执行和并发撤销、宿主 DLL 在测试进程中的加载／非法调用拒绝、对象发现的合成内存测试。

Unicorn 额外执行宿主 World/control getter 和恢复类型的原始 Tick；既有 C++ 队列→原生输入／Tick／查询回放再次通过。反射 RPC 本身是明确的测试边界，不冒充执行了网络同步。

**仍未完成／验证的产品门槛：**

1. **无手柄 P2 身份、登录／Engagement 与菜单加入闭环仍未实现。** 当前宿主要求两个已经有效的本地身份。
2. 游戏内宿主、实际四设备接管、自动对象发现、GC 并发、Tick 与能力消费先后顺序、视口门禁必须实测。此轮没有连接游戏。
3. 二维独立瞄准补丁仍默认关闭、未部署、未通过游戏脚本编译。新宿主尚未自动切换该 CVar；不能宣称二维双鼠标已完成。
4. 显式控制器的跨进程调用只完成编译和协议／导出解析检查，尚未在真实游戏进程运行。
5. cleanup 遇到 Unknown 对象或没有恢复的 Tick 会保留状态；不会强制写旧指针。状态 5 才代表 Hook／窗口恢复完成；宿主仍驻留。
6. 存在 UConsole 对象的构建、窗口线程与 Tick 不同的环境会拒绝开始，后续需根据实机证据扩展。

因此本轮补齐了可构建的宿主与控制路径，并修复 review 发现的问题；完整双键鼠成品仍取决于身份／菜单与实机验证。

## 使用方式

先按 [开发记录](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/DEVELOPMENT.md) 准备 Python 和 MSVC，在 PowerShell 构建：

~~~powershell
.\.venv\Scripts\python.exe tools\build_native.py
.\build\sf_control.exe --help
.\build\sf_input_probe.exe --list
~~~

设备 JSON 格式为四个字符串键：keyboard0、mouse0、keyboard1、mouse1。路径来自设备探针的实际枚举，不预设本机设备归属。在 Git Bash 生成：

~~~bash
./.venv/Scripts/python.exe tools/write_bindings.py config/devices.json --out config/devices.bin
~~~

进入实机验证时，控制器用法如下（PID、路径均需要替换；本轮没有执行）：

~~~powershell
.\build\sf_control.exe --live PID ABSOLUTE_DLL install ABSOLUTE_BINDINGS
.\build\sf_control.exe --live PID ABSOLUTE_DLL status
.\build\sf_control.exe --live PID ABSOLUTE_DLL start
.\build\sf_control.exe --live PID ABSOLUTE_DLL stop
.\build\sf_control.exe --live PID ABSOLUTE_DLL detach
~~~

控制器不启动游戏，也不自动加入 P2。Start 后需在 15 秒内返回游戏前台并松开按键。对超时远程调用，控制器保留参数内存，因为远程线程可能仍使用它；先读状态，不盲目重复安装。

## 复用出处

tick_gate、raw_registration_guard、dual_capture、device_bindings 以及窗口测试由用户提供的 it_takes_two_local_play（3530d02399cb72945230819733535b378e13d3b5）移植并修改。构建只引用新目录的文件；原项目未改动。
