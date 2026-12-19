# Datawhale 审查门禁

[![CI](https://github.com/Tangent-90C/humanful-writer-plugin/actions/workflows/test.yml/badge.svg)](https://github.com/Tangent-90C/humanful-writer-plugin/actions/workflows/test.yml)
[![License](https://img.shields.io/github/license/Tangent-90C/humanful-writer-plugin)](LICENSE)

Datawhale 审查门禁是一个自包含的 Codex 插件。Codex 准备提交课程改动时，门禁会逐字读取插件内置的 `write-chinese-tutorials`，从原文提取每个原则段落和列表项，要求 Codex 逐项确认并提交依据。原文条目没有完整确认时，提交不会执行。

人工核对发生在 Datawhale 编辑器里。插件不再要求用户在聊天里回复“批准”“核对通过”或类似口令。

这个仓库叫 `humanful-writer-plugin`，安装后的插件 ID 是 `datawhale-review-gate`。插件自带完整的 `write-chinese-tutorials` skill 和参考案例。Codex 中会显示为 `$datawhale-review-gate:write-chinese-tutorials`。

## 运行要求

- 支持插件和生命周期 hook 的 Codex。已在 Codex CLI 0.178.0 上验证。
- 终端能运行 `python3`，版本为 3.10 或更高。
- 当前在 Linux 上验证。macOS 尚未实测。Windows 当前不支持。
- 终端能运行 `whale`。
- 不需要单独安装 `write-chinese-tutorials`。

## 安装

在终端运行：

```bash
codex plugin marketplace add Tangent-90C/humanful-writer-plugin
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

打开新的 Codex 会话，执行 `/hooks`，检查并信任 `datawhale-review-gate@datawhale-review-gate` 的 `PreToolUse` hook。桌面版在“设置 > Hooks”中确认。只安装插件不会自动信任非托管 hook。

从本地源码安装、验证、更新和卸载的步骤见 [INSTALL.md](INSTALL.md)。

## 门禁要求什么

- 拦截 Codex 通过 Bash 执行的 `whale editor push` 和 `whale editor changes undo`。
- 直接读取 skill 原文，提取每个原则段落和列表项。门禁不另写或改写写作规则。
- 要求 Codex 对每个提取出的原文条目提交一次结果，不能遗漏或重复。
- 每项必须给出 `pass`、`fixed` 或 `not_applicable`，不能留空。
- 每项必须填写具体依据，例如改动位置、实际观察或验证结果。只写“已检查”“通过”不能记录。
- 历史案例索引和“提交前逐项确认”的流程说明不作为写作规则提取。
- 课程内容、插件内置写作 skill 或命令任一发生变化，已经记录的逐项结果都会失效。
- 一次完整检查只放行一次刚才被拦下的命令。
- 拒绝复合命令、变量、子 shell、shell 包装和间接调用。
- 没有待审查请求、缺少原文条目、证据字段无效或读取失败时，拒绝提交。

被拦下时，门禁会返回课程内容摘要、插件内 `write-chinese-tutorials` 的路径和版本摘要、待审改动，以及逐字提取的必须确认条目。

完整承诺和边界见 [GUARANTEE.md](GUARANTEE.md)。

## 一次提交流程

1. Codex 尝试运行 `whale editor push -m ...`，门禁将首次提交拦下。
2. Codex 查看实际 diff，并用 `$datawhale-review-gate:write-chinese-tutorials` 检查每个问题。
3. Codex 把每个原文条目的结果和依据通过 `submit-review` 命令交给门禁。
4. 门禁核对原文条目是否完整、内容是否仍一致，以及命令是否仍是同一条。
5. 全部通过后，Codex 可以原样重试一次刚才的命令。
6. 修改进入 Datawhale 编辑器后，由你在编辑器里核对并决定是否应用。

代理不能只写“已按 skill 检查”，也不应向用户索要聊天里的批准。你在聊天里回复“批准”不会作为审查依据，本插件也没有这样的批准入口。

门禁把课程摘要、写作 skill 摘要、命令摘要、原文条目状态和决定写入 `~/.local/state/datawhale-review-gate/audit.jsonl`。记录不包含课程正文、用户消息正文、逐项依据或 whale 凭据。

## 插件管不到的地方

门禁只覆盖 Codex 发出的命令。人或其他程序直接在终端运行 `whale`，它看不到。它也无法拦截 Datawhale 网页里的最终“应用”按钮。

如果获准运行的是脚本命令，脚本内部再调用 `whale`，门禁看不到脚本内部动作。

门禁会核对每项状态和依据是否已填写，不能判断模型写的依据是否诚实。Datawhale 编辑器里的人工核对仍然是最后一道检查。

`whale editor push` 对已有文档提交待确认提议，新建文档会直接进入目录。最终是否应用已有文档仍由用户在 Datawhale 编辑器里决定。

## 开发

测试只依赖 Python 标准库。CI 会额外安装 Codex CLI，验证插件市场和内置 skill：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

项目结构：

```text
.codex-plugin/plugin.json          Codex 插件清单
.agents/plugins/marketplace.json   仓库级插件市场，用于直接安装
plugin.json                        通用插件身份信息
.github/                           CI、issue 模板和拉取请求检查表
hooks/hooks.json                   只注册 PreToolUse
hooks/review_gate.py               原文条目门禁
skills/write-chinese-tutorials/    原始写作 skill、案例和 Codex 元数据
tests/                             回归测试、原文条目提取和 Codex 安装测试
GUARANTEE.md                       行为承诺和威胁边界
INSTALL.md                         安装、验证、更新和卸载
CONTRIBUTING.md                    贡献要求
SECURITY.md                        安全问题报告方式
```

修改门禁行为前，请先读 [CONTRIBUTING.md](CONTRIBUTING.md)。修改写作标准时，直接更新 `skills/write-chinese-tutorials/`，同步更新相关案例和版本记录。

## 许可证

MIT。见 [LICENSE](LICENSE)。
