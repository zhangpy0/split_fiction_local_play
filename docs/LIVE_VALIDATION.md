# 纯双键鼠：首轮实机验证

> 工具更新：旧向导与 CLI 已同步日志失败隔离、持久化不确定状态和异常停止。旧宿主缺少新会话记录时，请先清理并正常重启游戏再安装。详见 [同步说明](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PYTHON_TOOLS_REVIEW.md)。

日期：2026-09-27。本文保留底层命令和首轮验收方法。**后续 18:07 人工实测已通过无手柄加入与普通玩法，20:27 GUI 日志已确认主流程；当前状态见 [项目总览](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)。** 首轮 P2 对象校验失败是已修复的历史问题，见 [历史排查](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/LIVE_JOIN_DIAGNOSIS_20260927.md)。

## 推荐：双击测试向导

双击 [Start-Live-Test.cmd](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/Start-Live-Test.cmd)，菜单 1 按实际按键／鼠标移动自动识别设备，无需手填编号。按 [中文操作说明](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/TEST_WIZARD.md) 依次选择 1～6。向导自动识别进程、检查四设备并持续记录玩法状态；不要求手柄。下面保留底层命令，方便单独排查。

## 先配置四个物理设备

在 PowerShell 进入本目录，设置 Python（以下是本机已验证可用的解释器）：

~~~powershell
Set-Location D:\AI\codex_workspace\split_fiction_dual_kbm_feasibility
$sfPython = 'D:\AI\codex_workspace\itt-viewport-kbm-experiment\.venv\Scripts\python.exe'
& $sfPython tools\validate_live.py devices
& $sfPython tools\validate_live.py configure
& $sfPython tools\validate_live.py preflight
~~~

configure 按 **P1 键盘、P1 鼠标、P2 键盘、P2 鼠标** 询问枚举序号，生成 config/devices.json 和 devices.bin。不能仅根据产品名称判断物理设备；同一键盘可能暴露多个接口。可用独立探针检查分别操作时的计数：

~~~powershell
.\build\sf_input_probe.exe --watch K0 K1 M0 M1 20
~~~

将 K0/K1/M0/M1 替换成实际数字。注意探针 watch 的历史参数顺序与配置工具不同。此探针仅在自己进程注册输入，不接管游戏，不记录键入文字。用完关闭探针，再安装宿主。

## 纯双键鼠加入

手动启动游戏，用键盘进入“本地游玩”的玩家加入页，可保留已有一位玩家；两席都空时由工具先通过原生接口加入主玩家。保持原生菜单操作；不要求手柄。获取 PID：

~~~powershell
Get-Process SplitFiction | Select-Object Id,ProcessName
$sfPid = 12345
& $sfPython tools\validate_live.py install --live --pid $sfPid
& $sfPython tools\validate_live.py join --live --pid $sfPid --seconds 65
~~~

将 12345 换成实际 PID。发出 join 后返回游戏窗口。

join 在游戏窗口线程调用原生接口：设备编号 1 对应身份 → OnInputTakenFromController → 登录（若需要）→ 加载档案（若需要）→ 加入本地 Lobby。每步读取实际结果，最长 60 秒；登录弹窗需要正常完成，取消会停止流程。工具不直接写 Lobby member、伪造档案或禁用 Engagement 检查。

成功标志：日志中 **menu_joined_verified**，且画面显示两个本地玩家。仅 accepted=1 代表请求收到了，不是加入成功。若为 menu_no_distinct_local_identity_for_device_1、menu_identity_not_engaged 或登录超时，此次试验没有通过，请保留日志；当前构建已有无实体手柄的加入成功证据，其他版本／提供器仍需重新确认。

用普通键盘完成新游戏／继续游戏／章节选择，进入选角页，然后：

~~~powershell
& $sfPython tools\validate_live.py ready --live --pid $sfPid --seconds 65
~~~

返回游戏。ready 为已入席的两位玩家选择 Mio / Zoe（主身份在席时优先 Mio，否则按席位顺序），依次设置准备，回读后报告 **menu_both_ready_verified**。已有相反选角时会拒绝；先在原生菜单清空选角再重试。正常确认开始游戏。菜单仍由普通键盘统一操作，双设备分离从玩法 Start 开始。

## 玩法验证

进入普通可移动、可转视角场景，关闭菜单和暂停：

~~~powershell
& $sfPython tools\validate_live.py start --live --pid $sfPid
~~~

15 秒内返回游戏前台，松开全部键和鼠标按键。成功标志为 **state=3**。建议依次验证：

1. 仅 P1 W/A/S/D、跳跃与鼠标；P2 不跟随。
2. 仅 P2 做同样操作；P1 不跟随。
3. 双方同时按相同按键、反向移动鼠标，松开后不粘键。
4. 按 F8，确认键鼠恢复原生窗口输入；再 Start 能重新接管。
5. 切换窗口、暂停、移除设备时停止接管；重新插入后重新枚举／配置，必要时重启游戏再安装。

接管时 Esc/F8、Tab、Windows 键、反引号会停止会话；停止后再按一次进入正常菜单。暂停导致无组件 Tick 时，系统输入先恢复，原生动作清理需恢复 Tick，可能显示 state=4。

~~~powershell
& $sfPython tools\validate_live.py status --live --pid $sfPid
& $sfPython tools\validate_live.py stop --live --pid $sfPid
& $sfPython tools\validate_live.py detach --live --pid $sfPid
~~~

state=5 表示 Hook 和输入注册撤销完成。DLL 保留到退出游戏；更新版本须重启游戏。同一进程不能 Detach 后重新 Install。

每次调用自动写 logs/*.jsonl，含帧、Tick、双方包数、玩法状态和菜单结果。停止／撤销不依赖四设备仍在线。

## 本轮 review 和验证边界

新增／修复：等待 Start 状态被覆盖、失效场景稳定帧残留、无 Tick 时撤销观察 Hook、暂停输入恢复、菜单 Hook 安装线程退出导致失效、状态 ABI 扩展写入旧控制器缓冲区、异步选角重复提交、取消菜单后 Stop 锁存阻止重试、身份／根对象地址重用检查、登录查询相邻函数误配。

最新 MSVC /W4 /WX 构建通过，C++ 共 **405 项**（本轮新增主身份／成员分离回归 26 项）；菜单原生回放 **19 项**、控制工具检查 **19 项**、向导检查 **40 项**通过。

测试执行生产宿主代码、真实隐藏窗口／Raw Input 注册／消息 Hook／跳板，游戏内存、设备事件和原生调用替身明确隔离；另用 Unicorn 执行原始身份分配、加入门禁、成员变更和公开 RPC 包装器。报告见 [native_build.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/native_build.json) 和 [menu_replay.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/menu_replay.json)。

后续实测已确认该零售构建的加入与四设备普通玩法。仍需专项确认：不同登录／档案状态、窗口线程与能力消费顺序的更多场景、对象 GC、拔插和换章。离线证明可按编号创建身份的提供器为 DevTCP，**不能假定零售运行时一定使用它**。没有安装虚拟手柄驱动，也没有通过开发在线系统替换零售系统。

二维独立瞄准补丁仍在 patches/independent_2d_aim，默认关闭、未编译、未部署，宿主尚未切换其 CVar。先验收普通玩法；需要二维关卡双光标时还必须继续适配和验证。当前不是全关卡成品。
