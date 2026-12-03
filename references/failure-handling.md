# 异常处理

失败分三层，混在一起就会把"材料读不出来"和"某一行断言不合法"当成同一件事：

| 层 | 谁负责 | 表现 | 是否中断 |
|---|---|---|---|
| 摄入 | `intake.py` | 退出码 3，`work/intake-report.json` 写原因 | 中断，没有原文就没有后续 |
| 行级 | `apply_claims.py` / `link_evidence.py` | 该行进 `rejected` 或标 `unbound`，其余行继续 | 不中断 |
| 交付 | `audit.py` / `assemble.py` | `status: partial`，`uncertainty` 记录降级原因 | 不中断 |

原则：**能交付多少就交付多少，缺的部分要写在文件里，而不是返回一个漂亮但空的结果。**

## 1. 退出码

| 脚本 | 0 | 1 | 3 | 4 |
|---|---|---|---|---|
| `intake.py` | 成功 | — | 材料不可用（找不到、无文字层、<200 字符） | 参数错 |
| `apply_claims.py` | 有断言被接受 | — | 一行都没接受 | 参数错 |
| `link_evidence.py` | 有断言被处理 | — | 没有断言可绑定 | 参数错 |
| `build_nanopub.py` | 有纳米出版物 | id 重算不一致（`--verify`） | 一条都没产出 | 参数错 |
| `audit.py` | 0 error | 有 error | — | 参数错 |
| `assemble.py` | `success` 或 `partial` | `failed` | — | 参数错 |

`src/reproduce.py` 把这些退出码折成一个总判定：任一阶段非 0 即 `RESULT: FAIL`，但仍会写出 `results/run.log` 与 `results/skill_manifest.json`——失败也要留下证据。

## 2. 摄入阶段

| 症状 | 判定 | 行为 | 恢复 |
|---|---|---|---|
| 找不到材料 | `load_case` 返回空 | 退出 3，`reasons: ["no material found"]` | 检查 `case.json` 的键名：接受 `material/paper/source/input/file/path/pdf/materials/files/documents/document`，或内联 `text/content/markdown/body` |
| PDF 无文字层 | `pdf_to_text` 抛 `RuntimeError` | 退出 3，写明尝试过的抽取器 | 先 OCR，把文本作为 `text` 内联，或改交 `.md`。**不要**让管线继续跑出一堆空断言 |
| PDF 加密 | 同上（抽取器报错） | 退出 3 | 解密后重交 |
| 只有 URL | `resolve_material` 只记 `report` | 退出 3，`reasons` 说明"remote fetch is not attempted" | 下载后交本地文件。管线不联网，这是刻意的：URL 会引入不可复现的变量 |
| 文本 < 200 字符 | `len(text.strip()) < 200` | 退出 3，报实际字符数 | 材料不足就不要硬抽。200 是下限，不是目标 |
| 没有标题 | `segment` 找不到标题 | 不失败；`warnings` 加 "no section titles recognised"，全部段归入 `S00`，仍可抽取 | 定位串的 `§S00` 会一直是 S00；这不影响逐字核对，只影响按章筛选 |
| 没有表格 | 没有 `is_table` 段 | 不失败；`warnings` 加 "no table block detected" | 表格被当散文处理：单元格里的数字仍可作客体，但 `TABLE_EVIDENCE` 不会触发 |
| 中文材料 | `language: zh` | 句子切分认 。！？、作者解析认 `、，`、断言长度阈值降到 12 字 | 无需处理。阈值在 `assets/rules.json` 的 `min_statement_chars_zh` |
| 首个 H1 被误当章节 | `segment` 的首个 H1 视为文档标题 | 不进入 `sections`，进 `title` | 若标题其实不是标题，会被记成 `title_status: inferred`，可被下游推翻 |

## 3. 行级拒收

`apply_claims.py` 把拒收行连同理由一起写进 `work/claims.json` 的 `rejected`，**不静默丢弃**——静默丢弃看起来像成功，恰好藏住了最该看的失败模式。

| 代码 | 触发 | 怎么改 |
|---|---|---|
| `PARAGRAPH_UNKNOWN` | 段号不在 `source.json` | 用 `render_prompt.py` 生成的段号，别自己编号 |
| `SUBJECT_EMPTY` / `OBJECT_EMPTY` | 少于 2 字符 | 主体客体必须是原文里的实体或数值，不能是"该处理"这类指代 |
| `RELATION_UNMAPPED` | 关系不在 16 个 id 里 | 换成最接近的受控关系；**不要**加词表来迁就一句话，词表是判据不是容器 |
| `SUBJECT_NOT_IN_PARAGRAPH` / `OBJECT_NOT_IN_PARAGRAPH` | 词不在所引段落 | 换段，或把主体改成原文写法。跨段的主体等于承认这一段没说清 |
| `STATEMENT_TOO_SHORT` | 英文 < 30 / 中文 < 12 字符 | 补上下文，而不是删字 |
| `STATEMENT_TOO_LONG` | > 320 字符 | 拆成两条断言 |
| `NOT_ATOMIC` | 有 and / 分号 / whereas / while，且命中 ≥2 个谓词线索 | 拆。复合句不是"更全面"，是不可判断真假 |
| `QUALIFIER_TYPE_UNKNOWN` | 不在 8 类里 | 归到 condition / population / method / timepoint / dose / location / comparator / statistic |
| `QUALIFIER_NOT_IN_PARAGRAPH` | 限定词不是原文片段 | 限定词必须是原文措辞；转述的限定词会让 `QUALIFIER_IN_EVIDENCE` 之后必然失败 |
| `CAUSAL_FROM_INFERENCE` | 因果关系 + `inference` + `hedge: none` | 要么把关系降为 `associates_with`，要么标 `hedge: may` |
| `POLARITY_UNKNOWN` / `HEDGE_UNKNOWN` / `CONFIDENCE_BASIS_UNKNOWN` | 值不在枚举里 | 见 `references/assertion-model.md` |

## 4. 证据绑定

| 症状 | 判定 | 行为 |
|---|---|---|
| 引文找不到 | `link_evidence.py` 在段内找不到覆盖主体+客体+限定词的句子跨度 | `role: none`，不产出纳米出版物，`counts.unbound += 1`，状态降 `partial` |
| 只能跨段凑齐 | 段内无解，相邻段有解 | `role: expanded`，`method: expanded_search`，状态降 `partial`，并在 `EVIDENCE_DIRECT` 警告里标出来 |
| 引文跨了 2 句以上 | `max_sentences = 2` | `minimality: fail`，`EVIDENCE_MINIMAL` 警告。跨 3 句通常说明这段把两件事揉在一起了 |
| 引文超过 420 字符 | `max_quote_chars` | 同上按 minimality 处理；超长引文等于没有定位 |
| 表格行 | 段 `is_table` | `TABLE_EVIDENCE` 警告：表格里的数字脱离表头就失去含义，读的人要回表 |

`unbound` 的断言**不消失**：`evidence.md` 末尾逐条列出并说明"所引段落里没有同时包含主体与客体的片段"。这是可核查的缺失，不是静默丢弃。

## 5. 审计报错

十六项 error 检查（`references/qa-checks.md` 有完整表）。最常见的五条与对应动作：

| 检查 | 典型成因 | 动作 |
|---|---|---|
| `EVIDENCE_VERBATIM` | 手改过 `linked.json` 的引文，或改了 `source.json` 的规范化步骤 | 不要手改引文。引文是切片，不是抄写；重新跑 `link_evidence.py` |
| `DIRECTION_MATCH` | 整句判断方向，把 "raised CEC and lowered Cd" 里 Cd 的方向判反 | 方向按**管辖该客体的最近谓词**判定；改 `governing_cue` 的输入而不是改断言 |
| `CAUSAL_OVERREACH` | 相关性写成因果 | 引文有 because / due to / 导致 才允许 `causes`；否则用 `associates_with` |
| `HEDGE_DROPPED` | 引文有 may / suggest / 可能，断言写成事实 | 补 `hedge`。这是错误，不是风格问题 |
| `TRIG_ROUNDTRIP` | 手改 `nanopubs.trig`，或改了 `np_trig` 没重跑 | 重跑 `build_nanopub.py`。TriG 是记录的序列化，不是独立文件 |

`audit.py` 退出 1 时**不要**通过放宽阈值让它变 0。阈值在 `assets/rules.json`，改动会被 `selfcheck.py` 的关系断言和负例检查发现——那是设计，不是障碍。

## 6. 预算超限

平台给 64 次模型请求 / 900 秒。`render_prompt.py` 每段一个提示，段落多时会超。

降级顺序（先做前两条，通常就够）：

1. 只渲染 `result` / `discussion` / `abstract` 三类章节的段——方法与背景多数只提供条件，不提供结论；
2. 每段只提一次，答案里允许 0–6 条断言（`max_claims_per_paragraph`），不要追问补全；
3. 仍然超，就分批跑：已完成的段先落盘，`assemble.py` 如实标 `partial`，`counts.paragraphs` 与 `sections` 会显示覆盖了多少。

**不要**因为预算不足去编造断言填补空缺。`partial` 比虚构的 `success` 有用。

## 7. 自查时该看的三个数

```bash
python scripts/selfcheck.py   # 63 项，末行 SELFCHECK: 63 checks, 0 failed
python src/reproduce.py       # 末行 RESULT: PASS
```

- `SELFCHECK: N checks, 0 failed` —— 负例有没有失效（负例失效意味着检查变成恒真）；
- `FORMAT RESULT: PASS` 里的 `install-package-size` —— 文件数与字节数，别贴着上限；
- `QA` 里 `checks[].checked` 为 0 的项 —— 没东西可查不等于通过。

## 8. 不要做的事

- 不要为了让审计通过而改 `assets/rules.json` 的阈值；先确认断言本身对不对。
- 不要手改 `source.json`。它的 `sha256` 进 `SOURCE_IDENTITY` 与每个纳米出版物的 `provenance`，改了整批标识符都会变。
- 不要手改 `nanopubs.trig` 或 `result.json` 的计数——前者被 `TRIG_ROUNDTRIP` 挡，后者与 `assertions` 长度对不上时 `format_check.py` 会失败。
- 不要把 `unbound` 的断言删掉让 `status` 变 `success`。那是在改变结论，不是修 bug。
- 不要联网抓 DOI 元数据补 `paper` 字段。缺失就写 `not_reported`，猜出来的 DOI 比没有 DOI 更坏。
