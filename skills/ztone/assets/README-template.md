# <项目名>

> <一句话说清这是什么东西、给谁用>

- 产品方向（指南针）：[`.ztone/DIRECTION.md`](.ztone/DIRECTION.md)
- 产品需求文档：[`.ztone/prd/`](.ztone/prd/)

## 快速开始

```bash
<安装与启动命令>
```

## 本地开发

```bash
<本地运行步骤>
```

## 当前进度

见 [`.ztone/progress/STATUS.md`](.ztone/progress/STATUS.md)。安装用户级 ztone 后，在本项目中用 PowerShell 打开淘金看板。

```powershell
$ztoneBoard = Join-Path $env:USERPROFILE '.agents\skills\ztone\scripts\board\server.py'
python $ztoneBoard --background --open
```

## 目录导航

| 目录 | 作用 |
|---|---|
| `.ztone/DIRECTION.md` | 产品方向与成功标准 |
| `.ztone/prd/` | 产品需求与验收标准 |
| `.ztone/prototype/` | 可点击原型与预览 |
| `.ztone/docs/` | 技术方案、契约、部署与运行手册 |
| `.ztone/research/` | 研究、调研与外部证据 |
| `.ztone/progress/` | 热状态、功能清单、问题、归档 |
| `.ztone/evals/` | AI / skill / 路由 / 质量评估 |
| `.ztone/evidence/` | 验收、发布和运行证据索引 |
| `~/.agents/skills/ztone/` | 用户级 ztone 规则、模板和看板 |
| `AGENTS.md` | 给 AI 的项目入口指引 |

## 约定

- 密钥只放环境变量 / `.env`，不入库。
- `.ztone` 是唯一项目记录目录，不再创建平行的 `project/`、`docs/`、`prototype/` 记录目录。
