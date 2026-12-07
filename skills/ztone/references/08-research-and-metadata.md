# 研究文档与文章元数据

> 研究是为了“以后还能查到、能判断可不可信”，不是为了立刻排期实现。所有研究、PRD、技术方案、决策记录、评估报告和验收报告都必须留下作者模型与置信度。

## 1. 研究文档放在哪里

**统一放 `.ztone/research/`。**

```
.ztone/
├── research/
│   ├── gamma-tech-stack.md
│   ├── gamma-implementation-blueprint.md
│   └── deck-spec-v1.schema.json
├── prd/
├── decisions.md
└── progress/
```

规则：

- **文件名用 kebab-case**，不要带日期（日期写在元数据里），例如 `gamma-tech-stack.md`。
- **一篇研究一个主题**；配套的 schema、样例、数据文件可以放在同一目录，用相对链接互相引用。
- **研究不自动变成功能**。需要落地时：
  - 结论影响方向 → 更新 `.ztone/DIRECTION.md`；
  - 形成取舍 → 记到 `.ztone/decisions.md`；
  - 要落地 → 在 `.ztone/progress/features.md` 增加功能，并在说明里链接研究文件。
- **不要求马上实现**：研究文档可以长期保持 `status: draft` 或 `status: review`，等真正要用时再升级。
- 看板会自动把 `.ztone/research/*.md` 列在顶栏「研究报告」下，左侧显示每篇报告，不需要手工维护目录。
- 架构图/流程图用 Markdown 的 ```mermaid 代码块写，看板会本地渲染；点击图可全屏放大。

## 2. 文章元数据（frontmatter）

所有**文章型文档**（产品方向、PRD、研究报告、技术方案、决策记录、复盘报告）开头必须有：

```markdown
---
title: Gamma.app PPT 制作技术栈与架构调研
type: research          # direction | prd | research | tech | eval | evidence | decision | report | note
status: draft           # draft | review | confirmed | superseded
created: 2026-11-18
updated: 2026-11-18
authors:
  - model: DeepSeek-v4.1-1017
    role: 初稿
    date: 2026-11-18
confidence: high        # high | medium | low
confidence_note: 官方材料 + 线上产物交叉验证；数据库/队列选型未证实
---
```

字段说明：

| 字段 | 必填 | 说明 |
|---|---|---|
| `title` | 是 | 文章标题；看板左侧用它显示 |
| `type` | 是 | 文章类型，决定看板顶栏归类和标签 |
| `status` | 是 | `draft` 草稿 / `review` 待评审 / `confirmed` 已确认 / `superseded` 已被替代 |
| `created` / `updated` | 是 | `YYYY-MM-DD` |
| `authors` | 是 | 作者列表；AI 写作用 `model`，人写作用 `name` |
| `confidence` | 是 | `high` / `medium` / `low`，表示**结论可信度**，不是文笔质量 |
| `confidence_note` | 建议 | 一句话说明为什么高/中/低，以及哪些没证实 |
| `sources` | 建议 | 外部来源链接列表（YAML 数组） |
| `related` | 可选 | 相关文档路径列表 |

### 作者模型怎么记

- 必须写**准确模型 ID**（例如 `DeepSeek-v4.1-1017`），不要写“AI”“助手”“大模型”。
- 一次会话里 AI 只是小改标点/格式，不必追加；**实质性改写、补写章节、改变结论**时，在 `authors` 里追加一条：

```yaml
authors:
  - model: DeepSeek-v4.1-1017
    role: 初稿
    date: 2026-11-18
  - model: DeepSeek-v4.1-1017
    role: 修订（补充导出链路）
    date: 2026-11-19
```

- 历史文档不知道模型时写 `model: 未记录`，不要猜。
- 人类作者：`- name: 张三` + `role: 评审`。

### 置信度怎么定

| 级别 | 含义 |
|---|---|
| `high` | 官方文档/源码/产物直接证实，关键结论有证据链 |
| `medium` | 有间接证据或强推断，存在 1–2 个未证实点 |
| `low` | 主要是假设、二手信息或样本不足 |

> 读文章的人先看模型、再看置信度；模型不可靠或置信度低时，结论只能当参考。

## 3. 哪些文件不写 frontmatter

`.ztone/progress/` 下的 `STATUS.md`、`features.md`、`issues.md` 是**运行记录**，按各自固定格式写，不加 frontmatter；它们记录的是项目当前状态和功能，不需要单独记录作者。

## 4. 看板行为

- **一级菜单在顶栏**：概览 / 需求 PRD / 研究报告 / 技术方案 / 测试与验收。
- **二级菜单在左侧**：
  - 研究报告 → `.ztone/research/` 下每一篇；
  - 需求 PRD → `.ztone/prd/` 下每一篇；
  - 技术方案 → `.ztone/docs/` 下每一篇；
  - 测试与验收 → `.ztone/evals/` 的用例与评估文章及 `.ztone/evidence/` 的验收记录。左侧逐篇显示标题，点击查看正文。回归用例表和验收证据索引也可打开，评分规则和维护说明仅供维护时参考；
  - 概览 → 产品方向、淘金、当前状态、问题、决策。
- 文章页标题下方显示元数据条：类型 · 模型 · 日期 · 置信度。
- 看板只读，不修改文章。

## 5. 检查清单

- [ ] 研究文档在 `.ztone/research/`。
- [ ] 文章有 frontmatter，`title/type/status/created/updated/authors/confidence` 齐全。
- [ ] 作者模型写的是准确 ID；历史未知写“未记录”。
- [ ] 结论有 `confidence_note`，说明证据与未证实点。
- [ ] 研究要落地时，已链接到 `decisions.md` 或 `features.md`。
