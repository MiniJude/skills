# ⑧ 沉淀为 skill / 文档

> 把"这次怎么做的"变成"下次直接能用"，让团队越用越强。

## 记在哪里

- **可复用的做法** → `.agents/skills/<skill>/SKILL.md`（遵循 Agent Skills 规范：`SKILL.md` + YAML frontmatter，目录名 = `name`）。
- **skill 自身的改造、设计、修复** → 该 skill 目录的 `CHANGELOG.md` 与 Git 历史，不写项目的 `.ztone/progress/`。
- **skill 的触发 / 反例 / 质量案例 / 评估报告** → `.ztone/evals/`；沉淀前后都要能重跑关键案例。
- **研究/调研/逆向分析** → `.ztone/research/`（供后续阅读，不自动排期）。
- **架构/契约/部署变化** → `.ztone/docs/`。
- **方向/原则变化** → `.ztone/DIRECTION.md`。
- **重要取舍** → `.ztone/decisions.md`。

## 何时沉淀

- 某个流程/方法被复用两次以上；
- 发现"这类问题的标准解法"；
- 项目复盘，形成可传承的经验。

## skill 的组织建议（主流结构）

```
<skill>/
├── SKILL.md            # 只放"大局观 + 导航"，保持精简
├── CHANGELOG.md        # skill 自身的改造、设计与修复记录
├── references/         # 具体规则/步骤拆分（渐进披露，按需读取）
├── assets/             # 模板、样例等
└── scripts/            # 可执行校验/脚手架（可选）
```

- **SKILL.md 只做地图**：目标、何时用/不用、总流程、导航表、铁律；细节进 `references/`。
- 名字小写字母/数字/连字符，且与目录名一致；`description` 写清"是什么 + 何时用"。

## 完成标志

下次遇到同类项目，AI 只需读 SKILL.md 就能定位到该怎么做；经验不再只留在某个人脑子里。
