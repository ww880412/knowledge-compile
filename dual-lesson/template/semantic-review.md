# 学习页全量语义评审

评审文件是制作目录里的 `semantic-review.json`，与 `coverage.json` 同目录，不放公开目录。站点 `review.json` 仍只用于复习队列。构建先产出草稿，评审绑定该构建产物；随后 `verify/content_check.py` 做机器验收。语义评审不是上线门槛，只在改方法（模板、检查规则、提示词）时找 Claude；没有记录时 content_check 只提示，有记录时照常校验哈希和未关闭问题。

## 给评审者的提示词（复制到新会话）

```text
你是独立的内容保真评审者。目标是公开学习页保留原文全部实质信息。
只报问题，不改页面，不依据摘要推断已覆盖，也不联网补知识。

输入：
1. 按原序的全部原文块：块号、真实行号、文字；含讲者口述的全部分钟块。
2. 最终构建页按原序提取的可见正文及元素 id（无 id 如实标明），含可见组件内容。
   不给 HTML 属性里的 alt/title 当作讲解；不给 coverage summary 或写作者解释。
3. 需要核查的全部 skip/omit/gaps 决定、qualifier_omit、required_none_reason、length_reason、source_conflicts、numbers[*].forms 和 chinese_numbers 写法转换、对应原文和理由。不给 summary。

逐块读完原文，不抽样；一个块里多个事实要分别查。
检查观点、因果、数字、单位、样本、实验前提、例子、专名/文件名/API、作者自造概念、
比较边界、条件、他人声音、列表项及顺序、表格符号的含义。
标题和链接不能单独支持细节；原图只有标题或 alt 也不算保留。
图表需要实际图/表证据；如果当前可见文本不能判断图表，记缺口，不推断通过。
ASR 与课件可能冲突时，只报告疑点，不自行改字或断言识别错误。

再反向读完公开页，检查原文没有的评价/结论、错配来源和未标明的补充。
挂了 data-points 也可能是添加；.extra 仅说明补充身份，不证明内容正确。

问题类型（每类定义和反例）：
- 歪曲：改变原文判断的条件、程度、必要性或因果。反例：「不敢轻易」变成「没有人有把握」（I07）。
- 缺失：原文独立事实或必要步骤在讲解中没有落点。反例：只讲加权和过滤，漏掉先把验证器分数统一到同一尺度。
- 泛化：用笼统类别代替原文具体对象，使读者无法识别作者所指。反例：把 SymPy 只写成「数学工具」。
- 讲浅：相关事实虽在，但没有讲清理解或应用所需的机制。反例：只说「做加权」，没有解释权重如何影响合成分数。
- 添加：页面新增来源没有支持的评价或事实。反例：把多语言项目评价为「项目很杂」（I09）。
丢了限定词、必要性或程度词，一律算「歪曲」，不能记成讲浅或泛化。
例如「往往只是」变成「只会」（I19），或删掉可靠体系「必须」的判断（I11），都算歪曲。
每条含 id、block、source_quote（原文逐字，忽略空白后 ≤60 字）、page_quote、
target（元素 id，无落点填空）、type、severity（critical/major/minor）、status=open、reason。
不要用省略号拼接引文。完全缺失允许空 page_quote/target；添加可用相邻来源块定位，
原文没有对应句时 source_quote 为空。页面没有 id 时如实留空，reason 说明位置。
输出全部已读块号与全部已核查 skip/omit/gaps/forms id；未读的明确留下，不声称 completed。
只列问题，不生成逐条赞许或 PASS，不改正文，不替写作者关闭问题。
```

## 流程与验收

1. 写作者完成来源采集、字幕和 coverage，确认 required，构建最终 HTML 草稿。
2. 从 fidelity 的 `blocks()` 取得原文块；从最终 HTML 的 `main.deck` 取得可见正文和 id。忽略 CSS/JS、img alt、出处标签、隐藏节点；交互组件实际呈现的文字也要评审，不能只看原始 JSON 元数据。不给 coverage summary。
3. 在新会话全量评审。所有块、skip、数字 omit、terms_omit、gaps、numbers[*].forms 和 chinese_numbers 均有已审阅清单，并完成公开页反向核对。未读完的记录保持 `status: not_reviewed`。
4. 写作者处理问题；评审者复核后才将问题改为 closed 并写 resolution。页面、原文、coverage 有变化，原记录过期，重新审阅受影响内容并确认全量范围后更新绑定。不要直接改哈希冒充复评。
5. 对原文文件、coverage 文件、最终 HTML 的**文件字节**分别算 SHA-256，填入三个哈希字段。运行 content_check，错误非 0 退出。

门槛：未评审、不完整、任一哈希过期、任一未关闭「缺失 / 歪曲」均 ERROR。未关闭「泛化 / 讲浅 / 添加」的 major/critical 也 ERROR，minor 才 WARN。存在 reviewer_status 且值不为 closed 时，优先于作者填写的 status=closed，仍当 open 检查可见证据和门槛。没有评审文件仍只提示，不要求补一份记录才能上线。机器验证记录结构与证据绑定，不能证明真人/模型真的读完，也不会把问题清单空白当成有效独立评审。

## Schema 示例

这是格式示例，不是任何页面的实际评审结果；哈希占位符不能通过校验。

```json
{
  "version": 1,
  "status": "completed",
  "source_sha256": "<source.md 文件字节的 64 位 SHA-256>",
  "coverage_sha256": "<coverage.json 文件字节的 64 位 SHA-256>",
  "page_sha256": "<最终构建 HTML 文件字节的 64 位 SHA-256>",
  "reviewer": "<独立会话的评审者/模型及会话标识>",
  "date": "2026-10-27",
  "scope": {
    "blocks_reviewed": ["b0001", "b0002", "b0003"],
    "skips_reviewed": ["b0001"],
    "omits_reviewed": ["number:n0001", "term:p1:Today"],
    "gaps_reviewed": ["s1"],
    "forms_reviewed": ["form:n0002", "chinese:1"],
    "page_reviewed": true
  },
  "issues": [
    {
      "id": "r001",
      "block": "b0002",
      "point": "p1",
      "source_quote": "同一区域被改超过两次",
      "page_quote": "同一处改两次以上",
      "target": "e20",
      "type": "歪曲",
      "severity": "major",
      "status": "open",
      "reason": "严格大于改成大于等于，边界值被包含。"
    }
  ]
}
```

`point` 可选。所有 issue 都须保留 id/block/source_quote/type/severity/status/reason；原文摘录须逐字属于指定块。open 条目还须有 page_quote/target：非空 target 必须存在，页面摘录须逐字属于该元素可见正文；完全缺失可用空页面摘录/target；添加无 id 时可留空 target，页面摘录仍须在可见正文里。closed 条目须有非空 resolution；若存在 reviewer_status 且值不为 closed，则继续按 open 校验与阻断，不能用作者的 resolution 代替评审者复核。真正关闭后，旧 page_quote/target 可保留作历史证据，无须改写为当前页面内容，也不再校验其当前存在性。

scope 五个数组均须出现；无对应决定时用 `[]`。它们与 `blocks()`、coverage.skip、coverage.numbers[*].omit、coverage.terms_omit、coverage.gaps、coverage.numbers[*].forms 和 coverage.chinese_numbers 精确对应，不允许未知或重复 id。编号规则：数字 omit 为 `number:<数字 id>`；terms_omit 为 `term:<point>:<term>`；skip 用 block，gaps 用 section。`forms_reviewed` 中，每个非空 numbers[*].forms 用 `form:<数字 id>`；每条 chinese_numbers 用 `chinese:<从 1 开始的数组序号>`。整条映射的全部 forms 和 reason 都要核查；数组顺序变化也会改变 coverage 哈希，需要复核。`page_reviewed:true` 表示完成反向核对。全量列表而非计数，可阻止只填写「已审 20 条」冒充整页通过。

新增决定沿用上述数组：有理由的限定省略在 omits_reviewed 写 `qualifier:<point>:<word>`，空必保项理由写 `required-none:<point>`，顶层扩写理由写 `length`。每条 source_conflicts 在 forms_reviewed 写 `conflict:<从 1 开始的序号>`，核对字幕原话、另一来源、basis 与页面标注。理由只表示作者解释，不能自动证明省略或扩写合理；没有新增决定时保持原清单不变。

`not_reviewed` 记录使用空 reviewer/date、空审阅数组、page_reviewed:false、issues:[]。这只是待办；只要这份记录存在，content_check 就会失败（不想评审就不要生成记录）。不要把它说成零问题。

## 离线验收命令

```sh
python3 verify/content_check.py --page out/lesson.html --source source.md --coverage coverage.json --review semantic-review.json
```

原图/原表检查读取上述最终构建文件，`--assets link` 生成的纯标题资产无法通过。评审字段不进入 build 的公开内容，也不自动随产物复制。
