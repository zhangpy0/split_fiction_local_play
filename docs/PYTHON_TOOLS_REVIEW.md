# Python 工具故障保护同步

日期：2026-09-27。按用户授权，将 GUI 已有的关键故障保护同步到旧测试向导与单次命令行工具。GUI 与原生二进制保持现有构建，本轮没有启动游戏或向游戏进程提交命令。

## 改动

新增 [live_support.py](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/tools/live_support.py)，供 [live_test_wizard.py](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/tools/live_test_wizard.py) 与 [validate_live.py](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/tools/validate_live.py) 共用：

- 目标进程句柄、创建时间、实际宿主路径校验与按进程命名的 Python 控制互斥。
- 命令结果与状态协议校验，不以 accepted=1 当作游戏操作完成。
- runtime/python-session-PID-创建时间.json 保存原设备指纹、调用不确定状态、自动轮询暂停状态。
- 激活前原子写入进行中标记；调用中工具退出，重开仍禁止重复激活。
- 日志不可写只报告失败，不阻断停止、结束和有效状态回读。
- 会话缺失或损坏、原配置变化时限制激活；同路径已加载宿主仍可查看和清理。
- 辅助程序超时／Ctrl+C 时终止本次辅助进程；不会把终止辅助进程误认为取消游戏里已提交的调用。
- 自动轮询遇到不确定调用后停止；即使另一个 Python 工具才刚记录超时，旧客户端也会在派发前重读该状态。
- 状态读取失败不挡住 stop；停止只尝试一次，结果不能确认时提示正常退出游戏。
- 向导计时、采样异常和开始请求失败都会尝试停止，不再因 status 异常跳过清理。
- 设备 JSON／二进制由原子写入发布；write_bindings.py 同样使用完整替换。

GUI 与 Python 宿主路径不同，因此不互相接管同一个已加载进程。向导与单次 CLI 的路径相同，可以共享会话保护记录。首次改用新版 Python 工具时，如果旧宿主没有对应记录，会进入仅查看和清理模式；正常重启游戏后重新安装即可。

## 使用

既有入口不变：Start-Live-Test.cmd、tools/validate_live.py、tools/write_bindings.py。只更新 Python 源码，无需重编或替换 GUI EXE。

向导 --seconds 表示玩法采样时长，默认 90 秒，到时停止。validate_live.py --seconds 仍表示等待命令回读的时长；CLI 的 start 成功后不会计时停止，需要后续 stop，二者语义在帮助中明确区分。

会话结果未知时可手动查看状态、停止或结束；不要删除记录来绕过保护，正常退出游戏后建立新会话。结束回读 state=5 可以确认撤销；一次 stop 回读即使成功，也不代表之前仍在运行的远程调用已结束。

## 审查与验证

修复过程中额外检查了：

1. 状态预读失败是否使 stop 无法派发。
2. 写入会话标记时磁盘故障是否阻断清理。
3. 不确定状态在新工具和旧客户端之间是否同步。
4. 持有 Windows mutex 时是否覆盖另一工具的记录。
5. 辅助进程清理是否误入无界等待。
6. 目标进程在超时处理期间退出时是否掩盖原错误。
7. 配置 JSON 与实际传给 Install 的设备包是否一致。
8. 没有 --live --pid 时是否仍可能访问游戏。

验证运行旧行为回归、故障模拟、独立测试辅助进程超时，以及当前测试进程的 Win32 句柄／模块枚举／互斥检查。不对真实游戏操作。最新数量见 [wizard_checks.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/wizard_checks.json) 和 [controller_checks.json](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/controller_checks.json)。

## 用户反馈与剩余范围

用户本轮反馈 GUI“测试基本没问题”，已记录为基本使用的正向人工反馈，见 [反馈记录](D:/AI/codex_workspace/split_fiction_dual_kbm_feasibility/reports/user_feedback_gui_20260927.json)。没有把这句话转换为逐项测试问卷，也不改写之前的原始结果。

二维独立瞄准／双软光标指某些玩法中的两个独立屏幕准星：P1 鼠标只移动 P1 准星，P2 鼠标只移动 P2 准星。软件按各自鼠标位移维护准星位置，而非共用 Windows 唯一系统光标。这与普通鼠标转视角的输入分离是不同层的工作，候选补丁仍未编译／部署。

设备拔插、长时间运行、换章组合、二维特殊玩法等只有在用户明确测试或提供相应证据后才扩大验收范围。本轮 Python 更新有离线回归，没有新增实机结果。
