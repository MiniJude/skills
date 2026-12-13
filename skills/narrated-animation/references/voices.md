# 配音引擎和选声

各类作品共用一套旁白、字幕和画面时钟。正式选声时先确定听众、说话对象、必要语气和口音偏好。用一个听起来像自然对话的完整意思试听，保留真实疑问、转折和回答。已选定音色时按[配音导演](performance.md)做同声试录和全片复听。

## 默认主讲人

三种画面风格共用 [default-voice.json](../assets/default-voice.json)。默认使用 Aiden，中文讲解采用科技播客的紧凑节奏。换全局声音时，把试听选中的单条配置保存进这个文件，下一次运行生效。无需在每个分镜中复制配置。

- `speaker` 选择模型内置的说话人。程序按名称读取模型学到的声音特征。合成语言单独设为 `Chinese`。
- `instruct` 引导普通话发音、速度、语气和停顿，只有本地 1.7B 使用该字段。改变读法时可以保留同一说话人。
- `seed` 固定每段随机采样的起点。相同模型、文本、参数和运行环境有利于复现同一条读法。改稿后停顿、轻重音仍会变化。
- 选择顺序为段内 `speaker`、命令行 `--speaker`、分镜根 `speaker`、环境变量 `NARRATED_QWEN_SPEAKER`、默认配置。段内或全片显式指定的 `instruct` 与 `seed` 分别覆盖缺省值。切到其他说话人时不会自动套用 Aiden 的指令和种子。
- 未指定引擎或音色的新稿走 `auto`。要在另一台机器上严格沿用默认读法，请安装相同版本，显式选 `qwen-local` 和 `1.7B`。交接需要逐字节一致的旧声音时保留原始音频。

## 选用引擎

| 分镜根字段 `engine` | 选择依据 | 计时来源 |
| --- | --- | --- |
| `auto` | 新稿优先选本机已安装且内存够用的 1.7B、0.6B。都没安装且没指定 Qwen 参数时选 Edge | 取决于实际引擎 |
| `qwen-local` | 本地 [Qwen3-TTS CustomVoice](https://github.com/QwenLM/Qwen3-TTS)，可用 CPU。用 `qwen_size` 固定 `1.7B` 或 `0.6B` | 本地中文识别对齐，缺少可靠识别时按有声区间估算 |
| `qwen-cloud` | 明确允许外发并使用付费服务时，调用[百炼北京地域的 Qwen3-TTS Flash](https://help.aliyun.com/zh/model-studio/qwen-tts-api)。从进程环境读 `DASHSCOPE_API_KEY`。只用该服务支持的 `speaker`，缺省 Cherry | 同上 |
| `edge` | 在线轻量方案。旧分镜只指定 Edge 的 `voice` 时仍用原声。要沿用旧稿的晓晓默认声可显式传 `--engine edge`。用 `voice` 和 `rate` | 原生词边界 |
| `recording` | 全片逐段提供本地 `audio`。其他引擎也优先使用段内已有的录音 | 手填 `cuts` 和按秒计算的 `at`、`until` |

- `--engine`、`--qwen-size`、`--speaker` 覆盖分镜根字段。每段的音色、读法或种子优先。正式制作将选项写回项目分镜，避免重跑时漏传参数。更换引擎时移除不适用的选项。
- `auto` 在 Windows 和 Linux 上参考可用内存。保守预算为 1.7B 约 12 GiB、0.6B 约 6 GiB，非硬件最低要求。可用内存不足时给出提示，手动指定大小可越过估算。预算未知时优先已安装的大模型。不会自动下载模型、调用百炼或在合成失败后换服务。
- 在线服务会收到要合成的文字。私密稿始终使用 `--offline`，该参数同时禁止外部图标下载。依赖已就绪时给 uv 也传 `--offline`。禁止把密钥写入分镜、仓库或交付包。

## 安装与检查

模型存放在用户主目录的 `.local/share/narrated-animation`，也可在安装和运行前设置 `NARRATED_ANIMATION_HOME`。每台机器独立安装。只有选择本地模型时才需要安装这套环境。工作目录变量沿用 [SKILL.md](../SKILL.md)。

```powershell
$skill = Join-Path $HOME '.agents/skills/narrated-animation'
$render = Join-Path $skill 'scripts/animate.py'
$setup = Join-Path $skill 'scripts/setup_qwen.py'
python $setup --size 1.7B --align
python $setup --size 1.7B --align --verify
```

安装程序用 uv 创建独立的 Python 3.12 环境。默认装 CPU 版。可在安装时用 `--backend auto` 或 `--backend cu128` 选择兼容的 PyTorch 构建。运行时检查 CUDA 和剩余显存，条件不够就用 CPU。可用 `NARRATED_QWEN_DEVICE=cpu` 强制使用 CPU。首次安装需联网。模型固定到 ModelScope 上的 Qwen 官方版本，文件按 [SHA-256 清单](../assets/qwen-models.json) 校验。`--align` 增加 [sherpa-onnx 中文识别模型](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models)。`--verify` 仅离线检查导入和文件校验值。

小内存机器可只安装 `--size 0.6B`。该版支持预设音色，不能用 `instruct` 控制语气。需要语气指令时选 1.7B。只使用 Edge 或录音时跳过此节。

## 同稿选声

把备选配置写到项目的 `voices.json`。示例中的指令用于同一种场景。想单独比较音色时让各条的指令与种子一致。想比较实用效果时可以分别调整表达，说明差别。

```json
[
  {"speaker":"Aiden"},
  {"speaker":"Ryan","seed":5367,"instruct":"像给朋友解释一个技术问题，标准普通话，轻松连贯，结尾轻轻反问。"},
  {"speaker":"Serena","seed":5367,"instruct":"自然的标准普通话，语速轻快，咬字清楚，像在和朋友聊天。"}
]
```

```powershell
uv run --offline --script $render $story --out $build --audition ./voices.json --qwen-size 1.7B --offline
```

此模式只用本地 Qwen 朗读第一段 `say`，忽略首段录音、分段音色和镜头切换，以列表中的配置为准。接受 2 到 12 条配置。输出逐条 WAV、等响度连听版 `00-listen-all.mp3`、参数文件和含顺序、秒数、响度的 `audition.json`。每条只处理首尾和整体增益，不做语速拉伸。

[预设音色表](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice)中，普通话可先试 Serena、Vivian、Uncle_Fu。Ryan、Aiden、Sohee、Ono_Anna 也可合成中文，先听字音和重音。Dylan 和 Eric 分别带北京、四川方言特点。用户希望普通话自然时，优先避开方言预设。

## 确定讲述方式与验收

1. 把选定配置的 `speaker`、`seed` 和 `instruct` 写到根对象或单段。本地种子范围 0–2147483647。需要换读法时改变种子或调整指令。云端 Flash 只接受音色。保留选定干声，同一组参数在不同硬件上可能有差异。
2. `pace` 决定段间留白。Edge 的 `rate` 按百分比调节。本地 1.7B 的 Aiden 使用默认配置中的语气指令。其他音色未填 `instruct` 时按 `rate` 选择偏快、自然或稍慢的指令。显式指令优先。0.6B 和云端 Flash 保留模型原生语速。项目分镜启用 `brisk` 且有可靠的本地字级时间时，会依波形缩短合成音的长空白。录音和内置布局的 Qwen 段内停顿保持原样。
3. 先运行 `--voice-only`。在 `pacing.json` 看实际引擎、音色、各段时长和长停顿。在 `timeline.json` 检查每段 `speech.timing`。若为 `asr`，复听识别差异和插值处。若为 `estimated`，按有声时间分配的字幕与关键词需要人工复核。可安装对齐模型后用同一缓存重跑，或按[录音规则](storyboard.md#本地录音)改为手动秒数。显式 `--asr-dir` 沿用[语音复核](storyboard.md#复核发音)的运行方式。
4. 相同输出根目录共用 `.voice`。本地 Qwen 在一次运行中只加载一次模型。合成逐段保存，按模型、音色、实际指令、种子和文本复用。修改字幕切点或画面无需重配。试听确认后再制图，三种画面风格都随新音频重算时间轴。
