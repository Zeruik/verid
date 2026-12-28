# Verid · Recomputing a two-group contrast / 两组差值复算

## 先核对数字

这是固定算法的合成案例。对照组 6 个数之和是 60，处理组 6 个数之和是 72。两组均值分别是 10 和 12，处理组减对照组等于 **2**。若报告写 3，或图中把处理组标成 13，复核人应回到相应段落或图形核对。缺少的校准原件依然缺失。数值匹配无法证明数据真实、设计合理或具有因果效应。

逐条去掉一个样本重算，差值最小为 8/5，最大为 12/5。分别由第 2 行 C01 和第 7 行 C06 首先达到，行号包含表头。批次 A、B 内的差值各为 2。逐条剔除范围描述这组观测的敏感性，不能用作置信区间。

## Run the synthetic fixture / 重放合成样本

Use a trusted Verid installation or source checkout. Inspect the table and approve each run explicitly. The application also checks that the selected input has synthetic provenance. The Python API is a local library interface, so callers must enforce that provenance check themselves. Never load code from an unreviewed evidence package.

```python
from verid.analysis import run_analysis
from verid.fixtures import sample_documents
from verid.formats import parse_document

name = "observations.csv"
table = parse_document(name, sample_documents()[name])["table"]
result = run_analysis(table, approved=True)
print(result["exact"])
print(result["sensitivity"])
print(result["output_sha256"])
```

在可信安装或已审查的源码中运行。应用另行检查合成来源。直接使用 Python API 时，调用方负责来源核验。每次调用都要明确授权，默认拒绝执行。只把表格作为数据交给子进程，切勿运行陌生证据包所附代码。

From the source root, run `python -B -m unittest tests.test_analysis -v` to exercise authorization, denial probes, timeout recovery, numerical checks and the maximum API table size. Use `python3` where appropriate.

## Contract / 数据契约

| Field | Accepted values |
| --- | --- |
| Header | `sample_id,group,value,batch` in that order. Each cell is a string. |
| `sample_id` | Unique, case-sensitive. One to 64 characters. Start with a letter or number. Subsequent characters may also include `.`, `_` and `-`. |
| `group` | `control` or `treatment`. Both groups must be present. |
| `value` | Finite ASCII decimal, optionally signed. Up to 16 digits each side of a decimal point and an optional signed exponent of one or two digits. Absolute value ≤ 10⁹, exactly representable in steps of 10⁻⁹. |
| `batch` | Same character rules as sample IDs. Up to 256 distinct batches. |

The direct API accepts 2–10,000 observations and up to 4 MiB of canonical JSON. The [file importer](FORMATS.md) has its own limits. Invalid rows are rejected without coercion, interpolation or deletion. `AnalysisError.code` identifies the failure. `AnalysisError.row` gives the one-based table row when applicable. A duplicate ID is reported on its second occurrence.

表头顺序固定。每行四个字符串，样本编号唯一，分组必须同时包含对照和处理。数值按十亿分之一的整数单位累加，再用精确分数求均值和差值。展示用浮点数可能在极端量级下舍入，核对声明时以 `exact` 中的约分结果为准。错误行不会被静默删除、补值或改写。

## Interpret the checks / 如何阅读反证

The pooled contrast is the arithmetic mean of treatment minus the arithmetic mean of control. Each observation receives equal weight within its group. The separate balanced contrast averages the within-batch differences, giving every complete batch equal weight. If any batch lacks one group, the balanced result is `null` and the incomplete batch is flagged. The displayed estimates are descriptive and do not establish validity, causality or statistical significance.

| Record | Meaning |
| --- | --- |
| `metrics` and `exact` | Group sizes, displayed means and difference, plus reduced ratios for exact comparisons. |
| `sensitivity.leave_one_out` | Bounds after omitting one row. Ties use the first row. Omission of a singleton group is excluded and counted. With no eligible omissions both bounds are `null`. |
| `sensitivity.batches` | Sorted labels, counts and exact contrasts. Missing contrasts remain `null`. |
| `sensitivity.counterevidence` | Review prompts for unequal sizes, singleton groups, zero pooled difference, a reversal or zero after one omission, incomplete batches, and opposing or zero batch differences. A reversal requires opposite nonzero signs. |

A useful counterexample is encoded in `test_opposing_batch_effect_reveals_a_pooled_reversal`.

| Batch | Control observations | Treatment observations | Within-batch difference |
| --- | --- | --- | --- |
| A | 1, 1, 1 | 0 | −1 |
| B | 11 | 10, 10, 10 | −1 |

The pooled difference is +4 while each batch gives −1. Verid flags both `opposing_batch` and `balanced_direction_flip`. A reviewer should investigate the weighting and study design. The software leaves the original measurements intact.

合并计算为 +4，两个批次分别计算则都是 −1。系统保留两种结果，并提示复核人检查样本构成与研究设计。某批次缺少一组时，系统保留缺失状态，不将其当作差值为零。

## Reproduce the digests / 独立核对摘要

Compute a lowercase SHA-256 hex digest of the UTF-8 JSON bytes produced by the following function. No trailing newline is included. This is the Verid encoding convention for these records.

```python
from hashlib import sha256
import json

def digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(encoded).hexdigest()

assert digest(table) == result["input_sha256"]
body = {key: result[key] for key in ("metrics", "sensitivity", "exact")}
assert digest(body) == result["output_sha256"]
```

- `input_sha256` covers the entire parsed string table, including header, order and spelling. A CSV and a workbook may have different original bytes yet carry the same table.
- `output_sha256` covers the three result fields above. Environment facts are stored separately so a cross-platform replay can be compared.
- `code_sha256` applies the same JSON digest to a dictionary. Its three keys are `verid/analysis.py`, `verid/worker.py` and `verid/isolation/__init__.py`. Each value is the lowercase SHA-256 hex digest of that file's exact bytes. Preserve line endings. This covers the fixed recipe and its worker boundary. Interpreter, package initialization, parsing and presentation are outside this source digest.

| Synthetic fixture | SHA-256 |
| --- | --- |
| Parsed table | `a4b190d5fe91bec9689d711a59464339cdb34696de4a12bc7deb840c08937e79` |
| Computation | `761bd7a55413be47d192ca0149b65e5645e1c996f67f656a008efc648f5fc85f` |

原始文件、解析后的表、计算输出、代码清单与运行环境分开记录。上表中的输入摘要只覆盖含表头的字符串表，输出摘要只覆盖三个计算字段。摘要可帮助发现内容变化，无法证明实验确实发生，也不提供签名或独立时间证明。

## Execution boundary / 执行边界

Each run starts a fresh isolated CPython process with `-I -B -S -X utf8`, closed inherited descriptors, private standard streams, and a replacement environment. The worker loads trusted modules, checks the source digest, clears the remaining bootstrap environment and installs limits **before reading table bytes**. It probes denial of TCP and UDP socket creation for IPv4 and IPv6 and verifies denial of an attempt to open its own source. No probe connects to a server. Unsupported platforms or failed checks stop the run. The parent applies a 10-second subprocess timeout.

- Linux uses a 64-bit ABI-specific system-call allowlist, no new privileges, and hard limits of 5 CPU seconds and 256 MiB address space. Socket creation, file opens and process creation are absent from the allowlist. [Linux kernel filter documentation](https://www.kernel.org/doc/html/latest/userspace-api/seccomp_filter.html)
- Windows uses a job with one active process, 5 seconds of user CPU time and 256 MiB committed memory. Its single computation thread uses a privilege-restricted token with a restricting SID. The primary process token remains unchanged. [Job limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information) [Restricted tokens](https://learn.microsoft.com/en-us/windows/win32/secauthz/restricted-tokens)
- Both use an additional CPython audit hook. These measures depend on trusted application code, interpreter and local account. Audit hooks alone cannot contain hostile Python or native code. [Python audit-hook guidance](https://docs.python.org/3/library/sys.html#sys.addaudithook)

每次分析都使用新进程。读取输入前先清空启动环境，施加操作系统限制并实测网络套接字与源码文件的访问拒绝。隔离失败即停止。Windows 使用受限线程令牌与作业对象，Linux 使用系统调用白名单。两者都只接受内置可信算法，不支持用户脚本、插件或模型运行。Windows 限制仅作用于本次工作进程和单个计算线程。没有修改系统防火墙、全局权限或用户安全设置。

The synthetic fixture, denials and source-only replay were exercised on x86-64 Windows with CPython 3.12.10 and 3.14.7, and on x86-64 Ubuntu under WSL with CPython 3.12.3. ARM64, other interpreters and native non-WSL Linux hosts remain unverified. The isolation code declines unsupported platforms, including macOS.
