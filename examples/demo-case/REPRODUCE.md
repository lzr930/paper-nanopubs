# 复现这个示例

`input/` 里有这篇论文和 23 行模型答案，`output/` 是管线跑出来的结果。下面六条命令只用这两个输入，**不需要任何网络、模型或第三方包**，产出与 `output/` 逐字节一致。

```bash
cd <repo root>
W=.work-demo

python scripts/intake.py --input examples/demo-case/input/case.md --out $W --case-id demo-01

python scripts/apply_claims.py --source $W/source.json \
  --answer examples/demo-case/input/claims-answer.json --out $W/claims.json

python scripts/link_evidence.py --source $W/source.json \
  --claims $W/claims.json --out $W/linked.json

# --created-at 必须固定：它进 pubinfo 图，也就进内容标识符
python scripts/build_nanopub.py --source $W/source.json \
  --linked $W/linked.json --out $W/np --created-at 2021-06-14T00:00:00Z

python scripts/audit.py --source $W/source.json --linked $W/linked.json \
  --nanopubs $W/np/nanopubs.json --out $W/qa.json

python scripts/assemble.py --source $W/source.json --linked $W/linked.json \
  --nanopubs $W/np/nanopubs.json --qa $W/qa.json --out $W/output

cd $W/output && sha256sum -c SHA256SUMS
```

`sha256sum -c` 应当六行全 OK。六个文件与 `examples/demo-case/output/` 里的同名文件摘要相同：

| 文件 | sha256（前 16 位） |
|---|---|
| `result.json` | `6a5d1ff7cbbe15ab` |
| `nanopubs.json` | `d0e8b7d102e7dc60` |
| `nanopubs.trig` | `a807b736ef2ceae4` |
| `claims.csv` | `a9eb758e1c0ffcfd` |
| `evidence.md` | `2e4b83e6154ff31e` |
| `qa-report.json` | `4fdce5ffc567f374` |

## 不固定时间会怎样

`--created-at` 省略时取当前 UTC 时间。`created_at` 出现在 pubinfo 图里，而内容标识符是整个 TriG（含 pubinfo）的哈希，所以每次重跑都会得到新的 `RA…` 标识符与新的 TriG 摘要。

这不是缺陷，是内容寻址的必然结果：同一份内容、不同的时间戳，是两个不同的纳米出版物。要判断"同一批断言是否稳定"，应当比较 `assertions[]`（顺序、主体、关系、客体、引文、定位），而不是比较标识符。

`scripts/selfcheck.py` 的确定性检查就是按这个口径做的：固定 `--created-at` 后比对 `result.json` 与 `nanopubs.trig` 的字节；同时另有一条检查确认"改一个字的 statement 必须改变标识符"。

## 只跑审计

如果只想看审计结论，前五步里可以跳过 `assemble.py`：`qa.json` 已经包含 23 项检查的逐项结果与失败明细。

```bash
python -c "import json;d=json.load(open('.work-demo/qa.json'));print(d['passed'],d['counts'])"
```
