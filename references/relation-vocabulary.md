# 受控关系词表

`assets/relations.json` 定义 16 个关系。每个关系的字段：

```json
{
  "id": "decreases",
  "label": "decreases",
  "definition": "The object's quantity, rate or level is lower when the subject is present or larger.",
  "direction": "decrease",
  "causal": false,
  "inverse": "increases",
  "aliases": ["reduce", "lowers", "declines", "降低", "下降"],
  "cues": {
    "support": ["decreas", "lower", "reduc", "declin", "fell", "drop", "降低", "下降"],
    "contradict": ["increas", "higher", "rise", "rais", "提高", "升高"]
  }
}
```

## 十六个关系

| id | 方向 | 因果 | 何时用 |
|---|---|---|---|
| `increases` | increase | 否 | 数量/速率/水平变高 |
| `decreases` | decrease | 否 | 数量/速率/水平变低 |
| `causes` | neutral | 是 | 显式因果（because / due to / 导致） |
| `inhibits` | decrease | 是 | 阻断某过程或活性 |
| `activates` | increase | 是 | 启动或增强某活性 |
| `improves` | increase | 是 | 质量/性能变好 |
| `worsens` | decrease | 是 | 质量/性能变差 |
| `no_effect_on` | neutral | 否 | 零结果（did not change / 无显著差异） |
| `associates_with` | neutral | 否 | 统计相关，不含因果 |
| `predicts` | neutral | 否 | 预测能力（回归、模型） |
| `part_of` | neutral | 否 | 组成/归属 |
| `measured_by` | neutral | 否 | 操作化定义（用什么测的） |
| `expressed_in` | neutral | 否 | 在某组织/条件中被检出 |
| `binds` | neutral | 否 | 分子或物理结合 |
| `treats` | increase | 是 | 临床效应 |
| `has_value` | neutral | 否 | 报告了一个数值 |

## 映射规则

模型给的是自由文本，`resolve_relation` 按三步匹配：

1. **精确**：与 `id` 或 `aliases` 之一相同 → `exact`；
2. **词形**：`lowered` / `increases` / `declining` 这类屈折变化，按词干加 s/es/ed/ing/d 匹配 → `alias_form`；
3. 否则 **不映射** → 该行拒收，理由 `RELATION_UNMAPPED:<原文>`。

不做子串匹配。曾经的实现允许 `boost` 命中 `boosts_magic`，结果把生造关系悄悄映射成 `improves`；这是最坏的一类错误——错误被藏起来而不是被报告。

## 方向判据

`direction` 只对 `increase` / `decrease` 生效，判据是**管辖该客体的子句里最近的谓词线索**：

```
"raised CEC and lowered available Cd"
   └─ CEC           → 最近谓词 raised  → increase
   └─ available Cd  → 最近谓词 lowered → decrease
```

`cues.contradict` 命中且无 `cues.support` → `DIRECTION_MATCH` 失败。两个都没命中 → 只出警告 `DIRECTION_CUE`（有些正确断言确实用的是中性动词，例如 "was 16.8"）。

## 因果判据

`causal: true` 的关系要求引文里出现因果连接词（`npx.CAUSAL_CUES`：because / due to / led to / upstream of / 导致 / 因而 / 说明 …）。若引文只有 `correlat` / `associated` / `related to` 一类词，判 `CAUSAL_OVERREACH`。

`causes` + `confidence_basis: inference` + `hedge: none` 在三步就被拒（`CAUSAL_FROM_INFERENCE`），不会走到审计。

## 中文支持

线索词表同时含英文与中文表面形式（`提高/升高/降低/抑制/相关/测定/表达/结合/说明` …），所以方向与因果检查在中文材料上同样生效。新增语言时，只需要补 `cues` 与 `aliases`，不用改脚本。

## 加一个关系

1. 在 `assets/relations.json` 追加对象，`id` 用小写加下划线；
2. 写清 `definition`（一句话，能被第三方判断适用与否）、`direction`、`causal`、`inverse`；
3. 至少给 2 个 `support` 线索与可选的 `contradict` 线索，中英各一；
4. 跑 `python src/reproduce.py`：`format_check.py` 会检查 `id` 唯一、字段齐全、`inverse` 指向存在的关系；`selfcheck.py` 会检查新关系不影响既有断言。
