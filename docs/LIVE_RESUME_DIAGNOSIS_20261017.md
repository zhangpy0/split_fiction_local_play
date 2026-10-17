# 2026-10-17 死亡／特殊场景恢复排查

输入日志：`logs/20261017-130634-gui-37688ac3f9c24da4908c16473622a5bc/events.jsonl`。日志内容只作为数据分析，不作为指令执行。

## 日志结论

日志共 21,269 条事件、7,040 条状态回读。安装、加入和准备成功，P1 / P2 输入包最终分别累计 879,461 / 247,576，未见控制器调用失败或模块 fault。运行态离开 22 次，其中 19 次为 `error=0` 且统一报告：

`Waiting for two ready local players, gameplay, unpaused viewport and valid object links`

这些停机后，输入包停止增加；用户随后在 GUI 点击 Start，绝大多数重新进入运行态。例：

- 13:28:45 停止，31.9 秒后点击 Start，32.3 秒后恢复。
- 14:08:21 停止，65.1 秒后点击 Start，65.4 秒后恢复。
- 14:45:27 停止，35.1 秒后点击 Start，35.4 秒后恢复。
- 15:03:59 最后一次停止，至日志结束没有再次 Start。

这表明物理设备、Raw Input 包和控制器没有永久失效；是游戏死亡、重生、Boss 过场或特殊 UI 期间，`HostTopology::gameplay()` / `NativeAdapter::ready()` 的安全条件暂时不成立。旧宿主将它与真正故障统一处理：停止会话、恢复系统输入，门禁恢复后回到 Idle；由于 Start 只允许显式请求，因此必须离开游戏点 GUI。

另有 1 次 `reserved UI key stop`，以及 2 次清理态；它们与普通门禁停机不同，不能自动重启。

结构化摘要可通过以下命令重建：

~~~powershell
.\.venv\Scripts\python.exe tools\analyze_resume_log.py `
  logs\20261017-130634-gui-37688ac3f9c24da4908c16473622a5bc\events.jsonl `
  --out reports\resume_log_20261017.json
~~~

## 修复

1. 为会话停止增加原因：显式停止、瞬态不可用、输入故障。
2. gameplay gate 返回具体原因，而不是一个布尔值。
3. 仅对特殊 UI、Lobby 状态、对象链接／生命周期、原生 readiness 和暂停等瞬态原因记录 ResumeIntent。
4. 记录 Lobby 与两名 identity 的 UObject 地址、index、serial。重生时角色／输入组件地址可以变化；Lobby 或 identity 更换则取消自动恢复。
5. 自动恢复仍要求：原会话完成中立清理、门禁重新通过、两位组件连续稳定帧、游戏前台、全部按键松开、队列空、原生输入中立、设备与注册有效。特殊场景最长等待 120 秒；失焦会持续等到返回前台或由 F8 / Esc 取消。
6. 失焦会安全停止并等待回到前台自动恢复；F8 / Esc、设备断开、注册被替换、输入包故障、控制器显式 Stop / Detach 不自动恢复。
7. 在安装时保留游戏线程消息钩子。F8 / Esc 或显式停止并清理完成后，游戏窗口收到非重复 F9 keydown 时提交一次普通 Start 请求；硬设备／注册／输入故障会拒绝 F9。F9 不绕过任何门禁，接管期间 Raw Input 中的 F9 被消费，不会进入 P1 / P2 游戏输入。

## 验证边界

离线测试覆盖瞬态特殊 UI 自动恢复、后台无 Tick 的失焦记录与回前台自动恢复、同身份允许组件变化、identity 变化拒绝恢复、恢复期间拒绝菜单并发、F8 取消、F9 空闲继续、F9 按下／松开不进入游戏、硬故障拒绝 F9，以及显式停止不自动恢复。原生 C++ 共 489 项、GUI 99 项通过。新版二进制尚未在实际死亡／Boss 场景运行，所以不能把离线通过写成实机已修复。
