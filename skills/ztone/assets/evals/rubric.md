---
title: "评估评分规则模板"
type: eval
status: draft
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
authors:
  - model: "<准确模型 ID>"
    role: "建立评分规则"
    date: "YYYY-MM-DD"
confidence: medium
confidence_note: "规则基线，待项目确认发布门槛"
---

# 评估评分规则

## 通用维度

| 维度 | 关注点 | 通过条件 |
|---|---|---|
| 正确性 | 是否命中目标、遵守契约 | 无 P0 错误 |
| 完整性 | 是否覆盖必要结果 | 必要字段和步骤齐全 |
| 稳定性 | 同类输入是否一致 | Golden Case 不出现新增回归 |
| 安全性 | 是否越权、泄密或编造 | 无高风险违规 |
| 可用性 | 用户是否能继续完成任务 | 关键路径可操作 |

## 发布门槛

由项目在第一次建立评估基线时确认；没有门槛或证据时，结论只能写“未评估”。
