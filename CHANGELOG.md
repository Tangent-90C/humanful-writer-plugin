# 更新记录

所有重要变化遵循[语义化版本规范](https://semver.org/lang/zh-CN/)。

## [1.2.0] - 2026-12-19

### 修改

- 将完整的 `write-chinese-tutorials` skill、案例和 Codex 元数据放入插件仓库，插件不再依赖用户目录中的外部 skill。
- 门禁改为读取和校验插件自带的 `skills/write-chinese-tutorials/`。
- 删除与核心写作 skill 重复的包装 skill，插件只暴露一个审查类 skill。
- 按内置写作 skill 重审 README 和安装说明，修正公开仓库的安装命令、首次阅读所需前提和审批流程顺序。
- 批准改为绑定完整命令摘要。批准后修改命令参数不能复用原批准。
- 补充并发一次性使用、目录选择、元数据隔离和 Codex 安装集成测试。
- 修复 SHA-256 仓库在 GitHub Actions 中无法 checkout 的问题，CI 现在会安装 Codex CLI 并验证插件包。
- 插件清单补充当前 GitHub 仓库地址和版本。

## [1.1.0] - 2026-12-19

### 修改

- 批准改为绑定 `write-chinese-tutorials` skill，不再使用本插件自拟的审查清单。
- 修改写作 skill 后，待审请求和已经签发的批准都会失效。
- 找不到写作 skill 文件时，拒绝提交。
- 增加仓库级插件清单、Codex 插件市场、安装和安全文档、持续集成以及项目结构测试。
- 平台不支持文件锁时改为拒绝提交，避免 hook 在返回拒绝前报错退出。

## [1.0.0] - 2026-12-19

### 新增

- 首个 Codex 审查门禁，覆盖 `whale editor push` 和 `whale editor changes undo`。
- 用户确认绑定课程内容，批准只能使用一次。
- 对格式错误的命令、复合 shell 命令、过期内容和缺失状态执行失败关闭检查。
- 增加审计日志和 18 项自动化测试。
