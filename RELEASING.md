# 发布流程

本仓库直接作为 Codex 插件安装。一次发布由一个 Git 标签和对应的插件版本组成。

1. 更新 `.codex-plugin/plugin.json` 中的版本号。
2. 把 `CHANGELOG.md` 中尚未发布的说明移到新的日期版本下。
3. 运行完整检查。

   ```bash
   python3 -m unittest discover -s tests -p 'test_*.py' -v
   ```

4. 在隔离的 Codex 配置目录中测试安装。

   ```bash
   export CODEX_HOME="$(mktemp -d)"
   codex plugin marketplace add /absolute/path/to/datawhale-review-gate
   codex plugin add datawhale-review-gate@datawhale-review-gate
   codex plugin list
   ```

5. 提交发布内容，并创建带签名的附注标签，例如 `v1.2.0`。
6. 推送 Git 仓库和发布说明。

修改 hook 行为、插件内置写作 skill 或版本号时，要在发布说明中提醒用户重新信任 hook。Codex 会要求用户检查更新后的 hook，然后才允许运行。
