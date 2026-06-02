---
name: linear-workflow
description: 通用 Linear 任务协作流程。当用户想查看还有哪些需求或 bug 没做、选择某个 Linear issue 开始开发、同步 issue 状态到 In Progress 或 In Review、根据当前代码改动回写 Linear 时调用。也可在发布流程完成后将已关联的 issue 标记为 Done。
---

# Linear Workflow

这个 skill 负责围绕 Linear issue 拉取待办、开始处理、在仓库内完成实现、验证后把状态推进到 `In Progress` 或 `In Review`。

如果用户要做的是"生成版本日志"或"发布版本"，不要直接使用这个 skill，交给对应项目自己的发布流程。只有当发布流程以 `reason: "release-completed"` 移交已关联 issue 列表时，才由此 skill 批量标记 Done。

## 项目配置

此 skill 是通用模板，不绑定任何固定团队或项目。使用时优先读取 `assets/config.json`，也可以根据用户明确指定的团队、项目、issue key 或当前仓库上下文推断范围。

`assets/config.json` 可以保留示例占位值；安装到具体项目后再改成真实值。

推荐配置：

- `team`: Linear 团队名称或 key，例如 `"This is example team name"`
- `project`: Linear 项目名称，例如 `"This is example project name"`
- `issueKeyPrefix`: 可选，issue key 前缀，例如 `"ENG"`

如果配置仍是示例值或为空：

- 查询前先从用户目标、issue key、仓库名称、已有上下文判断项目范围。
- 仍无法判断时，只询问必要的团队/项目范围。
- 不要擅自操作明显属于其他团队或项目的 issues。

## 适用场景

- 用户问"还有哪些需求没做""看看当前未处理的 bug / feature"
- 用户要求"开始做某个 Linear issue"
- 用户要求"把这个 issue 标成 in progress / in review"
- 你已经完成仓库内修改，需要把结果同步回 Linear

## 可用工具

优先使用当前会话可用的 Linear 能力：

- `list_issues`: 查看待办、按状态/负责人/标签筛选（如支持，传 `includeArchived: false`）
- `get_issue`: 拉取 issue 详情、描述、评论、关联信息
- `save_issue`: 更新 issue 状态、标题、描述等
- `list_teams`: 确认团队
- `list_users`: 确认负责人

**重要**：

- 查询 issues 时必须尽量排除已归档内容；如果工具支持，设置 `includeArchived: false`。
- 如果工具 schema 支持 `project` / `team` 过滤参数，优先传入配置或用户指定的范围。
- 如果工具 schema 不支持范围参数，调用后必须在结果里按团队、项目、issue key、标题上下文过滤。

## 发布后标记 Done

当某个项目的发布流程在 git push 成功后调用此 skill 时，接收以下参数：

- `issueIds`: 需要标记为 Done 的 issue ID 列表（数组）
- `reason`: 触发原因，固定为 `"release-completed"`

执行步骤：

1. 对列表中的每个 issue 调用 `save_issue` 将状态更新为 `Done`
2. 返回操作结果摘要

### 工作流

### 1. 先拉取待办，再决定做哪一个

当用户没有指定 issue id 时：

- 查询当前项目范围内未完成的 issues，**必须过滤掉已归档的 issues**（如工具支持，使用 `includeArchived: false`）
- 优先展示 `Todo`、`Backlog`、`In Progress` 状态
- 简明总结每个 issue 的 `id`、标题、状态、优先级、负责人
- 如果候选很多，只给最相关的几条，不要把整页 Linear 原样倾倒给用户

如果用户已经给了 issue id，例如 `ENG-18`：

- 直接读取该 issue 详情
- 用 issue 标题、描述、评论提炼出本次实现目标、约束和验收点

### 2. 真正开工前再把状态切到 In Progress

只有在"确定现在开始做这个 issue"时才更新状态：

- 如果 issue 还不是 `In Progress`，调用 `save_issue` 将其更新为 `In Progress`
- 如果 issue 已经是 `In Progress`，不要重复改写
- 如果用户只是咨询、评估、读需求，不要抢先改状态

如果需求和代码现状明显冲突：

- 先把冲突点讲清楚
- 必要时建议用户先更新 issue 描述，再开始编码

### 3. 在仓库里实现时，始终以 issue 为主线

- 一次上下文窗口尽量只处理一个主要 issue
- 当前改动如果顺手影响到其他 issue，只把它们记为"可能关联"，不要擅自批量改状态
- issue 描述不完整时，用仓库现状补足，但要明确哪些是推断
- 如果实现过程中发现 issue 实际范围扩大或拆分更合理，明确告诉用户，不要悄悄吞掉额外需求

## 4. 完成后先验证，再推进到 In Review

识别到问题"已经实现"后，不要立刻标记完成，按这个顺序：

1. 汇总本次改动覆盖了什么
2. 运行与改动直接相关的本地验证
3. 告诉用户哪些验证通过了，哪些没跑或跑不了
4. 明确询问用户是否接受当前结果 / 是否视为验证通过

只有在用户明确确认"可以了""验证通过""提交评审"之后：

- 调用 `save_issue` 将状态更新为 `In Review`

不要做的事：

- 不要自动把 issue 标为 `Done`
- 不要把"代码写完"当成"已经发布"
- 不要在没有验证结论时直接推进到 `In Review`

## 状态更新规则

- `Todo` / `Backlog` -> `In Progress`：开始正式处理时
- `In Progress` -> `In Review`：代码和验证都完成，并得到用户确认后
- `In Review` -> `Done`：不属于这个 skill，交给发布或版本日志流程

## 项目约束

- 这是通用 Linear workflow skill，所有实现都必须回到当前仓库真实代码，而不是只按 issue 文案想象
- 与当前仓库改动冲突时，先以实际代码和用户当前目标为准，再决定是否需要回写 Linear
- 如果当前工作明显不值得单独建 issue，就不要为了"流程完整"强行创建新 issue
- **所有 Linear 操作必须限定在本次用户目标对应的团队和项目范围内，不得操作其他项目的 issues**

## 输出要求

对用户的反馈保持简洁，优先给这些信息：

- 当前处理的 issue id 和标题
- 现在处于哪个状态
- 你准备做什么或刚完成什么
- 本地验证结果
- 是否需要用户确认后再推进到 `In Review`

## 示例

### 示例 1：查看待办

用户：

```text
看看还有哪些需求没做
```

你应该：

- 查询未完成 issues
- 返回少量高相关候选
- 引导用户选择一个 issue 进入实现

### 示例 2：开始处理 issue

用户：

```text
开始做 ENG-18
```

你应该：

- 获取 `ENG-18` 详情
- 提炼目标
- 将状态切到 `In Progress`
- 开始在仓库里实现

### 示例 3：实现完成准备提审

用户：

```text
这个问题已经修好了
```

你应该：

- 先汇总改动和验证结果
- 询问用户是否确认通过
- 只有得到确认后，才把 issue 更新到 `In Review`
