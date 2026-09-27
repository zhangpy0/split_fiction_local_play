# 双键鼠原型开发进展

> 历史阶段文档：下文保留当时的结论与测试边界。当前原生普通玩法已有人工通过证据，GUI 主流程已有运行回读；最新状态与剩余工作见 [项目总览](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)。

> 本文为 2026-09-26 的第一轮记录。宿主／Tick／窗口接入及类型恢复策略已在下一轮更新，见[第二轮开发与审查](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/DEVELOPMENT_REVIEW.md)。

日期：2026-09-26。**已从可行性分析推进到可编译的 C++ 核心、原生适配 DLL、独立设备探针和二维瞄准补丁。完整的游戏内双键鼠接入尚未完成。**

开发与输出均在 D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility。没有启动游戏、打开游戏进程、注入 DLL、部署脚本或更改游戏安装文件。新 DLL 只在独立测试进程中加载过。

## 本轮实现

| 文件 | 实现及边界 |
|---|---|
| src/input_core.hpp | 双玩家线程安全队列、物理键去重、左右修饰键、扫描码释放配对、鼠标五键、相对 X/Y、滚轮；按键边沿跨消费帧交付 |
| src/native_adapter.cpp | 当前版本 VK/字符→FKey、鼠标 EKeys、原生键/轴/Reset；类型保存与恢复；每次交付检查线程、对象与场景门禁 |
| src/object_registry.hpp | 对象索引、serial、反向指针、原生拒绝标志检查；支持获取尚未分配的 serial；真实 GC 并发仍待验证 |
| src/adapter_api.h、src/adapter_exports.cpp | 版本化 C ABI，生成 sf_adapter.dll；宿主提供真实线程、场景、内存访问和对象租约 |
| src/input_probe.cpp | 独立 Raw Input 设备枚举和双设备分流测试，不连接游戏 |
| patches/independent_2d_aim/review.diff | 默认关闭的二维独立鼠标补丁，尚未通过游戏脚本编译器 |

高回报率鼠标按相邻 X/Y 包成对合并，保留两轴 sample count，包括零位移采样。不跨键盘／滚轮事件重排。队列满、设备移除、原生交付失败会进入停止流程。绝对定位设备和横向滚轮暂不支持。

按下时取得的 FKey 会持有到松开或复位；松开不重新查询键盘布局，避免布局变化造成“按下 A、松开 B”。传给两个原生 updater 的临时 FKey 都转移一个拥有的引用，原生函数负责消费；不能在返回后再析构同一引用。按键未绑定时的 false 返回值不等于适配器故障。

停止流程：停止接受新交付 → 对有效组件执行原生 Reset → 等待两个不同的原生帧观察到中立状态 → 恢复进入会话前的类型字节和同步计时。读取失败或 GC 标志拒绝是 Unknown，保留待清理状态；只有对象表证实输入组件已替换，才允许跳过该旧组件的恢复。宿主必须确保原始 Tick 确实运行、frame 参数来自真实引擎帧计数，并验证能力消费时序。

## 原生定位新增证据

全部地址为当前哈希 EXE 的 RVA：

| 项目 | RVA / 布局 | 证据 |
|---|---|---|
| FInputKeyManager 已初始化单例 | global 0x0F966D10；getter 0x02E914D0 | getter 读取全局，平台按下／松开调用 getter |
| GetKeyFromCodes | 0x02E91FB0 | RCX manager，RDX out FKey，R8D VK，R9D character；先查 VK map，再查 manager+0x50 character map |
| FKey 赋值 | 0x02E8FA10 | 增加新引用并释放目标旧引用；目标需要零初始化或有效拥有状态 |
| FKey Details | 0x02E90E60 | 已有 Details 快路径与原生全局注册表延迟查询均已回放 |
| FKey 析构 | 0x02E6A620 | 引用计数及最终 strong/weak 虚函数分派已回放 |
| UObject chunks / count | 0x0F628850 / 0x0F628864 | 0x10000 项一块，每项 24 字节，serial +0x10 |
| UObject serial 分配 | 0x02E310B0 | EDX index；原子 xadd 与 cmpxchg；必须先校验索引，非法索引会解引用空指针 |
| 对象拒绝标志 | global 0x0F52CA60 OR 0x00200000 | 来自原生 weak 解析指令，不能套用旧项目的固定 mask |

鼠标按钮、MouseX/Y、WheelAxis、ScrollUp/Down 常量由原生 EKeys 注册代码中的 RIP 相对引用生成，详见 [精确构建档案](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/adapter_profile.json)。生成器先检查完整 EXE SHA-256。DLL 的运行时检查包含 PE 元数据、原生入口签名和未改写的 Tick 槽；宿主仍负责实际文件哈希和模块来源验证。

类型策略与旧项目的差异：本轮将 +0x120 设为 Keyboard(1)，保留 +0x121 与 +0x124，让原始 Tick 继续处理类型同步。原生 setter 0x0B181180 同时写两个类型字节，直接用它无法恢复原先不同的 current/synchronized 值。会话结束按保存的原值分别恢复。**实际反射 RPC、界面提示和游戏内同步未实测**，可能仍需调整策略；本轮没有把 P2 身份改成 device 0，没有创建第二身份。

## 验证结果

| 验证 | 结果 | 实际范围 |
|---|---:|---|
| 既有 R/D 对照 | 37 组、210 检查通过 | 合成组件、身份、绑定与配置下执行原生视口、组件、Tick、查询 |
| 原生键管理器与 FKey | 23 检查通过 | VK 优先、字符回退、碰撞、无效键、延迟 Details、引用和析构；实际键表初始化与动态 Unicode 注册未覆盖 |
| C++ 输入队列与会话 | 40 检查通过 | 短点击、重复、两玩家、扫描码配对、滚轮、零位移、高回报率合并、停止／恢复／故障、并发生产者 |
| C++ 原生适配器 | 33 检查通过 | 合成地址空间与原生调用替身；入口签名、目标隔离、引用转移、布局变化、类型、错误拒绝 |
| C++ 对象表校验 | 12 检查通过 | 跨块索引、serial 变化、指针替换、拒绝标志、未知内存、线程门禁 |
| DLL 加载／ABI | 12 检查通过 | 独立测试进程 LoadLibrary、导出接口和无效参数拒绝 |
| C++ 队列→真实原生指令 | 7 检查通过 | 编译程序生成事件序列，在 Unicorn 中执行组件 updater、原始 Tick、动作／向量查询；41,400 条原生指令 |
| 原生 serial 分配 | 4 检查通过 | 合成跨块对象表上的已有 serial、原子分配与重复获取；65 条指令 |
| 二维补丁结构 | 6 检查通过 | 固定源版本、默认关闭、独立输入与反投影保留、花括号；不等于 .as 编译通过 |

构建使用 MSVC 14.50.35717、x64、C++17、静态 CRT、/W4 /WX。构建报告包含源码和二进制哈希：[native_build.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_build.json)。最终一致性由 verify_reports.py 检查。

独立探针的 --list 已在本机运行，Windows 报告 2 个鼠标接口、5 个键盘接口。复合 HID 会暴露多个接口，这不是已经识别出两套实体设备的结论。尚未做实际双设备 --watch 操作。

## 立即可用的离线命令

在本目录运行 Windows 构建（要求 MSVC x64 Build Tools、Python 3.12 及 requirements.txt）：

~~~powershell
.\.venv\Scripts\python.exe tools\build_native.py
.\build\sf_input_probe.exe --list
~~~

解释器路径可替换为已有环境。本次只借用了已有 Python 解释器，没有引用旧项目的编译源文件。

设备交互测试仍不需要游戏；根据 --list 选择两个不同键盘和两个不同鼠标接口：

~~~powershell
.\build\sf_input_probe.exe --watch K0 K1 M0 M1 30
~~~

K0/K1/M0/M1 是需要替换的数字索引。程序收集所选四个接口 30 秒，只报告事件计数，不保存键入内容；该模式在独立进程注册 Raw Input，退出时撤销注册。可测试按下／松开、快速点击和鼠标移动。与实际游戏帧／焦点／注册所有权的测试是不同环节。

在 Git Bash 运行额外隔离回放与完整报告校验：

~~~bash
./.venv/Scripts/python.exe tools/replay_keys.py
./.venv/Scripts/python.exe tools/replay_schedule.py
./.venv/Scripts/python.exe tools/replay_weak.py
./.venv/Scripts/python.exe tools/verify_reports.py
~~~

## DLL 接入契约与尚未完成部分

sf_adapter.dll 是供游戏内宿主使用的适配库，**不能仅复制进游戏目录便获得双键鼠**。它没有注入器、自动 Tick Hook 或游戏窗口 Raw Input 截获功能，也没有启动线程或 DllMain 副作用。

宿主需要按顺序完成：

1. 验证 EXE 哈希、已加载模块、GC 安全时点、真实游戏线程；找到 World→GI→Lobby→两玩家→组件／身份，核验类、控制权和本地玩法状态。
2. 用对象表和 native serial 获取稳定租约，提供 SFHost.lifetime/read/write/neutral 等回调；只有“组件真正退休”可以返回 Retired。提供的 ObjectRegistry/TopologyLease 是实现基础，尚未与真实宿主串接。
3. 安装可撤销的 Tick Hook，在每个原始组件 Tick 前后调用 SF_BeforeTick/SF_AfterTick；确认能力读取时序。真实帧计数、Hook in-flight 保护、卸载静默期仍需实现。
4. 游戏窗口的设备绑定、焦点、NOLEGACY 所有权／原注册恢复、消费与菜单隔离仍需接入。独立探针没有承担这些职责。
5. 只有有效会话才启用二维补丁的 Haze.DualKBM.Independent2DAim；退出先停止输入并完成清理，之后关闭补丁。脚本是否从 .as 重编译、缓存绕过和二维玩法表现待游戏验证。
6. **无手柄 P2 身份与菜单加入闭环仍未实现**。本适配器要求两个现存有效身份，不能用键盘类型字节代替身份／登录／Engagement。

C ABI 句柄只接受库自身返回的有效值。所有生命周期／Tick／状态操作在游戏线程；设备生产 API 可在生产线程调用。销毁前必须停止生产、排空回调、使状态回到 Idle；不得在 Stopping 或 Unknown 状态强制卸载。回调不能抛异常、重入会话或同时替换拓扑。

因此当前完成的是可测试的开发基础与限定原型，不宣称《双影奇境》双键鼠已经可玩。
