---
title: "验收与发布证据索引"
type: evidence
status: draft
created: "YYYY-MM-DD"
updated: "YYYY-MM-DD"
authors:
  - model: "<准确模型 ID>"
    role: "初始基线"
    date: "YYYY-MM-DD"
confidence: medium
confidence_note: "证据目录已建立，尚未填入项目验收结果"
---

# 验收与发布证据索引

这里记录“如何证明完成”，不复制产品代码和测试实现。

## 证据条目

| ID | 需求 / 功能 | 类型 | 结果 | 运行基线 | 证据路径 | 关联问题 |
|---|---|---|---|---|---|---|

## 约定

- 类型可以是 `test`、`browser`、`screenshot`、`export`、`eval`、`manual`。
- 大文件放临时或外部存储，索引只写稳定路径和校验信息，不写密钥。
- 未通过项必须关联 `.ztone/progress/issues.md` 的问题编号。
