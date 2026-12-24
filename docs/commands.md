# 源码安装与命令速查

[返回首页](../README.md) · [下载双击安装包](https://github.com/YangLing-xvil/context-guard/raw/main/downloads/Context-Guard.zip)

以下操作使用完整源码目录。普通用户直接使用首页的安装包即可。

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
| 70% | 首次静默整理节点 |
| 82% | 同档不重复提醒 |
| 85% | 触发复核，摘要与索引一致后返回一次回执 |

看到 `"snapshot_verified": true`，说明演示中保存、读取和快照核对成功。真实会话还需要客户端提供用量事件。

## 两种使用方式

| 使用方式 | 能做什么 | 需要什么 |
| --- | --- | --- |
| [仅使用技能](../SKILL.md) | 在关键进度整理摘要，按可用信号提醒 | 支持技能的助手，或手动采用其中的整理规则 |
| 本机 Codex 程序 | 检查用量、提醒去重、校验摘要、压缩前快照和重置提醒 | 符合上表版本要求的 Python，能读取本机会话记录、支持 Hooks 的 Codex 客户端 |

本机安装会添加一段用户级默认指令和五项事件配置。它不会修改 ChatGPT 账号、手机或网页端设置。仅安装技能也不会为客户端增加 token 读数、磁盘权限或后台服务。

## 安装与验证

1. 在已初始化本机 Codex 的电脑上，进入本项目目录。先阅读 [guard.py](../guard.py)，确认你接受它写入的文件和事件。
2. 使用你日常运行 Codex 的普通用户安装。不要使用 `sudo`。

```bash
python3 -I guard.py install
python3 -I guard.py doctor
```

3. 在本机 Codex 的输入框中输入 `/hooks`。只审阅命令指向你自己 `context-guard/guard.py hook` 的以下五项。确认每项均为 Active。其他扩展的事件应独立审阅。
4. 开一个本机 Codex 会话，要求助手“检查上下文用量，若没有读数请说明原因”。在普通终端里直接执行 `check` 可能缺少会话标识，这时可用 `doctor` 或 `demo`。

| 事件 | 触发时机 | 默认处理 |
| --- | --- | --- |
| `UserPromptSubmit` | 提交消息时 | 检查用量，按权限读取会话摘要、项目知识和通用习惯 |
| `Stop` | 回复结束时 | 静默计量，保留待整理项，不强制追加回复 |
| `PostToolUse` | 工具运行后 | 静默计量并去重，达到节点后登记待整理，不插入指令 |
| `PreCompact` | 压缩前 | 复制最近一次通过校验的摘要，回读验证 |
| `PostCompact` | 压缩后 | 重置提醒状态，避免旧读数立即触发 |

`doctor` 只核对文件和注册数量。正常安装后，`program_matches`、`instructions_match` 应为 `true`，五个注册计数应各为 `1`。最终是否运行请以客户端 `/hooks` 为准。

## 常用操作

以下命令在项目目录执行。Windows 可在项目目录中用 `py -3.13 -I .\guard.py` 加子命令。macOS 和 Linux 安装后也可将 `guard.py` 替换成 `"${CODEX_HOME:-$HOME/.codex}/context-guard/guard.py"`。

| 命令 | 用途 | 是否需要会话标识 |
| --- | --- | --- |
| `python3 -I guard.py center` | 独立记忆中心，跨项目搜索及管理 | 否 |
| `python3 -I guard.py center --manual` | 打印本机临时入口，保持终端运行 | 否 |
| `python3 -I guard.py center --section summary` | 从原项目核对摘要并续接 | 否 |
| `python3 -I guard.py demo` | 演示用量阈值和摘要回读 | 否 |
| `python3 -I guard.py doctor` | 查看版本、程序、指令和事件注册状态 | 否 |
| `python3 -I guard.py status` | 查看用量、备份与 `review_due` 待整理状态，不消耗提醒 | 是 |
| `python3 -I guard.py check` | 检查用量，登记首次触发的档位 | 是 |
| `python3 -I guard.py thresholds 65 80` | 把默认提醒改为 65% 和 80% | 否 |
| `python3 -I guard.py thresholds 70 85` | 恢复默认档位 | 否 |
| `python3 -I guard.py save` | 通过标准输入保存已筛选的 JSON | 是 |
| `python3 -I guard.py reviewed` | 仅在核对过且没有值得保存的新进展时确认 | 是 |
| `python3 -I guard.py pulse` | 工作模式从标准输入读取脱敏 JSON，检查记忆与待整理状态，缺少会话标识时只查询 | 写入时需要 |
| `python3 -I guard.py compact-first on` | 允许在 95% 至不足 100% 时向可用的本地接口请求原会话压缩，仅 macOS / Linux，改用 `off` 关闭 | 否 |
| `python3 -I guard.py rollover on` | 允许在真实用量达到上限、摘要已核对且没有正在进行的压缩时尝试同项目续接，改用 `off` 关闭 | 否 |
| `python3 -I guard.py receipt` | 检查交接状态和项目内会话编号 | 是 |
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

[完整使用手册](guide.md) 包含升级、无读数排查、摘要恢复、目录权限和卸载说明。[变更记录](../CHANGELOG.md) 列出了本版修改。

相关官方文档可查阅 [Codex Hooks](https://learn.chatgpt.com/docs/hooks)、[AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 和 [ChatGPT 技能](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)。
