---
title: "AI 与质量评估"
type: eval
status: draft
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
authors:
  - model: "<准确模型 ID>"
    role: "初始基线"
    date: "YYYY-MM-DD"
confidence: medium
confidence_note: "评估协议已建立，样例和门槛仍待项目确认"
---

# AI 与质量评估

## 目的

记录 AI、skill、路由、Prompt 和关键产品流程的可重复评估，不用一次人工观感代替质量结论。

## 目录

- `golden-cases.md`：稳定输入、期望结果、标签和最近结果。
- `rubric.md`：评分维度、通过门槛和人工复核规则。
- `reports/`：每次运行的模型、版本、通过率、失败案例和发布判断。

## 运行约定

每次修改模型、Prompt、skill、路由、工具链或输出契约后，重跑受影响的案例；报告必须记录运行时间、代码基线和结论。

## 当前基线

- 样例数量：0
- 最近运行：无
- 发布门槛：待项目确认
