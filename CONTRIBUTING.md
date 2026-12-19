# 贡献指南

欢迎帮助改进 Datawhale 审查门禁。

## 提交前

运行完整测试：

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

每个拉取请求尽量只解决一件事。只要修改了命令解析、摘要计算、逐项状态、用户界面流程或失败关闭行为，就应补充回归测试。CI 还会在隔离的 `CODEX_HOME` 中安装插件，检查内置 skill 是否被 Codex 发现。

## 设计约束

- `whale editor push` 必须等到内置 `write-chinese-tutorials` 的原文条目逐项确认完成。
- 不要加入聊天口令、`UserPromptSubmit` 或“让用户回复核对通过”的流程。人工核对留在 Datawhale 编辑器。
- 每项结果只能使用一次，并绑定课程内容、插件内置写作 skill 原文和完整命令。
- 缺少原文条目、状态错误、依据为空或只写占位词时，必须拒绝。
- 逐项依据只在内存中校验，不写入审计日志。
- 缺少必要文件、文件锁或状态时，必须拒绝提交。
- 删除内容前不要把浏览器操作或 Codex 之外执行的命令写成插件能够保证的行为。

## 文档和发布

产生用户可见变化时，同步更新 `CHANGELOG.md` 和 `.codex-plugin/plugin.json` 中的版本号。安装、信任或平台行为变化时，同步更新 `README.md` 和 `INSTALL.md`。

版本号遵循语义化版本规范。
