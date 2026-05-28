---
name: windows-command-pitfalls
description: Use when Codex is running or composing Windows PowerShell/cmd commands that read, write, transform, or inspect source files, shell scripts, Dockerfiles, UTF-8 files with non-ASCII characters, LF/CRLF line endings, or cross-platform repositories. Helps avoid mojibake, accidental CRLF shebang breakage, PowerShell native-command quirks, and misleading terminal output on Windows.
---

# Windows Command Pitfalls

## Core Rule

Assume Windows shell defaults can corrupt text or mislead diagnostics unless encoding and line endings are made explicit. This matters most for UTF-8 files containing symbols such as `—`, `→`, `✓`, `⚠`, Chinese text, or emoji, and for Linux shell scripts used inside Docker images.

## Encoding Hazards

Do not read and rewrite a UTF-8 source file through PowerShell defaults. In Windows PowerShell 5.x, commands such as `Get-Content -Raw` can decode using the system ANSI code page when no encoding is specified. Rewriting that string as UTF-8 permanently converts valid characters into mojibake such as `â€”`, `â†’`, `âœ“`, or `ï¿½`.

Avoid patterns like:

```powershell
$content = Get-Content file.sh -Raw
$content = $content -replace "`r`n", "`n"
[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))
```

Use byte-preserving or explicit UTF-8 patterns instead:

```powershell
$path = "file.sh"
$content = Get-Content -LiteralPath $path -Raw -Encoding UTF8
$content = $content -replace "`r`n", "`n"
[System.IO.File]::WriteAllText($path, $content, [System.Text.UTF8Encoding]::new($false))
```

For safer line-ending-only changes, prefer byte-level logic when possible:

```powershell
$path = "file.sh"
$bytes = [System.IO.File]::ReadAllBytes($path)
$text = [System.Text.Encoding]::UTF8.GetString($bytes)
$text = $text -replace "`r`n", "`n"
[System.IO.File]::WriteAllText($path, $text, [System.Text.UTF8Encoding]::new($false))
```

## Validate Suspected Mojibake

Check both source bytes and git diff. Terminal display can itself be wrong, so do not trust one view.

Useful checks:

```powershell
git diff -- path/to/file
Select-String -Path path/to/file -Pattern "â€”|â†’|âœ“|ï¿½|\uFFFD"
[byte[]]$b = [System.IO.File]::ReadAllBytes("path/to/file")
($b[0..15] | ForEach-Object { $_.ToString("X2") }) -join " "
```

If `git diff` shows symbols changed from `—`, `→`, `✓`, or `⚠` into mojibake, restore the text from Git or another known-good source before continuing.

## LF/CRLF Hazards

Linux scripts inside Docker need LF line endings. CRLF in a shebang can cause confusing errors such as:

```text
exec /path/to/entrypoint.sh: no such file or directory
```

even when the file exists.

Check line endings:

```powershell
[byte[]]$b = [System.IO.File]::ReadAllBytes("script.sh")
@{
  crlf = (($b | Where-Object { $_ -eq 13 }).Count)
  lf = (($b | Where-Object { $_ -eq 10 }).Count)
}
```

When Git warns `LF will be replaced by CRLF the next time Git touches it`, treat that as a real risk for Docker entrypoints and shell scripts. Consider adding or updating `.gitattributes`, for example:

```gitattributes
*.sh text eol=lf
Dockerfile text eol=lf
```

## Native Command Output

PowerShell can surface native command stderr as `NativeCommandError` even when the process exit code is zero. Docker build progress often triggers noisy PowerShell formatting. Always inspect `$LASTEXITCODE` or the shell command exit code before concluding failure.

For long Docker builds on Windows, capture full logs and return only a tail:

```powershell
$log = Join-Path $env:TEMP "container-build.log"
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
docker build --progress=plain -t image-name . *> $log
$code = $LASTEXITCODE
Get-Content $log -Encoding UTF8 -Tail 160
exit $code
```

## Recovery Pattern

When accidental mojibake is found:

1. Stop further edits to the affected file.
2. Restore the file from `git show HEAD:path/to/file`, another branch, or a backup.
3. Reapply only the intended change using explicit UTF-8 or byte-level operations.
4. Verify with `git diff`, targeted symbol searches, and line-ending byte checks.
5. If the file is a Docker entrypoint or Linux shell script, rebuild the image and validate container startup.
