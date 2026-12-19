# 仓库维护要求

修改本仓库时：

- 完成前运行 `python3 -m unittest discover -s tests -p 'test_*.py' -v`。
- 保持 hook 失败关闭。缺少文件、平台不支持文件锁、输入格式错误或状态读取失败时，都必须拒绝提交。
- 批准必须继续绑定课程摘要、当前生效的 `write-chinese-tutorials` 摘要、会话和一次性命令。
- 不得在状态或日志中保存课程正文、用户消息正文、凭据或 `.whale/` 数据。
- 不要把 `write-chinese-tutorials` 的写作标准复制到本仓库。它始终是唯一标准。
- 用户可见的改动需要同步更新 `CHANGELOG.md` 和 `.codex-plugin/plugin.json` 的版本号。
- 保持 `README.md`、`INSTALL.md`、`GUARANTEE.md` 和测试与 hook 行为一致。
