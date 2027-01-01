# Diffwisp

[![CI](https://github.com/ivesacigegov85-prog/diffwisp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ivesacigegov85-prog/diffwisp/actions/workflows/ci.yml)　Python 3.11+ · Git 2.36+ · [MIT](LICENSE)

**让 AI 改完代码后，先看看这次改动带来了什么。**

Diffwisp 在本机读取两个 Git 快照，找出新增、仍然存在、已解决和无法复核的问题。点开具体代码，核对证据，再把已确认的问题一键复制给 Codex、Claude Code、Cursor 或 Gemini CLI。核心检测无需购买 AI 服务，也无需注册账号。

[English](README.md) · [示例报告](examples/review.zh-CN.md) · [规则目录](docs/rules.md) · [计分办法](docs/scoring.md) · [插件示例](examples/plugin.py) · [竞品调研](COMPETITOR_ANALYSIS.md)

![Diffwisp 示例展示被删掉的重试逻辑及其行号和判断依据](docs/review.svg)

## 三步上手

有 [Windows x64 便携包](docs/windows.md) 时，先完整解压，再双击 `Demo.cmd` 体验演示，或双击 `Review.cmd` 选择本机仓库。运行便携包无需另装 Python。

使用常规命令行安装需要 Python 3.11 或更高版本，以及 Git 2.36 或更高版本。建议在虚拟环境中安装。Windows 没有 `python` 命令时可以使用 `py`。

```sh
python -m pip install "git+https://github.com/ivesacigegov85-prog/diffwisp.git"
diffwisp demo --lang zh --open
```

第一步用内置的模拟订单项目熟悉界面。示例不会改动你的仓库。也可以下载[单文件 HTML 报告](examples/review.html)，在浏览器里打开后点击右上角“中文”。

第二步进入自己的 Git 项目，在 AI 完成修改后执行一次检查。

```sh
diffwisp --lang zh --open
```

第三步查看“问题”里的证据、代码差异、修复建议与验收条件。点击“复制修复提示词”，粘贴给你的编程助手。提示词只包含新增且可以确认的观察结果。工具不会代你发送代码或自动修改文件。

频繁迭代时可以运行 `diffwisp serve --lang zh --open`，每轮改完点“重新扫描”。服务只监听本机回环地址，用 Ctrl+C 停止。

## AI 接手前已经有未提交改动

开始前运行 `diffwisp snapshot`，保存当前工作区作为本轮基准。AI 修改完成后只比较这一轮的变化。

```sh
diffwisp snapshot
# 等编程助手完成修改
diffwisp --since before --lang zh --open
```

快照保存在当前工作区的 Git 元数据目录，含未提交的可读明文源码和基准提交引用。它不会创建提交、切换分支或修改暂存区。始终在本机保管，完成后可以运行 `diffwisp snapshot --delete` 清理。多轮任务可以通过 `--name` 分别命名。快照记录的是两个时间点的差异，无法区分这段时间由谁编辑。

## 常用场景

| 目标 | 命令 |
| --- | --- |
| 检查未提交的全部改动，含未被忽略或排除的未跟踪文件 | `diffwisp` |
| 只看已暂存的修改 | `diffwisp --staged` |
| 检查指定提交，包括首次提交 | `diffwisp --commit HEAD` |
| 对比两个分支的最新提交 | `diffwisp --base main --head feature` |
| 从共同祖先起看当前分支 | `diffwisp --base origin/main --merge-base` |
| 显式联网拉取 PR 42 并对比 | `diffwisp --pr 42 --base origin/main --fetch-pr` |
| 已有 PR 分支，离线对比 | `diffwisp --pr 42 --base main --head pr/42` |
| 在另一个目录生成完整报告 | `diffwisp scan ../project --lang zh --out-dir diffwisp-reports` |
| 生成可复制的修复任务 | `diffwisp --format prompt --lang zh -o diffwisp-reports/fix.md` |
| 本地保存历次汇总 | `diffwisp --save-history .diffwisp/history.sqlite` |
| 查看最近的汇总 | `diffwisp history .diffwisp/history.sqlite` |

PR 的 `--base` 要指向实际目标分支。普通扫描不会主动拉取远程内容。比较两个已提交版本时不会混入工作区改动。

## 检测范围

- **Python** 使用 AST 和符号表。**JavaScript、JSX、TypeScript、TSX** 使用 Tree-sitter。其他语言仍可查看差异，也能通过插件扩展。
- **29 条内置规则**覆盖无效导入、虚构调用、重复实现、未使用变量、空函数、占位逻辑、无条件返回成功、异常处理、硬编码、测试删除、配置冲突和接口文档漂移等风险。
- **判断有边界。** 未在清单中声明、指定安装目录中缺少包、仓库里找不到相对路径是三种不同情况。可以用 `--python-site 目录` 或 `--node-modules 目录` 指定环境清单。工具不会导入被检查的包。
- **前后对比**会保留删除行的原坐标。原有告警仅仅移动行号不会变成新问题。解析失败时，之前的问题可能变为“无法复核”。
- **六维评分**的默认权重是正确性 30、可维护性 20、可靠性 20、测试完整性 15、性能表现 10、文档完整性 5。每项扣分可展开复核。没有评估条件的维度不记满分，总分按已评估的权重归一化。
- **覆盖率需要实测数据。** 提供两份口径一致的 coverage.py JSON、Istanbul 汇总、LCOV 或 Cobertura XML。未提供时标为未评估。测试数量、分支复杂度和依赖数会单独统计。

```sh
diffwisp --coverage-before before.json --coverage-after after.json --config review.toml --out-dir diffwisp-reports --lang zh
```

[配置示例](examples/policy.toml)包含权重、扣分、禁用规则与资源限制。CI 请使用来自可信版本的策略文件。默认不自动执行仓库内的插件。

## 报告与自动化

`--out-dir` 同时输出 HTML、Markdown、JSON、SARIF 2.1.0、GitHub PR 摘要和修复提示词。HTML 界面、规则证据、修复建议和提示词均可切换中英文。使用 `--lang zh` 可直接导出中文 Markdown、PR 摘要和提示词。HTML 和 JSON 默认包含代码片段，分享前建议使用 `--no-source` 并检查文件名、证据中的敏感信息。

使用 `--fail-on confirmed` 可以只拦截已确认的新问题，`--min-score 75` 可以设置最低分。退出码 0 表示完成，1 表示触发门槛，2 表示输入或运行错误。[GitHub Action](action.yml) 只需读权限，结果写入作业摘要。

静态分析不能证明业务逻辑完全正确。置信度是规则的启发式估计，性能项只检查结构风险。修改完成后，请运行项目自己的测试并再次对比。

[CLI 详解](docs/usage.md) · [编程助手工作流](docs/assistants.md) · [接入 CI](docs/automation.md) · [贡献指南](CONTRIBUTING.md) · [依赖许可](THIRD_PARTY.md) · [安全与隐私](SECURITY.md) · [MIT](LICENSE)
