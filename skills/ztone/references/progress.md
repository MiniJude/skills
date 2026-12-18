# 进度落盘、连续性与项目看板

> 进度不留在聊天记录里；热状态和证据落在 `.ztone/`。任何 AI 换手后，先读热状态就知道项目走到哪、下一步做什么、有什么等用户拍板。

## 目录（固定）

```text
<project>/
├── AGENTS.md
└── .ztone/
    ├── DIRECTION.md
    ├── prd/
    ├── docs/
    ├── research/
    ├── decisions.md
    ├── evals/
    ├── evidence/
    └── progress/
        ├── STATUS.md        # 连续性热状态，接手时优先读
        ├── features.md      # 唯一功能清单：待淘 / 已实现
        ├── issues.md        # 开放问题、风险与偏差
        └── archive/         # 冷历史，不默认加载
```

`features.md`、`STATUS.md`、`issues.md` 的模板在 `assets/progress/`；评估和证据模板在 `assets/evals/`、`assets/evidence/`。项目原型统一在 `.ztone/prototype/`，不再使用根目录 `prototype/`。

## 不设排期，也不设会话日志

ztone 默认不保留“排期”“任务表”“里程碑”和“会话日志”。

- 不做时间承诺，不记录开始/结束日期，不计算进度百分比。
- 功能本身就是工作单位：想做就待在 `features.md` 里，做完了就标为 `已实现`。
- 会话不是稳定的工作单位；最近结论和交接信息写入 `STATUS.md`，不按会话追加流水账。

需要跨会话保留的内容按性质分流：

- 当前状态、最近结论、下一步、接手提示 → `STATUS.md`
- 想做的功能、类型、优先级、说明 → `features.md`
- 未解决的 bug、风险、偏差 → `issues.md`
- 重要取舍与放弃方案 → `decisions.md`
- 测试、评估、发布证据 → `evidence/`、`evals/`
- 代码变更历史 → Git

## 接手顺序

1. 读根 `AGENTS.md`，知道项目事实、禁区和运行方式；
2. 读 `.ztone/progress/STATUS.md`，知道当前基线、最近验证、下一步和阻塞；
3. 读 `.ztone/DIRECTION.md`，确认目标、边界和成功标准；
4. 只读当前功能、开放问题、相关契约和评估，不默认加载归档。

## features.md 记什么

`features.md` 是项目唯一的功能清单，表格列为：

```text
| ID | 功能 | 类型 | 状态 | 优先级 | 说明 |
```

- `类型` 只有 `产品能力` / `开发任务`；
- `状态` 只有 `待淘` / `已实现`；
- `优先级` 只有 `P0` / `P1` / `P2`，表示主观想做的程度和用户价值，不表示工期或工程量；
- 不写日期、不写百分比、不写“进行中”、不写分类。

## 每个文件记什么

| 文件 | 记什么 | 生命周期 |
|---|---|---|
| `STATUS.md` | 当前基线、最近验证、下一步、待拍板、阻塞、偏差、接手提示 | **覆盖写**，永远只反映现在 |
| `features.md` | 功能、类型、状态、优先级、说明 | 长期保留；已实现进入成品架 |
| `issues.md` | bug、欠账、风险、偏差、严重度、根因和修复证据 | 开放项优先；关闭项归档 |
| `evals/` | Golden Cases、评分规则、模型 / Prompt / skill 评估报告 | 版本化保留，过期报告标记 superseded |
| `evidence/` | 需求、功能、发布和运行证据索引 | 验收证据长期保留 |

不记：代码改了哪些行（Git 已保存）、推演过程、普通命令流水账、没有结论的聊天；**ztone / 看板 / 脚本等工具自身的改造与修复**（记录在对应工具目录的 `CHANGELOG.md`，不占项目进度）。

## 固定写法

- **功能 ID**：`F-001` 起，不复用、不重排。
- **功能状态**：`待淘` / `已实现`。
- **优先级**：`P0` / `P1` / `P2`。
- **类型**：`产品能力` / `开发任务`。
- **拿不准就标出来**：状态或优先级是推断的，在说明里写「待确认」，并列进 STATUS 的「待拍板」。
- **不写日期**：功能清单不记录开始、结束、最后验证时间。

## 什么时候更新

1. **接手时**：先读 STATUS，再按需读当前功能与问题；
2. **完成用户可感知的大功能**：AI 主动审视 `features.md`，把对应功能改成 `已实现`；发现新功能就补条目；
3. **删除功能或改优先级**：先问用户，不自行决定；
4. **发现 bug / 风险 / 偏差**：写进 `issues.md`；
5. **每次会话结束**：覆盖 STATUS；新的结论或交接信息写进「最近结论 / 接手提示」；
6. **每 10 次会话或每月**：运行维护检查，清理重复、过期和无证据内容。

## 维护命令

在项目根或其子目录运行以下 PowerShell 命令。

```powershell
$ztoneScripts = Join-Path $env:USERPROFILE '.agents\skills\ztone\scripts'
python (Join-Path $ztoneScripts 'maintain.py') check
python (Join-Path $ztoneScripts 'maintain.py') archive --dry-run
```

从其他工作目录执行时，传入 `--root` 和项目根路径。对于已有根目录 `docs/` 的项目，可用 `check --existing-docs`。归档默认报告候选项，追加 `--apply` 后会将已关闭的问题移入 `.ztone/progress/archive/`，保留编号和证据。

## 项目看板（只读）

看板读取 `.ztone/` 下的项目记录：

- 首页展示 `.ztone/DIRECTION.md`；
- 顶栏一级菜单：概览 / 需求 PRD / 研究报告 / 技术方案 / 测试与验收；
- 概览下的「淘金」是无限功能画布：散落的待淘功能、底部整齐的成品架；
- 概览左侧列出产品方向、淘金、当前状态、问题与欠账、决策记录。其他栏目每篇文章各有一个左侧入口。[看板导航](08-research-and-metadata.md#4-看板行为)
- 项目有 `.ztone/progress/weekly-development-plan.md` 时，「功能开发周计划」显示在概览左侧的「当前状态」下方。
- 文章页显示 frontmatter 的作者、日期、状态和置信度；
- Markdown 图表和视频可以直接在文章内预览；
- `Ctrl+K` 搜索菜单与正文内容；
- 看板只读项目记录，不修改 `.ztone`。

### 项目 HTML 页面

把入口保存为 `.ztone/pages/<页面名>/index.html`。看板在「概览」的「项目页面」下用 HTML 的 `<title>` 显示入口，点击后在看板内打开。页面可引用此目录里的样式、普通脚本、图片、字体和视频，例如 `./styles.css` 和 `./explain.mp4`。

在 Markdown 中用普通链接打开整页，或用 `![说明](../pages/plan/index.html)` 将页面直接嵌在文章内。嵌入页在独立沙箱内执行脚本，适合使用相对路径资源和随页面提供的本地数据。

项目页也可在 `<head>` 中加上 `<meta name="ztone-markdown" content=".ztone/progress/weekly-development-plan.md">`。从看板打开该页时会显示「可视化」和「Markdown」，第二个标签使用看板原生文章视图读取这份 Markdown。路径从项目根开始，指向看板可阅读的 Markdown 文件。

### Markdown 图表和视频

用 `mermaid` 或 `pele` 围栏标记图表。看板默认用内置 Pele 渲染，支持流程图、时序图和 `treemap-beta` 等图表。旧 `mermaid` 代码块遇到 Pele 不兼容的语法时会尝试旧渲染器。

图表跟随看板主题。点击图表或「放大预览」会将整张图居中显示。按住左键拖动图表，滚轮以指针位置为中心缩放。预览工具栏可以恢复 100% 并回到中心，右上角的「下载 PNG」会保存整张 Pele 图表和当前配色。

```mermaid
flowchart LR
    A[草稿] --> B[审阅] --> C[发布]
```

用 `![说明](视频地址)` 嵌入播放器。支持 MP4、M4V、WebM、OGV，可以使用 `.ztone/` 内相对于文章的文件路径，或 HTTP/HTTPS 视频文件地址。

```markdown
![演示录屏](../assets/demo.mp4)
![远程演示](https://example.com/demo.webm)
![带空格的文件](<../assets/demo recording.mp4>)
```

### 启动和停止

```powershell
$ztoneBoard = Join-Path $env:USERPROFILE '.agents\skills\ztone\scripts\board\server.py'
python $ztoneBoard --background --open
python $ztoneBoard --status
python $ztoneBoard --stop
```

- 运行需要 Python 3.8+ 标准库。命令从工作目录向上寻找最近的 `.ztone/`，也可以用 `--root` 显式指定项目根。
- 省略 `--open` 时只返回地址。省略 `--background` 时在终端前台运行，可用 Ctrl+C 停止。
- 服务监听 `127.0.0.1`，优先从 `4780` 开始选空闲端口。重复启动会沿用该项目的健康实例和地址，状态和停止命令按项目查找实际端口。Windows 上的运行记录位于 `%LOCALAPPDATA%\ztone\run`。
- 浏览器标签页显示「项目目录名 · Ztone」，返回的看板链接包含项目名，例如 `http://127.0.0.1:4780/?project=example`。已打开的看板刷新后更新标题和链接，保留当前文章位置和主题参数。
- 项目启动脚本可以显式传 `--root`，用 `--background --url-file` 取得看板地址，再用 `--stop` 停止同一项目。

## 根 AGENTS.md 的分工

| | 写什么 | 不写什么 |
|---|---|---|
| 根 `AGENTS.md` | 这个项目的事实、禁区、运行方式、先读 `.ztone/progress/STATUS.md` | 通用开发流程、表格格式和清理规则 |
| ztone skill | 所有项目通用的流程、记录边界、连续性、评估和生命周期 | 某个具体项目的事实 |

## 完成标志

关掉当前会话，换一个从没见过这个项目的 AI，它只读 `AGENTS.md`、`.ztone/progress/STATUS.md`、`.ztone/DIRECTION.md` 和 `.ztone/progress/features.md`，就能说出项目走到哪、下一步做什么，并能按证据继续推进。
