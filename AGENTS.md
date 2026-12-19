# 仓库维护要求

修改本仓库时：

- 完成前运行 `python3 -m unittest discover -s tests -p 'test_*.py' -v`。
- 保持 hook 失败关闭。缺少文件、平台不支持文件锁、输入格式错误或状态读取失败时，都必须拒绝提交。
- 提交前必须逐项确认从 skill 原文提取的每个段落和列表项。不得加入聊天批准口令或 `UserPromptSubmit` 流程。
- 逐项结果必须绑定课程摘要、插件内置 `write-chinese-tutorials` 摘要、完整命令摘要，并且只能使用一次。
- 每项必须有具体状态和依据。不要接受空依据或只写“已检查”的占位词。
- 不得在状态、审计或日志中保存课程正文、用户消息正文、逐项依据、凭据或 `.whale/` 数据。
- 写作标准只放在 `skills/write-chinese-tutorials/`。不要在门禁中另写、改写或编号写作规则。
- 用户可见的改动需要同步更新 `CHANGELOG.md` 和 `.codex-plugin/plugin.json` 的版本号。
- 保持 `README.md`、`INSTALL.md`、`GUARANTEE.md` 和测试与 hook 行为一致。
