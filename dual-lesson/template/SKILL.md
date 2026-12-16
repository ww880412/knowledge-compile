---
name: xuexi-template
description: 收录、保存、入库时只采集并核对来源，保存原文及来源指针。只有明确要求学习、继续学习、精读或做学习页时才制作。制作时默认图文长读，原文精读和代码走读用左右对照，旧课保留翻卡片。
---

# 学习页工作流

制作学习页时，交付能读、能回查的页面。公开版保留讲解、短引用、标注的原图原表。页面产物中，只有待加密精读版可包含原文全文。原文正本保存在既有、已授权的 `_private` 目录。只用本目录的构建器与组件，不手写输出页，不引入依赖、CDN 或网络字体。

## 0. 先判断是收录还是做学习页

用户说「收录」「保存」「入库」时，只采集并核对来源，在既有权威收录处保存原文和必要来源指针，然后给简短确认。不要默认制作整套教学页、截图、加密精读或发布。

既有权威位置沿用现有权限与版权，不新建库：
- 原文和制作材料放学习站仓库的 `_private/x-articles/` 或 `_private/x-posts/`（这些目录不发布）。
- 若用户还没要求做学习页，来源指针可以同时写入 `inbox.md` 和 `data/inbox.json`。inbox 只记链接，不能代替保存原文。
- 原文不宜公开时，只放在上述已授权私有位置，不写进公开目录。

用户说「学习」「继续学习」「精读」「做学习页」时，才按本文件后续章节做完整学习页，并沿用既有模板、EXPRESSION及bot设置的全部原验收要求。

已有成品保留，不重做、不删、不迁移。用户要求「补存」已有页时，按缺项补齐原文及来源指针，不重做学习页，也不重新截图或发布。

话术路由：
- 「收录一下」加链接：采集、核对、保存原文和来源指针，简短确认，不出学习页、不发布。不得只记链接。
- 「收录，包括原文」：同上，必须保存原文全文，不能只记链接。
- 「继续学习这个」「做学习页」「精读」：按后续章节完整制作并验收。
- 「补存」已有页：按缺项补齐原文及来源指针，不重做学习页。

## 1. 确认材料边界，先检查采集

先读来源、作者、日期、材料种类和版本。`source.md` 开头记录 `作者:`、`日期:`、`URL:`。图片写 `![原图注](images/file.png)`，缺失写 `MISSING`，不能拿占位图冒充。表格用 GFM，代码用带语言的围栏，公式用独占行 `$$`，参考资料保留真实 URL。不得猜链接或小节锚点。

课程/影片的讲者口述（字幕、逐字稿）属于原文，必须按分钟附在 `source.md` 末尾并走同样的 coverage。保留原字幕、时间戳、视频 ID 和来源 URL。每部影片一个 `## 讲者口述 · 影片 N（视频 ID，主题）` 小节，每分钟一段；不静默纠正 ASR。公众号等采集必须保留 `**加粗**`，不能用普通换行替代强调标记。

```sh
python3 template/transcript.py --source source.md --transcript subtitles/video.txt --number 1 --video-id VIDEO_ID --topic '影片主题'
```

工具离线读取每行 `[mm:ss] 正文` 的字幕，验证分钟递增、拒绝重复追加。来源变更后重建 inventory，逐分钟登记；一个分钟块中的多个独立事实必须能分别核对。原文正本（含字幕）保存在既有、已授权的 `_private` 目录。coverage 和评审文件只放制作目录。页面产物中，只有待加密精读版可包含原文全文。

```sh
python3 fidelity.py --capture-check source.md
python3 fidelity.py lesson.html --source source.md --inventory
```

X Article（x.com/i/article）采集时，正文 `plain_text` 不含代码块和完整示例；必须同时读 `article.entities.code`（每项的 `content` 带语言围栏），按原位置把每段代码原样插回 `source.md`，并在交付里写「正文 N 段 + entities.code M 段已核对」。M 不为 0 却没插回，按采集缺失处理。插入位置靠上下文判断（例如「turn it into a prompt」之后）；拿不准就写进 coverage 的 gaps 并说明。

采集检查：C1 缺作者/日期/URL 为 ERROR；C2 孤立图注或 MISSING、C3 压平表、C4 长文标题不足、C5 参考资料缺链接为 WARN。警告需逐条修正或在交付中说明缺口，不能宣称源站完整。

解析支持 ATX 标题、旧导出的尾随 `#` 标题、空行分段、列表、行内 Markdown 链接和图片、GFM 表、fenced code、`$$` 公式。源头 HTML、引用式链接、缩进代码需先在输入副本显式转换。规范化不改变正文；转换记录与原文件一起保留。

## 2. 拆要点和资产，写 coverage.json

每个可见 h1/h2 须在 coverage.`headings` 登记对应原句（2026-11-30）：`[{tag, text, source_sentence}, …]`，`source_sentence` 是原文里能按去空白子串找到的句子，缺登记不能过。每个原文块 `b0001…` 归入一个要点，或在 `skip` 写原因。每个要点记录 `id / blocks / lines / kind / summary / required / target`，kind 区分观点、证据、数字、限定、例子、他人观点（`view/evidence/number/limit/example/attribution`）。一个块有多个独立判断时必须能分别核对，可以拆为多个要点。`lines` 必须等于所属块最早起行、最晚末行（含代码/公式围栏、整张表），不能填占位行号或只写块起行。`required` 锁定专名、限定和比较关系。`summary` 用一句自己的话概括，或留空保留行号；与原文块最长公共子串超过 40 字会 WARN。

专名流程：自动抽拉丁专名/文件名/API/模型名候选 → 写作者核对原文 → 必保项写入对应要点 `required` → P4 在该要点实际讲解元素的可见正文中逐项匹配。img alt、title、隐藏节点、出处标签和原始 JSON 不算讲解正文。确实可略的候选用 `terms_omit:[{"point":"p1","term":"Today","reason":"幻灯片导航标签，无新增信息"}]` 登记；不在讲解、required 或有理由的 terms_omit 中则 WARN。自动候选不是语义判断，中文专名和漏抽名称需人工补入 required；不得以类别词取代原名。`**加粗句**` 自动提示为 required 候选；有候选却 `required` 为空时汇总报 `ERROR P4-EMPTY`，列出数量和要点 id。确实不用保留时，在该要点写非空 `required_none_reason`，说明理由。英文句首常用词、ASR 标记和 `--` 结尾的残片不作专名候选；`P4-TERM` 每个要点最多一条，列出候选名，避免刷屏。

`kind:limit` 的 required 为空会 WARN。每个要点逐一锁定原文里的强限定，丢了报 `ERROR P5-QUAL`（规则见下文）；同一数值/单位的比较边界改变会 ERROR（含「一」「两」等中文数字）。`超过两次` 与 `两次以上`、`不超过 1 次` 与 `不到 1 次` 不等价，不能互换。比较条件应同时写入 required。比较词、数值和单位之间允许空白或换行；比较逐个讲解元素进行，不跨元素拼接；共享元素内属于其他已挂要点原文的比较表达，只有在本要点自身的比较关系仍出现在其讲解中时才不误算为改写；不能借另一要点的条件遮住本要点关系消失。中文后置比较若不带单位，左侧须为词界，避免把「统一以上」识别为数量；带单位仍识别「改两次以上」。限定词使用「大约 / 约为」等；「约 / 約」后接阿拉伯或中文数值，中间可无空格或有空白（如「约19小时」「约 10 次」），不匹配约束、节约 30%、预约 3 次、签约 2 年。

新增 coverage 字段和写法：

- 要点 `qualifier_omit:[{"word":"往往","reason":"此处只解释术语，限定由 p2 的结论承接"}]`：按等价组登记省略理由，word 写组内任一词都计入该组，每条默认只放行该组 1 次；同组多次省略可逐条写，或加正整数 `count`（如 `"count":2`）。空理由、非正整数 count 不放行。强限定包括频率、程度、必要性、不确定性和范围，例如往往、通常、容易、大多、必须、只能、只有、仅、不一定、未必、看似、似乎、几乎、可能、至少、最多、前提、假设、理论上、不敢轻易。每个要点按等价组计数：原文出现几个就逐个查，不能留一个抵全部；讲解中同组词的次数加上有效省略次数仍不足时，按组报错，列出原文全部位置和上下文、原文总次数及讲解次数（如「往往组 原文 2 处（位置 a：…；位置 b：…），讲解只有 1 处」），有省略时同时显示登记次数，不推断具体丢了哪一处。折叠 `<details>` 内的词不计为保留。合并句子减少次数时，也须用 qualifier_omit 写明理由和省略次数。只认代码中的小等价组，例如往往/通常/常常/多半/一般/经常/时常/常会/常要，看似/看起来，必须/务必/一定要，可能/也许/或许/可能会，大约/约为/约/左右；不是任意换同义词。数字前的「约」和数字单位后的「左右」才算约数，节约、预约、约束不算。
- 弱限定如以上、以下、超过、有时、忽略、无视丢失仍 WARN，排除「以下几点」等引出列表的用法。已有数值比较边界的 ERROR 保持，不能用省略理由绕过。
- 语种按整篇原文正文（排除 heading/image/code/math）与所有挂 data-points 的讲解元素的可见文字判断一次；页面其他文字和组件 JSON 不参与，同一篇的要点共用结果，required 的同语种原样检查也用此结果。英文到中文的限定按小词表提示（usually/often/typically/must/only/might/may/likely/almost/at least/at most/roughly/about+数字），每要点汇总一条 WARN，不作跨语种 ERROR。它是核对提示，不证明译文保真。
- `required` 用能独立理解的完整词或短语，不能截几字凑数。中文不足 2 个汉字，或同语种时不在原文中原样出现，报 `WARN P4-FRAG`；英文在原文中须落在词边界。跨语种可登记中文必保译法，如「同一尺度」；页面缺它仍 ERROR。中文短语是否完整仍需作者核对，机器不能判断所有词义边界。
- 顶层 `source_conflicts:[{"point":"p0023","transcript":"字幕说答案对但中间步骤错","other":"论文说最终答案错","basis":"论文 Weaver §3 / 论文链接"}]`：页面与字幕/原文不一致时必须登记，两种说法分清来源。该要点可见讲解里须出现 `basis` 开头的来源名（如「Weaver」或「论文 Weaver」），否则 `ERROR P6-CONFLICT`；只写「论文」或「口述」不够。basis 先写来源名，再写小节或链接；开头可带「论文」，匹配前去掉此前缀（「论文 Weaver §3」匹配「Weaver」）；机器只检查已登记冲突的标注，发现未登记冲突仍靠逐块核对。
- 顶层 `mode:"guide"|"full"`：同语种文章默认 `guide`。同语种文章公开页是导读，讲解目标不超过原文核心正文的 0.6 倍，要点、数字和限定都保留，全文看精读版 close reading。一个要点可对应多个原文块，所有必保检查照常生效。课程（原文有时间戳或「讲者口述」标识）和跨语种默认 `full`；精读版不受 0.6 约束。其他无上述标识的课程明确写 `mode:"full"`。
- 页头阅读时长标签跟 mode 走（2026-11-09 起）：`guide` 写「导读约 N 分钟」，`full`（跨语种文章、课程）写「全文讲解约 N 分钟」。英文文章的公开页讲的是全文，不能标「导读」。不一致时 fidelity 报 `WARN LABEL-MODE`。
- 顶层 `length_reason:"补充了哪些说明，为什么需要"`：补充或扩写过多时说明用途，不能空填。这是供复核的作者理由，不是语义正确的证明；有语义评审记录时必须纳入评审。

限定省略、空必保项理由、来源冲突和扩写理由都要交给语义评审核查（有记录时）。`scope.omits_reviewed` 分别用 `qualifier:<point>:<word>`、`required-none:<point>`、`length`；`scope.forms_reviewed` 的冲突用 `conflict:<从 1 开始的序号>`。不另建自动通过记录。

列表规则：Markdown 列表每项单独成块；段内 `、` 清单也逐项检查，不改变已有块号。段内换行先合并，取句号、逗号、分号、冒号、括号、引号、破折号之间的顿号组；去掉无顿号的括注；项首连词（而、但、和、及、以及、或、或者、只有、还有）仅在去掉后至少剩 2 字时移除，每项不超过 24 字。两项组若含「但、哪里、什么、能不能」等明显连接句式则交语义评审，词表在 inline_lists 中。每项须在所属要点 required 中有至少 2 字、完整可理解、逐字来自该项且在该要点的全部列表项中只命中这一项的锚定词（随后由 P4 保证可见），或该要点讲解含该项连续 4 字（不足 4 字取全项）。Markdown 项若含「：」，落点检查仅取第一个「：」之前的标签（如「闸门漏斗」）；标签不足 4 字时仍取整项（字数按去空白后计算）；没有「：」时仍取整项。「不测」不能同时锚定「不测缺省兜底」和「不测边界相等值」。合法改写无法满足时由写作者确认完整的锚定词，不能截碎片凑数；不能用无 data-points 的相邻列表项算覆盖。此规则检查文字落点，不证明语义或顺序正确。

只有标题、短题注或链接的小节 WARN「缺源」；用 `gaps:[{"section":"s28","reason":"信息由原图 img-28 与字幕 b0123 承接，已逐项核对"}]` 明确登记承接位置。短题注规则为无图/表/代码/公式、去 URL 和省略号后剩余正文 ≤20 字；它是提醒，不是来源充分性结论。所有 skip、omit、gaps 和数字写法转换都纳入全量语义评审。

`data-points="p001 p002"` 只放在段落、列表项、图、表、stat、story、callout 或 pair 讲解 step 上。`section`、`header`、`.section-head` 和出处标签不能承担要点映射。`target` 是这些实际元素的 id 数组；一个要点分散在几处时全部列出，删掉任何已登记的讲解元素都会报 P2。旧 deck 不受这项元素层级规则影响。

资产包含每张图、表、代码、公式和链接，分别记录 `id/kind/block`；本地图和外部代码文件记 `file/sha256`，图记 `alt`。页面用 `data-asset` 标落点。原图必须对应正确帖或章节；串帖额外记 `thread`，页面写 `data-thread`。`source_url` 优先指向原小节，没有锚点则写 `anchor_reason`。

数字从原文逐项登记 `id/block/value/unit/point`；保留约数、单位、比较条件，未保留写 `omit` 和原因。换写法时列 `forms` 并写 `reason`。中文约数列 `chinese_numbers` 白名单，不自动推算。`numbers[*].forms` 和每条 `chinese_numbers` 必须列入语义评审 `scope.forms_reviewed`，分别用 `form:<数字 id>` 和 `chinese:<从 1 开始的数组序号>` 登记。stat 的 `data-source-lines` 必须指到含该数字的原文行；中文数量和序数的转换也须由该行原文及白名单支持。

数字抽取先移除行首时间戳，Q1、K4、FP16、A100、H2O 等混合标识交给专名检查；已识别的数字单位（含 萬/億、KB/GB）仍是数值；114k、128K、7B、10x 的 k/m/b/x 数量级后缀（不区分大小写）必须登记为单位，页面匹配这些后缀时也忽略大小写（如 128K 与 128k）；拉丁单位后不能紧跟字母，tokens?/ms 不匹配 tokenizer/msg 的词首。4o 仍只抽出数值部分，2023.、0.15. 的句末句点不阻止抽取。无 point 又无 omit 的数字 WARN，不回退全页查找，也不计为保留通过。更改抽取规则或来源后须核对数字 id、值和块号，不能沿用过期登记。

原代码和完整操作示例（2026-11-09 起）：作者给出的整段代码、任务说明、配置或操作步骤示例，公开页原样整段展示，不截成一行。登记方式：代码用 `kind:"code"` + `block`（整块）；正文里的多段操作示例用 `kind:"example"` + `blocks:[…]`，页面用 `<figure data-asset="ex-1"><div class="example-text">原文逐段</div><figcaption>原示例 1：…</figcaption><p class="source-anchor">出处：… <a href="…">…</a></p></figure>`。逐字相同、可见、带可点出处（example 另需「原示例」标签）的才不计 60 字连续照抄和累计额度，fidelity 报告「原代码/原示例豁免」；任何一项不满足就按普通照抄计算并 `WARN COPY-ORIGINAL`。代码只登记部分行（`lines` 不是整块）时必须写非空 `partial_reason`，否则 `ERROR A1-PARTIAL`；有理由也会 `WARN COPY-PARTIAL`，要逐条核对删掉的行里有没有必要步骤。外部代码文件（`file`）只做 A1 逐字核对，不享受豁免。普通正文段落不能登记成 example 来绕过照抄额度。

`source_sha256` 固定源版本。精读专用图记 `private:true`，`public_asset_dirs` 列公开资源目录，用于检查泄漏。样本里的 coverage 是格式实例。

## 3. 按内容自动选排版，再列大纲

| 输入 | 自动排版 | 用途 |
|---|---|---|
| close-reading，且有 `.card`、无 `.pair-source` | `deck` | 旧精读仍用迁出的 legacy-read 样式与滚动脚本，无需 --source，保留 __H，不引 gh.js/progress.js |
| 其余第一行 `<!-- mode: close-reading -->` | `pair` | 全文按原顺序，左原文、右逐段讲解 |
| 有 `<section class="sec">` | `article` | 默认图文长读，可穿插局部 pair |
| 只有旧 `.card` | `deck` | 旧课过渡，不要求改写内容 |

`--layout article|pair|deck` 显式覆盖；旧 `--style a|b` 分别作为 article/deck 别名。`--assets embed|link` 保留，默认公开原图原表正常呈现，link 只保留图表标题和出处；精读拒绝 link。link 产物缺原图/原表正文，不能通过无损验收。

大纲每节列：要回答的问题、结论、要点 id、资产 id、组件。长文按主张、证据、机制、限定、案例、结论；课程按核心概念组织，每个概念讲定义、机制、例子、边界，分钟号只作出处，不按口述时间写流水账；串帖保留原帖顺序与回复关系；论文保留假设、方法、实验和限制。不要为了固定卡数删除内容。

| 材料中的证据 | 优先呈现 |
|---|---|
| 已有原图 | `figure.orig`，保留图注，说明怎么看 |
| 有原表或准确对照 | `table.data`，保留单位和脚注 |
| 独立数字 | `stat`，数值、单位、语境、原行号 |
| 需要解释结构 | `figure.redraw`，标「据原文整理（原文 Lxx）」 |
| 原文确实在讲步骤/分支 | `steps/flow/sim`；否则不用流程框代替段落 |
| 需要逐行/逐段讲 | 局部 `pair codewalk` 或 `pair material-pair` |

## 4. 写讲解与组件

完整表达要求见 [EXPRESSION.md](EXPRESSION.md)。正文保持 17–18px、1.8 行高、约 680px；宽图只向右扩展，旁注不跨进目录。所有新界面图标用 `<i data-icon="copy"></i>`，构建器从 `icons.json` 内联 Lucide；缺图标列入报告，不能自绘替代。

| 组件 | 写法与要点 |
|---|---|
| hero / toc | `.hero` 有标题、作者日期、阅读时长、结论、原文 href；目录由外壳生成 |
| tldr / argmap | HTML 列表，3–5 个速览点，链接到实际节 |
| sec | `<section class="sec" id="s3" data-source-section="s7">`；h2 写结论，来源节号不必等于导航号 |
| figure.orig | `data-asset`、img 的 src/alt、figcaption、出处行、怎么看 |
| table.data | caption、thead/th、tbody、每个 td 的 data-label、单位和脚注 |
| stat | b 数值、span 单位/语境，data-unit、data-source-lines；约数标「约」 |
| quote | blockquote.quote，短文 p，cite 与原文 href；每条 ≤60 字 |
| callout | key 关键、limit 作者限定、extra 补充、myth 误区；limit 不折叠 |
| collection-notes | 固定采集说明分区：`<aside class="collection-notes">`，放在 hero 文档头之后或文末参考文献之前。只放采集过程说明（机器转写、未经播放核对、本页没有另核等），不登记进 coverage，不进入 h2 或 callout.limit。采集类句子出现在此分区和 `.extra` 以外时报 WARN；h2 / callout.limit 仍为 ERROR。 |
| aside | 桌面右旁注，手机回正文；旁注放本节顶部避免撞图 |
| story | event/consequence/prevention 三字段用 data-field 标记；补充预防意见要标补充 |
| steps / ladder | ol.steps / ol.ladder，按顺序或强弱分档，不暗示未给的量化差距 |
| compare / matrix | 中性比较；matrix 写 data-x/data-y，HTML 中同时显示轴名 |
| refs | 原文每个 URL 都有 href，不能只有链接标题 |
| thread / formula | thread 的帖号、时间、链接和 data-reply；formula 用 MathML、data-tex、symbols 符号表 |

每张原图的 figcaption 从「原图 1」起连续编号，每张原表 caption 从「原表 1」起连续编号。下方独立 `.source-anchor` 行格式：`出处：作者或原文标题 · <a href="原文#小节">对应小节</a>`。原表豁免要求 caption 标「原表」、带出处、data-asset 对应 coverage 表资产，且与原文逐格相同；只有通过这些检查的表才不计照抄额度，并豁免措辞/术语提示。只写「原表」不能获得豁免。

图注的已知模板空话（清单在 lint.py 的 EMPTY_CAPTIONS）报 ERROR；同页重复图注报 WARN。存在 `.how` 时比较该解读文字，否则比较去编号、出处后的图注。公开正文 p/li 没有自身或祖先 data-points、也未标 `.extra` 时逐条 WARN，供反向语义核对「添加」。反向链接检查将 href 与原文 URL 都去掉 `#` 片段后比较，跳过纯 `#…` 站内锚点；href 不在原文 URL 集合且自身或祖先未标 `.extra` 时另报 ADDITION-LINK WARN，挂了要点也不免除。已经挂点仍可能添加，必须全页审阅。

新 JSON 使用 `<script type="application/json">`，一个组件只放一个数据 script。JSON 字符串中的 `<` 写成 `\u003c`，避免结束 HTML script；旧 data-flow/data-sim/data-quiz/data-bars 继续兼容。

```html
<div class="checkpoint"><script type="application/json">
{"q":"条件不满足时怎样处理？","opts":["立即执行","先停止并核对"],"a":1,"why":"条件是执行的前提。","back":3}
</script></div>
```

- flow：`{nodes:[{id,x,y,t,s?,w?,h?}],edges:[{f,t,l?,route?,lane?,bend?}]}`。节点和边引用必须存在。
- sim：`{flow,steps:[{act,edge?,say,msg?:{r,t,n?}}],alts?:[{label,steps}],note?,predict?}`。msg.r 为 user/asst/tool/err/sys。教学轨迹必须标「教学示例」，不能冒充真实运行。predict 为先预测的问题。
- quiz：`[{q,opts,a,why,back}]`；a 从 0 起，back 指向存在的非小测节/卡。答错只标所选项，既不标正确项，也不显示 why。checkpoint 同格式单题，不计分。
- bars：`{unit?,basis?,items:[{l,v,unit?,basis?,note?}],axis?,caption?}`；v 缺失用 null。不同单位/口径只允许 `axis:"independent"`，各行独立，禁止比较条长。
- stack 用静态 `.stack > .row`，按原消息顺序展示角色与内容。

代码走读保留完整原文件或明确行段，语言、缩进、空行都不改：

```html
<div class="pair codewalk" data-asset="code-1">
  <div class="pair-source" tabindex="0"><pre data-lines="1"><code data-language="python">原代码</code></pre></div>
  <div class="pair-notes"><div class="step" tabindex="0" data-hl="1-3"><h3>这一步的结论</h3><p>对应讲解。</p></div></div>
</div>
```

普通段落对照用 `.pair.material-pair`，左侧 `.source-block[data-source-id]`，右 `.step[data-explains]`。素材栏自己滚，以讲解可视区域约 40% 高度为判定线，高亮最后跨过此线的步骤；页尾可激活最后一步。桌面 codewalk 的代码栏占 60%，长行可在栏内横向滚动；复制按钮和滚动提示放在独立工具条。手机素材在顶上，连工具条最多 40dvh。复制代码使用原串，不含行号。

小测自查用 `?q=N&pick=K`：N 从 1 起，K 从 0 起。`?q=N&pick=wrong` 自动选择该题第一个错误项，只显示所选项错误，不泄露正确答案或 why。

小测回看显示目标节名，back 仍指向原有节/卡。`?sim=N&zoom=1` 无锚点时先滚到第一个模拟器所在节，再定位节点；放大图已不在视口内时也先定位整页，可见时仅滚图内。A/B/C 风格读取 `site-theme`；深浅色读取 `theme`，显式 light/dark 优先于系统设置，切换按钮写回 `theme`。

## 5. 精读：逐块全文与解释

第一行写模式标记，使用 `.pair.read-pair`。左 `.pair-source` 按 inventory 原序放全部 `.source-block[data-source-id][data-kind]`，内部 `.source-text` 只放原文，外部 `.source-anchor[data-source-section]` 显示「原文 §x.y」或小节名及出处链接。内部块号、原文行号仅放在 data-source-id / data-source-lines 等属性中。右 `.pair-notes > section.sec` 按原文小节组织，每块对应 `.step[data-explains]` 与至少一段实际解释；标签只写「讲解」。公开页的 § 小节出处也放在标题后的 `.source-anchor.heading-source`，不写进 h1/h2/h3 正文。图片必须 base64 data URI，不能复制到公开 assets；引用和正文全文只在此模式出现。

文本匹配保留标点与运算符，只忽略空白及 Markdown 排版。代码逐字保留（仅统一换行），表格逐单元格检查，图片核对本地字节与 alt，公式保留原串。机器不判断解释是否理解正确。`__H=location.hash` 保留解密后的节回跳。

## 6. 构建、检查、交付

构建精读页时，最终 HTML 的第一行必须仍是 `<!-- mode: close-reading -->`，然后再是 `<!DOCTYPE html>`。检查器按第一行判断精读或公开页。不得靠事后给检查副本补这一行注释来宣称通过。

```sh
bash build.sh lesson.html output.html "课程名" --source source.md
python3 lint.py lesson.html terms.txt --source source.md --coverage coverage.json
python3 fidelity.py lesson.html --source source.md --coverage coverage.json
python3 -m unittest discover -s tests # 在本任务目录执行
python3 verify/content_check.py --page output.html --source source.md --coverage coverage.json --review semantic-review.json
```

新 article/pair 构建必须提供 --source 和 coverage.json。旧 deck 可独立构建，会明确提示未做保真。构建阶段任何 ERROR 阻止写出；构建成功仅生成待验收产物，随后必须运行 content_check。它读取最终 HTML，检查实际原图字节、表格正文；有 semantic-review.json 时校验其哈希与未关闭问题，没有只提示。段落 >120 字、句子 >40 字、节点多、顺序异常、长节无视觉等是 WARN，逐条判断，不机械删内容。长度按去空白后的字符数统计，英文、数字、标点也算；原文去采集头、Markdown 排版、URL、标题和图片，保留正文、代码、公式、表格单元格。页面沿用 `public_text()` 的可见正文和组件 JSON 字符串提取口径，另去标题、纯出处行，分为三栏且不重复计数：讲解（有 data-points 的正文）、补充（.extra，包括 .src.extra，以及未挂要点的正文）、导航图注小测（hero、目录、速览、图注、小测、模拟器等）。教学辅助区域优先于 data-points 分类，.extra 优先归补充。JSON 按各状态字符串累计，含现有提取器读到的标识字符串，不是同屏字数；不计图片像素里的文字。报告格式为 `LENGTH: 原文 X｜讲解 A（A/X 倍）｜补充 B｜导航图注小测 C`。

总长只作信息，不因总长拦上线。补充超过讲解 15% 或超过 800 字，且没有非空 length_reason，报 ERROR；同语种讲解超过原文 1.5 倍且净增超过 1000 字、没有理由，也报 ERROR，并列出按来源小节对齐后净增最多的 3 节。这些起点阈值在 fidelity.py 中集中定义，尚未作多样本校准。guide 讲解超过 0.6 倍只报 WARN，有 length_reason 则改为信息。跨语种不作长度比值 ERROR，只提示人工核对；补充自身的 15%/800 字门槛仍适用。不得为过长度检查删必要解释。

公开引用（blockquote、q、.quote、data-quote）逐字出自原文，只忽略空白和 Markdown 排版，不改字/标点、不自动去掉正文引号。每条 ≤60 字，连续照抄仍 ≤60 字；累计 ≤正文15% 且 ≤600 字。专名和 `、` 分隔的名词列表不计累计额度。仅对照抄累计额度，该要点原文中的限定词及紧邻其后的 2–6 个汉字、该要点原样登记的短 required 短语，在该要点正文中出现时也不计额度；required 含中文时去空白后最多 8 字，英文最多 3 个词，更长的 required 照常计入额度。不能通过换序/泛化降额度。公开引用累计额度不使用限定短语或 required 的新豁免。实现使用源中单词/标识候选，不将整行英文标题视作专名。顿号列表项以短名词短语规则筛选：去空白后 ≤8 字，且不含提升、下降、增加、减少、是、有、会、能、可以、明显、大幅等动词/谓语标记，也排除否定、代词等标记（完整词表见 fidelity.py 的 exempt_positions）；不删除「六大类」等后缀。拉丁词按词边界匹配，AI 不豁免 RAIL 内的字母；边界在去空白前判断，再映射到累计位置。只豁免实际匹配位置，不删除后拼接相邻句子；顿号仅在两侧都豁免时豁免。检查输出实际扣减的子串及次数，供人工确认没有整句被免额。此保守规则不能自动识别所有名词，边界需人工核对，不能把长句标成列表规避额度。显式短引用的逐字与 60 字上限不享受此豁免；已核验原表规则保持。照抄累计与连续 60 字检查使用 keep_hidden=True，包含 hidden、aria-hidden 的正文和隐藏组件 JSON 文字；照抄与公开引用的累计额度分母只按可见正文计算，隐藏填充不增加额度；P2/P3/P4 仍使用可见正文，隐藏内容不能抵消讲解缺失。属性/出处标签继续走 PUBLIC-HIDDEN 检查。

语义评审不是上线门槛：逐页上线只看机器检查（lint、fidelity、照抄额度、专名必保、数字、引文）和截图；只在改方法（模板、检查规则、提示词）时找 Claude 做评审，用它的发现改方法。需要评审时，在新会话做独立、全量语义评审，逐块核对全部来源（含字幕）、全部 skip/omit/gaps 与数字写法转换，再反向核对公开页添加。每页 `semantic-review.json` 与 coverage.json 同目录，不能使用站点复习队列的 review.json，也不能进入公开目录。评审者只看原文块和页面可见文本/元素 id，不给 coverage summary；skip/omit/gaps、numbers[*].forms、chinese_numbers 的决定及理由另列供核查。问题分「歪曲 / 缺失 / 泛化 / 讲浅 / 添加」，只报问题不改页面。提示词和完整 schema 见 [semantic-review.md](semantic-review.md)。

验收硬门槛：机器 ERROR=0（lint、fidelity、content_check），截图抽看桌面与手机。有 semantic-review.json 时还要求：评审 status=completed、原文/coverage/最终页面三个 sha256 当前有效；审阅块号和 skip/omit/gaps/forms 清单全量且完成反向检查；未关闭「缺失」=0、「歪曲」=0，其他三类 major/critical 的未关闭问题也须为 0，minor 才 WARN 并逐条交付。存在 reviewer_status 且值不是 closed 时（包括 open、reopened、pending 或空值），即使作者把 status 写成 closed，仍当未关闭；未提供 reviewer_status 的旧记录继续按 status 判断。记录过期、不完整或仍有上述阻断问题时非 0 退出；没有记录只提示。不得把空问题数组当作评审已完成，也不得自己编造独立通过记录；改文后若保留记录，须重建、复核并重新绑定三个哈希。

有 Chrome 的机器运行：

```sh
CHROME=/usr/bin/google-chrome bash shot.sh output.html shots --section s3 --q '?sim=3&zoom=1'
CHROME=/usr/bin/google-chrome bash shot.sh output.html shots --full
CHROME=/usr/bin/google-chrome bash shot.sh old-deck.html shots 1 9
```

截图脚本用 Node 内置 API 与 Chrome pipe，等待页面、图像、字体和绘制，按真实锚点定位；截图失败非零，不接受旧 PNG。profile 只放系统临时目录；等 Chrome 完全退出后删除，删除失败只警告。整页 deck 截图临时展开卡片，不修改页面文件。实际浏览器核对 320/390/430 宽度、桌面、200% 放大、深色、手机粘性、模拟器每个分支、目录、图片 dialog 和完成按钮。≤1179px 时完成按钮固定在顶栏预留区，当前节名省略号让位；三种外壳共用，deck 底栏继续翻页。≥1180px 保留原桌面位置；中间宽度补查 1024×768、1100×800、860×900。

制作与验收分工：制作 CLI 负责按学习搭子设置第 2 条及本文既有截图要求拍齐，并跑 lint、fidelity、content_check；不对全部截图做全量模型审图。制作时仍按本文和 EXPRESSION.md 完成实际浏览器核对；浏览器核对清单不据此增加必交截图。最终验收由学习搭子（最终验收方，无论是否派工）对冻结版本（页面与整套截图哈希）全量逐张 Read 一次。已有同一冻结版本、可验证的验收记录时，不再重复全量审图。返修后，由学习搭子（最终验收方，无论是否派工）逐张 Read 受影响的截图并确认修订版通过；若共享样式或全局组件影响全页，须覆盖全部受影响项。第一次交付须交齐上述截图要求，缺项不算可交；不另增拍摄种类。截图缺失、哈希不符或学习搭子无法逐张 Read 时，仍为待验收。

每课在独立 git worktree 中制作，不与其他课共享同一工作树写内容。会改共享首页、INDEX 或 data 的 `build.mjs`（及同类站点级生成）必须串行。同一课从同步共享文件基线、运行生成到提交这些共享文件，占用同一串行时段；其他课可在各自 worktree 并行制作和检查。

保留 `<main class="deck">`。finish.js 逐字不改，继续通过 onclick 写 done:<path>；pos:<path> 独立保存阅读位置。公开页在学习站内构建时末尾依次引 gh.js、progress.js，精读不引。输出在站外只告警，不模拟云同步。close.html 是明文中间产物，沿既有 staticrypt 流程加密后才能发布。
