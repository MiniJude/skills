# ⑤ 目录结构与脚手架

> 一次把“东西该放哪、怎么跑、怎么入库”定好，之后不再为琐碎纠结；项目记录统一收进 `.ztone/`。

## 通用骨架

```text
<project>/
├── README.md                # 怎么跑、怎么交付、目录入口
├── AGENTS.md                # 给任何 AI 的项目事实与接手顺序
├── .agents/skills/          # 可复用 skill 实现；skill 自身演进记在各 skill 的 CHANGELOG.md
├── .ztone/                  # ztone 唯一项目记录目录
│   ├── DIRECTION.md         # 产品方向、边界、成功标准
│   ├── prd/                 # 需求、用户旅程、验收标准
│   ├── prototype/           # 可点击原型与预览
│   ├── docs/                # 架构、接口契约、数据、安全、部署
│   ├── research/            # 研究、调研、逆向分析与来源
│   ├── decisions.md         # 早期决策；复杂后可拆成 decisions/
│   ├── progress/            # STATUS、功能清单、问题、archive/
│   ├── evals/               # AI / skill / 路由 / 质量评估
│   ├── evidence/            # 验收、发布和运行证据索引
│   └── assets/              # 参考资料、样例、输入材料
├── backend/ · frontend/ …   # 产品代码
├── tests/                   # 产品自动化测试
└── scripts/                 # 产品启动、构建、运维脚本
```

README、AGENTS、产品代码和测试不属于 ztone 记录；它们可以留在根目录。不要创建平行的 `project/`、`docs/` 或 `prototype/` 作为项目资料目录。

## 什么记在哪里

- **产品方向 / 理念 / 成功标准** → `.ztone/DIRECTION.md`
- **详细需求 / 用户 / 场景 / 验收（FR）** → `.ztone/prd/`
- **研究 / 调研 / 逆向分析 / 技术选型对比** → `.ztone/research/`
- **重要决策与放弃的方案** → `.ztone/decisions.md` 或 `.ztone/decisions/`
- **接口契约 / 架构 / 数据 / 安全 / 部署** → `.ztone/docs/`
- **可点击原型** → `.ztone/prototype/`
- **AI / skill / 路由 / 质量评估** → `.ztone/evals/`
- **验收 / 发布 / 运行证据** → `.ztone/evidence/`
- **做到哪了 / 下一步 / 待拍板 / 已知问题** → `.ztone/progress/`
- **可复用的做法** → `.agents/skills/<skill>/SKILL.md`
- **skill 自身的改造与修复** → 该 skill 目录的 `CHANGELOG.md`，不写 `.ztone/`
- **怎么跑起来** → `README.md`
- **临时产物 / 缓存 / 密钥** → `.gitignore`；密钥只走环境变量

## 脚手架清单

- [ ] `.gitignore` 先配好：依赖目录、构建产物、临时目录、`.env`、密钥和评估临时输出。
- [ ] `.env.example` 给变量样例；真实 `.env` 不入库。
- [ ] `README.md`、`AGENTS.md` 写清运行方式和 `.ztone` 接手顺序。
- [ ] 从 skill 的 `assets/` 创建 `.ztone/DIRECTION.md`、README 和 AGENTS。
- [ ] 创建 `.ztone/prd/`、`.ztone/research/`、`.ztone/docs/`、`.ztone/prototype/`。
- [ ] 从 `assets/progress/` 创建三个进度文件（`STATUS.md`、`features.md`、`issues.md`）与 `progress/archive/`。
- [ ] 创建 `.ztone/evals/`：README、golden cases、rubric、reports/。
- [ ] 创建 `.ztone/evidence/`：验收和发布证据索引。
- [ ] 启动脚本顺带启动只读看板；停止脚本一并停掉。看板失败只提示，不影响主服务。
- [ ] 用用户级 ztone 的 `scripts/maintain.py check` 检查项目结构、文章元数据和状态。
- [ ] **Git 提交、远端创建、推送必须得到用户明确授权**；不要把 `git commit`、`gh repo create` 或 `push` 当作默认脚手架动作。

## 完成标志

任何成员按 README 能跑起来；任何 AI 只读 AGENTS、热状态和方向即可接手；所有 ztone 记录只在 `.ztone/` 有一套真源；关键功能、AI 行为和评估都有可定位证据。
