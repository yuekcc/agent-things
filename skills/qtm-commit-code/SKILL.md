---
name: qtm-commit-code
description: 【量子】分批提交代码。用户指定才能使用
disable-model-invocation: true
---

分析代码仓的变更，按业务逻辑分批提交代码。使用中文撰写 commit message。

commit message 模板：

```
<type>(<scope>): <subject>

<body>

<footer>
```

- type 必填，取值：

  | 类型       | 说明                     | 示例场景                 |
  | ---------- | ------------------------ | ------------------------ |
  | `feat`     | 新功能                   | 添加用户注册模块         |
  | `fix`      | 修复缺陷                 | 修复登录页白屏问题       |
  | `docs`     | 文档变更                 | 更新 API 接口文档        |
  | `style`    | 代码格式（不影响逻辑）   | 调整缩进、补充分号       |
  | `refactor` | 重构（非新功能、非修复） | 拆分过长的服务类         |
  | `perf`     | 性能优化                 | 优化首页列表查询速度     |
  | `test`     | 测试相关                 | 补充用户模块单元测试     |
  | `chore`    | 构建/工具/依赖变更       | 升级 webpack 到 v5       |
  | `ci`       | 持续集成配置             | 修改 GitHub Actions 流程 |
  | `revert`   | 回滚提交                 | 回滚 v2.1.0 的登录重构   |

- scope，可选，指本次修改的模块

- subject：必填，用命令的语气一句话说明本次的变更内容

- type + scope + subject 不超过 70 字

- body: 可选，说明这次修改的动机、原因

- footer：可选，本次修改涉及的一些 issue 单或需求单号