# 2026-09-27 首轮 P2 加入失败：日志分析与实现对照

## 本次结论

四个实体输入接口已通过操作识别，构建指纹检查通过，游戏进程 PID 22472 成功加载宿主。两次 Join 都在最初的菜单对象快照检查失败，结果为 menu_invalid_local_lobby_or_object_links。

当前证据无法进一步区分游戏实例发现失败、根对象生命周期验证失败、大厅成员结构不符合预期、主身份验证失败等分支。它没有到达获取设备 1 身份、登录、加载档案或加入成员的步骤，不能把此次失败归因于没有手柄、零售身份提供器拒绝 P2、或者缺少启动参数。

## 时间线（北京时间）

| 时间 | 事件 | 日志事实 |
|---|---|---|
| 17:11:27—17:12:03 | 四设备自动识别 | P1 键盘 10 次 W 按松；P2 键盘 24 次；两鼠标分别 599 / 710 次移动采样；四个不同路径 |
| 17:12:08 | 离线检查 | 游戏和工具构建指纹通过 |
| 17:13:37 | 安装宿主 | install=1；state=1、error=0 |
| 17:13:42 | 首次 Join | accepted=1；先等待游戏前台 |
| 17:13:55 | 首次失败 | menu_pending=0；menu_invalid_local_lobby_or_object_links |
| 17:14:05—17:14:06 | 第二次 Join | 同样的对象快照检查失败 |
| 17:14:31 | 退出向导 | 日志记录选择 Q；没有停止／撤销回读，不能从这份日志单独证明退出清理已完成 |

原始证据：[events.jsonl](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/logs/20260927-171111-wizard-1790500271715572800/events.jsonl:63)。

results.json 全部“未测”表示用户没有用 R 填写结果，不覆盖事件日志已经确认的 Join 失败。分析没有修改原始日志或设备配置。

frame=0、ticks=0、packets=[0,0] 是玩法输入组件的计数。测试尚未进入玩法接管，不能据此断言菜单 Hook 没有运行；菜单已经从等待前台推进到对象快照检查。error=0 是宿主状态字段，菜单失败要看 menu_detail。

## 《双人成行》与当前方案有何区别

| 项目 | 《双人成行》现有实现 | 《双影奇境》本次原型 |
|---|---|---|
| 游戏启动 | 管理器调用 Steam，附带参数 | 用户正常通过 Steam 启动 |
| 菜单修改 | 部署修改后的 ChapterSelectWidget.as、CharacterSelectWidget.as，其中包含命令桥 | 未部署修改后的菜单脚本 |
| 命令通道 | 每次启动的 session/root 参数、请求文件、SaveGame 回执 | sf_control 调用进程内 DLL 导出，再由游戏窗口消息回调处理 |
| 获取大厅 | 菜单脚本直接访问自己的 Lobby | 原生代码扫描 UObject 表找 GameInstance，校验 Lobby / Online / Profile / World |
| P2 加入 | 脚本获取设备编号 1 的身份，设置 PendingJoinIdentity，复用菜单 ProceedPendingJoin 及原有回调 | 直接调用对应的原生身份、登录、档案、加入接口，通过状态机轮询结果 |
| 加入页面 | ChapterSelect | LobbyPlayers |
| 选角准备 | May / Cody 的菜单脚本接口 | Mio / Zoe 的原生选角／准备接口 |
| 额外验证负担 | 脚本编译、部署和回执一致性 | 对象布局、虚表、生命周期、线程与异步时序 |

启动参数在 [GameLaunch.cs](D:/AI/codex_workspace/it_takes_two_local_play/gui/GameLaunch.cs:40) 中定义：

- -as-ignore-precompiled-data：让游戏忽略预编译 AngelScript 数据，从脚本源文件构建，因此部署的菜单修改才能生效。
- -native-kbm-menu-session=...：为本次启动的菜单通信提供独立会话标识。
- -native-kbm-menu-root=...：指定管理器和菜单脚本交换请求的目录。

旧方案本身也是 Steam 启动。差异在于脚本部署和附加参数，而非“官方 Steam”与“非官方启动”。这些参数不负责模拟手柄，也不自动创建第二玩家。脚本桥主动读取 session/root，未提供时不会处理命令；见 [NativeKbmMenuBridgeV2.as](D:/AI/codex_workspace/it_takes_two_local_play/menu/source/NativeKbmMenuBridgeV2.as:87)。

旧加入实现见 [ChapterJoinV2.as](D:/AI/codex_workspace/it_takes_two_local_play/menu/source/ChapterJoinV2.as:28)。双影奇境自带 LobbyPlayersWidget.as 同样存在 ProceedPendingJoin、PromptIdentitySignIn、LoadProfile 等流程。当前 DLL 路线是在原生层另建调用和等待流程，没有完整复用菜单控件里的异步状态。

因此，当前版本从正常 Steam 启动符合它的设计。仅添加旧启动参数不会补上缺失的菜单脚本桥，也没有证据能修复此次对象快照失败。

## 本轮改进：细化诊断，尚未宣称修复加入

之前 NativeMenu::snapshot() 的多个 false 返回全部被菜单工作流折叠为同一条错误，这是实机定位能力的缺口。已保留原有校验条件，添加诊断后缀：

| 新信息 | 含义 |
|---|---|
| snapshot=gi_not_found | 没有找到符合当前条件的 GameInstance；附对象总数、匹配虚表数、模板数、serial 校验失败数、缺少根链接数 |
| snapshot=lobby_stamp / online_stamp / profile_stamp / world_stamp | 对应根对象的生命周期校验未通过；附是否空指针、内部索引、虚表是否在主模块 |
| snapshot=..._replaced | 缓存对象或根链接发生变化 |
| snapshot=members_shape | 大厅成员结构不符合当前期望；附 state、network、num、capacity 和指针是否为空 |
| snapshot=member_stamp / member_replaced | 成员身份对象验证失败 |
| snapshot=owner_not_in_members / owner_not_local | 主身份不在成员列表或不是本地身份 |

生产代码仍以精确 GI 虚表定位、排除 CDO/archetype、使用对象索引和 serial 验证、检查根链接及本地大厅。未通过更改枚举值、移除校验或添加启动参数来强行越过失败点。身份提供器诊断在成功取得身份后继续保留。

新增 9 项原生菜单诊断检查；完整 C++ 检查为 379 项。菜单原始指令回放 14 项、控制工具 19 项、向导 40 项通过。离线测试没有重现本次真实内存状态，所以不能判断具体哪个分支是根因。

## 下一次最小验证

1. 正常退出旧游戏进程，重新从 Steam 启动，让新的诊断 DLL 在下次安装时生效。
2. 原四设备不变时，无需重新配置；向导选 2 确认设备仍在线。
3. 进入“本地游玩”的玩家加入页，仅主玩家已加入。
4. 选 3 安装，再选 4，并立即返回游戏前台。只需复测这一阶段。
5. 若失败，保留这次新的 events.jsonl，重点查看 snapshot= 后面的分支和数值。

进一步路线建议：先用细化信息修正真实对象发现／校验问题，再判断零售身份获取。若目标是完整复用成熟的加入与登录回调，菜单层可以另行移植旧方案的脚本桥，但必须为双影奇境的 LobbyPlayersWidget / LobbyCharacterSelectWidget、脚本编译与回执重新适配和验证；游戏内输入分流 DLL 可继续沿用。
