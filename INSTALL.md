# 安装

## 运行要求

- 支持插件和生命周期 hook 的 Codex。本项目在 Codex CLI 0.178.0 上完成验证。
- 终端能运行 `python3`，版本为 3.10 或更高。
- 当前在 Linux 上验证。macOS 尚未实测。Windows 缺少所需文件锁，会拒绝提交。
- `PATH` 中有 `whale`。
- 不需要单独安装 `write-chinese-tutorials`。插件自带 skill 原文和 `references/` 案例。

## 从 GitHub 安装

```bash
codex plugin marketplace add Tangent-90C/humanful-writer-plugin
codex plugin add datawhale-review-gate@datawhale-review-gate
codex plugin list
```

插件列表应显示 `datawhale-review-gate@datawhale-review-gate`，当前版本为 `1.4.2`，状态为 `enabled: true`。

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
3. 检查 `datawhale-review-gate@datawhale-review-gate` 的 `PreToolUse` hook。
4. 信任这条 hook。

Codex 桌面版在“设置 > Hooks”中操作。

插件只注册 `PreToolUse` hook，在命令执行前检查逐项结果。人工核对在 Datawhale 编辑器里进行。

## 验证安装

运行项目测试：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

装有 Codex CLI 时，测试还会在隔离的 `CODEX_HOME` 中安装插件，并确认 `datawhale-review-gate:write-chinese-tutorials` 能被发现。测试不会向 Datawhale 提交内容。

## 更新

从 GitHub 安装时，先刷新插件市场，再重新安装插件。

```bash
codex plugin marketplace upgrade datawhale-review-gate
codex plugin remove datawhale-review-gate@datawhale-review-gate
codex plugin add datawhale-review-gate@datawhale-review-gate
```

从本地源码安装时，先更新源码，再执行同样的重新安装命令，不需要刷新市场。

hook 定义、脚本或内置写作 skill 变化后，Codex 会重新要求信任。请再次打开 `/hooks` 检查更新后的 hook。

## 卸载

```bash
codex plugin remove datawhale-review-gate@datawhale-review-gate
```

状态和审计记录保留在 `~/.local/state/datawhale-review-gate/`。确认不需要保留记录时，可以自行删除该目录。
