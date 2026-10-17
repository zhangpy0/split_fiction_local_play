# GUI Code Review 与修复（2026-09-27）

> 后续证据更新：20:27 GUI 日志确认连接、加入、准备、开始与结束主流程成功。下文保留本轮当时的测试范围；最新综合结论见 [项目总览](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/docs/PROJECT_OVERVIEW.md)。

本轮审查范围为 GUI 入口、设备与资源管理、控制器调用、状态轮询、计时、退出清理及打包测试。审查发现的以下问题均已修复，当前构建通过 98 项 GUI 离线检查。本轮没有启动或注入游戏，已通过实测的原生 DLL、控制器和设备探针保持原二进制。

## 已修复的问题

| 优先级 | 触发与影响 | 修复 |
|---|---|---|
| P1 | 日志文件被占用或磁盘写入失败时，journal.Write 在 stop 前抛异常；异常处理再次写日志还可能使 async void 事件失控 | 日志故障记录在界面，停止／结束／状态读取继续可用 |
| P1 | 会话文件丢失、损坏或不可写时，重连或清理失败，已加载模块无法从 GUI 停止 | 同路径已加载模块可进入仅清理模式；激活仍要求有效的原绑定与持久化记录，停止不依赖记录写入成功 |
| P1 | 控制器或探针超过 GUI 超时后仍在后台运行，可能在用户停止后迟到提交原操作 | 超时终止本次辅助进程并核对退出，同时保留游戏内调用结果未知；不会终止游戏进程或远程线程 |
| P1 | 远程状态调用已超时，GUI 仍自动轮询；可能继续追加远程线程及保留的参数内存 | 暂停自动刷新并持久化，新增手动刷新；加入／准备／开始被禁用，保留停止和结束。未完成的远程调用无法由终止辅助进程撤销，要求正常退出游戏 |
| P2 | 计时停止位于成功读取状态之后；状态持续读取失败使自动停止被跳过 | 在读取前和读取失败后检查截止时间。开始确认丢失时也保留兜底截止时间；自动刷新暂停时仍只尝试一次到期停止 |
| P2 | Steam 启动请求返回后永久设置 launchSent；游戏没启动或启动失败时无法重试 | 去除永久禁用标记；每次点击仍检查是否已有游戏进程 |
| P2 | 首次解包直接写目标文件，进程中断留下损坏文件，后续启动只能报哈希不匹配 | 临时文件完整写入并校验后发布；增加按资源目录命名的互斥锁，修复并发解包中的 Windows 共享冲突 |
| P2 | 设备二进制直接覆写可能留下部分内容；安装尚未提交就失败后 client 留在界面里，无法重连 | 设备包原子写入；未触及游戏模块的失败连接释放目标，允许重试 |

还修正了进行中操作的持久化标记：GUI 若在提交后意外退出，重开会同时禁止激活与自动轮询。关闭时若仍存在未确认的远程调用，不把一次停止回读当作全部清理完成。

## 代码位置

- [日志失败隔离和原子写入](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/Core.cs:38)
- [资源解包互斥与完整发布](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/Core.cs:81)
- [辅助进程和管道读取超时](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/Core.cs:151)
- [会话恢复与激活／清理规则](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/Core.cs:237)
- [轮询、计时与退出](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/MainForm.cs:234)
- [故障回归测试](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/gui/Tests.cs:85)

## 验证

[GUI 构建报告](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/gui_build.json) 共 98 项通过（审查前 59 项，新增 39 项）。新增验证实际锁定日志与会话文件，构造缺失／损坏记录、超时状态调用和不完成的异步响应，并检查：

- 写日志失败不会挡住停止，也不会丢掉有效状态。
- 无有效原会话配置时，只允许刷新／停止／结束。
- 超时后周期轮询不再派发，手动刷新仍可用。
- 计时在状态读取失败、读取过程中到期、自动轮询暂停时仍会提交一次停止。
- 重叠轮询不重复调用；控制器执行中关闭窗口会等待。
- GUI 意外退出留下的提交标记阻止重开自动操作。
- 延迟写标记的测试辅助进程在超时后确实退出，迟到动作未执行。
- 多线程解包得到完整一致的资源，遗留临时文件不影响启动，已被修改的资源不会被静默覆盖。

编译器开启警告视为错误。独立 EXE 在仅含 Windows System32 的 PATH 和中文空格目录下完成资源校验与界面预览；已检查最小窗口与设备识别界面布局。完整报告与输入哈希校验见 [verification.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/verification.json)。

## 仍需实机验证的范围

本文件主体记录 2026-09-27 当时的 98 项审查结论。后续 2026-10-17 已增加死亡／特殊场景及回前台受限自动恢复、F8/Esc 取消与 F9 继续，当前 GUI 为 99 项，见 LIVE_RESUME_DIAGNOSIS_20261017.md。二维独立瞄准补丁仍未部署。

产物：[修复后的 EXE](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/dist/SplitFictionDualKbm.exe)。使用前关闭正在运行的旧 GUI，再打开新版本。
