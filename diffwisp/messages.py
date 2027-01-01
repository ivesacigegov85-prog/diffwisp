"""Translate evidence at the point of observation, keeping all values identical."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    en: str
    zh: str


MESSAGES = {
    "marker": (
        "{0} appears in a source comment.",
        "源码注释中出现了 {0} 标记。",
    ),
    "setting": (
        "{0} is assigned a literal environment value (value omitted).",
        "{0} 直接写入了环境配置值，报告已省略该值。",
    ),
    "duplicate": (
        "{0} matches the normalized body of {1} at {2}:{3}.",
        "{0} 的函数体经规范化后与 {2}:{3} 中的 {1} 相同。",
    ),
    "route": (
        "{0} is documented but absent from the scanned route declarations. Check mounted prefixes and generated routes.",
        "文档标明了 {0}，扫描到的路由声明中没有匹配项。请检查挂载前缀和自动生成的路由。",
    ),
    "unused_py": (
        "{0} is assigned but never read in {1} or a closure.",
        "已给 {0} 赋值，但 {1} 及其闭包中没有读取该变量。",
    ),
    "empty_py": (
        "{0} contains no executable implementation.",
        "{0} 没有可执行的实现。",
    ),
    "placeholder": (
        "{0} contains only an explicit placeholder.",
        "{0} 仅包含明确的占位逻辑。",
    ),
    "success_py": (
        "{0} returns success unconditionally without a check or side effect.",
        "{0} 无条件返回成功，未发现校验或实际操作。",
    ),
    "inactive_py": (
        "{0} has a skip or expected-failure decorator.",
        "{0} 带有跳过测试或预期失败的装饰器。",
    ),
    "complexity": (
        "{0} has complexity {1} (limit {2}).",
        "{0} 的分支复杂度为 {1}，超过上限 {2}。",
    ),
    "except": (
        "The handler for {0} has no action or re-raise.",
        "处理 {0} 的分支没有执行任何操作，也没有重新抛出异常。",
    ),
    "same": (
        "Both operands refer to {0}. NaN checks can be intentional.",
        "双方都引用了 {0}。请确认是否有意检查 NaN。",
    ),
    "nested_py": (
        "This loop may rescan a separate collection on each iteration of line {0}. Check the input bounds.",
        "第 {0} 行每循环一次，这里可能重新遍历另一集合。请确认输入规模。",
    ),
    "method_py": (
        "{0} has no visible member {1} in this file. Runtime injection is possible.",
        "本文件中的 {0} 没有可见的 {1} 成员。请检查运行时是否会注入该方法。",
    ),
    "boundary_py": (
        "{0} has no local exception boundary in {1}. Its caller may handle errors.",
        "{1} 内调用 {0} 时没有局部异常处理。上层调用方可能已经处理。",
    ),
    "blocking_py": (
        "{0} calls synchronous {1} in an async function.",
        "异步函数 {0} 调用了同步操作 {1}。",
    ),
    "param": (
        "The docstring of {0} describes {1}, absent from its signature.",
        "{0} 的文档字符串描述了签名中不存在的参数 {1}。",
    ),
    "parser_py": (
        "Python parser: {0}",
        "Python 解析器报告了错误「{0}」。",
    ),
    "empty_js": (
        "{0} has an empty block.",
        "{0} 的函数体为空。",
    ),
    "success_js": (
        "{0} returns success without a check or side effect.",
        "{0} 直接返回成功，未发现校验或实际操作。",
    ),
    "inactive_js": (
        "{0} marks this test as inactive.",
        "{0} 将此测试标为非活动状态。",
    ),
    "method_js": (
        "{0} has no visible member {1}. Runtime extensions are possible.",
        "{0} 没有可见的 {1} 成员。请检查运行时扩展。",
    ),
    "boundary_js": (
        "{0} has no local try/catch or rejection handler. Check the caller.",
        "在 {0} 附近未发现 try/catch 或 Promise 拒绝处理。请检查调用方。",
    ),
    "blocking_js": (
        "{0} runs synchronously in an async function.",
        "{0} 在异步函数中同步执行。",
    ),
    "nested_js": (
        "This loop is nested inside the loop at line {0}. Input bounds are unknown.",
        "该循环嵌套在第 {0} 行的循环中，输入规模未知。",
    ),
    "parser_js": (
        "The {0} grammar could not parse this construct. Check dialect and syntax.",
        "{0} 语法解析失败。请核对方言、语言版本和语法。",
    ),
    "catch": (
        "The catch block neither handles nor rethrows the failure.",
        "catch 块既未处理失败，也未重新抛出异常。",
    ),
    "unused_js": (
        "{0} is declared in a function with no other identifier use.",
        "函数内声明了 {0}，未发现其他使用该标识符的位置。",
    ),
    "json_duplicate": (
        "One JSON object repeats a key from line {0}. The first definition can be lost.",
        "同一个 JSON 对象中重复出现了第 {0} 行的键，较早的值可能丢失。",
    ),
    "json_invalid": (
        "JSON parser: {0}.",
        "JSON 解析器报告了错误「{0}」。",
    ),
    "toml_duplicate": (
        "TOML parser rejected a duplicate declaration.",
        "TOML 解析器拒绝了重复声明。",
    ),
    "toml_invalid": (
        "TOML parser rejected the configuration.",
        "TOML 解析器无法读取这份配置。",
    ),
    "conflict": (
        "The file contains a complete set of Git conflict markers.",
        "文件中仍有一整组 Git 合并冲突标记。",
    ),
    "duplicate_setting": (
        "A setting is assigned twice within one section.",
        "同一配置节内某项设置被重复赋值。",
    ),
    "pins": (
        "{0} is pinned to different versions in the same requirements file.",
        "同一份依赖清单为 {0} 指定了不同的固定版本。",
    ),
    "yaml_duplicate": (
        "A plain YAML mapping repeats a key at the same nesting level.",
        "YAML 映射的同一层级中出现了重复的键。",
    ),
    "lock_mismatch": (
        "{0}.{1} differs between package.json and the root entry of package-lock.json.",
        "package.json 与 package-lock.json 根条目中的 {0}.{1} 不一致。",
    ),
    "module_py": (
        "No local Python module matches {0}{1}. Generated modules may be absent.",
        "本地找不到与 {0}{1} 匹配的 Python 模块。它可能尚未生成。",
    ),
    "dependency_py": (
        "Import {0} has no matching direct declaration in the nearest Python manifests. Distribution names may differ.",
        "最近的 Python 依赖清单没有与导入名 {0} 匹配的直接声明。发行包名可能不同。",
    ),
    "dependency_js": (
        "{0} is absent from the nearest package.json dependency sections. A resolver alias may apply.",
        "最近的 package.json 依赖列表里没有 {0}。解析器别名可能会影响结果。",
    ),
    "module_js": (
        "No local file or index resolves {0}. Check generators and bundler extensions.",
        "本地文件和索引模块都无法解析 {0}。请检查代码生成步骤与打包器扩展名设置。",
    ),
    "inventory": (
        "No entry for {0} was found in the supplied {1} directory. Other search paths or custom loaders may resolve it.",
        "指定的 {1} 目录里没有找到 {0}。其他搜索路径或自定义加载器仍可能解析它。",
    ),
    "symbol": (
        "{0} is not a visible top-level binding of {1}. Check dynamic exports.",
        "{1} 中未找到可见的顶层符号 {0}。请核对动态导出。",
    ),
    "method_import": (
        "{0} in {1} has no visible member {2}. Check runtime extensions.",
        "{1} 中的 {0} 没有可见的 {2} 成员。请检查运行时扩展。",
    ),
    "assertions": (
        "{0} had {1} explicit check(s) and now has none. A helper may still assert.",
        "{0} 原有 {1} 处显式检查，目前为零。辅助函数内仍可能有断言。",
    ),
    "stub": (
        "{0} previously had an implementation and now has an empty, placeholder or unconditional success body.",
        "{0} 原本有实际实现，现在只剩空函数、占位逻辑或直接返回成功的代码。",
    ),
    "test_removed": (
        "{0} disappeared from the reviewed tests. A renamed or replacement test may exist.",
        "本次检查的测试中没有找到 {0}。请核对是否重命名或已有替代用例。",
    ),
    "removed": (
        "{0} is no longer publicly declared in the changed files. Check renames and downstream callers.",
        "变更文件中不再公开声明 {0}。请检查是否重命名以及调用方是否已迁移。",
    ),
    "churn": (
        "{0} lines changed with equal normalized syntax. Comments and spacing can still matter.",
        "共改动 {0} 行，规范化后的语法结构相同。注释和空白仍可能影响行为。",
    ),
    "test_file": (
        "A test-path file was deleted. Verify its coverage was moved.",
        "测试目录中的文件被删除，请核对相应覆盖是否已迁移。",
    ),
    "coverage": (
        "Supplied line coverage decreased from {0}% to {1}%. Check that report scopes match.",
        "提供的行覆盖率从 {0}% 降至 {1}%。请确认两份报告的统计口径一致。",
    ),
}


def msg(key: str, *values) -> Evidence:
    en, zh = MESSAGES[key]
    return Evidence(en.format(*values), zh.format(*values))
