# 仓库维护要求

修改本仓库时：

- 完成前运行 `python3 -m unittest discover -s tests -p 'test_*.py' -v`。
- 保持 hook 失败关闭。缺少文件、平台不支持文件锁、输入格式错误或状态读取失败时，都必须拒绝提交。
- 批准必须继续绑定课程摘要、插件内置 `write-chinese-tutorials` 的摘要、会话、完整命令摘要和一次性使用。
- 不得在状态或日志中保存课程正文、用户消息正文、凭据或 `.whale/` 数据。
- 写作标准只放在 `skills/write-chinese-tutorials/`。不要在 hook 或说明文档里另建一套并行清单。
- 修改内置写作 skill 时，保持 `references/` 和 `agents/` 目录完整，并同步更新 `CHANGELOG.md`。
- 用户可见的改动需要同步更新 `CHANGELOG.md` 和 `.codex-plugin/plugin.json` 的版本号。
- 保持 `README.md`、`INSTALL.md`、`GUARANTEE.md` 和测试与 hook 行为一致。
