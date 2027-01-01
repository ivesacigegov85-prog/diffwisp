# Windows x64 · 便携版

[中文首页](../README.zh-CN.md) · [English instructions](#use-the-portable-folder) · [Build from source](#build-from-source) · [组件许可](../THIRD_PARTY.md)

## 打开便携包

1. 将 `diffwisp-0.1.0-windows-x64.zip` 完整解压到自己的目录，打开其中的 `Diffwisp` 文件夹。不要在压缩包预览中直接运行。GitHub 的 **Download ZIP** 是源码，构建方式见下文。
2. 双击 `Demo.cmd` 打开中文订单示例，先体验差异、评分和复制修复提示词。演示不依赖 Git。
3. 双击 `Review.cmd` 选择一个 Git 项目，或把项目文件夹拖到这个文件上。默认比较 HEAD 和当前工作区，包含暂存、未暂存和未忽略的新文件。
4. 报告在默认浏览器中打开。`--open` 会在系统临时目录写入一份 HTML，可能包含代码和路径。敏感项目可用下面的命令明确指定输出目录和 `--no-source`。报告仍含证据和标识符，分享前请检查。

在解压后的 Diffwisp 文件夹中打开 PowerShell，运行以下命令可得到包含多种格式的报告。路径请换成本机的 Git 项目和报告目录。

```powershell
.\diffwisp.cmd scan "D:\my project" --lang zh --no-source --out-dir "D:\review" --open
```

如果 AI 修改前已经有未提交的工作，可先保存本轮起点。快照包含本机 Git 元数据目录下的明文源码，完成后请清理。

```powershell
.\diffwisp.cmd snapshot "D:\my project"
# 在此期间让编程助手修改代码
.\diffwisp.cmd scan "D:\my project" --since before --lang zh --open
.\diffwisp.cmd snapshot "D:\my project" --delete
```

检查真实项目需要本机 Git 2.36 或更高版本。若组织策略禁用了文件选择窗口，可直接使用 `diffwisp.cmd scan`。如果默认浏览器没有自动打开，请用 `--out-dir` 保存报告，再手动打开 `report.html`。

## Use the portable folder

Extract the entire x64 archive into a directory you control. No administrator rights or separate Python installation are needed to run it. Double-click `Demo.cmd` for an offline example or `Review.cmd` to select a Git project. You can also drop a folder on `Review.cmd`. These shortcuts default to Chinese. Switch to **EN** in the report, or use the command line for English.

```powershell
.\diffwisp.cmd demo --open
.\diffwisp.cmd scan "D:\my project" --open
.\diffwisp.cmd serve "D:\my project" --open
.\diffwisp.cmd scan --help
```

The viewer is a standalone local HTML document. The optional `serve` mode keeps a loopback-only process running for **Rescan**. Stop it with Ctrl+C. Treat [saved reports and snapshots](usage.md) as private source. Delete temporary reports after use.

The picker uses Windows PowerShell and Windows Forms. Git 2.36+ is a separate prerequisite for repository scans. On Windows the scanner looks for `git.exe` in absolute PATH entries, then the standard system and per-user Git for Windows locations, then the Codex runtime under `%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\native\git\cmd`. It does not change PATH. Only use environments and Git installations you trust.

## Build from source

Use a trusted checkout with Python 3.11+ and pip. From the project root build the project wheel first, then assemble a Windows x64 archive. The first build requires the network. Release testing should take place on Windows x64.

```powershell
python -m pip wheel --no-deps --wheel-dir dist .
python tools/build_windows.py
python tools/build_windows.py --offline
Get-FileHash .\dist\diffwisp-0.1.0-windows-x64.zip -Algorithm SHA256
```

The assembly step verifies the [runtime and notice digests](../tools/windows.lock.json) and downloads exactly the three [locked parser wheels](../requirements.lock). Its default cache is `dist/windows-cache`. With that cache populated, `--offline` repeats the assembly using local inputs. It fails if an input is missing or altered. A clean build of the project wheel itself still requires an available build backend. Given the same wheel contents, verified inputs, source files and compressor, the builder writes a stable file order and timestamps. Compare its two printed hashes.

The archive preserves dependency metadata and CPython's license, with supplementary notices and upstream inventory under `notices`. See the [license review](../THIRD_PARTY.md#optional-windows-x64-bundle) for the Windows-specific redistribution conditions. This project does not sign the composite ZIP. Verify the provenance of any downloaded executable before opening it.
