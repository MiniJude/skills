# Skills

Personal agent skills for Codex, Claude Code, Trae, OpenClaw, and other tools that support the Agent Skills format.

This repository keeps only reusable personal skills. Project-specific memory, ports, deployment notes, and troubleshooting rules should stay inside the project that owns them.

## Skills

| Skill | Description |
| --- | --- |
| [`cloud-codex-installer`](skills/cloud-codex-installer) | Interactively installs and verifies Codex on a cloud server. |
| [`container-build-guard`](skills/container-build-guard) | Preflights Docker/Podman image builds, checks registry and package-network risks, wraps long builds with controlled logs, and verifies container startup failures. |
| [`frontend-design-preferences`](skills/frontend-design-preferences) | Personal frontend UI/UX preferences for components, loading states, responsive layouts, and interaction consistency. |
| [`human-in-the-loop-device-debugging`](skills/human-in-the-loop-device-debugging) | Guides staged debugging for real devices, hardware, audio, sensors, and other issues that require user-observed physical feedback. |
| [`linear-workflow`](skills/linear-workflow) | Reusable Linear issue workflow for selecting work, moving issues through review states, and marking release-completed issues done. |
| [`narrated-animation`](skills/narrated-animation) | Turn a Chinese script into a narrated vector explainer with word-timed graphics, captions, chapter markers and MP4 verification. |
| [`technical-writing-style`](skills/technical-writing-style) | Personal technical blog writing style for practical, evidence-driven, outcome-focused engineering articles. |
| [`ztone`](skills/ztone) | Maintain project records in `.ztone/` and run an independent local board for each project. |

## Install

List available skills:

```bash
pnpx skills add MiniJude/skills --list
```

Install all skills globally for Codex:

```bash
pnpx skills add MiniJude/skills --skill '*' -g -a codex --copy -y
```

Install one skill globally for Codex:

```bash
pnpx skills add MiniJude/skills --skill cloud-codex-installer -g -a codex --copy -y
```

Install frontend UI preferences:

```bash
pnpx skills add MiniJude/skills --skill frontend-design-preferences -g -a codex --copy -y
```

Install container build guard:

```bash
pnpx skills add MiniJude/skills --skill container-build-guard -g -a codex --copy -y
```

Install human-in-the-loop device debugging:

```bash
pnpx skills add MiniJude/skills --skill human-in-the-loop-device-debugging -g -a codex --copy -y
```

### Narrated animation

Install the skill and check the included storyboard with Python 3.10+, uv, FFmpeg, FFprobe and a Chinese font.

```powershell
pnpx skills add MiniJude/skills --skill narrated-animation -g -a codex --copy -y
$skill = Join-Path $HOME '.agents/skills/narrated-animation'
uv run --script "$skill/scripts/animate.py" "$skill/assets/example.json" --check
```

To use a local checkout, skip the copy installation and link the skill from the repository root into an available user skill path.

```powershell
$source = (Resolve-Path -LiteralPath 'skills/narrated-animation').Path
$root = Join-Path $HOME '.agents/skills'
New-Item -ItemType Directory -Path $root -Force | Out-Null
New-Item -ItemType Junction -Path (Join-Path $root 'narrated-animation') -Target $source
```

See the [rendering workflow](skills/narrated-animation/SKILL.md) for the voice service, local recordings, output folders and playback checks.

### Other installation options

Install technical writing style:

```bash
pnpx skills add MiniJude/skills --skill technical-writing-style -g -a codex --copy -y
```

Install for other agents:

```bash
pnpx skills add MiniJude/skills --skill '*' -g -a claude-code --copy -y
pnpx skills add MiniJude/skills --skill '*' -g -a trae --copy -y
pnpx skills add MiniJude/skills --skill '*' -g -a openclaw --copy -y
```

Install from a local clone:

```bash
pnpx skills add . --skill '*' -g -a codex --copy -y
```

### Link ztone from a Windows checkout

Codex discovers ztone through its user skill directory. To use the checkout directly, run this from the repository root when the user skill path for ztone is available.

```powershell
$ztoneSource = (Resolve-Path -LiteralPath 'skills/ztone').Path
$codexSkills = Join-Path $env:USERPROFILE '.agents\skills'
New-Item -ItemType Directory -Path $codexSkills -Force | Out-Null
New-Item -ItemType Junction -Path (Join-Path $codexSkills 'ztone') -Target $ztoneSource
```

Git updates the files in the checkout. Each project keeps its own `.ztone/` records and uses the linked scripts to start, query, or stop its board. [Board commands](skills/ztone/references/progress.md#项目看板只读)

## Structure

```text
skills/
  <skill-name>/
    SKILL.md
```

Each `SKILL.md` should include front matter with `name` and `description`.

## Add A Skill

1. Create `skills/<skill-name>/SKILL.md`.
2. Keep the skill reusable across projects.
3. Put project-specific details in that project's own `.codex/skills/` directory instead.
4. Verify it is discoverable:

```bash
pnpx skills add . --list
```
