# 安装

## 运行要求

- 支持插件和生命周期 hook 的 Codex。本项目在 Codex CLI 0.178.0 上完成验证。
- Python 3.10 或更高版本。hook 命令会调用 `python3`。
- Linux 或 macOS，并提供 `fcntl` 文件锁。不支持的平台会拒绝提交。
- `PATH` 中有 `whale`。
- Codex 中已安装 `write-chinese-tutorials`。默认查找路径是 `~/.codex/skills/write-chinese-tutorials/`。

## 从本地仓库安装

请把仓库放在固定位置，因为本地插件市场会引用该路径。

```bash
codex plugin marketplace add /absolute/path/to/datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

插件列表应显示 `datawhale-review-gate@datawhale-review-gate`，版本为 `1.1.0`，状态为 `enabled: true`。

## 信任 hook

安装插件不会自动信任非托管 hook。

1. 打开新的 Codex 会话。
2. 执行 `/hooks`。
3. 检查 `datawhale-review-gate@datawhale-review-gate` 的 `PreToolUse` 和 `UserPromptSubmit`。
4. 信任这两条 hook。

Codex 桌面版在“设置 > Hooks”中操作。

完成信任后，确认 Codex 能发现本插件的 skill，并确认 `$write-chinese-tutorials` 已经安装。找不到 `write-chinese-tutorials` 时，门禁会拒绝提交，不会跳过审查。

## 验证安装

运行项目测试：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

测试只使用临时课程目录和临时状态目录，不会向 Datawhale 提交内容。

## 更新

先更新本地仓库。Codex 的安装目录是副本，所以修改源码后需要重新安装插件。

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
```

hook 定义或脚本变化后，Codex 会重新要求信任。请再次打开 `/hooks` 审查更新后的定义。

## 卸载

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
```

审计记录和临时批准文件保留在 `~/.local/state/datawhale-review-gate/`，卸载不会删除它们。如果不再需要审计记录，可以自行删除该目录。
