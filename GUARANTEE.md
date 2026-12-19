# Datawhale 审查门禁保证书

这份保证书约束的是会产生后果的提交动作。它依据的唯一写作规范是当前 `$write-chinese-tutorials` 及其附件，不使用本插件自创的第二套写作标准。

在启用、信任本插件后，Codex 每次尝试运行 `whale editor push` 或 `whale editor changes undo`，都会先经过强制检查。没有绑定当前课程内容和当前 `write-chinese-tutorials` 版本的批准，命令不会执行。

## 审批依据

默认依据目录是 `$CODEX_HOME/skills/write-chinese-tutorials/`，通常是 `~/.codex/skills/write-chinese-tutorials/`。

门禁对 `SKILL.md` 和 `references/` 下的非备份活动文件计算版本摘要。拒绝原因会显示规范路径和版本摘要。用户批准时，同时绑定课程内容摘要与规范版本摘要。两者任一发生变化，旧批准立即失效。这样，规范更新后不会继续沿用旧规范作出的批准。

## 具体保证

- **失败关闭。** 找不到课程目录、找不到 `write-chinese-tutorials` skill、读取文件失败、无法计算摘要或 hook 自身出错，都会拒绝提交。
- **只绑定一个规范。** `write-chinese-tutorials` 是写作审查依据。本插件只说明流程，不再复制或另写一份会分叉的写作清单。
- **绑定当前内容。** 课程摘要覆盖课程目录里的文件内容、文件名和符号链接目标，排除 `.whale`、版本库和缓存目录。
- **只接受真的用户输入。** `UserPromptSubmit` 只处理你亲自提交的消息。代理写在回答里的口令不会登记为批准。
- **一次性使用。** 一次批准只能放行一次命令。命令执行后批准立即删除。
- **只允许一个直接动作。** 管道、重定向、`cd` 串联、变量、子 shell、shell 包装和多个提交动作都不能获得批准。
- **保留审计。** 每次拒绝、批准和放行都会写入 `~/.local/state/datawhale-review-gate/audit.jsonl`。记录包含课程摘要和规范摘要，不含课程正文、消息正文或 whale 令牌。
- **不碰登录凭据。** 插件不读取或复制 `.whale/` 和 whale 的令牌文件。

## 它能保证到哪里

门禁能证明批准针对的是哪一份课程内容和哪一版 `write-chinese-tutorials`。它不能证明代理在文字报告里说的每句话都真实，也不能替代用户查看实际差异。审查 skill 因此要求代理展示真实 diff、实际运行过的验证和未覆盖项。

下面这些路径不在 Codex 插件的控制范围内：

- 你或其他程序在终端直接运行 whale。
- 浏览器里在 Datawhale 编辑器点击最终“应用”。
- 代理使用 `--dangerously-bypass-hook-trust`，删除或禁用插件，或通过未经过 hook 的外部服务提交。
- 代理先写一个脚本，再让脚本内部调用 whale。门禁会检查脚本启动命令，不会追踪脚本内部的所有行为。

如果要在 Datawhale 网页最终应用时也强制经过 `write-chinese-tutorials` 审查，需要浏览器扩展或 Datawhale 服务端审批机制。

## 首次启用

安装插件后，Codex 不会自动信任非托管 hook。打开新会话，在 `/hooks` 中检查本插件的两条 hook 并确认信任。桌面版在 Settings > Hooks 中确认。插件脚本或 `write-chinese-tutorials` 更新后，旧审查和旧批准都不能继续沿用。
