# Verid · 单位与声明自洽性 / Units and internal consistency

## 两种检查回答不同问题

- **核对原始数据**。把某次重算得到的精确分数从数据表声明的单位换至报告单位，再按报告的绝对容差核对。
- **核对报告自身**。只查看同一份当前来源中、指向同一数据表的对照均值、处理均值和差值。报告写 10、13、3，三者自洽。若数据重算为 10、12、2，后两条仍与原始数据冲突。

文件中的单位、来源、数值与容差均需复核人确认。数值相符不意味着研究设计成立。同属一个量纲也无法证明两条记录在描述同一测量对象。

## Supported units / 支持的单位

| Family / 类别 | Exact relationship / 精确关系 |
| --- | --- |
| Ratio / 比例 | `1` is the unit for a ratio. A ratio of 1 equals 100 `%`. |
| Time / 时间 | 1 `s` = 1,000 `ms` |
| Length / 长度 | 1 `m` = 100 `cm` = 1,000 `mm` |
| Mass / 质量 | 1 `kg` = 1,000 `g` |
| Group size / 样本量 | `count` only. The application requires nonnegative integers and zero tolerance for `control_n` and `treatment_n`. |
| Undeclared / 未声明 | `unknown` always leaves a numerical comparison unresolved, including two unknown units. |

A percentage contrast is an absolute difference in percentage points. From 40% to 25% the contrast is −15 points, equivalent to a ratio difference of −0.15. Relative change is outside this recipe. A measurement labelled `count` stays separate from dimensionless ratios. The application chooses `count` for group sizes independently of the measurement unit.

百分号用于差值时表示百分点。例如从 40% 到 25% 相差 −15 个百分点。这里不计算相对变化率。计数与比例分别处理。毫秒、秒、毫米、厘米、米、克和千克都使用区分大小写的固定符号。

## Exact comparisons / 精确比较

```python
from fractions import Fraction
from verid.units import compare

result = compare(Fraction(2), "s", "ms", "1999", "1")
assert result["unit_status"] == "converted"
assert result["observed_exact"] == "2000"
assert result["matches"] is True
```

The measured input is an exact fraction or integer. Values and absolute tolerances in claims are decimal strings in the declared claim unit. Verid compares the absolute residual to the tolerance inclusively, using exact fractions throughout. Floating-point fields facilitate display. Their `*_exact` counterparts preserve reduced fractions.

`same` and `converted` return a boolean judgement. `incompatible` and `unknown` return null for the observation and judgement. A unit change requires the reviewer to check the tolerance in the new unit too. A tolerance of 1 ms corresponds to 0.001 s.

声明值和绝对容差使用声明单位。差值恰好等于容差时判定为相符。换单位时也要换算容差。未声明单位或量纲不兼容时，不给出相符或冲突的数值判断。

## Within-source checks / 同源三项复核

`consistency(claims)` accepts current claim records and groups them by their immutable source version ID and case-insensitive dataset name. Only active sources contribute. A group needs all three metrics. Counts and incomplete groups are omitted. Multiple assertions of any required metric produce one `ambiguous` result for the entire group, even when their values are identical. Verid never searches combinations for a pleasing answer.

For an unambiguous triple, both means and all three declared absolute tolerances are expressed in the reported difference unit. The expected difference is treatment mean minus control mean. The allowed discrepancy is the sum of the three converted absolute tolerances. This checks whether the three closed rounding intervals admit a consistent assignment. It does not estimate sampling uncertainty or infer rounding from decimal places.

| Example | Report |
| --- | --- |
| Control | 0.900 s ± 0.001 s |
| Treatment | 1,100 ms ± 1 ms |
| Difference | 202 ms ± 0 ms |
| Expected and allowed discrepancy | 200 ms ± 2 ms, at the inclusive boundary |

只在同一当前来源版本、同一逻辑数据表内复核。缺项时跳过，重项时标为有歧义，绝不自行配对。把三个绝对容差都换至所报差值的单位后相加。示例中，换算得对照均值 900 毫秒，处理均值 1100 毫秒，预期差值 200 毫秒。报告的 202 毫秒正好落在允许边界。显示的小数位数不会自动产生容差，统计置信区间也不能替代这里的明示舍入范围。

Each result lists claim IDs in control, treatment and difference order. `difference` is the reported value, `expected` the contrast derived from the two statements, and `tolerance` the combined absolute limit. A conflict is an arithmetic inconsistency, independent of any execution result. If a unit is undeclared the outcome is `unknown`. Otherwise mixed dimensions give `incompatible`. Both preserve a unique reported difference and omit an inferred expected value. Ambiguous groups have no selected quantities.

## Limits and verification / 限制与复核

The module accepts at most 250 claims. Decimal strings use ASCII digits, an optional leading sign and decimal point, up to 13 digits before the decimal and 12 after it. Absolute inputs cannot exceed 10¹². Tolerances are nonnegative. Exponents, formulas, fractions in decimal fields, non-finite numbers and unrecognized unit codes raise `UnitError`. Each observation numerator and denominator is limited to 432 bits before conversion. The API excludes binary float inputs.

Run `python -B -m unittest tests.test_units -v` from a trusted source checkout. The suite checks all 121 ordered unit pairs, the distinction between percentages and ratios, precision beyond floating-point display, closed boundaries, source changes, duplicate assertions and bounded failure cases.
