---
name: paper-nanopubs
description: Turn a research paper into atomic, evidence-bound nanopublications. Splits prose into single-predicate assertions, binds each one to the smallest verbatim quote with a character locator, maps relations onto a controlled vocabulary, and exports TriG + JSON with content-addressed identifiers. Use when a paper must become machine-readable claims with provenance (nanopublication, assertion extraction, claim-evidence alignment, knowledge graph ingest).
---

# paper-nanopubs — 论文 → 可复核的纳米出版物

把一个 PDF / Markdown / 纯文本论文拆成**一条条可独立判断真假的断言**，每条绑定**最小充分证据片段**与**可回查的字符定位**，再导出成机器可直接解析的 TriG 与 JSON。

关键不是"总结得好"，而是**每条陈述都能被第三方按记录回到原文逐字核对**。

## 什么时候用

适用：

- 要把论文结论做成知识图谱 / 断言库 / 数据库的输入，下游程序直接消费；
- 要回答"这句话原文在哪、原话怎么说"，而不是给一段概述；
- 要区分"论文测到的"与"作者推测的"，并且希望这个区别被记录而不是被抹平；
- 同一批论文要反复抽取，结果需要可复现（同输入同输出、同标识符）。

不适用：

- 只要一段摘要或综述（那是阅读任务，不是断言抽取）；
- 材料没有文字层（扫描件）且没有 OCR 结果 —— 见"异常处理"；
- 要求覆盖论文全部句子 —— 本 Skill 只抽**可证伪的科研断言**，背景与方法罗列会被有意略过。

## 评测环境入口

平台把案例输入放在 `/input/case.json`，中间产物写 `/app/work`，交付物写 `/app/output`：

```bash
python scripts/intake.py --input /input/case.json --out /app/work --task /input/task.md
python scripts/render_prompt.py --source /app/work/source.json --out /app/work/prompts
# 模型按 prompts/P003.md 逐段作答，结果写成 /app/work/answers.json
python scripts/apply_claims.py  --source /app/work/source.json --answer /app/work/answers.json --out /app/work/claims.json
python scripts/link_evidence.py --source /app/work/source.json --claims /app/work/claims.json --out /app/work/linked.json
python scripts/build_nanopub.py --source /app/work/source.json --linked /app/work/linked.json --out /app/work
python scripts/audit.py         --source /app/work/source.json --linked /app/work/linked.json --nanopubs /app/work/nanopubs.json --out /app/work/qa-report.json
python scripts/assemble.py      --source /app/work/source.json --linked /app/work/linked.json --nanopubs /app/work/nanopubs.json --qa /app/work/qa-report.json --out /app/output
```

`case_id` 取 `case.json` 的 `case_id` / `id` 字段；没有就用 `--case-id` 指定。`--input` 也可以直接指向论文文件或目录（目录里取第一个 `.pdf/.md/.txt`）。

`intake.py` 也接受**已经抽好的文本**（`case.json` 里内联 `text`），以及 PDF（`pdftotext` 优先，`pypdf` 兜底）。

## 七个步骤

| 步骤 | 脚本 | 输入 → 输出 | 这一步负责什么 |
|---|---|---|---|
| 1 摄入 | `intake.py` | 材料 → `work/source.json` | 段落切分、字符偏移、标题分级、元数据（标题/作者/年/DOI/版本哈希） |
| 2 提问 | `render_prompt.py` | `source.json` → `work/prompts/P001.md` | 每段一个提示，带受控关系表与输出契约 |
| 3 校验 | `apply_claims.py` | 模型答案 → `work/claims.json` | 结构、关系映射、原子性、主体是否真在该段；拒收行带理由 |
| 4 绑定 | `link_evidence.py` | `claims.json` → `work/linked.json` | 最小句子跨度、逐字引文、定位串、直接/扩展证据 |
| 5 构建 | `build_nanopub.py` | `linked.json` → `work/nanopubs.{json,trig}` | 三个命名图 + 内容标识符 |
| 6 审计 | `audit.py` | 以上 → `work/qa-report.json` | 23 项检查，16 项错误阻断交付 |
| 7 组装 | `assemble.py` | 全部 → `output/` | `result.json` + 六种导出（含 `SHA256SUMS`），状态三档 |

全部纯标准库，不需要安装依赖。

## 断言长什么样

一条断言只允许**一个主体、一个关系、一个客体**，限定条件单独存放：

```json
{
  "paragraph": "P011",
  "subject": "available Cd",
  "relation": "decreases",
  "object": "0.027 mg kg-1",
  "statement": "Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season.",
  "qualifiers": [
    {"type": "dose", "text": "40 t ha-1"},
    {"type": "timepoint", "text": "first season"}
  ],
  "polarity": "positive",
  "hedge": "none",
  "confidence_basis": "direct_measurement"
}
```

- `relation` 必须取自 `assets/relations.json` 的 16 个 id；生造词会被拒收（`RELATION_UNMAPPED`）。
- `qualifiers` 的类型限于 condition / population / method / timepoint / dose / location / comparator / statistic。
- `hedge` 记录原文的语气（none / may / suggests / uncertain）。**把 may 写成没有**是错误，不是风格问题。
- `confidence_basis` 说明这个结论怎么来的：direct_measurement / reported_statistic / inference / not_reported。

## 证据怎么绑定

证据不是手抄的引文，而是**原文的切片**：

```
quote  ==  paragraph_text[start:end]        # 逐字，由构造保证
locator =  "P011 §S09 @3447-3530"           # 段号 §章节 @全文绝对偏移
```

选取规则：在引用段内找**覆盖主体、客体与全部限定词的最短连续句子跨度**；一句话不够时扩到相邻段（记为 `role: expanded`，并降级为 indirect）。找不到就不产出纳米出版物，而是把断言记为 `unbound` 并写进 `uncertainty`。

## 标识符

每条纳米出版物有 `RA` 开头的内容标识符：

```
canonical = TriG(np) 中把自身 URI 置空后的序列化
id        = "RA" + base64url(sha256(canonical))[:24]
```

改一个字，标识符就变；同一输入重跑，标识符不变。`audit.py` 会重算并比对（`IDENTIFIER_STABLE`、`TRIG_ROUNDTRIP`）。这不声称与 nanopub-java 的 artifact code 逐字节兼容，只保证内容寻址与可复现；见 `references/serialisation.md`。

## 质量门（会真的失败）

| 检查 | 严重度 | 触发条件 |
|---|---|---|
| EVIDENCE_VERBATIM | 错误 | 引文不等于原文切片 |
| EVIDENCE_LOCATOR | 错误 | 定位串与偏移不一致 |
| SUBJECT_IN_EVIDENCE / OBJECT_IN_EVIDENCE | 错误 | 引文里找不到主体或客体 |
| QUALIFIER_IN_EVIDENCE | 错误 | 限定词不在引文里（说明条件被放宽了） |
| DIRECTION_MATCH | 错误 | 关系方向与管辖该客体的谓词相反 |
| CAUSAL_OVERREACH | 错误 | 因果断言，引文只有相关性措辞 |
| HEDGE_DROPPED | 错误 | 引文有 may / suggest，断言却写得像事实 |
| NO_EFFECT_SUPPORTED | 错误 | 断言"无影响"，引文没有零结果表述 |
| ATOMICITY | 错误 | 一句话里两个谓词被 and / 分号连在一起 |
| DUPLICATE_ASSERTION | 错误 | 同主体同关系同客体重复 |
| SOURCE_IDENTITY / IDENTIFIER_STABLE / TRIG_ROUNDTRIP | 错误 | 来源或标识符不可复现 |
| EVIDENCE_DIRECT | 警告 | 支撑来自邻段（间接证据已标注） |
| EVIDENCE_MINIMAL | 警告 | 引文跨了 2 句以上 |
| SOURCE_METADATA | 警告 | DOI / 作者 / 年份未报告 |

`result.json` 的 `status` 由审计决定：无断言 → `failed`；有错误或有间接/未绑定证据 → `partial`；全绿 → `success`。**partial 是正常结论，不是失败**——它准确描述了"哪些能交付、哪些不能"。

## 异常处理

| 情况 | 行为 |
|---|---|
| PDF 无文字层 / 加密 | `intake.py` 退出 3，写 `work/intake-report.json` 说明原因，不产出空结果 |
| 文本 < 200 字符 | 同样退出 3：材料不足以支撑断言 |
| 段落无标题 | 退化为"全文一段"，记为 `warnings`，仍可抽取 |
| 模型给出生造关系 | 该行拒收并记 `RELATION_UNMAPPED`，其余行继续 |
| 主体/客体不在所引段落 | 拒收 `SUBJECT_NOT_IN_PARAGRAPH` / `OBJECT_NOT_IN_PARAGRAPH` |
| 引文找不到 | 断言保留但标 `unbound`，不生成纳米出版物，状态降到 `partial` |
| 元数据缺失 | 字段置 null，`*_status: not_reported`，出警告；**不猜** |
| 中文材料 | 句子切分、作者解析、关系线索词均有中文支持；断言长度阈值降到 12 字 |

预算：平台给 64 次模型请求 / 900 秒。按段提问时优先 **results / discussion / abstract**，方法与背景通常只提供条件而非结论。一次跑不完就先把已完成的段落落盘，`assemble.py` 会如实标 `partial`。

## 自查

```bash
python scripts/selfcheck.py    # 63 项：三篇论文端到端 + 9 类审计负例 + 边界 + 确定性
python src/reproduce.py        # 全链路：自查 → 安装副本 → 格式门 → ARM schema
```

## 边界

- 不判断论文结论**对不对**，只保证断言与原文、证据与位置三者一致。
- 不做跨论文合并：实体用规范化标签加哈希做局部归一，不做全局消歧（同一术语在不同论文里可能是两个实体）。
- 不处理图像内容：图注文字可抽，图像本身不解读。
- 页码不进入定位：分页依赖抽取工具，字符偏移才是文档内稳定坐标。
- 提交包只放评测接收的类型（`.md .json .py .yaml .txt .csv`）；`.jsonl` / `.tsv` 会被预检退回，管线因此从不写行式 JSON。

版本 1.0.0。改动见 `CHANGELOG.md`。
