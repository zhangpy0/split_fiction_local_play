# 《双影奇境》双键鼠移植可行性分析

> 历史阶段文档：下文保留当时的结论与测试边界。当前原生普通玩法已有人工通过证据，GUI 主流程已有运行回读；最新状态与剩余工作见 [项目总览](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)。

> 后续进展：已完成限定配置的离线输入链与原生读取对照，37 组、210 项检查通过。本文为前期分析/计划，最新覆盖范围及修正见 [离线执行结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/OFFLINE_RESULTS.md)。

分析日期：2026-09-26。研究对象为本机安装版本；结论以文件哈希限定。当前阶段为可行性研究，尚未形成可运行的双键鼠适配器。

## 1. 结论与适用范围

**原方案的总体架构可以复用，原生适配层必须重新实现；普通玩法的双键鼠原型有较强技术依据，但无手柄加入第二名玩家、二维双鼠标瞄准和全流程稳定性仍有明确验证门槛。**

本次从安装包中找到了可读 AngelScript、绑定缓存、真实输入函数及组件结构，并在隔离模拟器中执行了当前 EXE 的部分原生指令。57 项检查通过，证明合成的两份输入组件能够分别保存轴累计、采样数、修饰键状态和键鼠类型。它没有证明完整游戏已能运行双键鼠。

| 目标 | 当前判断 | 依据与剩余条件 |
|---|---|---|
| 复用 Windows 物理键鼠识别、分流、队列框架 | 可复用设计和通用代码 | Raw Input 仍存在；窗口绑定、注册竞争和恢复需重新接入 |
| 在已有两名本地角色的普通场景中分流输入 | 值得进入受限原型阶段 | 每角色输入组件和原生键/轴入口已定位；发布链和实机对象仍需验证 |
| 两套真实键鼠、没有实体手柄也能从菜单加入 P2 | 尚未闭环 | 第二身份的设备关联、登录、档案加载和 Engagement 必须成立 |
| 二维瞄准时两名玩家各用一只鼠标 | 原样移植存在明确冲突 | 现有脚本互斥鼠标瞄准，并有共享系统光标路径 |
| 直接运行旧 DLL／只替换几个 RVA | 不可行 | 设备语义、结构偏移、控制流、异常展开信息均已变化 |
| 所有关卡、重生、换章和设备断连都稳定 | 当前不能确认 | 缺少完整发布、生命周期、特殊能力和实机验证 |

建议将目标拆为三个交付：**游戏内原生输入分流、菜单身份接入、特殊玩法的双鼠标兼容**。只完成第一项不能声称整套方案已经移植。

## 2. 已完成的研究及证据强度

工作目录：[split_fiction_dual_kbm_feasibility](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/README.md)。原工程和游戏目录均作为只读资料。

本次读取安装文件、解析 PE 和绑定缓存、反汇编目标代码，使用 Unicorn 执行有边界的原生指令回放。没有启动游戏、打开游戏进程、注入 DLL、部署脚本或修改游戏文件。没有生成可供加载的补丁。

- **源码事实**：直接来自当前安装目录的 .as 文件，例如加入条件和二维鼠标互斥。
- **静态原生证据**：由构造函数、虚表、调用链、反汇编和 PE 异常表相互印证；函数语义名为研究标注，未使用完整 PDB。
- **隔离执行证据**：真实 EXE 指令在合成对象和内存中运行；不包含真实 World、设备或操作系统消息。
- **待验证假设**：无手柄 P2 身份创建、运行时脚本编译、真实 Tick 顺序、完整输入发布和全关卡兼容。

不能把字符串出现当成接口已经可调用，也不能把一个 PE .pdata 片段当成完整函数。探索性数字命名反汇编保留在 reports/disasm；最终判断优先引用具名档案与源码证据。

## 3. 原《双人成行》项目的技术原理

参考源码基线为提交 3530d02399cb72945230819733535b378e13d3b5。原项目 README 记录了移动、跳跃、镜头、菜单加入和部分恢复场景的实测结果；本次没有重新实测旧项目。

### 3.1 为什么必须从物理设备开始分流

Windows 普通键盘和鼠标消息会把多台设备汇合到一个桌面输入流。只对游戏窗口发送按键，通常无法判断按键来自第一把还是第二把键盘。原方案通过 Raw Input 的设备句柄和设备路径，绑定 P1 键盘／鼠标与 P2 键盘／鼠标四个来源。

[dual_capture.hpp](D:/AI/codex_workspace/it_takes_two_local_play/src/dual_capture.hpp:1) 负责设备枚举、窗口消息接入、读取 WM_INPUT、按设备分配事件，以及失焦、设备移除和窗口销毁时停止。它还抑制会产生重复输入的普通消息，并保存、核对、恢复 Raw Input 注册。游戏自身可能重新注册鼠标，所以还有 RegisterRawInputDevices 的 IAT 防护。

这层处理的是 Windows 输入来源，不依赖 Cody／May 的玩法逻辑，因此是最有复用价值的部分。但新游戏窗口、IAT 位置和实际注册行为需要重新核验。

### 3.2 分玩家队列与逐帧交付

[dual_queue.hpp](D:/AI/codex_workspace/it_takes_two_local_play/src/dual_queue.hpp:1) 保存每位玩家的键鼠事件与状态；[frame_delivery.hpp](D:/AI/codex_workspace/it_takes_two_local_play/src/frame_delivery.hpp:1) 展示了交付约束：输入带代次，旧世界或失焦前的事件不能在恢复后重新生效，同一个键的按下与松开不能被随意压进一次游戏采样。

例如一次很快的按下／松开，若在原生输入 Tick 之前直接写成“按下然后立刻松开”，最终可能只留下松开状态，能力系统看不到按下边沿。因此要保留事件顺序和帧边界；发生部分交付失败时需要原生复位，单看输入函数返回 true 并不足以证明动作已消费。

鼠标也不应简单转换成手柄摇杆：原生 MouseX／MouseY 的相对位移、采样数、灵敏度和滤波语义，与摇杆的持续方向值不同。复用原生 FKey 和组件处理链，目的是保留游戏原有键鼠行为。

### 3.3 私有视口函数副本和同步路由上下文

[viewport_clone.cpp](D:/AI/codex_workspace/it_takes_two_local_play/src/viewport_clone.cpp:1) 复制精确版本的键／轴函数，修正 RIP 相对引用、相对跳转和异常展开表，并把角色选择、输入类型与下层转发位置改接到桥接函数。

[viewport_bridge.cpp](D:/AI/codex_workspace/it_takes_two_local_play/src/viewport_bridge.cpp:8) 为一次同步调用设置线程局部的 Lease：它包含当前目标角色、组件、视口、身份和线程条件。函数副本仍执行游戏原生输入处理，但查找玩家时使用这次调用的目标，不再依赖一个全局键盘归属。

实际双键鼠会话中，两名玩家都使用 gameplay-only 路径。它避开控制台和全局菜单前置逻辑，并抑制不适合重复触发的下层转发。这是改变输入路由，再复用引擎处理；移动、跳跃和相机能力仍由游戏执行。

### 3.4 原生 FKey 和输入类型是两个独立问题

FKey 不是一个 Windows 虚拟键整数：旧工程需要把键盘／鼠标事件转换成原生 FKey，并正确处理其中共享对象的生命周期。

同时，目标玩家的 ControllerType 会影响提示图标、鼠标瞄准能力、镜头参数等。把一份输入送到 P2，并不自动使 P2 使用键鼠语义。旧工程因此要保存／设置／恢复类型及身份状态，而不能只“把 WASD 发过去”。

### 3.5 游戏线程与对象生命周期

[runtime_module.cpp](D:/AI/codex_workspace/it_takes_two_local_play/src/runtime_module.cpp:158) 在原生输入组件 Tick 附近执行队列交付，并继续调用游戏自己的 Tick。UI 线程或外部控制器只提交命令，不直接在任意时刻操作游戏组件。

[runtime_topology.cpp](D:/AI/codex_workspace/it_takes_two_local_play/src/runtime_topology.cpp:1) 检查角色、组件、身份、世界以及对象序号。换章、重生、菜单切换会销毁并重建对象，仅保存一个裸地址容易访问失效对象。代次与弱对象标识的设计可以复用，具体 UObject 布局和解析入口必须重做。

[runtime_alloc.cpp](D:/AI/codex_workspace/it_takes_two_local_play/src/runtime_alloc.cpp:38) 的 TickGate 还处理退出时的并发调用与恢复：先关闭入口、等待在途调用，再恢复原始槽位。生命周期设计比“能 Hook 成功”更关键。

### 3.6 菜单走语义事务

菜单加入与选角不是对角色输入组件塞事件就能完成。旧工程用 AngelScript 菜单辅助执行游戏已有语义操作，再通过带会话标识、序号和令牌的 offer → prepared → commit → result 协议返回结果。

这能区分“发送了命令”和“游戏确认加入成功”。事务思想、去重、超时和恢复框架可复用；旧菜单类、角色名、回执格式和保存接口不能直接套用。

### 3.7 原方案的数据流

~~~mermaid
flowchart LR
    A[两套物理键鼠] --> B[Raw Input 与设备绑定]
    B --> C[P1/P2 独立队列]
    C --> D[游戏线程逐帧交付]
    D --> E[FKey 转换与目标 Lease]
    E --> F[游戏原生输入适配]
    F --> G[P1 输入组件]
    F --> H[P2 输入组件]
    G --> I[原生 Tick 发布轴和动作]
    H --> I
    I --> J[移动、相机与玩法能力]
    K[管理器] --> L[菜单语义事务]
    L --> M[加入、档案、选角与就绪]
    M -.身份与角色拓扑.-> D
~~~

## 4. 新游戏提供了哪些有利条件

### 4.1 保留了可研究的脚本与原生输入分层

安装目录共扫描到 15,942 个文件，其中 15,812 个 .as 文件；另有 Binds.Cache、Binds.Cache.Headers、PrecompiledScript.Cache，以及 pak／utoc／ucas 资源。无需先解包全部关卡资产，就能检查菜单和主要输入消费方式。

[PlayerCharacter.as](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/Core/Players/PlayerCharacter.as:1>) 仍从 AHazePlayerCharacter 派生，并包含 UHazeInputComponent。移动、镜头、瞄准能力继续消费原生属性和动作。

### 4.2 原生键／轴路径已找到

通过视口构造函数设置的输入接口虚表定位到：键入口 RVA 0x0B291010，轴入口 RVA 0x0B290C30。两者都会路由到角色输入组件。角色指针上 +0x428 取到输入组件，组件键更新为 0x0B180930，轴更新为 0x0B17EDA0。

组件候选 Tick 0x0B17E070 的函数体明确调用轴帧处理和动作帧处理，并包含类型同步、身份和复位分支；其虚表槽位为 0x0E635860。这为沿用“输入先入组件、由原生 Tick 发布”的设计提供了依据，但实际线程与帧次序仍需实机确认。

### 4.3 状态确实可以按组件独立保存

轴更新从组件内的映射查询 FKey，找到条目后执行：

~~~text
条目.axis_accumulator += delta
条目.sample_count     += samples
~~~

当前版本条目步长为 0x68，累计值位于条目 +0x4C，样本数位于 +0x50；映射位于组件 +0x1E8。不是所有输入都写进一个唯一的“全局鼠标状态”。

隔离测试给 P1 输入 +3.5、2 个采样，再输入 0、1 个采样；给 P2 输入 -7、1 个采样，再输入 +2、3 个采样。真实原函数最终得到 P1=(3.5,3)、P2=(-5,4)，互不覆盖。零增量仍增加样本数，说明适配器不能只传 delta 而忽略采样语义。

## 5. 必须重做的差异

| 项目 | 《双人成行》基线 | 本机《双影奇境》 | 工程影响 |
|---|---|---|---|
| 键盘逻辑设备 ID | -1 | 0 | 旧键盘编号不可沿用 |
| KeyEvent +0x0C | 旧桥接填零的 padding | 被读取的 InputDeviceId | 不能保留旧结构初始化方式 |
| 角色 → 输入组件 | +0x380 | +0x428 | 重新建立拓扑解析 |
| 角色枚举字段 | +0x2F8 | +0x3D0 | 重新核对 Mio／Zoe 和玩家绑定 |
| 组件类型／同步类型 | +0xD8／+0xD9 | +0x120／+0x121 | 旧写入会访问错误字段 |
| GameInstance → Lobby | +0x2E8 | +0x330 | 身份查询链变化 |
| 键函数大小 | 684 字节 | 1599 字节 | 旧切片与补丁位置失效 |
| 轴函数大小 | 510 字节 | 982 字节 | 新控制流需要单独重定位 |
| 视口异常处理 | 旧生成器支持的形态 | 根条目 flags=3，另有 CHAININFO | 旧生成器明确拒绝；需完整处理 handler 数据 |
| FKey | 24 字节 | 仍见 24 字节 | 仅尺寸相同不足以证明所有权 ABI 相同；新代码使用原子引用计数 |
| Haze → UE 下层转发 | 旧研究存在归零路径 | 已检查的新路径保留设备 ID | 不可照搬旧故障原因或补丁 |

以上 RVA 与偏移只对报告指纹对应的 EXE 有效。RVA 是模块内相对地址，实际运行地址需要加上当次模块基址。

### 5.1 三种身份不能混为一谈

**物理设备句柄、引擎 FInputDeviceId、游戏 UHazePlayerIdentity 是三个层次。**

Raw Input 能区分第二把键盘，不代表游戏会分配第二个本地身份。当前键盘设备 ID 为 0，身份的类型 getter 将 0 解释为 Keyboard；1 会进入手柄类型范围。把第二把键盘标成 1，即使路由有所变化，也可能让 P2 进入手柄瞄准和提示分支。

建议适配层把“事件来自哪个物理设备”“投递给哪个角色”“目标采用哪种输入语义”分别表达。不要让编号同时承担这些职责。

### 5.2 旧函数克隆生成器有确定的不兼容

[prepare_native.py](D:/AI/codex_workspace/it_takes_two_local_play/tools/prepare_native.py:24) 在 flags & 3 非零时抛出 Unsupported unwind handler/version。新视口键、轴的根 UNWIND_INFO 都带 flags=3，引用 handler 0x0CB860C8；其他片段通过 CHAININFO 链接回根条目。

该 handler 会读取 dispatcher 的 handler data，并调用校验辅助函数，形态与 GS 安全 cookie 处理相符，但本次没有把其元数据完整还原。克隆必须正确处理代码地址、handler RVA、handler-specific data 和展开基址，不能删除 flags 或仅复制旧表以求“先跑起来”。正常输入路径没崩溃也不能证明异常展开正确。

### 5.3 按键 updater 的额外寄存器保存不应夸大

0x0B180930 入口保存 R9B，初看像是新增有效参数。检查完整函数后，保存位置在真正使用前被按下／松开常量覆盖，没有发现它参与所检查范围的行为。隔离用不同 R9B 值验证了修饰键路径。

因此目前不能把它写成已确认的新语义参数或确定阻塞项；正式调用仍需独立确认 Windows x64 调用约定、FKey 传值／所有权、返回值和所有路径。

## 6. 两个最重要的功能门槛

### 6.1 无手柄 P2 的加入是独立课题

[LobbyPlayersWidget.as](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/GUI/MainMenu/Lobby/LobbyPlayersWidget.as:239>) 用事件的 InputDeviceId 获取在线身份和 Lobby 身份。加入要求本地大厅、人数小于 2、没有待处理加入，以及合适的控制器归属。

[ProceedPendingJoin](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/GUI/MainMenu/Lobby/LobbyPlayersWidget.as:372>) 继续检查登录、是否已经在大厅，以及档案是否加载；需要时通过回调完成，再调用 Menu_AddLocalIdentityToLobby。加入以后，[Tick](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/GUI/MainMenu/Lobby/LobbyPlayersWidget.as:474>) 会在宽限期结束后移除未处于 Engaged 的次要身份。

这意味着“成功调用一次 AddLocalIdentity”也不等于稳定加入。

原生 Online::GetLocalIdentityAssociatedWithInputDevice 已定位到 0x0B1E5BA0：经过 World／GameInstance 后，在在线子系统 +0x340 上转发到虚槽 +0x2F0。尚未证明一个不存在的设备 ID 能返回可用的独立身份；也尚未证明无需实体控制器即可维持该身份的 Engagement。

脚本缓存存在 FInputDeviceId，但本次没有找到公开构造字段或 AllocateNewInputDeviceId。对全部可读脚本的搜索也未发现 FInputDeviceId(...) 构造用法。**这只能说明目前没有找到，不能证明手写绑定或其他原生路径不存在。**

研发次序上，可先在正常加入了两名本地角色的场景验证输入分流，以分离问题；随后必须回到完全没有实体手柄的目标环境完成加入、选角和就绪验收。这种中间验证不应被算作最终无手柄方案完成。

### 6.2 二维瞄准存在明确的单鼠标假设

[AimingMouseInputCapability2D.as:36](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/Core/Aiming/Capabilities/AimingMouseInputCapability2D.as:36>) 在另一名玩家 bIsUsingMouseAiming 为真时返回 false。该文件还有每玩家 CursorUV、玩家视口反投影和原生 RightStickRaw 相对输入路径，说明独立软光标具备可以利用的结构，但默认并不允许两人一起启用这套能力。

同文件第 74 行只要 UseSystemCursor 或 UseSystemSensitivity 任一非零就读取系统光标。默认 [UseSystemSensitivity=1](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Script/Core/Aiming/PlayerAimingSettings.as:32>)，因此仅关闭“显示系统光标”还不够。

后续适配应在双键鼠会话内：

1. 让两名玩家能够独立激活鼠标瞄准能力。
2. 使用各自原生轴输入累计 CursorUV，处理玩家视口尺寸、灵敏度、反向与边界。
3. 为每人维护和绘制独立软光标，审查 CrosshairContainer 和全屏视角切换。
4. 结束会话时恢复相应配置与能力状态。

不能只删掉互斥判断，因为共享系统光标路径仍然存在；也不能只关闭两个 CVar，因为互斥判断仍会阻止第二位玩家。该问题的静态证据很明确，实际受影响的关卡集合及最终修复仍需验证。

## 7. 复用清单与技术路线

| 模块 | 建议 | 需要适配的边界 |
|---|---|---|
| device_bindings、Raw Input 解析、键鼠设备选择 UI | 沿用通用实现 | 窗口、设备热插拔、注册位置、不同键盘布局 |
| DualQueue、代次、键边沿、溢出和停止策略 | 沿用设计与通用代码 | 新引擎帧次序、鼠标采样和清理确认 |
| 游戏线程调度、命令通道、超时和日志 | 复用框架 | 新 Tick 候选和稳定状态定义 |
| 弱对象／拓扑验证 | 复用机制，重写解析 | UObject 序号、World、Lobby、角色和组件偏移 |
| FKey 管理器 | 重建新版本适配 | VK 到 FKey 的入口、Details 初始化和引用计数 |
| 私有键／轴克隆 | 重做 | 所有补丁点、重定位、GS／异常展开和下层分支 |
| 类型／身份同步与复位 | 重新实现并回放 | 新字段、身份方法、复位标志和恢复顺序 |
| 菜单事务和部署回滚 | 复用协议与事务框架 | 新菜单类、Mio／Zoe、异步流程、脚本缓存和回执格式 |
| 二维瞄准和独立光标 | 新增专项适配 | 原方案的通用原生桥无法自动消除脚本互斥 |

### 路线 A：重建私有视口副本

优点是较完整地保留新游戏的输入外围语义。成本是重新审计大幅扩张的控制流、广播列表、类型更新和 UE 下层调用，并实现新异常元数据的正确重定位。

如果选择此路，先完成精确版本代码切片、所有外部引用和异常展开的独立验证，再接入游戏。当前统计键／轴分别有 26／20 个外部分支或 RIP 相对引用记录；这不是总风险数，也不等于改完这些地址就能工作。

### 路线 B：直接调用目标角色的原生输入组件更新函数

优点是绕开视口的玩家身份选择和全局菜单前置逻辑，现有轴隔离回放已经为此提供局部证明；可避免为调用现有函数而复制其异常表。

代价是调用方必须补齐视口原本负责的上下文：目标有效性、拥有控制权、类型更新、身份复位条件、FKey 所有权和正确的 Tick 时机。组件键更新之后还会写内部待处理集合，最终由 Tick 发布，不能把它当作一个孤立的“设置某键状态”函数。

**建议优先把路线 B 作为受限 gameplay 原型候选；保留路线 A 作为对照。** 选择依据是新版本的异常处理复杂度和已验证的组件入口，而不是假设较短代码天然更安全。要用同一组事件比较新原生链与适配链的可见状态，证明没有遗漏必要行为后再确定正式路线。

### 其他方案的适用性

纯 AngelScript 通用注入：目前反射缓存只有输入读取、类型控制和 ResetPlayerInput 等接口，未找到通用 FKey 提交入口；脚本适合菜单和瞄准兼容，尚不足以单独支撑全部底层分流。

键鼠转虚拟手柄：可作为另一个产品方案，但摇杆镜头、死区、提示和鼠标瞄准会走手柄语义，不能用它来证明原生双键鼠移植成功。

Haze.SendAllInputToBothPlayers：其作用是把同一份输入广播给两名角色，不会区分两套物理设备。不能解决独立控制。

## 8. 菜单脚本和回执的移植注意点

EXE 中不仅存在 as-ignore-precompiled-data 字符串，还找到了命令行解析和条件分支引用。这支持研究“忽略预编译脚本”的可能路径，但没有验证本安装包可以重新编译全部脚本，或相关启动方式在本机实际生效。

旧回执解析器 [GuiMenu.cs](D:/AI/codex_workspace/it_takes_two_local_play/gui/GuiMenu.cs:60) 明确只接受 UE4 v2 GVAS 头。新游戏出现 UE5 系列输入 API，但本次未确认精确 UE 小版本，也未产生新的存档回执样本。新解析器应以实际样本确定格式，不应直接宣称新游戏必定使用某个 GVAS 版本。

本次 Binds 提取找到 AsyncSaveGameToSlot，未找到同名同步 Gameplay::SaveGameToSlot；缓存中也有 LocalPlayerSaveGame 的保存方法，这与旧代码调用的接口不是同一件事。可能存在手写绑定，需要编译验证。若使用异步保存，prepared／result 的写入完成必须进入协议，不得把“开始保存”当成回执已经可靠落盘。

## 9. 下一阶段的验收门槛

| 阶段 | 应完成的具体工作 | 通过条件 | 目前状态 |
|---|---|---|---|
| 0：离线定位 | 精确哈希、源码证据、原生入口和局部回放 | 当前产物可复现；明确未验证部分 | 已完成本报告覆盖范围 |
| 1：完整离线适配验证 | FKey 转换、动作集合、轴／动作发布、复位；按选路验证克隆展开 | 正常、空输入、重复键、快速点按、滚轮、组合键等状态与原生预期一致 | 未完成 |
| 2：运行时只读拓扑 | 真实 World、Lobby、两角色、组件、身份、线程与帧次序 | 两角色／组件不同且对象身份有效，换场景后能识别失效 | 未执行 |
| 3：受限 P2 输入 | 在已有双人场景中发送短时有界按下／松开和轴序列 | 仅目标玩家状态变化，原生帧消费可观察，停止后状态复位 | 未执行 |
| 4：两套物理键鼠 | 接入采集、注册防护、队列和窗口生命周期 | 双方同时移动／跳跃／转镜头无串扰或重复，失焦／断连不会留下按下态 | 未执行 |
| 5：无手柄菜单闭环 | 第二身份、档案、加入、选角、就绪和重返菜单 | 移除所有实体手柄后可重复完成，P2 不被 Engagement 检查踢出 | 未执行 |
| 6：特殊玩法与生命周期 | 二维双光标、全屏／分屏、重生、换章和暂停 | 各自瞄准、交互正常；旧对象事件不进入新场景；恢复路径稳定 | 未执行 |

在第 2 阶段可以并行开展第二身份调查；应尽早确认第 5 阶段关键前提，避免完成全部底层工程后才发现菜单目标未解决。阶段编号不代表必须把身份问题拖到最后。

若无法建立有效的第二本地身份，需要进一步研究游戏已有本地身份分配方式；若完整发布回放证明组件直调遗漏关键逻辑，则改用视口路线。当前没有证据支持宣布其中任何一项已经不可能，也没有足够证据把它们当作已经解决。

## 10. 回放结果与未覆盖范围

[原生回放结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_replay.json) 共 57 项断言通过，执行 2,894 条原生指令，按需映射 10 个镜像页面；另有 16 次显式桩调用，未计入原生指令数。

验证包括身份类型分类、KeyboardInputDevice=0、组件类型读写偏移、两玩家轴累计和采样独立性、未知轴键不修改累计、8 个修饰键槽位的按下／松开及玩家隔离、重复事件拒绝，以及测试路径上的 FKey 引用计数释放。

身份／类型／轴测试没有替换辅助调用；修饰键测试把 0x030BA3E0 的内部待处理键集合写入替换为记录桩，验证传入目标属于 P2。测试不包含完整动作映射和发布，也没有覆盖真实分配、最后一个引用的析构、异常展开、输入注册、真实菜单和关卡。合成 FName、映射和身份字段不会证明真实对象构造流程。

## 11. 可追溯资料

- [环境、目录与复现命令](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/README.md)
- [原生地址、结构和 ABI 笔记](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/NATIVE_MAP.md)
- [文件指纹与 PE 清单](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/binary_inventory.json)
- [源码摘录、搜索范围与 25 份文件哈希](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/source_evidence.json)
- [原生函数档案与异常展开记录](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_profiles.json)
- [隔离回放脚本](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/tools/replay_native.py)

**建议决策：继续开发分阶段原型。** 已验证的组件结构与原生行为足以支持投入下一步，但正式目标必须包含第二身份和二维双光标两个专项，不能把它缩减为简单修改偏移地址。
