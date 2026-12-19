# 更新记录

所有重要变化遵循[语义化版本规范](https://semver.org/lang/zh-CN/)。

## [1.1.0] - 2026-12-19

### 修改

- 批准改为绑定当前的 `write-chinese-tutorials` skill，不再使用本插件自拟的审查清单。
- 规范版本覆盖 `SKILL.md` 和 `references/` 下的生效文件，不包含本地备份和缓存。
- 修改写作 skill 后，待审请求和已经签发的批准都会失效。
- 找不到写作 skill 文件时，拒绝提交。
- 配套 skill 只说明提交流程，写作标准统一指向 `$write-chinese-tutorials`。
- 增加仓库级插件清单、Codex 插件市场、安装和安全文档、持续集成以及项目结构测试。
- 平台不支持文件锁时改为拒绝提交，避免 hook 在返回拒绝前报错退出。

## [1.0.0] - 2026-12-19

### 新增

- 首个 Codex 审查门禁，覆盖 `whale editor push` 和 `whale editor changes undo`。
- 用户确认绑定课程内容，批准只能使用一次。
- 对格式错误的命令、复合 shell 命令、过期内容和缺失状态执行失败关闭检查。
- 增加审计日志和 18 项自动化测试。
