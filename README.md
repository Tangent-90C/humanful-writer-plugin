# Datawhale 审查门禁

[![CI](https://github.com/Tangent-90C/humanful-writer-plugin/actions/workflows/test.yml/badge.svg)](https://github.com/Tangent-90C/humanful-writer-plugin/actions/workflows/test.yml)
[![License](https://img.shields.io/github/license/Tangent-90C/humanful-writer-plugin)](LICENSE)

Datawhale 审查门禁是一个自包含的 Codex 插件。它会在提交课程改动前停下，要求你查看实际差异，再针对当前内容作一次性批准。

这个仓库叫 `humanful-writer-plugin`，安装后的插件 ID 是 `datawhale-review-gate`。插件自带完整的 `write-chinese-tutorials` skill，包括写作规则和案例。Codex 中会显示为 `$datawhale-review-gate:write-chinese-tutorials`。门禁直接读取这份内置副本，不要求你另外安装同名 skill。

## 运行要求

- 支持插件和生命周期 hook 的 Codex。已在 Codex CLI 0.178.0 上验证。
- 终端能运行 `python3`，版本为 3.10 或更高。
- 当前在 Linux 上验证。macOS 尚未实测。Windows 当前不支持。
- 终端能运行 `whale`。
- Codex 中的 `$datawhale-review-gate:write-chinese-tutorials` 由本插件提供，不需要单独安装。

## 安装

在终端运行：

```bash
codex plugin marketplace add Tangent-90C/humanful-writer-plugin
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

打开新的 Codex 会话，执行 `/hooks`，检查并信任 `datawhale-review-gate@datawhale-review-gate` 的两条 hook。桌面版在“设置 > Hooks”中确认。只安装插件不会自动信任非托管 hook。

从本地源码安装、验证、更新和卸载的步骤见 [INSTALL.md](INSTALL.md)。

## 它检查什么

- Codex 通过 Bash 执行的 `whale editor push` 和 `whale editor changes undo` 会被拦下。
- 每次提交必须有当前内容和当前命令的批准。批准后改动文件或修改命令参数，都必须重新审查。
- 门禁只接受真实用户消息中的口令。代理自己写的、写错的或已经用过的口令都不能放行。
- 复合命令、变量、子 shell、shell 包装和间接调用不能获得批准。

被拦下时，门禁会返回课程内容摘要、插件内 `write-chinese-tutorials` 的路径和版本摘要，以及 `whale editor diff --json` 列出的改动。

找不到课程、内置写作 skill、文件锁或状态文件时，门禁会拒绝提交，不会跳过检查。

完整承诺和边界见 [GUARANTEE.md](GUARANTEE.md)。

## 一次提交流程

1. Codex 尝试运行 `whale editor push -m ...`，门禁将首次提交拦下。
2. Codex 查看实际 diff，并用 `$datawhale-review-gate:write-chinese-tutorials` 审查改动。
3. Codex 向你展示真实差异、验证证据、未验证项，以及课程内容摘要、写作 skill 版本和批准口令。
4. 你核对后，亲自回复完整口令，例如 `批准发布 12ab34cd56ef`。
5. Codex 原样重试刚才被拦下的命令。门禁放行一次，随后批准立即失效。

代理写在回答里的口令不算批准。课程文件或插件内置写作 skill 发生变化后，待审请求和已签发的批准都会失效。

门禁把课程摘要、写作 skill 摘要、决定和时间写入 `~/.local/state/datawhale-review-gate/audit.jsonl`。记录不包含课程正文、用户消息正文或 whale 凭据。

## 插件管不到的地方

门禁只覆盖 Codex 发出的命令。人或其他程序直接在终端运行 `whale`，它看不到。它也无法拦截 Datawhale 网页里的最终“应用”按钮。

如果获准的是一条脚本命令，脚本内部再调用 `whale`，门禁看不到脚本内部的动作。

门禁能证明批准对应哪一版课程内容和哪一版插件内置写作 skill。它无法用程序证明模型确实执行了 skill 中的每项判断，你仍需查看实际差异和验证证据。

## 开发

测试只依赖 Python 标准库：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

项目结构：

```text
.codex-plugin/plugin.json          Codex 插件清单
.github/                           CI、issue 模板和拉取请求检查表
.agents/plugins/marketplace.json   仓库级插件市场，用于直接安装
plugin.json                        通用插件身份信息
hooks/hooks.json                   Codex 生命周期 hook 注册
hooks/review_gate.py               审查门禁实现
skills/write-chinese-tutorials/    随插件发布的写作 skill、案例和 Codex 元数据
tests/                             回归测试和清单检查
GUARANTEE.md                       行为承诺和威胁边界
INSTALL.md                         安装、验证、更新和卸载
CONTRIBUTING.md                    贡献要求
SECURITY.md                        安全问题报告方式
```

修改 hook 行为前，请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。修改写作标准时，直接更新 `skills/write-chinese-tutorials/`，同步更新相关案例和版本记录，不要在门禁文档里另写一套简化规则。

## 许可证

MIT。见 [LICENSE](LICENSE)。
