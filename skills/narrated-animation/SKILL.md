---
name: narrated-animation
description: 把中文文章、技术方案、教程或讲稿做成有旁白和字幕的原创矢量讲解动画。适合用户要求制作配音动画、把图解做成 MP4、跟随解说卡点、按词逐项展示、优化中文配音与停顿，或给 Markdown 和 ztone 文章配动画时使用。支持本地录音、Edge TTS、Skia 矢量绘制与 FFmpeg 成片验证。
---

# 中文配音动画

交付可播放的 MP4，保留可编辑的分镜和时间轴。默认使用中文晓晓语音、1080p、50 帧/秒、内嵌画面字幕与章节。按用户指定的声音、内容范围和发布位置调整。

## 1. 先把文章改写成能听懂的讲稿

1. 找出观众最想知道的问题。用一个具体例子开场，按因果顺序拆章。复盘时区分已知事实、证据不足的推断和拟议方案。每个问题讲完原因就接上措施和验收方式。
2. 看[示例分镜](assets/example.json)和[分镜字段与卡点规则](references/storyboard.md)。在当前项目的工作目录写一份新的 `story.json`，原文和本项目数据留在项目内。代理负责编辑文稿和设计分镜，渲染器只读取分镜。
3. 一镜讲一个变化，用口语写 `say`，用 `|` 划分画面上的短句。按名词和动作给图形填 `at`，让数据、箭头和结论随讲解出现。把缩写和数字写成自然读法。否定词、数量、条件和结论放在同一条字幕里。
4. 从流程、对照、分组、清单等画面中挑最容易说明当前概念的一种。需要专属图形时，复制脚本到项目工作目录，按[扩展方法](references/storyboard.md#自定义画面)增加绘制函数，保持全局 Skill 可复用。

## 2. 确认配音方式和环境

- 默认由 Edge TTS 在线合成，服务会收到每镜的旁白文本。只提交可对外处理的文案。对敏感材料，先改写为公开例子或使用获准的本地录音与 `--offline`。不把原文、客户标识、日志、凭据和其他内部材料传给语音服务。旁白无法外发又没有录音时，保留分镜并告知缺少哪段本地音频。
- 准备 Python 3.10+、uv、带 libx264、AAC、loudnorm 的 FFmpeg 和 FFprobe，以及覆盖目标文字的字体。入口脚本含依赖声明，优先用 uv 隔离运行。首次解析依赖可能要联网。找不到工具时指定 `--ffmpeg-dir`，缺字时用 `--font` 指向 TTF 或 OTF。
- 以下为 PowerShell 示例。将 `$skill` 指向当前 SKILL.md 所在目录。所有输出写入任务的工作目录，避免放在 Skill 内。其他系统使用相同参数，换成相应的文件路径。

```powershell
$skill = Join-Path $HOME '.agents/skills/narrated-animation'
$render = Join-Path $skill 'scripts/animate.py'
$story = Join-Path $PWD '.work/animation/story.json'
$build = Join-Path $PWD '.work/animation/build'
uv run --script $render $story --check
```

只想试用时，将 `$story` 设为 `Join-Path $skill 'assets/example.json'`。检查只校验分镜、字体和编码工具，不请求语音。

## 3. 按实测时长制作

```powershell
uv run --script $render $story --out $build --stills
uv run --script $render $story --out $build --offline --draft
uv run --script $render $story --out $build --offline
```

- 第一步生成 `voice.wav`、`timeline.json`、`captions.srt`、章节、海报和逐镜联系表。回听旁白，对照 `frames-*.png` 检查标签、数字和字幕。发现歧义，先改稿再合成。若全程用本地录音，第一步也加 `--offline`。
- 第二步输出 960 × 540、25 帧/秒的预览，检查关键词出现时刻和镜头衔接。短片可直接做正式版。最后一步输出 1920 × 1080、50 帧/秒的 `film.mp4`。
- 三次运行共用 `$build/.voice` 内按文本、声音和语速缓存的配音。只改布局或字幕分段时可复用。旁白有变化时，重新执行第一步生成缺失片段。查看每次打印的 `Run` 路径，重复运行会新建带编号的目录。
- 有本地识别模型时，可在各阶段加入[语音复核](references/storyboard.md#复核发音)。核查复述、专有名词、多音字和句末停顿。转写差异要回听确认。

## 4. 验收与交付

1. 查看正式版 `checks.json`。脚本检查完整解码、音视频时长、每帧时间戳、章节、字幕顺序、响度和每镜的音轨偏移。处理所有失败项，复核警告。波形对齐只能证明合成没有引入明显偏移，画面是否讲对仍要看关键帧和回听。
2. 有 Chrome 时，用独立浏览器会话完整播放一次，再检查跳转。下例的 `$movie` 需指向本次实际输出。缺少 Chrome 时用 `--browser` 指定支持 H.264 的 Chromium。优先复用已安装的 Python Playwright，否则使用 uv。

```powershell
$movie = Join-Path $build 'final/film.mp4'
python -c "import playwright.sync_api" 2>$null
if ($LASTEXITCODE -eq 0) {
    python "$skill/scripts/playback.py" $movie
} else {
    uv run --script "$skill/scripts/playback.py" $movie
}
```

3. 按要求将通过验收的 MP4 复制到交付目录。给用户成片链接、时长、验证结果和实际存在的限制。保留分镜、时间轴、可选 SRT、测试报告和录音供后续编辑。不要随成片发布语音缓存和内部材料。
4. 需要配到 ztone 时，按项目约定放入 `.ztone/assets/`，在同级研究目录的文章中写 `![中文配音动画](../assets/文件名.mp4)`，使用真实文件名并核对相对路径。打开本地看板的文章链接，运行 `playback.py "本地文章网址" --selector "#docArticle video"` 验证嵌入播放。只在用户要求时更新文档或对外发布。
