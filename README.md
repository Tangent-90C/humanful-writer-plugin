# Datawhale 审查门禁

一个 Codex 插件。它在提交 Datawhale 课程改动前强制停下，要求用户先看清实际差异，再针对当前内容作一次性批准。

本仓库不另写一套写作标准。审批依据直接绑定当前的 `$write-chinese-tutorials` skill。课程内容或写作 skill 任一发生变化，原批准都会失效。

## 它能做什么

- 拦截 Codex 通过 Bash 执行的 `whale editor push` 和 `whale editor changes undo`。
- 未获批准时，返回课程摘要、`write-chinese-tutorials` 路径和版本摘要，以及 `whale editor diff --json` 列出的改动。
- 只接受用户在真实消息中输入的一次性批准口令。
- 批准只能使用一次。每次放行后立即失效。
- 课程文件或写作 skill 的生效文件变化后，批准立即失效。
- 拒绝复合命令、变量、子 shell、shell 包装和间接调用。
- 找不到课程、写作 skill、文件锁或状态文件时，选择拒绝，不放行。

完整承诺和边界见 [GUARANTEE.md](GUARANTEE.md)。

## 运行要求

- 支持插件和生命周期 hook 的 Codex。已在 Codex CLI 0.178.0 上验证。
- `PATH` 中有 Python 3.10 或更高版本。
- 支持 POSIX 文件锁。目前验证平台为 Linux，面向 Linux 和 macOS。
- `PATH` 中有 `whale` 命令。
- 已安装 `write-chinese-tutorials` skill。默认位置是 `~/.codex/skills/write-chinese-tutorials/`。

## 安装

在本地仓库执行：

```bash
codex plugin marketplace add /home/jianuo/CODE/datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

仓库发布到 GitHub 后，也可以用 Git 地址替代本地路径。

打开新的 Codex 会话，执行 `/hooks`，检查并信任 `datawhale-review-gate@datawhale-review-gate` 的两条 hook。桌面版在“设置 > Hooks”中确认。只安装插件不会自动信任非托管 hook。

验证、更新和卸载步骤见 [INSTALL.md](INSTALL.md)。

## 审批流程

1. Codex 运行 `whale editor diff --json`，并按 `$write-chinese-tutorials` 审查改动。
2. Codex 向用户展示真实差异、验证证据、未验证项，以及门禁给出的内容摘要和规范版本摘要。
3. Codex 尝试运行 `whale editor push -m ...`，门禁将其拦下。
4. 用户回复门禁给出的完整口令，例如 `批准发布 12ab34cd56ef`。
5. Codex 可以执行一次刚才被拦下的命令，随后批准立即失效。

hook 把课程摘要、规范摘要、决定和时间写入 `~/.local/state/datawhale-review-gate/audit.jsonl`。记录不包含课程正文、用户消息正文或 whale 凭据。

## 范围和限制

门禁只覆盖 Codex 发出的命令。它无法阻止人或其他程序直接运行 `whale`，也无法拦截 Datawhale 网页里的最终“应用”按钮。一条脚本命令如果本身获准，脚本内部再调用 `whale`，门禁也不会追踪。

门禁可以证明批准对应哪一版课程内容和哪一版写作规范。它无法用程序证明模型真的执行了 `write-chinese-tutorials` 中的每项判断。用户仍需查看实际差异和验证证据。

## 开发

测试只依赖 Python 标准库：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

项目结构：

```text
.codex-plugin/plugin.json          Codex 插件清单
.agents/plugins/marketplace.json   仓库级插件市场，用于直接安装
plugin.json                        通用插件身份信息
hooks/hooks.json                   Codex 生命周期 hook 注册
hooks/review_gate.py               审查门禁实现
skills/datawhale-review-gate/      提交流程说明
tests/                             回归测试和清单检查
GUARANTEE.md                       行为承诺和威胁边界
INSTALL.md                         安装、验证、更新和卸载
CONTRIBUTING.md                    贡献要求
SECURITY.md                        安全问题报告方式
```

修改 hook 行为前，请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。写作标准属于 `write-chinese-tutorials`，不要在本项目中再维护一份简化清单。

## 许可证

MIT。见 [LICENSE](LICENSE)。
