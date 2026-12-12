---
name: ztone
description: 用 .ztone/ 维护长期项目的方向、需求、技术契约、功能、进度和验收证据，按项目独立启动只读的淘金看板。用于初始化或接手采用 ztone 的项目、查看淘金或功能进度、维护项目记录和评估证据。
license: MIT
metadata:
  category: project-lifecycle
  version: "0.6.0"
  applies_to: new-project-and-compatible-existing
---

# ztone：AI 原生长期项目操作系统

> 目标不是把文档写得更多，而是让一个人和多个 AI 在长周期内持续做对、接得上、找得到证据，并能定期收敛项目记忆。

## 何时使用 / 何时不启用

- **新项目** → 直接采用本 skill，在项目根创建 `.ztone/`。
- **已有项目** → 先读 [`references/old-project-check.md`](references/old-project-check.md)。不符合时不要擅自搬家；可以选择补齐骨架，或建立兼容映射后按现有结构使用。
- **纯一次性脚本 / 临时实验** → 不必启用完整流程，只保留 README、运行方式和必要测试。

## 核心目标

1. **可接续**：新 AI 只读入口、热状态和当前工作集，就能继续推进。
2. **可验证**：产品验收、系统测试、AI skill 评估都有可重复证据。
3. **可回溯**：重要决定记录背景、备选、代价和重新评估条件。
4. **可收敛**：已关闭问题、过期研究、失效证据定期归档，不让记忆无限膨胀。
5. **不造第二套真相**：代码、测试、契约、需求、进度各自有明确边界。

## 项目记录边界

一份用户级 ztone（Windows 默认位于 %USERPROFILE%\.agents\skills\ztone）提供通用规则、模板、维护脚本和看板。每个项目保存自己的资料，由 AGENTS.md 和 README.md 提供接手与启动入口。

所有由 ztone 管理的项目记录都放在项目根 `.ztone/`，包括产品方向、PRD、研究、决策、技术文档、进度、原型、评估和验收证据：

```text
<project>/
├── .ztone/
│   ├── DIRECTION.md          # 产品方向与成功标准
│   ├── prd/                  # 需求、用户旅程、验收标准
│   ├── prototype/            # 可点击原型与原型预览
│   ├── pages/                # 看板的项目自定义 HTML 页面（按需）
│   ├── docs/                 # 已采用的架构、契约、部署与运行手册
│   ├── research/             # 研究、调研、逆向分析与证据
│   ├── decisions.md         # 早期决策；复杂后可拆成 decisions/ADR-*.md
│   ├── progress/             # 热状态、功能清单、问题、archive/
│   ├── evals/                # AI / skill / 路由 / 质量评估与报告
│   ├── evidence/             # 验收、截图、发布和运行证据索引
│   └── assets/               # 项目资料、样例、输入材料
├── AGENTS.md                 # 根入口，只写项目事实与导航
├── README.md                 # 怎么跑、怎么交付、指向 .ztone
├── backend/ · frontend/ …    # 产品代码
└── tests/                    # 产品自动化测试
```

`README.md`、`AGENTS.md` 和根目录代码不属于 ztone 记录，不搬进 `.ztone`；它们只负责入口和运行。不要再创建第二套 `project/`、`docs/` 或 `prototype/` 作为 ztone 资料目录。

## 记录边界：项目内容 vs 工具自身

`.ztone/` 只记录**这个项目本身**：产品方向、需求、原型、技术契约、研究、进度、评估和验收证据。

以下内容**不写入项目 `.ztone/`**：

- ztone skill 自身的改造、设计、规则调整；
- ztone 看板、模板、脚本的 bug 修复与界面优化；
- 其他开发工具的升级与维护记录。

它们记录在用户级安装的 [CHANGELOG.md](CHANGELOG.md) 中。影响项目交付方式、数据格式或验收标准的工具变更，在 `.ztone/decisions.md` 记录相关项目影响。

同理，skill / 看板等工具自身的 bug 不进入 `.ztone/progress/issues.md`，工具改造也不进入项目进度记录。

## 写作与图表

- 每句话都提供新事实、依据或行动。删掉铺垫、重复总结和对图表的复述。
- 文章有配套视频时，将[视频](references/progress.md#markdown-图表和视频)放在文章开头，作为正文的第一个内容块。已有的元数据和文章主标题保留在视频之前。
- 时序、流程、结构和对比能用图讲清时，优先在看板使用 Pele。正文只补必要条件、例外和来源。
- 会话、复盘和验收优先引用关键原话或观察结果，附时间、角色和证据位置，标明摘录与删节。

## 总流程

```text
① 产品方向 → ② 需求与范围 → ③ 可点击原型 → ④ 技术契约
→ ⑤ 目录与脚手架 → ⑥ 按功能块实现 → ⑦ 验证与交付 → ⑧ 沉淀 skill
```

| 步 | 做什么 | 详见 | 产出 / 记录位置 |
|---|---|---|---|
| ① | 明确产品方向、边界、成功标准 | [`00-product-direction.md`](references/00-product-direction.md) | `.ztone/DIRECTION.md` |
| ② | 写可验收需求与用户旅程 | [`01-requirements-prd.md`](references/01-requirements-prd.md) | `.ztone/prd/` |
| ③ | 用原型验证主流程与状态 | [`02-prototype.md`](references/02-prototype.md) | `.ztone/prototype/` |
| ④ | 定架构、接口、数据与安全契约 | [`03-tech-plan.md`](references/03-tech-plan.md) | `.ztone/docs/`、`.ztone/decisions.md` |
| ⑤ | 建根目录、脚手架和运行方式 | [`04-structure-and-scaffold.md`](references/04-structure-and-scaffold.md) | 仓库根 + `.ztone/` |
| ⑥ | 按功能块实现可演示增量 | [`05-implementation.md`](references/05-implementation.md) | 产品代码 + `.ztone/progress/` |
| ⑦ | 测试、验收、评估、交付 | [`06-verify-and-deliver.md`](references/06-verify-and-deliver.md) | `.ztone/evidence/`、`.ztone/evals/` |
| ⑧ | 把可复用做法沉淀为 skill | [`07-distill.md`](references/07-distill.md) | `.agents/skills/` + `.ztone/evals/` |
| 全程 | 维护连续性、评估证据和生命周期 | [`09-continuity-evals-hygiene.md`](references/09-continuity-evals-hygiene.md) | `.ztone/progress/`、`evals/`、`evidence/` |
| · | 研究与文章元数据 | [`08-research-and-metadata.md`](references/08-research-and-metadata.md) | `.ztone/research/`、文章 frontmatter |

## 五条铁律

1. **先定方向，再改实现**：方向或范围变化先改 `.ztone/DIRECTION.md` / PRD，再改代码。
2. **记录决定未来行为的事实**：不记录聊天流水账，不复制 Git 已经保存的代码细节。
3. **每个结论都尽量有证据**：测试、评估、截图、运行结果或外部来源必须可定位。
4. **热状态优先**：接手先读 `AGENTS.md`、`.ztone/progress/STATUS.md`、`.ztone/DIRECTION.md`，再按当前功能读取相关契约，不默认通读历史。
5. **定期收敛**：已关闭问题、过期研究进入 `.ztone/progress/archive/`，重要决策与验收证据不删除，只标记 superseded 或归档。

## 怎么用

- 进入某个阶段时只读对应 reference，不一次加载全部历史。
- 开始一个功能前在 `.ztone/progress/features.md` 确认它的优先级和说明；不要在别的文件再建任务表。
- 完成用户可感知的大功能后，AI 主动审视 `features.md`：已实现就改状态，发现新功能就补条目；删除功能和改优先级先问用户。
- 结束工作时更新 STATUS、问题和证据；改变设计时追加决策。
- 修改模型、Prompt、skill、路由或生成链路后，按 [`09-continuity-evals-hygiene.md`](references/09-continuity-evals-hygiene.md) 重跑评估。
- 使用当前 skill 目录下的 `scripts/maintain.py` 检查项目结构或预演归档。
- 用户说“看淘金 / 看功能 / 看进度 / 打开看板”时，运行当前 skill 目录下的 `scripts/board/server.py --background`，使用该项目的根目录并返回实际地址。启动、查询、停止和目录定位示例见[看板与维护命令](references/progress.md)。
