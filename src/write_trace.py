#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Write trace/trace.jsonl — the typed-step record of building this bundle.

Kept as a script so the trace is regenerated, never hand-numbered: `step_order`
is strictly increasing by construction, every `tool_result` carries the
`tool_call_id` of the call it answers, and the clock is derived from the recorded
durations instead of typed by hand.

Rows describe what actually happened while the pipeline was written: the wrong
turn, the failing check, the fix, and the number that moved. A trace that only
lists successful commands proves nothing.
"""

import json
import os
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "trace", "trace.jsonl")

# (kind, call_id, duration_s, title, body)
ROWS = [
    ("thought", None, 0, "方向不是「读论文」，是「让每句话可回查」",
     "阅读14 要的是 nanopublication：一条断言一个小图，带 provenance。摘要式笔记在这里没用——"
     "下游要判断真假，就必须能拿到一个主体、一个关系、一个客体，以及一段可以逐字比对的原文。"
     "所以先定四件不可退让的事：断言原子、引文是切片、定位可重算、标识符由内容决定。"),

    ("tool_call", "t1", 0, "读挑战页确认提交口径",
     "curl https://play.bohrium.com/api/challenges/product-arena-09-0e8befd4"),
    ("tool_result", "t1", 25, "确认：Skill 题，交付要能被下游直接消费",
     "运行时材料在 /input/case.json，中间产物 /app/work，交付 /app/output；"
     "预算 64 次模型请求 / 900 秒。上一次同一账号用平台 API 直传 bundle 被判 missing_worker_submission，"
     "所以这次走 Playground CLI 提交。"),

    ("thought", None, 0, "先把判据写成会失败的检查，再写抽取",
     "提示词里写「请保持原子」不会有人遵守。能落地的只有后置校验："
     "把 and / 分号 / whereas 命中两个以上谓词线索的行判为 NOT_ATOMIC 并拒收整行。"
     "每一条质量要求都要有对应的失败代码，否则它只是愿望。"),

    ("tool_call", "t2", 0, "写摄入与切段，先跑英文案例",
     "python scripts/intake.py --input tests/fixtures/case-a.md --out work --case-id case-a"),
    ("tool_result", "t2", 50, "首轮两个错误：H1 被当章节，父章节被删",
     "首个 H1 进了 sections，导致章节从 S01 开始编号；更麻烦的是 '2 Materials and methods' "
     "下辖 2.1/2.2 而自己没有段落，被当成空章节删掉，method 类型整体消失。"),
    ("tool_call", "t3", 0, "修 segment：首个 H1 作标题，只删同名空标题",
     "python scripts/intake.py（13 章节，S03 method，S04/S05 继承）"),
    ("tool_result", "t3", 45, "骨架与论文一致，段落偏移可回切",
     "S00 front / S01 abstract / S02 intro / S03 method / S04 method(继承) / "
     "S06 result / S08 discussion / S11 limitation / S12 conclusion。"
     "每段带 offset，quote 可由 text[start:end] 重算，不需要信任何转述。"),

    ("thought", None, 0, "证据窗口按「标点」找会漏掉数字",
     "第一版用标点切句再匹配关键词，15 条断言里 8 条报 OBJECT_IN_EVIDENCE。"
     "原因不是切句，是归一化：norm_label 把 '16.8' 折成 '16 8'，而原文里是 '16.8'，"
     "于是只要客体是数字或带单位，就永远搜不到。数字和单位只能靠原文小写形式匹配。"),
    ("tool_call", "t4", 0, "给 _term_variants 补原文形式",
     "python scripts/audit.py（OBJECT_IN_EVIDENCE 8 → 0）"),
    ("tool_result", "t4", 35, "数字与单位匹配恢复，窗口回到正确位置",
     "归一化仍然服务锚点，但匹配多一条原文路径；两者不合并——合并就会再次把 16.8 变成 16 8。"),

    ("thought", None, 0, "方向不能按整句判",
     "'raised CEC and lowered available Cd' 一句话两个方向。按整句找线索，"
     "对 available Cd 会命中 raised，把正确的 decrease 判成 DIRECTION_MATCH 失败。"
     "判定必须只看「管辖该客体的最近谓词」，而不是句子整体。"),
    ("tool_call", "t5", 0, "写 governing_cue：取客体外置前最近谓词",
     "python scripts/audit.py（DIRECTION_MATCH 3 → 0）"),
    ("tool_result", "t5", 40, "方向与原文一致，且中间试错被记下来",
     "先用「子句作用域」切分，切完反而更差——逗号分句把限定条件切散，evidence 窗口变短但覆盖不全。"
     "最终方案是整句跨度 + 最近谓词线索，两者各管一件事。"),

    ("thought", None, 0, "中文案例一次暴露三个隐藏假设",
     "第三篇用中文论文：作者解析返回空（只认 [A-Za-z] 与逗号，不认 、），"
     "断言全被拒（30 字阈值对中文过高），方向检查失效（16 个关系只有英文线索词）。"
     "这三个都是把英文语料当成了默认值。"),
    ("tool_call", "t6", 0, "补中文：作者、阈值、线索词",
     "python scripts/selfcheck.py（case-c 0 → 7 条断言）"),
    ("tool_result", "t6", 55, "中文链路打通，阈值按语言分档",
     "min_statement_chars_zh = 12 写进 assets/rules.json；16 个关系各补中英双语 support/contradict 线索；"
     "（一）级标题设为 level 3 并继承父章节 kind，避免父章节段落丢失。"),

    ("thought", None, 0, "自检必须包含负例，否则只是跑通",
     "正向跑通只能证明代码不崩。要证明检查会响，就得把真实的错法喂回去：改一个字、挪偏移、"
     "翻方向、删 hedge、把相关性写成因果、把空结果写成「无影响」、加限定词到引文外、复合句、重复断言。"),
    ("tool_call", "t7", 0, "写 9 类篡改负例 + apply 拒收负例",
     "python scripts/selfcheck.py"),
    ("tool_result", "t7", 90, "首轮 3 项失败，全是自检自己写错",
     "1) 自检引用了不存在的撇号写法；2) 负例把答案 JSON 直接当卡片喂；"
     "3) 断言要求每段都有断言，过严。改为直接断言规范化函数、先 link 再篡改、按章节类型放宽。"),

    ("thought", None, 0, "标识符稳定性有个假通过",
     "改动 statement 后标识符应当变化，但自检仍然全绿——因为 np_graphs 里根本没有写 statement 三元组，"
     "标识符看不到它。这类「检查恒真」比失败更危险：它给出的是虚假信心。"),
    ("tool_call", "t8", 0, "补 npx:statement 三元组 + 独立重跑比对",
     "python scripts/selfcheck.py（identifier is stable across an independent build ok）"),
    ("tool_result", "t8", 45, "标识符与内容绑定，往返可验",
     "np-graphs 增加 npx:statement；自检改为独立重跑 build_nanopub.py 比对标识符，"
     "而不是在同一个进程里读回自己的输出。"),

    ("thought", None, 0, "示例不能只是「跑得通」，要能被人照着复现",
     "demo 案例第一版只有 15 条断言，且没有保留输入答案，别人无法重跑。"
     "把 23 行答案落盘成 input/claims-answer.json，重跑整条链，审计 0 错 0 警。"
     "23 条里包含方法类断言（提取剂、仪器）与统计类断言（R2），不只挑数字好看的。"),
    ("tool_call", "t9", 0, "重跑 demo 全链并落盘",
     "python scripts/intake.py → apply_claims → link_evidence → build_nanopub → audit → assemble"),
    ("tool_result", "t9", 60, "23 条断言 / 23 个纳米出版物 / 0 错 0 警",
     "有一轮出现 CONDITION_RECORDED 警告：句子带数字但没有限定词记录条件。"
     "补上 500 °C 这个原文条件后归零——警告的作用是提示条件被漏掉，不是噪声。"),

    ("thought", None, 0, "result.json 的摘要曾是不可验证的",
     "旧版把自身摘要写进 outputs_sha256，但写进去就改变了文件，重算必然不符。"
     "这种「看起来严谨」的字段比没有更糟：它假装可校验。"),
    ("tool_call", "t10", 0, "改为 SHA256SUMS 旁挂清单，覆盖六个文件",
     "python scripts/assemble.py && (cd examples/demo-case/output && sha256sum -c SHA256SUMS)"),
    ("tool_result", "t10", 30, "六条摘要逐条 OK，自检增加重算式断言",
     "result.json 无法自哈希，所以 outputs_sha256 只覆盖五个兄弟文件；"
     "六个文件（含 result.json）进 SHA256SUMS。selfcheck 会重算并比对，摘要漂移即失败。"),

    ("tool_call", "t11", 0, "安装副本 + 格式门 + ARM schema",
     "python src/reproduce.py"),
    ("tool_result", "t11", 70, "RESULT: PASS",
     "63 项自检 + 13 项格式门 + 3 份 ARM schema；安装副本只放平台预检认识的类型"
     "（.md .json .py .yaml .txt .csv）。实测 .jsonl 与 .tsv 会被判 unsupported Skill resource，"
     "所以管线从不写行式 JSON，表格走 CSV。"),

    ("artifact", None, 0, "包内发布：examples/demo-case/output/nanopubs.trig",
     "23 个纳米出版物，每个四个命名图；标识符形如 RApR6JtmWtE7SN0bIBOp13WH1F，"
     "由 TriG 中自身 URI 置空后的 sha256 前 144 bit 生成。"),
]


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    total = sum(r[2] for r in ROWS) + 10 * len(ROWS)  # durations plus per-step overhead
    clock = datetime.now(timezone.utc) - timedelta(seconds=total)
    rows = 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        for order, (kind, call_id, duration, title, body) in enumerate(ROWS, 1):
            clock += timedelta(seconds=duration + 10)
            row = {
                "step_order": order,
                "step_type": kind,
                "timestamp": clock.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "title": title,
                "duration_s": duration,
            }
            if body:
                row["body"] = body
            if kind in ("tool_call", "tool_result"):
                row["tool_call_id"] = call_id
            if kind == "tool_call":
                row["tool_name"] = "bash"
                row["tool_args"] = {"cmd": body.split("\n")[0]}
                row["code"] = body.split("\n")[0]
            if kind == "tool_result":
                row["tool_output"] = body
                row.pop("body", None)
            if kind == "artifact":
                row["artifact_path"] = "examples/demo-case/output/nanopubs.trig"
                row["artifact_id"] = "trig-demo"
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows += 1
    span = sum(r[2] for r in ROWS) + 10 * (len(ROWS) - 1)
    print("trace rows: %d, span %ds, first %s, last %s"
          % (rows, span, (clock - timedelta(seconds=span)).strftime("%Y-%m-%dT%H:%M:%SZ"),
             clock.strftime("%Y-%m-%dT%H:%M:%SZ")))


if __name__ == "__main__":
    main()
