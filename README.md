# Context Guard

**电脑上检查上下文用量，手机上接着做。换设备只带走已经核对的进度。**

[多端安装与交接](docs/devices.md) · [快速体验](#快速体验) · [安装与验证](#安装与验证) · [常用操作](#常用操作) · [详细手册](docs/guide.md) · [隐私与排错](docs/guide.md#隐私边界)

当一次任务经历多轮改动，你往往只需要知道最后定了什么、哪一步已经验证、还有什么没做。Context Guard 让助手先整理这些事实，再由本机程序校验、写入和回读。程序不需要 API 密钥，也不调用远程模型。

**v1.4.0** · Windows / macOS / Linux · 网页 / iPhone / iPad / 安卓 · 独立项目

**能否显示百分比取决于当前会话有没有提供用量。** 同一台电脑上，Work 对话和本机 CLI 也可能提供不同的数据。运行 `status` 查看原因。用量为空时，继续按进度保存，暂时无法按百分比触发提醒。

## 每新增约 10,000 Token 整理一次

计数从启用后开始。比如累计 13,278 时触发一次，保留 3,278，距下次还有 6,722。多个节点同时跨过时合并一次整理。程序向助手发出整理请求，助手负责筛选结论，写入并核对。没有事件或可执行工具的聊天端只能尽力跟踪。

- 会话保留最新摘要及一份压缩前快照。重复保存不增加版本。
- 本机项目按目录隔离，同一类别的相同内容合并。不同结论标记待核实。换目标时保留长期结论，当前进度单独管理。
- 只有明确确认可复用的经验才写进本机全局库，同主题更新时核对原版本。默认不分享、不联网、不在后台常驻。

[查看计数、去重、分档与查询示例](docs/guide.md#增量整理与知识库)

## 按设备选择

| 当前环境 | 怎么开始 | 备份方式 |
| --- | --- | --- |
| Windows 原生 Codex | [PowerShell 安装](docs/devices.md#windows-原生安装)，Python 3.13+ | 本机事件、精简快照、手动导入与导出 |
| macOS、Linux、WSL | [终端安装](docs/devices.md#macos-和-linux-安装)，Python 3.9+ | 本机事件、精简快照、手动导入与导出 |
| 网页、iPhone、iPad、安卓 | [复制对话指令](docs/devices.md#网页与手机)，无需 Python | 按关键进度生成可复制的精简摘要 |

换设备时可以直接说 **“我要换设备，请生成一份交接 JSON”**，确认内容后粘贴到另一端。接收端先核对，再继续。不会自动上传，也不会在设备之间自动同步本机文件。客户端没有真实用量读数时按进度整理，不估算百分比。

## 快速体验

在解压后的项目目录执行下面两行。Windows 用户把下文的 `python3` 换成 `py -3.13` 或实际安装的更新版本。演示不会安装程序、修改 Codex 配置或读取你的会话。

```bash
python3 --version
python3 -I guard.py demo
```

演示会生成一个 1,000 token 的模拟窗口，依次写入四个读数，并核对保存的摘要和压缩前快照。退出后临时目录自动删除。

| 模拟用量 | 结果 |
| --- | --- |
| 69% | 保持安静 |
| 70% | 第一次提醒，约剩 300 tokens |
| 82% | 同档不重复提醒 |
| 85% | 第二次提醒，约剩 150 tokens |

看到 `"snapshot_verified": true`，说明演示中保存、读取和快照核对成功。真实会话还需要客户端提供用量事件。

## 两种使用方式

| 使用方式 | 能做什么 | 需要什么 |
| --- | --- | --- |
| [仅使用技能](SKILL.md) | 在关键进度整理摘要，按可用信号提醒 | 支持技能的助手，或手动采用其中的整理规则 |
| 本机 Codex 程序 | 检查用量、提醒去重、校验摘要、压缩前快照和重置提醒 | 符合上表版本要求的 Python，能读取本机会话记录、支持 Hooks 的 Codex 客户端 |

本机安装会添加一段用户级默认指令和五项事件配置。它不会修改 ChatGPT 账号、手机或网页端设置。仅安装技能也不会为客户端增加 token 读数、磁盘权限或后台服务。

## 安装与验证

1. 在已初始化本机 Codex 的电脑上，进入本项目目录。先阅读 [guard.py](guard.py)，确认你接受它写入的文件和事件。
2. 使用你日常运行 Codex 的普通用户安装。不要使用 `sudo`。

```bash
python3 -I guard.py install
python3 -I guard.py doctor
```

3. 在本机 Codex 的输入框中输入 `/hooks`。只审阅命令指向你自己 `context-guard/guard.py hook` 的以下五项。确认每项均为 Active。其他扩展的事件应独立审阅。
4. 开一个本机 Codex 会话，要求助手“检查上下文用量，若没有读数请说明原因”。在普通终端里直接执行 `check` 可能缺少会话标识，这时可用 `doctor` 或 `demo`。

| 事件 | 触发时机 | 默认处理 |
| --- | --- | --- |
| `UserPromptSubmit` | 提交消息时 | 检查最近一次用量 |
| `Stop` | 回复结束时 | 估算最终回复，待整理项留到下一轮处理 |
| `PostToolUse` | 工具运行后 | 检查用量并去重，达到阈值时提示助手更新摘要 |
| `PreCompact` | 压缩前 | 复制最近一次通过校验的摘要，回读验证 |
| `PostCompact` | 压缩后 | 重置提醒状态，避免旧读数立即触发 |

`doctor` 只核对文件和注册数量。正常安装后，`program_matches`、`instructions_match` 应为 `true`，五个注册计数应各为 `1`。最终是否运行请以客户端 `/hooks` 为准。

## 常用操作

以下命令在项目目录执行。Windows 可在项目目录中用 `py -3.13 -I .\guard.py` 加子命令。macOS 和 Linux 安装后也可将 `guard.py` 替换成 `"${CODEX_HOME:-$HOME/.codex}/context-guard/guard.py"`。

| 命令 | 用途 | 是否需要会话标识 |
| --- | --- | --- |
| `python3 -I guard.py demo` | 演示两档提醒和摘要回读 | 否 |
| `python3 -I guard.py doctor` | 查看版本、程序、指令和事件注册状态 | 否 |
| `python3 -I guard.py status` | 只读查看用量、剩余量和备份是否存在，不消耗提醒 | 是 |
| `python3 -I guard.py check` | 检查用量，登记首次触发的档位 | 是 |
| `python3 -I guard.py thresholds 65 80` | 把默认提醒改为 65% 和 80% | 否 |
| `python3 -I guard.py thresholds 70 85` | 恢复默认档位 | 否 |
| `python3 -I guard.py save` | 通过标准输入保存已筛选的 JSON | 是 |
| `python3 -I guard.py read` | 读取本会话最新摘要，必要时尝试压缩前快照 | 是 |
| `python3 -I guard.py export` | 输出只含格式标记与精简摘要的 JSON，可用 `--out` 新建文件 | 是 |
| `python3 -I guard.py import --file transfer.json` | 只预览指定文件，不写入 | 否 |
| `python3 -I guard.py import --file transfer.json --apply` | 核对后导入当前空会话，已有记录则拒绝覆盖 | 是 |
| `python3 -I guard.py remove` | 撤下默认指令和事件，保留程序、配置备份及摘要 | 否 |

## 一份合格的摘要

例如需求从“做一份综合报告”调整为“只对比两个渠道”，已经核对总数，退款口径还有争议。可以只保存下面四项。

```json
{
  "目标": "对比两个渠道的有效订单数",
  "决定": "仅保留这两个渠道，按下单日期统计",
  "已验证": "各渠道订单总数已与导出表核对",
  "下一步": "确认部分退款是否剔除，再计算转化率"
}
```

每项最多 200 字，合计最多 800 字。同一份内容重复保存不会改动时间。程序只处理提交的摘要，**不会从原始聊天中自动提炼结论**。未提前保存时，压缩事件只报告缺少摘要。

## 使用边界

- 百分比用最近一次有效 token 用量除以模型窗口，向下取整。读数可能滞后。客户端可以提前压缩，也可能跨过两档。
- `percent: null` 表示没有可信读数。此时通过助手按关键进度保存，不推测百分比。
- 记录默认存放在本机用户目录，按会话隔离。`temporary: true` 表示保存在临时位置，可能被系统清理。
- 普通短问答不需要保存摘要。隐私过滤只能降低误写概率，保存前仍需人工或助手先做筛选。
- Windows 使用原生文件锁，macOS 和 Linux 使用 POSIX 文件锁。移动端和网页端使用摘要接续，无法直接运行电脑的 Hooks。

## 自测与更多说明

```bash
python3 -I -m unittest discover -s tests -v
```

[跨平台测试](https://github.com/YangLing-xvil/context-guard/actions/workflows/platforms.yml) 覆盖本机程序和模拟事件。客户端是否已信任事件，请在各自设备上确认。

[完整使用手册](docs/guide.md) 包含升级、无读数排查、摘要恢复、目录权限和卸载说明。[变更记录](CHANGELOG.md) 列出了本版修改。

相关官方文档可查阅 [Codex Hooks](https://learn.chatgpt.com/docs/hooks)、[AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 和 [ChatGPT 技能](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)。
