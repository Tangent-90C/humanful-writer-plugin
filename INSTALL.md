# 安装

## 运行要求

- 支持插件和生命周期 hook 的 Codex。本项目在 Codex CLI 0.178.0 上完成验证。
- 终端能运行 `python3`，版本为 3.10 或更高。
- 当前在 Linux 上验证。macOS 尚未实测。Windows 缺少所需文件锁，会拒绝提交。
- `PATH` 中有 `whale`。
- 不需要单独安装 `write-chinese-tutorials`。插件已经自带这个 skill 和 `references/` 案例。

## 从 GitHub 安装

```bash
codex plugin marketplace add Tangent-90C/humanful-writer-plugin
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

插件列表应显示 `datawhale-review-gate@datawhale-review-gate`，当前版本为 `1.2.0`，状态为 `enabled: true`。

## 从本地源码安装

调试插件源码时，直接引用本地仓库。

```bash
codex plugin marketplace add /absolute/path/to/datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

本地插件市场会引用这个目录，请把它放在固定位置。

## 信任 hook

安装插件不会自动信任非托管 hook。

1. 打开新的 Codex 会话。
2. 执行 `/hooks`。
3. 检查 `datawhale-review-gate@datawhale-review-gate` 的 `PreToolUse` 和 `UserPromptSubmit`。
4. 信任这两条 hook。

Codex 桌面版在“设置 > Hooks”中操作。

完成信任后，确认 Codex 能发现 `$datawhale-review-gate:write-chinese-tutorials`。它由插件提供，默认不需要检查 `~/.codex/skills/` 下的同名目录。门禁实际使用的是安装目录内的 `skills/write-chinese-tutorials/`。

## 验证安装

运行项目测试：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

测试使用临时课程目录和临时状态目录，不会向 Datawhale 提交内容。

## 更新

从 GitHub 安装时，先刷新插件市场，再重新安装插件。

```bash
codex plugin marketplace upgrade datawhale-review-gate
codex plugin remove datawhale-review-gate@datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
```

从本地源码安装时，先更新源码，再执行同样的重新安装命令，不需要刷新市场。

hook 定义、脚本或内置写作 skill 变化后，Codex 会重新要求信任。请再次打开 `/hooks` 审查更新后的定义。

## 卸载

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
```

审计记录和临时批准文件保留在 `~/.local/state/datawhale-review-gate/`，卸载不会删除它们。如果不再需要审计记录，可以自行删除该目录。
