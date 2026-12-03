# 输出契约

`assemble.py` 写出的 `output/` 是交付面。下游程序只读这一层，`work/` 是中间过程，可以丢。

七个文件，两种读者：

| 文件 | 读者 | 一句话 |
|---|---|---|
| `result.json` | 平台 / 下游程序 | 机器契约：状态、断言数组、计数、审计摘要、校验和 |
| `nanopubs.json` | 程序 | 每条纳米出版物的四部分：assertion / provenance / pubinfo / head |
| `nanopubs.trig` | RDF 工具 | 同一批数据的 TriG 序列化，三元组库可直接加载 |
| `claims.csv` | 表格复核 | 一断言一行，固定 13 列，可拼接比较 |
| `evidence.md` | 人 | 逐条断言 + 引文 + 定位串，按序读一遍即可复核 |
| `qa-report.json` | 审计 | 每项检查的 `checked` 数与失败明细 |
| `SHA256SUMS` | 任何人 | 上述六个文件的 sha256，`sha256sum -c` 直接验 |

格式统一：UTF-8 无 BOM、LF 换行、文件末尾一个换行、JSON `indent=2` 且键按生成顺序写出（不排序，因此 diff 稳定）。

## 1. `result.json` 顶层

| 字段 | 类型 | 含义 | 为空意味着 |
|---|---|---|---|
| `case_id` | string | 案例标识，取自 `case.json` 或用 `--case-id` | 不可能为空，兜底 `"case"` |
| `status` | `success` / `partial` / `failed` | 交付档位，见 §2 | — |
| `task` | string | 本次任务的一句话描述（固定文本） | 无 |
| `paper` | object | `title` / `authors` / `year` / `doi`，各配一个 `*_status` | 字段为 `null` 且 `*_status: not_reported`，**不猜** |
| `source` | object | `path` / `format` / `extractor` / `chars` / `sha256` / `version` | 不存在，摄入失败就不会走到这里 |
| `assertions` | array | 已交付的断言，每条对应一个纳米出版物 | 空数组只出现在 `failed` |
| `counts` | object | 八个计数器，见 §4 | — |
| `qa` | object | `passed` / `checks` / `errors` / `warnings` / `report` | — |
| `uncertainty` | array | 每条被降级的断言及原因 | 空数组表示没有降级项 |
| `change_log` | array | 三步各做了什么、结果如何 | 固定三条 |
| `outputs` | object | 六个别名到相对路径的映射 | — |
| `skill` | object | `name` / `version` | — |
| `outputs_sha256` | object | 五个兄弟文件的摘要，**不含自身**，见 §7 | — |

`paper.*_status` 三值：`reported`（原文明确写了）、`inferred`（从版式或上下文推断，如首个 H1 当标题）、`not_reported`（没有）。三者的区别是有意的：`inferred` 可以被推翻，`not_reported` 不能被填成看似确定的空字符串。

## 2. `status` 三档

判定在 `assemble.py`，只看两件事——有没有断言、审计是否干净：

| 值 | 条件 | 含义 |
|---|---|---|
| `failed` | 一条断言都没有 | 材料不可用或全部被拒。仍然写出全部文件，方便看 `intake-report.json` 与拒收理由 |
| `partial` | 审计有 error，**或**存在 `unbound`（证据找不到），**或**存在 `expanded`（证据来自邻段） | 能交付的部分已交付，缺的部分写在 `uncertainty` 与 `evidence.md` 末尾 |
| `success` | 有断言且审计 0 error、无 unbound、无 expanded | 每条断言都有段内直接证据 |

**`partial` 是正常结论，不是失败。** 它准确描述了"哪些能交付、哪些不能"，比把 23 条里 2 条证据不足的强行标成 `success` 有用。

注意 `partial` 的三种触发原因互不相同，读 `counts` 区分：`unbound > 0` 是证据缺失，`expanded_evidence > 0` 是证据跨段，`qa.errors > 0` 是断言本身有问题。

## 3. `assertions[]` 单条

| 字段 | 说明 |
|---|---|
| `id` | `A001` 起，按产出顺序；与 `claims.csv`、`evidence.md`、`uncertainty.claim` 对齐 |
| `paragraph` | 来源段号 `P004` |
| `nanopub_id` | `RA` + 24 字符 base64url，144 bit |
| `nanopub_uri` | `https://w3id.org/paper-nanopubs/np/<id>` |
| `statement` | 断言正文，单谓词，30–320 字符（中文 12 起） |
| `subject` / `object` | `{label, normalized, uri}`；`normalized` 供匹配，`label` 是原文写法 |
| `relation` | `{id, label, direction, causal}`，`id` 必属 16 个受控关系 |
| `qualifiers` | `[{type, text}]`，8 类，`text` 必须是原文片段 |
| `polarity` | `positive` / `negative` |
| `evidence` | `{quote, locator, abs_start, abs_end, role, minimality, coverage}` |
| `confidence` | 字符串小数，来自 `assets/rules.json` 的映射，不是模型自评 |
| `confidence_basis` | `direct_measurement` / `reported_statistic` / `inference` / `not_reported` |
| `hedge` | `none` / `may` / `suggests` / `uncertain` |

`confidence` 是**字符串**不是数字，故意的：RDF 里写成 `"0.80"^^xsd:decimal`，JSON 里保持同形，避免 `0.8` 与 `0.80` 在两边表示不同。

## 4. `counts`

| 键 | 含义 |
|---|---|
| `assertions` | 已交付断言数 = `len(assertions)` |
| `nanopublications` | 纳米出版物数，正常等于 `assertions` |
| `paragraphs` / `sections` | 摄入阶段切出的段数与章节数 |
| `direct_evidence` | 证据来自引用段本身 |
| `expanded_evidence` | 证据扩到相邻段（`role: expanded`） |
| `unbound` | 找不到证据，未产出纳米出版物 |
| `rejected_rows` | `apply_claims.py` 拒收的行数，来自 `work/claims.json` |

`rejected_rows` 只统计模型给的行被拒，不统计"模型没提到的句子"——本 Skill 不承诺全文覆盖，别把它误读成召回率。

## 5. 定位串

```
locator = "P004 §S01 @547-685"
           └段号  └章节  └全文绝对字符偏移 [start, end)
```

四个数必须自洽：

```
evidence.quote == paragraphs[P004].text[start:end]
abs_start      == paragraphs[P004].offset + start
abs_end        == abs_start + (end - start)
```

`audit.py` 的 `EVIDENCE_VERBATIM` 用前两式重算，`EVIDENCE_LOCATOR` 用第三式。任一处对不上就报 error——这是"可回查"的全部含义：拿到 `source.json` 的原文，按 locator 切出来的字符串必须与 `quote` 逐字相同，不需要信任任何人的转述。

## 6. `nanopubs.json` 与 `nanopubs.trig`

一条记录 = 四个命名图：

```
<.../np/RAxxxx#assertion>   主体、关系、客体、限定词、原文句
<.../np/RAxxxx#provenance>  agent、method、document{identifier,sha256,version}、hedge、confidence_basis
<.../np/RAxxxx#pubinfo>     created_at、creator、case_id、statement、confidence、license
<.../np/RAxxxx>             头图，用 np:hasAssertion / hasProvenance / hasPublicationInfo 指向三者
```

IRI 模板固定，改模板等于改标识符，`audit.py` 的 `IDENTIFIER_STABLE` 会立刻失败。

TriG 侧只允许四种前缀 `np:` `npx:` `rel:` `prov:`；`format_check.py` 的 `trig-shape` 数 `np:Nanopublication ;` 的块数、配平花括号、并要求 `#assertion` / `#provenance` / `#pubinfo` 各至少出现块数次——三者之一缺失，说明序列化函数被改坏了。

`nanopubs.trig` 必须整体等于 `nanopubs.json` 的重新序列化（`TRIG_ROUNDTRIP`），所以**不要手改 TriG**：改了也过不了审计。

## 7. 校验和：为什么是两份

`result.json` 不能包含自己的摘要——任何写进去的值都会改变文件本身。于是：

- `result.outputs_sha256` 覆盖五个兄弟文件：`nanopubs.json`、`nanopubs.trig`、`claims.csv`、`evidence.md`、`qa-report.json`；
- `output/SHA256SUMS` 覆盖六个（含 `result.json`），格式与 `sha256sum` 输出一致。

复核：

```bash
cd output && sha256sum -c SHA256SUMS
```

`selfcheck.py` 会重算这六条并对比，所以 `SHA256SUMS` 不是装饰——摘要漂移会让自检失败。

## 8. `claims.csv` 十三列

```
id, paragraph, subject, relation, object, statement,
qualifier_type, qualifier_text, evidence_locator, evidence_role,
confidence, confidence_basis, nanopub_id
```

一条断言带多个限定词时按限定词展开成多行（`id` 相同），这样表格工具里可以直接按 `qualifier_type` 筛选，不需要解析嵌套结构。拼接多篇论文时保留 `id` 列并在前面加一列 `case_id`，不要重编号。

## 9. `evidence.md`

固定版式：一级标题 → 论文行 → 版本行 → 说明 → 每条断言一个二级标题，下面 3–4 行 bullet（主体/关系/客体、限定词、证据定位、置信度）→ 引文引用块。末尾列出 `unbound` 的断言并说明为什么没交付。

它的用途是**人工抽检**：随机挑三条，按 locator 回原文，看引文是否逐字。如果这一步反复通过，`EVIDENCE_VERBATIM` 的可信度就不依赖代码自证。

## 10. `qa-report.json`

```json
{"case_id": "...", "passed": true,
 "counts": {"claims": 23, "errors": 0, "warnings": 0, "checks": 23, "nanopublications": 23},
 "checks": [{"id": "EVIDENCE_VERBATIM", "severity": "error", "status": "pass",
             "checked": 23, "failures": [], "note": ""}],
 "uncertainty": [...]}
```

`checks[].checked` 是该检查实际检查了多少条——0 的检查不算通过，只是没东西可查，读报告时先看这个数再看 `status`。失败明细带断言 id，可直接回 `evidence.md` 定位。

## 11. 下游怎么读

1. 先看 `status`。`failed` 就停，读 `intake-report.json`；`partial` 继续，但把 `uncertainty` 一起入库。
2. 用 `assertions[].id` 做主键，`nanopub_id` 做内容指纹；两者不要混用——前者是本次运行的序号，后者是内容决定的。
3. `unbound` 的断言不在 `assertions[]` 里（没有纳米出版物就不算交付）。要它们就读 `result.json` 以外的 `work/claims.json`，或看 `evidence.md` 末尾。
4. 不要把 `hedge: may` 的断言当事实入库；`confidence` 与 `hedge` 是两个独立信号，前者说证据类型，后者说原文语气。
