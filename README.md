# Skill 精选

来源：

- [mattpocock/skills](https://github.com/mattpocock/skills/releases/tag/v1.0.1)
- [playwright-cli](https://github.com/microsoft/playwright-cli/releases/tag/v0.1.15)
- [claude-plugins-official](https://github.com/anthropics/claude-plugins-official)
- [humanizer-zh](https://github.com/bd-dxg/skills/blob/main/humanizer-zh/SKILL.md)（译自 [blader/humanizer](https://github.com/blader/humanizer)）

## 索引

共 41 个 skill，按用途分组。标为「手动」的 skill 设置了 `disable-model-invocation: true`，只能由用户显式调用（如 `/recap`），不会自动触发。

### 需求与规划

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [readback](skills/readback/SKILL.md) | 用自己的话复述目标和要解决的问题，开工前确认双方理解一致 | 手动 |
| [sharpen](skills/sharpen/SKILL.md) | 把任务做深而不是做大：补充专家做法、一手材料、方法和外部检验，再据此重写提示词 | 手动 |
| [grilling](skills/grilling/SKILL.md) | 围绕计划或想法连续追问，检验思路是否站得住 | |
| [grill-me](skills/grill-me/SKILL.md) | 以面试方式连续追问，打磨计划或设计 | 手动 |
| [grill-with-docs](skills/grill-with-docs/SKILL.md) | 同上，过程中产出 ADR 和术语表 | 手动 |
| [facts](skills/facts/SKILL.md) | 用平实语言向工程师说明一件事的关键事实和影响 | 手动 |
| [to-spec](skills/to-spec/SKILL.md) | 把当前对话整理成 spec，发布到 issue tracker | 手动 |
| [to-tickets](skills/to-tickets/SKILL.md) | 把计划或 spec 拆成带阻塞关系的 tracer-bullet 任务单 | 手动 |
| [implement](skills/implement/SKILL.md) | 按 spec 实现 | 手动 |
| [prototype](skills/prototype/SKILL.md) | 写一次性原型，验证状态模型、逻辑或 UI 方向 | |

### 代码质量

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [code-review](skills/code-review/SKILL.md) | 从固定点起审查改动：一边对照规范，一边对照 spec，并行完成后并列汇报 | |
| [ponytail-review](skills/ponytail-review/SKILL.md) | 审查一次改动：逻辑、安全、负载、测试、性能，以及每一行是否必要；读相关代码，不只读 diff | |
| [ponytail-audit](skills/ponytail-audit/SKILL.md) | 审计整个仓库：bug、安全隐患、负载风险、慢路径、可删可并的代码；只出排名报告，不改代码 | |
| [diagnosing-bugs](skills/diagnosing-bugs/SKILL.md) | 疑难 bug 和性能回归的诊断流程 | |
| [tdd](skills/tdd/SKILL.md) | 测试先行，红-绿-重构，含集成测试 | |
| [simplify](skills/simplify/SKILL.md) | 不改变行为的前提下简化代码 | |
| [karpathy-guidelines](skills/karpathy-guidelines/SKILL.md) | 减少 LLM 常见编码错误的行为准则：先想再写、改动精准、把假设说出来、定义可验证的成功标准 | |
| [ponytail](skills/ponytail/SKILL.md) | 偷懒资深开发模式：最小改动解决问题，回复一读就懂，分 lite/full/ultra 三档 | |
| [domain-modeling](skills/domain-modeling/SKILL.md) | 建立并完善领域模型、GLOSSARY.md 和 ADR | |

### 开发流程

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [pr](skills/pr/SKILL.md) | 撰写 PR 描述 | |
| [qtm-commit-code](skills/qtm-commit-code/SKILL.md) | 分批提交代码，需用户指定 | 手动 |
| [handoff](skills/handoff/SKILL.md) | 把对话整理成交接文档，供另一个 agent 接手 | 手动 |
| [recap](skills/recap/SKILL.md) | 用两三句话总结本次会话的最新进展 | 手动 |
| [teach](skills/teach/SKILL.md) | 在当前工作区内教用户一个新技能或概念 | 手动 |

### 表达与呈现

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [asd-ste100-zh](skills/asd-ste100-zh/SKILL.md) | 按 ASD-STE100 简化技术英语的规则写中文技术文字 | |
| [bro](skills/bro/SKILL.md) | 用大白话重述上一条消息，去掉术语 | 手动 |
| [one-pager](skills/one-pager/SKILL.md) | 做一页 HTML：多图少字，用于分享或复盘 | 手动 |

### 写作与文档

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [officecli](skills/officecli/SKILL.md) | 用 CLI 创建、分析、校对和修改 Word、Excel、PPT 文档 | |
| [technical-writing](skills/technical-writing/SKILL.md) | 分层写作标准：Diátaxis 结构、Google 风格、STE 指令规则、Global English | 手动 |
| [humanizer-zh](skills/humanizer-zh/SKILL.md) | 去除 AI 写作痕迹，让文字更自然 | |
| [typst](skills/typst/SKILL.md) | 创建、编辑、调试 Typst 文档和模板，含中文排版与 PDF/HTML 导出 | |
| [writing-for-agents](skills/writing-for-agents/SKILL.md) | 写给 agent 看的文档：skill、AGENTS.md、CLAUDE.md | |

### 语言规范

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [go-modern](skills/go-modern/SKILL.md) | Go 1.23–1.26 新特性、迁移和现代化写法 | |
| [write-c3](skills/write-c3/SKILL.md) | C3 语言编程指导 | |
| [write-odin](skills/write-odin/SKILL.md) | Odin 语言编程指导 | |
| [write-zig](skills/write-zig/SKILL.md) | Zig 语言编程指导 | |
| [system-programming](skills/system-programming/SKILL.md) | TigerBeetle 的系统编程风格：C 和 Odin 的断言、错误处理、内存布局与命名约定 | |

### 前端

| Skill | 说明 | 备注 |
| --- | --- | --- |
| [chrome-devtools-cli](skills/chrome-devtools-cli/SKILL.md) | 用命令行通过 Chrome DevTools 自动化浏览器操作 | |
| [chrome-extensions](skills/chrome-extensions/SKILL.md) | 按 Manifest V3 构建并发布 Chrome 扩展 | |
| [modern-web-guidance](skills/modern-web-guidance/SKILL.md) | 实现前端界面前，先检索现代 Web 最佳实践 | |
| [playwright-cli](skills/playwright-cli/SKILL.md) | 浏览器自动化、页面测试与 Playwright 测试 | |
