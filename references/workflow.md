# 流程与数据流

七个脚本，每一步一个 JSON 产物。中间产物都在 `work/`，交付物在 `output/`。

```
材料 (pdf/md/txt/case.json)
  └─ intake.py ──────────────► work/source.json       段落 + 偏移 + 元数据
        │                       work/intake-report.json
        ├─ render_prompt.py ──► work/prompts/P001.md …  每段一个提示
        │      （模型作答）
        ├─ apply_claims.py ───► work/claims.json        校验后的断言 + 拒收理由
        ├─ link_evidence.py ──► work/linked.json        引文 + 定位 + 直接/扩展
        ├─ build_nanopub.py ──► work/nanopubs.json      四个图 + 标识符
        │                       work/nanopubs.trig
        │                       work/ids.txt
        ├─ audit.py ──────────► work/qa-report.json     23 项检查（16 error / 7 warning）
        └─ assemble.py ───────► output/{result.json,nanopubs.json,nanopubs.trig,claims.csv,evidence.md,qa-report.json,SHA256SUMS}
```

## 每一步的退出码

| 脚本 | 0 | 非 0 |
|---|---|---|
| intake.py | 成功 | 3 = 材料不可用（无文字层、过短、找不到） |
| apply_claims.py | 至少一条通过 | 3 = 全部被拒 |
| link_evidence.py | 至少一条绑上证据 | 3 = 无断言 |
| build_nanopub.py | 生成了纳米出版物 | 2 = 标识符不可复现；3 = 没有可构建的断言 |
| audit.py | 无错误 | 1 = 有错误（警告不影响退出码） |
| assemble.py | status ≠ failed | 1 = status = failed |

退出码是给人看的契约：`src/reproduce.py` 直接用退出码判断整包是否可交付。

## 分段提问与预算

平台预算 64 次模型请求 / 900 秒。实践顺序：

1. 先 `intake.py`，看 `source.json` 的段落数与 `warnings`；
2. 再对 **abstract / results / discussion / conclusion** 的段落渲染提示并作答（这些段落承载可证伪结论）；
3. 方法与背景段落按剩余预算处理，它们多半只给条件，抽取收益低；
4. 任何时刻都可以先跑完 `link → build → audit → assemble`，得到一份 `partial` 的交付物，再继续补段落重跑。

`render_prompt.py --print P011` 只渲染一段，适合逐段推进；`--only P011` 只写一个文件。

## 幂等

同一份 `source.json` + 同一份答案 + 同一个 `--created-at`，七个脚本重跑得到**逐字节相同**的 `nanopubs.trig` 与 `result.json`。`selfcheck.py` 的第 8 组会验证这一点；不确定的部分（时间戳）由 `--created-at` 显式固定，而不是藏在代码里。

## 不建议的做法

- 跳过 `apply_claims.py` 直接把模型输出拼进 `linked.json`：关系不会映射，原子性不会被检查，审计会把它们当作既成事实。
- 手改 `work/linked.json` 里的 `quote`：`EVIDENCE_VERBATIM` 会立刻失败，因为引文必须等于原文切片。
- 用 `assemble.py` 之前的中间文件当交付物：`result.json` 里才有状态、统计与摘要哈希。
