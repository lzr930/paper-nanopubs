# 证据绑定：引文、定位与最小性

## 引文是切片，不是抄写

```python
quote  ==  paragraph_text[start:end]      # 由构造保证，不是靠人核对
```

`link_evidence.py` 只做三件事：在段落里定位术语、选出覆盖全部术语的最短句子跨度、把这段切片写进 `quote`。因为它是切片，`EVIDENCE_VERBATIM` 在正常情况下永远通过；一旦不通过，说明有人手改了 JSON 或段落文本被替换过——这正是这条检查要抓的。

## 定位串

```
P011 §S09 @3447-3530
 │     │      └── 全文绝对字符偏移（含 § 与段号）
 │     └───────── 段落所属章节 id
 └─────────────── 段落 id
```

三个值都能在 `source.json` 里复核：

```python
para = source["paragraphs"][10]                 # P011
assert para["section_id"] == "S09"
assert para["start"] + ev_start == 3447
assert source_text[3447:3530] == quote
```

`EVIDENCE_LOCATOR` 检查这三条同时成立。**页码不参与定位**：分页取决于 PDF 抽取工具，换一个工具页码全变；字符偏移只取决于文本本身。

## 最小性：为什么用整句而不是子句

按子句切能得到更短的引文，但会切断上下文，读者无法判断这句是不是断章取义。因此：

1. 把段落切成句子（容忍 `16.8` 这样的小数点，也容忍中文 `。！？`）；
2. 找**覆盖主体、客体与全部限定词的最短连续句子跨度**；
3. 记录跨度里的句子数（`sentences`）。

`max_sentences = 2`：跨三句及以上 → 警告 `EVIDENCE_MINIMAL`（不是错误，因为跨句证据有时确实必要，例如条件在前一句、结果在后一句）。`max_quote_chars = 420` 是硬上限，超过 → `too_long`。

## 直接证据与扩展证据

默认只在断言所引的段落里找。找不到（某个限定词在邻段），会按"上一段、下一段、上两段、下两段"的顺序扩展，并：

- `role: expanded`（否则 `direct`）
- `cite_paragraph` 保留原引用段，`paragraph` 记录真正取到证据的段
- `method: expanded_search`

`assemble.py` 把 `expanded` 计入 `uncertainty`，并把 `status` 降到 `partial`。**间接证据不是错误，装作直接证据才是。**

一段都找不到 → `role: none`，不构建纳米出版物，断言进 `unbound` 列表，`evidence.md` 末尾单独列出。

## 一个真实例子

原文（P011）：

> Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season, a reduction of 42.6%. The reduction was smaller at 20 t ha-1 (29.8%) and smaller again in the third season (18.3%). Grain Cd tracked available Cd across all treatments, and the relationship was linear with an R2 of 0.87.

断言：`available Cd` `decreases` `0.027 mg kg-1`，qualifiers: `40 t ha-1`、`first season`。

绑定结果是第一句（47–83 字符段内偏移），因为三个术语都在这一句里：

```
locator  P011 §S09 @3447-3530
quote    Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season
```

它不包含后面两句——那两句讲的是别的剂量和另一个变量。这就是"最小充分"的实际含义：**不是最短的字符串，而是最短的、仍然能支撑这条断言的完整陈述。**

## 术语匹配的坑

`norm_label` 会把标点替换成空格，`16.8` 变成 `16 8`，因此在原文里永远搜不到。所以 `_term_variants` 同时保留：

- 原文小写形式（`16.8 cmol kg-1`）——数字与单位只能靠它匹配；
- 规范化形式（`16 8 cmol kg-1`）——跨标点差异时有用；
- 首词词干——容忍复数与派生。

这个 bug 曾经让 15 条断言里 8 条绑错证据窗口，而审计当时只会报"客体不在引文里"，看起来像模型写错了断言。现在 `selfcheck.py` 用 `16.8`、`42.6%`、`0.027 mg kg-1`、`R2 of 0.87` 这些带标点的数字做回归。
