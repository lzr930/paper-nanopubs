# 序列化：TriG、JSON 与标识符

## 三个命名图

每条断言是一个纳米出版物，含三个图，IRI 都由同一个内容标识符派生：

```
<https://w3id.org/paper-nanopubs/np/RA…> {                       # 头图
    <…/RA…> a np:Nanopublication ;
        np:hasAssertion     <…/RA…#assertion> ;
        np:hasProvenance    <…/RA…#provenance> ;
        np:hasPublicationInfo <…/RA…#pubinfo> .
}

<…/RA…#assertion> {          # 断言：这条话说了什么
    npx:assertion-A011 a npx:Assertion ;
        npx:subject   <…/entity/available-cd-…> ;
        npx:relation  <…/relation/decreases> ;
        npx:object    <…/entity/0-027-mg-kg-1-…> ;
        npx:qualifier _:q1, _:q2 ;
        npx:polarity  "positive" ;
        npx:statement "Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season." ;
        npx:statedIn  npx:P011 .
    npx:P011 a npx:Paragraph ;
        npx:locator "P011 §S09 @3447-3530" ;
        npx:sourceDocument _:doc .
    _:doc dct:identifier "10.1016/j.geoderma.2021.114982" ; npx:sha256 "…" .
}

<…/RA…#provenance> {         # 来源：凭什么说的
    npx:evidenceNode _:e1 ;
        _:e1 npx:quote "…" ;
             npx:locator "P011 §S09 @3447-3530" ;
             npx:paragraphOffsetStart 311 ;
             npx:paragraphOffsetEnd   394 ;
             npx:documentOffsetStart  3447 ;
             npx:documentOffsetEnd    3530 ;
             npx:evidenceRole   "direct" ;
             npx:minimality     "pass" .
    npx:derivedBy <…/np/agent/paper-nanopubs> ;
    npx:method "…" ; npx:skillVersion "1.0.0" .
}

<…/RA…#pubinfo> {            # 出版信息：谁、何时、多可信
    prov:generatedAtTime "…"^^xsd:dateTime ;
    pav:createdBy <…/np/agent/paper-nanopubs> ;
    npx:caseId "case-a" ;
    npx:confidence "0.80"^^xsd:decimal ;
    npx:confidenceBasis "reported_statistic" ;
    npx:skillVersion "1.0.0" .
}
```

命名空间：`np:` 用官方的 `http://www.nanopub.org/nschema#`；`npx:`、`rel:`、`entity:` 是本包自己维护的（`https://w3id.org/paper-nanopubs/…`），定义写在本文档与 `assets/relations.json` 里，不冒充外部本体已有的词。

## 偏移为什么有两种

`paragraphOffsetStart/End` 相对段落，`documentOffsetStart/End` 相对全文。只写一种就会让人算错：同一个 `311`，在段内是第 311 个字符，在全文是第 3558 个。定位串里的数字是**全文偏移**，与 `documentOffset*` 一致。

## 标识符算法

```python
canonical = np_trig(record, with_uri=False)     # 头图 URI 写成 <>
digest    = sha256(canonical.encode("utf-8")).digest()
id_       = "RA" + base64.urlsafe_b64encode(digest).decode().rstrip("=")[:24]
```

- 24 个 base64url 字符 = 144 bit，碰撞概率在任何现实语料上可忽略；
- 序列化确定性来自固定前缀顺序、固定图顺序、三元组按行排序；
- 算标识符时把自身 URI 置空，避免自指；
- 改 `statement`、改引文、改关系、改限定词，标识符都会变；只改 `created_at` 也会变（时间是内容的一部分，这是有意的）。

**不声称与 nanopub-java 的 artifact code 逐字节兼容。** 官方的 artifact code 对 RDF 做规范化（canonicalisation）后再哈希，本包用的是自己写死的 TriG 序列化。因此：同一个标识符在本包内稳定可复现，但不能拿官方工具的标识符直接比对。这一点写在 `TRACE.md` 里，也写在这里，避免被当成"标准实现"。

`audit.py` 有两条对应的检查：`IDENTIFIER_STABLE`（重算等于记录值）与 `TRIG_ROUNDTRIP`（`nanopubs.trig` 整体等于 `nanopubs.json` 的重新序列化）。后者能抓住"文件被手改过"和"改了序列化函数但没重新生成"两种漂移。

## JSON 与 TriG 的关系

`nanopubs.json` 是记录，`nanopubs.trig` 是它的序列化。两者信息等价，选哪个取决于下游：三元组库读 TriG，程序读 JSON，人读 `evidence.md`。`result.json` 里的 `outputs_sha256` 给出每个交付文件的摘要，方便确认拿到的是同一批。

## 一条断言长什么样（JSON）

```json
{
  "assertion": {
    "id": "assertion-A011",
    "paragraph": "P011",
    "statement": "Available Cd decreased from 0.047 to 0.027 mg kg-1 at 40 t ha-1 in the first season.",
    "subject":  {"label": "available Cd", "normalized": "available cd", "uri": "…/entity/available-cd-…"},
    "relation": {"id": "decreases", "label": "decreases", "direction": "decrease", "causal": false},
    "object":   {"label": "0.027 mg kg-1", "normalized": "0 027 mg kg-1", "uri": "…/entity/0-027-mg-kg-1-…"},
    "qualifiers": [{"type": "dose", "text": "40 t ha-1"}, {"type": "timepoint", "text": "first season"}],
    "polarity": "positive"
  },
  "evidence": {"quote": "…", "locator": "P011 §S09 @3447-3530", "role": "direct",
               "minimality": "pass", "coverage": 1.0},
  "provenance": {"agent": "paper-nanopubs", "method": "…", "created_at": "…",
                 "document": {"identifier": "10.1016/…", "sha256": "…", "version": "sha256:…"}},
  "pubinfo": {"case_id": "case-a", "confidence": "0.90", "confidence_basis": "direct_measurement"},
  "nanopub_id": "RA…",
  "uri": "https://w3id.org/paper-nanopubs/np/RA…"
}
```
