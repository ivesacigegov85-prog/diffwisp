# Diffwisp · 竞品调研与命名决策

**2027-01-01 · 开发前调研** · [English decision brief](#decision-brief)

面向在 Codex、Claude Code、Cursor 或 Gemini CLI 完成一轮修改之后，想在提交前确认行为是否退化的开发者。核心问题是“这一次改动引入了什么，证据在哪里，还要人工判断什么”。

## 名称筛选

| 候选 | 可复核证据 | 决定 |
| --- | --- | --- |
| CodeLens AI | [同名 VS Code 扩展](https://marketplace.visualstudio.com/items?itemName=codelens-ai.codelens-ai)已做提示词上下文和 diff 选择。[CodeLens.space](https://www.codelens.space/) 直接做 PR 审查。[gitstq/CodeLens](https://github.com/gitstq/CodeLens) 也是静态检查与 AI 评审 CLI。 | 搜索词、用户和安装场景都重叠，放弃。 |
| Hunkwise、Patchloom | [Hunkwise](https://github.com/molon/hunkwise) 用于 AI 代码逐块验收。[Patchloom](https://pypi.org/project/patchloom/) 是现存 Python 分发包。 | 放弃。 |
| **Diffwisp** | 精确词及开发工具组合词的网页搜索没有找到同名审查产品。[GitHub 名称检索](https://api.github.com/search/repositories?q=diffwisp+in:name) 返回 0，且 incomplete_results 为 false。[PyPI](https://pypi.org/pypi/diffwisp/json)、[npm](https://registry.npmjs.org/diffwisp)、[crates.io](https://crates.io/api/v1/crates/diffwisp) 精确包查询在调研时均为 HTTP 404。 | 采用 Diffwisp，命令和包名使用小写 `diffwisp`。 |

以上是创建项目之前的检索快照。索引有遗漏，名称未预留，未完成商标法律审查。仓库上线以后，相同查询的结果将改变。

## 方法与边界

先核对上游仓库、官方部署和计费文档，再读具体问题报告中的复现条件。下面分列九个有开源核心的项目和两个商业产品。许可证范围只指所链接的代码，插件、模型、规则和商业服务分别授权。费用栏说明哪些能力要额外服务，避免写死易变的金额。反馈是单一场景的历史证据，已关闭的问题也有设计价值。没有由此推算普遍故障率或宣称当前版本仍有缺陷。最后一列是本项目的判断。未进行竞品性能跑分，也未复制竞品实现、规则库、界面或品牌素材。

### 九个开源项目

| 项目与定位 | 核心功能、本地运行与费用边界 | 用户反馈与真实问题 | AI 修改后的不足和产品决策 |
| --- | --- | --- | --- |
| [SonarQube Community Build](https://github.com/SonarSource/sonarqube) · 持续质量管理，仓库 LGPL-3.0 | [自托管](https://docs.sonarsource.com/sonarqube-community-build)服务、扫描器、质量门和历史指标。免费 Community Build 只分析主分支。[官方版本表](https://docs.sonarsource.com/sonarqube-community-build/feature-comparison-table)把 PR 分析与多分支能力分列，Cloud Free 另有边界。 | [actions/checkout #2373](https://github.com/actions/checkout/issues/2373) 的集成用户报告分支扫描和 PR 扫描覆盖子模块的行为不一致。该报告涉及 Server，不能据此归因于 Community Build。 | 开发者还没推送时也需要审查。读本地树和 Git 对象，列出跳过的文件和原因，不把没检查的范围展示为通过。 |
| [Semgrep CE](https://github.com/semgrep/semgrep) · 模式静态分析，LGPL-2.1 | [本地规则和 CLI](https://docs.semgrep.dev/deployment/oss-deployment)可独立运行。[平台版](https://semgrep.dev/products/semgrep-vs-ce/)提供更深入的分析和协作，[规则授权](https://docs.semgrep.dev/licensing)独立于引擎，[平台额度](https://docs.semgrep.dev/usage-and-billing/overview)也不等于 CE 限制。 | [#11868](https://github.com/semgrep/semgrep/issues/11868) 提出同一个 PR 可以同时引入风险和削弱扫描策略的治理问题。 | 编程助手可能顺手修改配置。默认规则固定，项目策略须显式选择，CI 示例从受信任环境读取策略，扫描目标不能自行加载插件。 |
| [ESLint](https://github.com/eslint/eslint) · JavaScript 规则框架，MIT | [CLI](https://eslint.org/docs/latest/use/command-line-interface)、作用域检查、插件和自动修复，本地免费，第三方解析器需配置。 | [#20353](https://github.com/eslint/eslint/issues/20353) 用户质疑返回赋值表达式时的未使用变量提示，暴露“值被返回”和“变量随后被读取”的语义差异。 | 一个 lint 信号无法解释业务意图。展示判定范围，保守标注疑似未使用，不自动删副作用表达式。 |
| [Ruff](https://github.com/astral-sh/ruff) · Python lint 与格式化，MIT | [本地 CLI](https://docs.astral.sh/ruff/linter/) 支持规则集、修复和缓存，可免费使用。 | [#20120](https://github.com/astral-sh/ruff/issues/20120) 描述某些子模块导入会注册属性，肉眼没看到变量引用不等于导入无用。 | 不建议根据单一引用计数删除子模块。分开检查语法、仓库内目标和清单声明，后两者明确说明环境假设。 |
| [Pylint](https://github.com/pylint-dev/pylint) · Python 推断与规范，GPL-2.0 系列 | [本地静态检查](https://pylint.readthedocs.io/en/latest/)和扩展无需付费服务。 | [#9883](https://github.com/pylint-dev/pylint/issues/9883) 报告两个命名空间下存在同名模块时，成员推断可能失准。 | 对助手编造的方法，优先检查能追踪到明确类的调用，遇到继承、装饰器、动态属性时收敛范围。给出类名和查找依据。 |
| [reviewdog](https://github.com/reviewdog/reviewdog) · 诊断与 diff 桥梁，MIT | [过滤器与 reporter](https://github.com/reviewdog/reviewdog#readme)将各种工具的诊断投递到评审界面，有免费本地输出。发评论则需平台权限。 | [#2906](https://github.com/reviewdog/reviewdog/issues/2906) 复现前一段增加行数后，后一段新增行被旧行号过滤掉的情况。 | 删除功能的证据只存在于旧侧。每个变更块保留两套坐标，文件级跟踪新增、持续与消失的信号，避免简单按行号去重。 |
| [diff-cover](https://github.com/Bachmann1234/diff_cover) · 差异覆盖率，Apache-2.0 | 免费本地读取已有 XML/LCOV 和 Git 差异，支持阈值。实际测量仍靠测试工具。 | [#401](https://github.com/Bachmann1234/diff_cover/issues/401) 用户删除测试后生成了覆盖率结果，但差异里没有相应的可测代码行。 | 测试移除和覆盖率变化应单独展示。没有两份可用测量就不给变化值，测试数量不能充当覆盖率。 |
| [PMD / CPD](https://github.com/pmd/pmd) · 多语言分析与重复检查，[BSD 风格主许可及组件条款](https://github.com/pmd/pmd/blob/main/LICENSE) | [CPD](https://docs.pmd-code.org/latest/pmd_userdocs_cpd.html) 本地按 token 门槛检测重复，命令行免费。 | [#4942](https://github.com/pmd/pmd/issues/4942) 记录了 7.0.0 中忽略重复文件选项的回归。 | 助手常在另一个文件重写同一函数。保留两处位置，设最小规模，避开短模板和纯文件移动。 |
| [PR-Agent](https://github.com/The-PR-Agent/pr-agent) · 基于模型的 PR 助手，当前上游 MIT | [CLI、Docker、自托管](https://github.com/The-PR-Agent/pr-agent/blob/main/docs/docs/installation/locally.md)支持描述、审查、改进。项目开源，推理仍需模型端点，云端费用或本地算力另计。 | [#2042](https://github.com/The-PR-Agent/pr-agent/issues/2042) 用户在接近十万 token 的 PR 上切换多个模型仍遇到预测失败。 | 大改动先做可重复的本地检查，限制分析资源并列明缺口，只把经确认的问题整理成可复制任务。 |

### 两个商业参照

| 产品 | 本地能力和收费 | 实际使用反馈 | 差异化选择 |
| --- | --- | --- | --- |
| [CodeRabbit](https://docs.coderabbit.ai/cli) · AI 审查、PR 摘要、终端反馈 | CLI 在终端启动，官方流程要求登录，有自托管选项。[定价](https://www.coderabbit.ai/pricing)区分个人额度、公共仓库限额和付费使用。不能仅凭 CLI 在本地就认定可以断网推理。 | [下游 pfBlockerNG #729](https://github.com/pfBlockerNG/pfBlockerNG/issues/729) 维护者追踪因额度跳过的 PR 并安排补审。它是这个仓库的记录，不代表其他套餐。 | 任何用户都可无密钥反复扫描，未扫描与扫描无发现有不同状态。把模型选择留给已有编程助手。 |
| [Qodana](https://www.jetbrains.com/help/qodana/about-qodana.html) · IDE 检查与 CI 质量门 | [本地 IDE](https://www.jetbrains.com/help/qodana/qodana-ide-plugin.html)、CLI/容器、基线、快速修复和团队报告。[Community 限定功能，Ultimate 系列按活跃贡献者授权](https://www.jetbrains.com/help/qodana/pricing.html)。 | [JetBrains 讨论 #306](https://github.com/JetBrains/Qodana/discussions/306) 描述开发者难以对齐 IDE 和 Action 的检查配置。这是公开讨论，未当成确认缺陷。 | CLI、HTML 和 CI 使用同一份分析结果，报告公开权重、扣分项和生效范围，避免不同展示端重新算分。 |

## 设计取舍

1. **证据先于解释。** 两侧在同一策略下分析。保留问题的路径、行号、证据、置信度和验证方式。语法解析失败可以确认，功能移除是否意外必须由人决定。文件未能分析就明确标出。
2. **质量分要能复算。** 六维度分别记录权重和扣分，每条扣分都有对应问题。未评估维度不自动获得满分，展示已评估分母和归一化方式。两侧覆盖面不同要提示谨慎比较。
3. **零服务起步。** Python 自带 AST 分析 Python，Tree-sitter 解析 JS/TS，Git 读取对象，浏览器直接打开内嵌资源报告。无需数据库服务器、守护进程、模型账户或桌面运行时。SQLite 只用于用户主动保存的历史。
4. **互操作。** 人读 HTML、Markdown 和 GitHub 摘要，机器读 JSON 和 [SARIF 2.1.0](https://docs.github.com/en/code-security/reference/code-scanning/sarif-files/sarif-support)。允许规则、语言适配器与导出器独立扩展。
5. **以反例验收。** 至少覆盖重命名、两个变更块行号偏移、同文件历史问题、删除测试、无覆盖率报告、动态属性、受信任规则配置、二进制跳过、大输入、HTML 特殊字符。既验证能找到什么，也验证哪些情况应当安静。

## Decision brief

Diffwisp is a local review tool for the interval between an agent edit and a commit. Existing tools excel at language diagnostics, quality gates, coverage measurement or model-assisted review. The opportunity is to connect those signals to a specific edit and explain the limits of each one. The design favors paired snapshots, evidence at the correct side of the diff, an explicit unassessed state and an opt-in handoff to the developer's existing assistant. The issue links above describe individual reports, including resolved cases. They are design inputs, not a ranking or a claim about current defect rates.
