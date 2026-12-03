# Changelog

## 1.0.0 — 2026-12-03

首个交付版本。面向 **阅读14｜Nanopublication**（`product-arena-09-0e8befd4`）。

### 能力

- **七步管线**：`intake` → `render_prompt` → `apply_claims` → `link_evidence` → `build_nanopub` → `audit` → `assemble`，每步一个脚本、一个退出码、一份中间产物。
- **断言模型**：一主体 + 一关系 + 一客体；限定词单独存放（8 类）；`hedge` 与 `confidence_basis` 记录"这话有多硬、凭什么"。
- **受控关系词表**：16 个 id，带方向、因果标志、inverse、中英双语线索；映射走精确 → 词形 → 失败，不做子串匹配。
- **最小证据绑定**：引文是原文切片 `text[start:end]`，定位串 `P004 §S01 @547-685` 可重算；一句话不够时扩到邻段并标 `expanded`。
- **四图纳米出版物**：assertion / provenance / pubinfo + 头图；`RA` 前缀内容标识符，`"RA" + base64url(sha256(TriG-URI-置空))[:24]`。
- **23 项审计**：16 项 error 阻断交付，7 项 warning 提示降级；拒收行带理由留下，`unbound` 断言在 `evidence.md` 末尾显式说明。
- **中英双语**：句子切分、作者解析、方向线索、断言长度阈值均分语言处理（`min_statement_chars_zh = 12`）。

### 交付物

- `output/` 七个文件：`result.json`、`nanopubs.json`、`nanopubs.trig`、`claims.csv`、`evidence.md`、`qa-report.json`、`SHA256SUMS`。
- `status` 三档 `success` / `partial` / `failed`，由审计与证据绑定共同决定，`partial` 是正常结论。
- 示例：`examples/demo-case/` 一篇 4968 字符论文 → 23 条断言 / 23 个纳米出版物 / 审计 0 错 0 警，输入答案一并落盘，可重跑。

### 开发中修掉的缺陷

这些都不是"改进"，是原本会出错的地方，记下来是因为它们各自留下了一条检查：

| 缺陷 | 表现 | 留下的检查 |
|---|---|---|
| `norm_label("16.8") → "16 8"` | 15 条里 8 条证据窗口跑偏 | `OBJECT_IN_EVIDENCE` + `_term_variants` 保留原文形式 |
| 方向按整句判定 | `raised CEC and lowered Cd` 里 Cd 的方向判反 | `DIRECTION_MATCH` + `governing_cue` 取最近谓词 |
| 首个 H1 被当章节 | 章节编号整体偏移 | `format_check.py` 的 demo 契约 |
| 空标题父章节被删 | `2 Materials and methods` 连同 method 类型消失 | 自检的章节骨架断言 |
| 中文断言全被拒 | 30 字阈值对中文过高 | `STATEMENT_TOO_SHORT` + 分语言阈值 |
| 关系子串匹配 | `boosts_magic` 被吞成 `improves` | `RELATION_UNMAPPED` |
| 标识符看不见 statement | 改断言不改 id，自检仍全绿（恒真） | `npx:statement` 三元组 + 独立重跑比对 |
| `outputs_sha256` 含自身 | 写入即改变文件，摘要永远对不上 | 改为 `SHA256SUMS` 覆盖六个文件，自检重算 |

### 已知边界

- 不判断结论对错，不覆盖全文，不做实体消歧，不解读图像。
- `RA` 标识符与 nanopub-java 的 artifact code 不逐字节兼容（规范化流程自建）。
- 原子性规则有召回代价：一句话里两个结果只能留一个，示例里因此漏掉 season 3 的 18.3%（见 `characterization.json`）。

### 测试与门

- `scripts/selfcheck.py`：63 项（三篇论文端到端 + 9 类篡改负例 + 边界 + 确定性）。
- `src/format_check.py`：13 项打包与格式检查。
- `src/arm_validate.py`：3 份 ARM schema。
- `src/reproduce.py` 串起全部：`RESULT: PASS` 才算可交付。
