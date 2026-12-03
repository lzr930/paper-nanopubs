# 审计：十六项检查

`scripts/audit.py` 输出 `qa-report.json`，每项含 `id`、`severity`、`status`（pass / warn / fail）、`checked`、`failures[]`。**错误阻断交付**（`status` 最多到 `partial`），警告只记录。

| # | 检查 | 严重度 | 判据 | 修法 |
|---|---|---|---|---|
| 1 | `EVIDENCE_PRESENT` | 错误 | 每条断言都有引文 | 换段落或改写断言 |
| 2 | `EVIDENCE_VERBATIM` | 错误 | `quote == text[start:end]` | 重跑 `link_evidence.py`，别手改 |
| 3 | `EVIDENCE_LOCATOR` | 错误 | 定位串的段号/章节/偏移与记录一致 | 同上 |
| 4 | `SUBJECT_IN_EVIDENCE` | 错误 | 主体出现在引文里 | 主体写宽了或写偏了 |
| 5 | `OBJECT_IN_EVIDENCE` | 错误 | 客体出现在引文里 | 同上 |
| 6 | `QUALIFIER_IN_EVIDENCE` | 错误 | 每个限定词都出现在引文里 | 条件被放宽，或限定词抄错 |
| 7 | `DIRECTION_MATCH` | 错误 | 管辖客体的谓词线索与关系方向一致 | 关系方向反了 |
| 8 | `CAUSAL_OVERREACH` | 错误 | 因果关系统治的引文里有因果连接词 | 把相关写成因果 |
| 9 | `HEDGE_DROPPED` | 错误 | 引文有 may/suggest/可能，断言不能写 `hedge: none` | 补 hedge |
| 10 | `NO_EFFECT_SUPPORTED` | 错误 | `no_effect_on` 的引文里有零结果表述 | 零结果必须有"未见差异"之类的原话 |
| 11 | `ATOMICITY` | 错误 | `statement` 里没有"连词 + 两个谓词" | 拆成两条 |
| 12 | `RELATION_VOCAB` | 错误 | 关系 id 在词表内 | 用受控 id |
| 13 | `DUPLICATE_ASSERTION` | 错误 | 主体/关系/客体的规范化三元组唯一 | 合并或删除 |
| 14 | `SOURCE_IDENTITY` | 错误 | 来源有 sha256、内容版本号、路径 | 重跑 `intake.py` |
| 15 | `IDENTIFIER_STABLE` + `TRIG_ROUNDTRIP` | 错误 | 标识符可重算，TriG 是记录的序列化 | 重跑 `build_nanopub.py` |
| 16 | `EVIDENCE_DIRECT` / `EVIDENCE_MINIMAL` / `DIRECTION_CUE` / `HEDGE_UNSUPPORTED` / `TABLE_EVIDENCE` / `CONDITION_RECORDED` / `SOURCE_METADATA` | 警告 | 见下 | 视情况修 |

## 七条警告的含义

- `EVIDENCE_DIRECT`：支撑来自邻段（`role: expanded`）。间接证据可用，但要被标注。
- `EVIDENCE_MINIMAL`：引文跨 2 句以上（`max_sentences`），或超长。跨句常常是必要的，所以不阻断。
- `DIRECTION_CUE`：引文里没有方向性线索（例如 "CEC was 16.8" 这类 `has_value`）。方向无法从文本直接确认。
- `HEDGE_UNSUPPORTED`：断言标了 hedge，引文却没有对冲词。可能标错了。
- `TABLE_EVIDENCE`：断言来自表格块，但引文里没有表格行（缺 `|`）。
- `CONDITION_RECORDED`：原文段落里有数字（通常是条件），断言却没记任何限定词。这是"结论照抄、条件丢失"的早期信号。
- `SOURCE_METADATA`：标题 / 作者 / 年份 / DOI 有缺失。字段置 null 而不是编造，缺了只警告。

## 为什么这些检查能真的失败

`selfcheck.py` 第 5 组对同一份 `linked.json` 做九次篡改，逐项断言对应检查必须出现：

| 篡改 | 必须触发 |
|---|---|
| 把 `quote` 换成不存在的句子 | `EVIDENCE_VERBATIM` |
| `start += 5` | `EVIDENCE_VERBATIM` |
| 关系 `increases` → `decreases` | `DIRECTION_MATCH` |
| 把 hedge 从 `may` 改成 `none` | `HEDGE_DROPPED` |
| 把 `predicts` 改成 `causes`（引文只有 relationship） | `CAUSAL_OVERREACH` |
| 把 `increases` 改成 `no_effect_on` | `NO_EFFECT_SUPPORTED` |
| 加一个引文里没有的限定词 | `QUALIFIER_IN_EVIDENCE` |
| 断言写成 "…rose and …were lost" | `ATOMICITY` |
| 复制一条断言 | `DUPLICATE_ASSERTION` |

一个检查如果不会因为对应的错误而失败，它在评审眼里就只是装饰。这九条篡改是这个模块存在的理由。

## 读报告的顺序

1. 先看 `counts.errors`，非 0 就修；
2. 再看 `uncertainty`：它列出每条被降级的断言及原因（hedge、expanded、basis、minimality）；
3. 最后看 warnings，决定哪些是可接受的现实（例如中文材料没有 DOI）。

`assemble.py` 把 `uncertainty` 原样搬进 `result.json`，所以下游不需要读 `qa-report.json` 也能知道哪些断言需要人工再看一眼。
