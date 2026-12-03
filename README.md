# paper-nanopubs

把论文拆成**可独立判断真假的断言**，每条绑定**最小逐字引文**与**可回查的字符定位**，导出成 TriG / JSON / CSV 三种形态的纳米出版物集合。

面向 **阅读14｜Nanopublication**（`product-arena-09-0e8befd4`）。仓库：见 `GITHUB_URL.txt`。

## 1. 这是什么

四个问题，四个机制：

| 问题 | 机制 | 失败会怎样 |
|---|---|---|
| 拆得细 | 一条断言 = 一个主体 + 一个关系 + 一个客体；连词与分号触发原子性检查 | `NOT_ATOMIC` 拒收整行，而不是把复合句塞进一个字段 |
| 对得上 | 引文是原文切片 `text[start:end]`，不是抄写 | `EVIDENCE_VERBATIM` 直接失败 |
| 追得回 | 定位串 `P011 §S09 @3447-3530` + 论文 DOI/版本哈希 + 内容标识符 | `EVIDENCE_LOCATOR` / `SOURCE_IDENTITY` 失败 |
| 读得懂 | TriG 三个命名图 + JSON 同构记录 + 固定列 CSV | `TRIG_ROUNDTRIP` 失败（文件不是记录的序列化） |

它不判断论文结论对不对，只保证"断言说了什么、原文在哪、凭什么这么说"三者一致。

## 2. 快速开始

```bash
# 材料 → 段落与元数据
python scripts/intake.py --input paper.md --out work --case-id demo-01

# 每段一个提示（也可 --print P011 只渲染一段）
python scripts/render_prompt.py --source work/source.json --out work/prompts

# 模型答案 → 结构校验（拒收行会带理由留下）
python scripts/apply_claims.py  --source work/source.json --answer answers.json --out work/claims.json

# 绑定最小引文
python scripts/link_evidence.py --source work/source.json --claims work/claims.json --out work/linked.json

# 生成纳米出版物与标识符
python scripts/build_nanopub.py --source work/source.json --linked work/linked.json --out work

# 审计 → 组装
python scripts/audit.py    --source work/source.json --linked work/linked.json --nanopubs work/nanopubs.json --out work/qa-report.json
python scripts/assemble.py --source work/source.json --linked work/linked.json --nanopubs work/nanopubs.json --qa work/qa-report.json --out output
```

最小可运行示例见 `examples/demo-case/`：一篇 4968 字符的论文，产出 23 条断言、23 个纳米出版物、审计 0 错 0 警；输入答案 `input/claims-answer.json` 一并落盘，可以端到端重跑；固定 `--created-at` 后与 `output/` 逐字节一致，命令与摘要见 [`examples/demo-case/REPRODUCE.md`](examples/demo-case/REPRODUCE.md)。**那是示例，不是正式案例结果。**

## 3. 输出契约

`output/` 下七个文件，全部 UTF-8、LF、末尾换行：

| 文件 | 给谁看 | 内容 |
|---|---|---|
| `result.json` | 平台 / 下游程序 | `case_id`、`status`、`paper`、`source`、`assertions[]`、`counts`、`qa`、`uncertainty`、`change_log`、`outputs_sha256`、`skill` |
| `nanopubs.json` | 程序 | 每条纳米出版物的四个图、证据、来源、置信度 |
| `nanopubs.trig` | RDF 工具 | 同一批数据的 TriG 序列化，可被三元组库直接加载 |
| `claims.csv` | 表格复核 | 一断言一行，固定 13 列，含定位串与标识符 |
| `evidence.md` | 人 | 逐条断言 + 引文 + 定位串，按顺序读一遍即可复核 |
| `qa-report.json` | 审计 | 23 项检查的逐项结果与失败明细 |
| `SHA256SUMS` | 任何人 | 上述六个文件的摘要，`sha256sum -c` 直接验 |

`status` 三档：`failed`（无断言）/ `partial`（有错误，或有间接、未绑定证据）/ `success`（全绿）。

`result.json` 不能包含自己的摘要——写进去就改变了文件。所以 `outputs_sha256` 只覆盖五个兄弟文件，六个文件（含 `result.json`）统一由 `SHA256SUMS` 覆盖，`selfcheck.py` 会重算比对。

## 4. 方法与判据

- **原子性**：断言的 `statement` 里出现 and / 分号 / whereas / while，且能匹配到两个以上谓词线索 → 判为复合句。复合句不是"更全面"，而是不可判断真假。
- **证据最小性**：以**整句**为单位寻找覆盖全部关键词的最短连续跨度。切子句会得到更短的引文，但容易变成断章取义，因此不用。
- **方向判定**：在**管辖该客体的子句**内找最近的谓词线索。"raised CEC and lowered available Cd" 对 `available Cd` 来说谓词是 lowered，不是 raised——按整句判断会把正确的断言判错。
- **因果克制**：关系 `causes` 要求引文里有因果连接词（because / due to / 导致 / 说明 …）。只有 correlat / associated 时判 `CAUSAL_OVERREACH`。
- **对冲保留**：引文有 may / might / suggest / 可能，断言写 `hedge: none` → `HEDGE_DROPPED`。
- **内容寻址**：`id = "RA" + base64url(sha256(TriG 中 URI 置空))[:24]`，144 bit。改一个字就变，重跑不变。

## 5. 目录与文件

```
SKILL.md                  触发条件与使用说明（平台加载的入口）
scripts/                  npx.py 核心库 + 七步脚本 + selfcheck.py
assets/relations.json     16 个受控关系：定义、方向、正负线索（中英）、别名
assets/rules.json         阈值：断言长度、引文跨度、置信度映射（中文单独一档）
references/               八篇方法说明：流程、断言模型、词表、证据、序列化、审计、输出契约、异常
examples/demo-case/       一次真实运行的最小示例（输入 + 输出）
tests/fixtures/           三篇论文（英/英/中）与三份模型答案，自检的输入
src/                      复现入口、格式门、安装副本构建、ARM schema 校验、打包
schemas/                  平台提供的三份 ARM schema（自写最小校验器使用）
```

`skills/` 是生成的安装副本（`python src/build_install.py`），不要手改。

## 6. 打包与提交限制

`skills/` 只放评测接收的类型：`.md .json .py .yaml .txt .csv`。

平台预检的实测结论（来自平台返回的 `execLog`）：`.jsonl` 与 `.tsv` 会被判为 `unsupported Skill resource` 并退回整次提交；且 `--outputs` 目录会被整体拷成包内 `outputs/` 与 `results/` 两份，一个违规文件报两条。因此本包**不产出行式 JSON**，表格用 CSV。

限制：≤50 个文本文件、单文件 ≤500KB、合计 ≤2MB、无符号链接。当前安装副本 37 文件 / 约 337KB。

示例里的 `nanopubs.trig`（`.trig` 不在白名单）与 `SHA256SUMS`（无后缀，类型不可判定）不进安装副本，只留在仓库里。它们由管线在运行期生成，不需要随 Skill 分发。

## 7. 限制

- **不做实体消歧**：实体的 URI 由规范化标签加哈希得到，同一术语在不同论文里仍是两个实体，跨论文合并需下游自己决定。
- **不做图像理解**：图注可抽，图中的曲线与色标不解读。
- **不做全文覆盖**：一段里可能有多条断言只被抽出部分，`counts.rejected_rows` 与 `uncertainty` 会说明缺了什么；覆盖率不是本 Skill 的指标，可证伪性才是。
- **标识符不与 nanopub-java 逐字节兼容**：`RA` 前缀与 base64url 规范一致，但规范化流程是本包自己的，见 `references/serialisation.md`。
- **中文断言偏短**：`min_statement_chars_zh = 12`，比英文的 30 低，原因是字符信息密度不同；这条阈值在 `assets/rules.json` 里可改。

## 8. 维护

- 改词表：先改 `assets/relations.json`，再跑 `python src/reproduce.py`；`selfcheck.py` 的关系断言会立刻暴露不一致。
- 改阈值：只改 `assets/rules.json`。阈值写进脚本会让"判据"变成隐藏行为。
- 改序列化：`scripts/npx.py` 的 `np_graphs` 与 `np_trig` 必须同步，`audit.py` 的 `TRIG_ROUNDTRIP` 会挡住漂移。
- 任何改动后必须 `RESULT: PASS`，并且 `skills/` 重新生成（`src/reproduce.py` 会自动做）。
