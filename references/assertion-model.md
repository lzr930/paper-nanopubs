# 断言模型：什么叫"一条"

一条断言 = **一个主体** + **一个关系** + **一个客体**，外加可选的限定词。它必须能单独拿出来问"这是真的吗"，并且答案只能是真或假。

## 拆分规则

| 原文形态 | 拆成 | 不拆的后果 |
|---|---|---|
| `X increased and Y decreased` | 2 条（X↑ / Y↓） | 一条断言里两个方向，无法判断真假 |
| `A reduced B by lowering C` | 2 条（A 降低 B；A 通过改变 C 起作用） | 机制与效应混在一起，证据只能覆盖一半 |
| `Treatment X lowered Y at 40 t ha-1 but not at 10` | 2 条（40 有效；10 无效），各自带 dose 限定 | 丢掉"在什么剂量下"就等于放宽结论 |
| `The trial covered three seasons, so results may not transfer` | 1 条（迁移性受限，hedge=may）+ 1 条条件记录 | 把限定条件写成结论会造出过宽断言 |
| 表格一行 | 1 条（`has_value`），列名进 qualifier | 整张表塞进 object 无法核对 |

## 六种限定词

| type | 用途 | 例子 |
|---|---|---|
| `condition` | 成立的前提 | `at the highest rate`、`after allergen challenge` |
| `population` | 对象总体 | `in BALB/c mice`、`in patients with asthma` |
| `method` | 测定方式 | `by ammonium acetate saturation` |
| `timepoint` | 时间点或时长 | `in the third season`、`at 24 h` |
| `dose` | 剂量或强度 | `40 t ha-1`、`200 µg` |
| `location` | 地点或部位 | `in Ningxiang, Hunan Province`、`in lavage fluid` |
| `comparator` | 对照 | `relative to the control`、`rather than IL-33` |
| `statistic` | 统计量 | `p = 0.71`、`R2 of 0.87`、`r = -0.78` |

限定词的文字**必须出现在引文里**，否则 `QUALIFIER_IN_EVIDENCE` 失败——这条规则的作用是防止"结论照抄、条件丢失"。

## 三个语气字段

- `polarity`：`positive` / `negative`。否定结果（"did not change"）用 `negative` + 关系 `no_effect_on`。
- `hedge`：`none` / `may` / `suggests` / `uncertain`。原文用 may / might / suggest / 可能 / 说明，就必须记录；写成 `none` 会被 `HEDGE_DROPPED` 抓住。
- `confidence_basis`：
  - `direct_measurement` — 研究报告了这次测量（0.90）
  - `reported_statistic` — 有检验或拟合支撑（0.80）
  - `inference` — 由两句以上推出（0.50）
  - `not_reported` — 原文没说（0.30）

**因果断言不允许 `inference` + `hedge: none` 的组合**：机制推断必须以推测语气出现，否则拒收（`CAUSAL_FROM_INFERENCE`）。

## 反模式

- 主体写成 "the study" 或 "this paper"：那不是科研断言，是元陈述。
- 客体写成整句："lowered Cd, which is important for food safety" —— 后半句是评价，不是客体。
- 把方法当结论："CEC was measured by ammonium acetate" 只有在 `measured_by` 关系下才是断言，写成 `increases` 就是错的。
- 主体与客体颠倒：`IL-13 causes mucus metaplasia` ≠ `mucus metaplasia causes IL-13`。方向错了，引文往往仍然包含两个词，只有 `DIRECTION_MATCH` 能发现。

## 规模的现实预期

一篇 5000 字符的结果型论文，可抽 12–18 条；一篇 3000 字符的机制论文，8–10 条。低于 5 条通常意味着提示里给的段落不对，而不是论文没有结论。`apply_claims.py` 的 `counts.rejected_rows` 与 `audit.py` 的失败明细是调参依据，不是噪声。
