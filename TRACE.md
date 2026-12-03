# TRACE — 这个包是怎么被做出来的

记录顺序按"问题 → 判断 → 代价"写，不按时间线。每一步都能在 `trace/trace.jsonl` 里找到对应行（32 行 typed steps，11 对 tool_call/tool_result）。

## 0. 目标与不可退让的四条

阅读14 要的是 nanopublication：一条断言一个小图，带 provenance。摘要式笔记在这里没有用——下游要判断真假，必须能拿到一个主体、一个关系、一个客体，以及一段可以逐字比对的原文。

所以先定四件不做妥协的事，后面每个决定都从它们推出来：

1. **断言原子**：一条 = 一主体 + 一关系 + 一客体。连词连接的两个结果不是"更全面"，是不可判断真假。
2. **引文是切片**：`quote == text[start:end]` 由构造保证，不是抄写。
3. **定位可重算**：`P004 §S01 @547-685` 三个字段互相约束，拿到原文就能复现那一刀。
4. **标识符由内容决定**：改一个字就变，重跑不变。

## 1. 为什么先写判据再写抽取

提示词里写"请保持原子"不会有人遵守，模型也不知道"原子"的边界在哪。能落地的只有后置校验：把 `and` / 分号 / `whereas` / `while` 出现在 statement 里、且命中两个以上谓词线索的行判为 `NOT_ATOMIC` 并**拒收整行**。

代价是真实存在的。示例论文里这句话：

> the CEC gain was only 2.1 cmol kg-1 and available Cd reduction fell to 18.3%

只能留一半。23 条断言里因此少了 season 3 的 18.3%，这一条明确记在 `characterization.json` 的 `deviations_from_paper` 里，`score: 0.0`。把召回损失写进特征文件，比在文档里说"存在少量召回损失"有用。

## 2. 六个真问题

### 2.1 数字永远匹配不上

第一版证据窗口按标点切句再匹配关键词，15 条里 8 条报 `OBJECT_IN_EVIDENCE`。原因不在切句，在归一化：`norm_label("16.8")` 把小数点吃掉，得到 `"16 8"`，而原文里是 `16.8`。**只要客体是数字或带单位，就永远搜不到。**

修法不是改归一化（它服务锚点，必须折叠空白与标点），而是给 `_term_variants` 加一条原文小写形式。两条路径各管一件事。

### 2.2 方向不能按整句判

`raised CEC and lowered available Cd` 一句话两个方向。按整句找线索，对 `available Cd` 会命中 `raised`，把正确的 decrease 判成 `DIRECTION_MATCH` 失败。

中间试过"子句作用域"（按逗号切），效果更差：逗号把限定条件切散，窗口变短但覆盖不全。最终是**整句跨度 + 管辖该客体的最近谓词**——跨度管完整，谓词管方向。

### 2.3 章节骨架两处错误

- 首个 H1 被当成普通章节，编号整体偏移；它是文档标题，不该进 `sections`。
- `2 Materials and methods` 下辖 2.1/2.2 而自己没有段落，被当成空章节删掉，`method` 类型整体消失。

改成：首个 H1 作 `title`；只删除"同名且无内容"的空标题，父章节保留并让子章节继承 `kind`。

### 2.4 中文一次暴露三个假设

第三篇 fixture 用中文论文，三个地方同时崩：

- 作者解析返回空（只认 `[A-Za-z]`，分隔符不认 `、`）；
- 断言全部被拒（30 字符阈值对中文过高）；
- 方向检查失效（16 个关系只有英文线索词）。

三个都是把英文语料当默认值。修法分别是：认 CJK 与 `、，`；`min_statement_chars_zh = 12` 单独一档；16 个关系各补中英双语 support/contradict 线索。

### 2.5 自检里的两个"恒真"

- **标识符检查**：改 statement 后标识符应当变化，但自检一直绿——因为 `np_graphs` 里根本没写 statement 三元组，标识符看不到它。补 `npx:statement` 之后才真正绑定，并把自检改成独立重跑 `build_nanopub.py` 比对，而不是在同一进程里读回自己的输出。
- **`outputs_sha256` 含自身**：把 `result.json` 的摘要写进 `result.json`，写进去就改变了文件，重算永远不符。这种字段比没有更糟，它假装可校验。改成 `SHA256SUMS` 覆盖六个文件，`selfcheck.py` 重算比对，`sha256sum -c` 也能直接验。

### 2.6 关系映射的子串陷阱

`boosts_magic` 被吞成 `improves`，因为线索词匹配用了 `in`。改为精确 → 词形（inflection）→ 失败，**不做子串匹配**。宁可拒收并报 `RELATION_UNMAPPED`，也不要猜。

## 3. 验证矩阵

| 层 | 内容 | 现状 |
|---|---|---|
| 端到端 | case-a（英，含表格）/ case-b（英，无局限章节）/ case-c（中） | 3/3 `success` |
| 篡改负例 | 改字、挪偏移、翻方向、删 hedge、相关性写因果、空结果写"无影响"、限定词移出引文、复合句、重复断言 | 9/9 触发预期检查 |
| 拒收负例 | 生造关系、主体不在段、过短、非法限定词类型 | 按预期拒绝并带理由 |
| 边界 | 空文件、过短文本、无文字层 PDF、`case.json` 相对路径、中文 | 退出码与报告符合契约 |
| 确定性 | 同输入重跑 | `result.json` 与 `nanopubs.trig` 字节一致 |
| 打包 | 安装副本 50 文件 / 500KB / 2MB 上限，只含预检认识的类型 | 通过 |
| ARM schema | manifest / characterization / trace-step | 3/3 通过 |

合计 `SELFCHECK: 63 checks, 0 failed`，`python src/reproduce.py` 末行 `RESULT: PASS`。

## 4. 敏感性实测（不是估计）

在 case-a 上改 `assets/rules.json` 的阈值重跑 `link_evidence.py`：

| 参数 | 范围 | 指标 | 结果 |
|---|---|---|---|
| `max_sentences` | 1..4 | minimality 通过率 | 0.933 → 1.0（1 句时 15 条中 1 条跨句） |
| `max_quote_chars` | 200..800 | minimality 通过率 | 0.933 → 1.0 |
| `max_sentences` | 1..4 | unbound+expanded 率 | 0.0 → 0.0（这个旋钮不改变绑定成功率，只改变冗余告警） |

第三条是反直觉但重要的：放宽跨度不会让更多断言"找得到证据"，只会让找得到的那些更啰嗦。所以 `max_sentences = 2` 是保守选择，不是调参结果。

## 5. 提交路径

同一账号此前用平台 API 直传 bundle 被判 `missing_worker_submission`（score 0），所以这次走 Playground CLI：

```bash
playground submit --challenge-id product-arena-09-0e8befd4 \
  --outputs skills --skill skills/paper-nanopubs --no-auto-skills \
  --trace .scratch/session.jsonl --model "DeepSeek-V4.1-Flash" --harness "WorkBuddy"
```

提交前确认两件事：包内没有 `.jsonl` / `.tsv`（平台预检会判 `unsupported Skill resource` 并退回整次提交），也没有令牌或会话内容。

## 6. 没做的事

- **不声称与 nanopub-java 逐字节兼容**。`RA` 前缀与 base64url 规范一致，但规范化流程是自建的，官方 artifact code 对 RDF 做规范化后再哈希。这条写在 `references/serialisation.md` 与 `SKILL.md` 里，避免被当成标准实现。
- **不做实体消歧**。实体 URI 由规范化标签加哈希得到，跨论文合并留给下游。
- **不做图像理解**。图注可抽，曲线与色标不解读。
- **不提供常驻 chunk 索引**。`source.json` 每次按案例重建，预建索引会与论文版本哈希脱钩；`handoff.next_owner_hint` 里写了如果要补 RAG 该怎么做。

## 7. 一条经验

这个包里最值钱的不是 23 条断言，是那 9 个篡改负例。正向跑通只能证明代码不崩；负例才证明检查会响。每次加一条检查，都要同时加一条"故意违反它"的用例——否则那条检查很可能永远是绿的，而你不知道为什么。
