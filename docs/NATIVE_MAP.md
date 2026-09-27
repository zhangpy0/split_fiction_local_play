# 原生输入映射与 ABI 研究笔记

> 后续进展：已完成限定配置的离线输入链与原生读取对照，37 组、210 项检查通过。本文为前期分析/计划，最新覆盖范围及修正见 [离线执行结果](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/OFFLINE_RESULTS.md)。

本文件记录静态和隔离执行证据，不是可直接用于注入的稳定 SDK。地址全部为 RVA；运行时必须使用实际模块基址。只有当前 EXE 哈希匹配时才可作为研究起点。

## 1. 构建指纹

| 文件 | 大小（字节） | SHA-256 |
|---|---:|---|
| SplitFiction.exe | 279069712 | b5abb4d50776e557264b9436e842179d913b38263c8643eb943d04e8d04617d1 |
| Binds.Cache | 3807888 | eefe140eea641294acf9b75532a9cb2f37dc80e2f8d3d70d6da480169165b7de |
| Binds.Cache.Headers | 1334158 | c86de9e4890bee5283a7486b690ddb935c0a18c338b45aadba017cf38de7cfa6 |
| PrecompiledScript.Cache | 127081325 | c76b032aeacd914ceafca24925a127e2bd4b5294d777249ae5dddfdcaa404d9a |

EXE 位置：[SplitFiction.exe](<E:/SteamLibrary/steamapps/common/Split Fiction/Split/Binaries/Win64/SplitFiction.exe>)。Steam AppID 2001120；PE 为 x64，首选 ImageBase=0x140000000，SizeOfImage=0x10EB8000。PE 引用 Split.pdb，但安装包没有提供可用的完整 PDB。

输入设备 API 和资源布局支持 UE5 系列判断；本次没有确认精确 UE 小版本。不把 PE timestamp 当作可靠发行日期。

## 2. 视口入口与定位链

| 对象／函数 | RVA 或对象内偏移 | 证据 |
|---|---|---|
| HazeViewport 构造初始化路径 | 0x070A8600 | 写入主虚表和输入接口虚表 |
| 主虚表 | 0x0E6E40A0 | 构造路径 RIP 引用 |
| 输入接口子对象 | object +0x28 | 构造路径明确写入 |
| 输入接口虚表 | 0x0E6E3E58 | +0x48／+0x50 指向键／轴 |
| Haze key | [0x0B291010, 0x0B29164F) | 完整反汇编至最终返回，1599 字节 |
| Haze axis | [0x0B290C30, 0x0B291006) | 完整反汇编至最终返回，982 字节 |
| 下层 UE key | 0x05784160 | Haze key 尾部调用 |
| 下层 UE axis | 0x057847F0 | Haze axis 尾部调用 |
| GameInstance 解析辅助 | 0x0B107090 | 多处 World→GI 调用相互支持 |
| GI → Lobby | +0x330 | key、axis、组件 Tick 一致 |
| Lobby 输入身份查询候选 | 0x0B19DE80 | 视口传入设备 ID |
| Lobby 玩家查询候选 | 0x0B19DDF0 | 视口查找并访问玩家组件 |

证据文件：[viewport_key](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/disasm/viewport_key.txt)、[viewport_axis](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/disasm/viewport_axis.txt)、[构造路径](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/disasm/viewport_constructor.txt)。

注意：静态导出的 base_key／base_axis 是检查窗口，可能包含相邻函数或未覆盖完整函数，不以其窗口长度作为正式函数长度。原生语义名称来自调用关系和注册信息交叉核对，没有完整调试符号。

### 新 KeyEvent 的已见字段

| 相对事件地址 | 内容 | 确认范围 |
|---|---|---|
| +0x00 | 视口指针 | 入口复制 |
| +0x08 | 32 位兼容控制器字段 | 入口复制，具体命名需按实际 ABI 最终核验 |
| +0x0C | 32 位 InputDeviceId | 被复制且参与新路由；不再是旧桥接 padding |
| +0x10 | FKey 的第一 qword（FName 相关） | 原生复制与查询 |
| +0x18 | FKey Details／共享指针数据部分 | 原生复制 |
| +0x20 | FKey 引用控制块部分 | 原子增减引用计数 |
| +0x28 | 事件种类 | 32 位读取，组件更新接受 0／1 |
| +0x2C | amount | float 读取 |
| +0x30 | gamepad 布尔字段 | byte 读取 |

只记录已访问字段，不由此声称整个 C++ 类型声明、尾部填充和所有重载均已还原。旧桥接初始化 KeyEvent 时将 +0x0C 填 0；对新游戏照搬会把该处变成键盘设备 ID。

### 下层转发的关键区别

key 在 0x0B2915A6 调用 UE base key，传入已复制的新事件；axis 在 0x0B290F49 调用 base axis，设备 ID 仍来自 EBX。未见旧工程所依赖的相同强制归零行为。

下层仍可能包含全局快捷键、设备映射、委托和 PlayerController 路由，因此必须独立决定是否转发。不能仅因为上层保留 ID，就推断下层双键鼠完全正确；也不能照搬旧“P2 被强制送到 UE0”的结论。

## 3. 输入组件

| 项目 | RVA／偏移 | 证据强度 |
|---|---|---|
| 类注册大小 | 0x388 | 静态注册 |
| 构造函数 | 0x0B17CB40 | 构造写虚表 |
| 输入组件虚表 | 0x0E635440 | 静态指针表 |
| Tick 候选 | 0x0B17E070 | 强静态证据：轴帧、动作帧、类型、身份复位 |
| Tick 虚槽偏移／槽位 RVA | +0x420／0x0E635860 | 虚表条目 |
| 轴帧处理候选 | 0x0B17EF90 | Tick 直接调用 |
| 动作帧处理候选 | 0x0B180D50 | Tick 直接调用 |
| 复位候选 | 0x0B17CF00 | Tick 身份无效／要求复位时调用 |
| 按键更新 | [0x0B180930,0x0B180D4D) | 静态＋有桩修饰键回放 |
| 轴更新 | [0x0B17EDA0,0x0B17EF8C) | 静态＋无桩有限路径回放 |
| 类型 getter | [0x0B181160,0x0B181172) | 原生回放 |
| 类型及 sync setter | [0x0B181180,0x0B18118D) | 原生回放；正式 RPC/反射调用层另核验 |
| IsUsingGamePad | 0x0B181110 | 静态分类分支 |
| owner 相关字段 | +0xE0 | Tick 使用 |
| 玩家 backlink | +0x118 | 轴 updater、Tick 使用 |
| ControllerType／同步字段 | +0x120／+0x121 | getter、setter、Tick 一致 |
| 按键→动作绑定映射 | +0x128 | 键 updater |
| 动作状态映射 | +0x188 | 键 updater |
| 变更动作集合 | +0x1D8 | 键 updater／动作帧处理 |
| 轴映射 | +0x1E8 | 轴 updater／键 updater |
| 待处理按键集合 | +0x238 | 键 updater |
| 8 个左右修饰键状态 | +0x328..+0x32F | 静态比较＋按玩家回放 |
| 近期身份指针 | +0x350 | Tick 写入 |
| 玩家对象 → 组件 | player +0x428 | 视口获取 |
| 玩家枚举 | player +0x3D0 | 身份查询 |

0x0B17E630 虽在组件虚表中，但其函数体为清理数组等路径；不能因为处于虚表就将其当作 Tick。当前 Tick 候选需要真实线程与调用时序验证后才能作为 Hook 合约。

[组件 Tick 反汇编](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/disasm/component_tick.txt) 显示，轴／动作发布之外，还检查身份复位条件，并可能清空输入。因此绕过视口投递组件也必须处理身份有效性。

### 轴映射和调用约定

轴 updater 已验证调用入口：RCX=组件，RDX=临时 FKey 地址，XMM2=float delta，第五个参数 samples 位于函数入口 RSP+0x28。没有因此完整断言第四参数类型；原视口调用还涉及时间等参数，需要正式对接时核验。

映射基址为组件 +0x1E8：

- 元素数组指针 +0x1E8；计数字段 +0x1F0；空闲相关字段 +0x21C。
- 内联 hash bucket +0x220；可选外部 bucket 指针 +0x228；bucket 数量 +0x230。
- 元素步长 0x68；按 FName 相关 qword 比较；链表下一项索引 +0x60。
- 命中条目：累计 delta 在 +0x4C，sample count 在 +0x50。
- 存在按玩家反向配置的前置分支；回放将相应模拟全局置零。
- 接收的临时 FKey 在返回路径被释放一次；测试保留了其他引用，没有执行最后引用析构。

回放只构造单条映射，不覆盖全部碰撞、多轴、空闲链或映射扩容。真实原函数本身没有被改写。

### 按键路径

event >1 时原函数拒绝并释放临时 FKey；event 0=按下、1=松开。按键首先更新组件内修饰键，随后查询动作绑定并处理修饰键条件，最后写内部待处理集合。未知按键还可能通过轴绑定查询决定 handled。

入口保存 R9B 到 caller home slot，但所检查函数中该位置在使用前被常量覆盖。不能仅据保存动作推断新的有效参数。回放覆盖不同 R9B 的修饰键分支；完整动作路径和所有权还需验证。

回放桩 0x030BA3E0 只记录目标集合、FKey 名称和按下／松开值，不实现原生容器。不要把 16 次记录桩命中视为“内部容器和动作发布已验证”。

## 4. 身份与设备编号

| 项目 | RVA／偏移 | 已确认含义 |
|---|---|---|
| 基础身份类构造 | 0x06FEA8F0 | 虚表和类布局证据 |
| 基础身份虚表 | 0x0E6803D0 | 不代表所有平台派生实现一致 |
| 基础身份大小 | 0x50 | 注册信息 |
| 类型 getter | [0x0B1A2790,0x0B1A27CA) | 隔离执行 |
| TakesInputFromController | 0x0B1A1E70 | 静态模式分派 |
| 记录最近设备的基础实现 | 0x0B1A2440 | 写 identity+0x38 |
| reset flag getter | 0x0B1A2450 | 读 identity+0x32 |
| 激活相关字段 | +0x30 | 零时类型 getter 返回 0 |
| 设备选择模式 | +0x31 | primary／latest／强制 keyboard 分支 |
| primary ID／latest ID | +0x34／+0x38 | 类型 getter 使用 |
| GetKeyboardInputDevice | [0x02A53A10,0x02A53A1A) | out 参数写入 0 |
| GetLocalIdentityAssociatedWithInputDevice | [0x0B1E5BA0,0x0B1E5BED) | 正确注册 wrapper 与原生链相互印证 |
| GI → online 子系统 | +0x340 | 原生 Online 查询 |
| online 本地身份查询虚槽 | +0x2F0 | 动态实现还需核验 |

类型 getter 的已测试规律：未激活→0；强制 keyboard 模式→1；在读取设备 ID 的模式下，0→Keyboard(1)、1..17→2、18..35→3、36 及以上→4。旧 -1 在该 getter 中得到 2，而非 Keyboard。

这只是此函数的整数分类，不代表所有上述 ID 都是有效设备，也不代表任意 ID 会创建身份。身份虚表 +0x328/+0x330/+0x308 分别在视口中参与最近设备、reset flag、类型查询，平台派生实现与生命周期必须另验。

**本地身份查询的正确 RVA 是 0x0B1E5BA0。** 早期探索中的 0x0B1E6940 属于附近的其他 Online 路径，最终具名档案已纠正，不用于移植结论。注册函数经常交错装载下一项名称与上一项函数指针，不能用最近的字符串引用直接命名函数。

## 5. 异常展开与克隆限制

[函数档案](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_profiles.json) 记录了完整范围内的各 .pdata 片段。

| 函数 | 字节数 | 相对引用记录 | .pdata 片段 | 根 UNWIND_INFO |
|---|---:|---:|---:|---|
| viewport key | 1599 | 26 | 3 | flags=3，handler 0x0CB860C8 |
| viewport axis | 982 | 20 | 6 | flags=3，handler 0x0CB860C8 |

两函数均使用 security cookie 全局和 0x0CB85300 校验。handler 0x0CB860C8 从 dispatcher context 的 +0x38 取得 handler data，调用 0x0CB860E8。形态与 GS 校验相关；本次没有完整证明 handler 元数据格式。

旧生成器拒绝 flags & 3，不兼容是确定事实。解决方案不是删掉 flags，而是还原并正确重定位所有关联数据，或选择不需要复制视口函数的原生调用路线。Unicorn 正常路径回放不覆盖 Windows RtlVirtualUnwind、异常派发或安全 cookie 的完整克隆行为。

## 6. Windows 输入接入

| IAT 符号 | RVA |
|---|---|
| RegisterRawInputDevices | 0x0CCFB1B8 |
| GetRawInputData | 0x0CCFB1A8 |
| GetRawInputDeviceList | 0x0CCFB158 |
| GetRawInputDeviceInfoA | 0x0CCFB150 |

0x02EA99B0 附近的注册函数构造 mouse usage page=1、usage=2 的 RAWINPUTDEVICE，结构大小 16 字节；在 0x02EA9AC7 通过 IAT 调用注册，路径包含注册／REMOVE 切换。证明旧框架的“游戏可能重新抢占 Raw Input 注册”调查仍有价值。

不因此声称整个程序只有这一处注册调用，或具体 flag 合并策略已完成实机验证。旧 IAT guard 的所有权检查、恢复与在途调用处理可复用，新位置和兼容条件需独立建立。

## 7. 脚本证据及未决点

详见[源码证据](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/source_evidence.json)及[主报告](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/FEASIBILITY.md)。

- Binds.Cache 提取 80,009 个具有长度前缀的可打印 ASCII 字符串；这是提取器结果，不等同于完整绑定语法解析。
- UHazeInputComponent 相关反射段暴露 getter、GetDebugInfo、IsUsingGamePad、NetSyncControlType，没有发现通用 InputKey／InputAxis 提交方法。
- ResetPlayerInput 出现在 AHazePlayerCharacter 扩展接口附近；只是可研究的每玩家复位入口，不能由名字推断它清理全部新适配状态。
- 有 FInputDeviceId 类型；未在已检查缓存与可读脚本中找到有效构造方式。手写绑定未排除。
- 命令行 as-ignore-precompiled-data 字符串位于 0x0E483140，代码引用位于 0x06A1C419；尚未做脚本重新编译。
- 二维瞄准的玩家互斥与共享系统光标是源码直接证据；需要额外适配。
- 精确 VK→FKey 管理器、真实 UObject 弱引用布局、第二身份分配／Engagement、完整动作发布、克隆异常展开均未完成。

## 8. 证据使用规则

优先使用具名反汇编、源码行号和经过记录的回放结果。数字命名文件是探索输出：可能只覆盖 .pdata 的一个片段，也可能从人为指定的中间地址解码；不应逐个当作确认的函数。

静态研究结果允许制定原型，但不能代替 live ABI 校验。游戏更新后必须重新取哈希、定位和回放；不按旧地址尝试加载。
