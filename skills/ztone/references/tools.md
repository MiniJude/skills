# 工具清单（按阶段）

> 按需选用；不是每个项目都要全用。工具结果只有在能改变决策、证明验收或帮助接手时才写入 `.ztone/`。

| 阶段 | 可能用到的工具 |
|---|---|
| 澄清需求 | 逐轮提问 / grilling；把模糊想法逼成明确决策 |
| 文档产出 | office-docx / office-xlsx / office-pptx；正式记录放 `.ztone/` |
| 原型 | `.ztone/prototype/` 单文件 HTML + 无头浏览器截图自检 |
| 技术方案 | `.ztone/docs/` 架构图 / 契约表 / 数据模型；`.ztone/decisions.md` 记录取舍 |
| 目录与仓库 | git（init / commit 需用户授权）、`.gitignore`；远端创建和 push 需明确确认 |
| 实现 | 编码 Agent；按功能块小步推进，功能挂说明和验收证据 |
| 验证 | pytest / 前端 typecheck / 浏览器冒烟 / 截图；结果索引到 `.ztone/evidence/` |
| AI 质量 | `.ztone/evals/` Golden Cases、rubric、模型 / Prompt / skill 版本和报告 |
| 生命周期 | 用户级 ztone 的 `scripts/maintain.py check` 和 `archive --dry-run` / `--apply` |
| 外部信息 | 联网搜索（需要时），在 `.ztone/research/` 标注来源、置信度和未证实边界 |
| 交付 | `present` 交付文件；README、`.ztone/evidence/` 和回滚说明 |

## 原则

- 优先用已有 / 轻量工具，别为工具而工具；
- 密钥只走环境变量；任何产出都不得包含真实密钥；
- 默认先检查、预演，再应用归档或其他可能改变记录的动作；
- 不把工具输出原样倾倒进长期记录，先提炼结论、证据和下一步。
