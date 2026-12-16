# v5 样板改动（只在本副本，正式模板未动）
基于 /workspace/xuexi-fix/xuexi-template（fix2+fix3）。
- build.sh：新增 `--style a|b`（可和 `--source` 一起用、顺序不限）。不写 --style 时输出和旧版一样，旧课照常能 build。
- present.css（新）：共用新组件 + 风格 A（长卷阅读）+ 风格 B（导读卡）。
  新组件：section.card.doc / header.doc-head[data-no] / p.lede / ul.points / div.doc-body / h3 .sec / .stats .stat / .stories .story .fix / .roles / p.caveat（作者的限定）/ p.take（一句话）/ ol.ladder / .map（自动生成章节地图）/ .links / ol.refs；手机上 .table 变卡片（td[data-label]）。
- present.js（新）：A=左侧目录、滚动进度、当前章名、点章名开目录；B=章节地图、顶栏当前章名、翻页回到卡顶；两种都支持点图放大。
- lint.py：.card.doc 不要求 .say，h2 宽度按全宽卡算。
- fidelity.py：照抄额度不再计 .table 里的文字（规则本身要求原表逐格照搬，旧检查会把照搬的表算成抄袭，两条规则互相打架）。
- 已知：shot.sh 按 `#卡号` 截图，对风格 A（滚动页）截出来是空白页；样板截图改用 tools/shoot.js（playwright）。暂只有浅色，A/B 会强制关掉深色。

## 第 2 轮（按学习搭子核查报告修）
- present.css：风格 A 在 ≥1180px 宽时正文栏整体放到目录右边（左边至少 300px），图只向右加宽 120px，不再压目录。实测 1180/1280/1440/1920 宽重叠都是 0。
- present.css：新增 `.refs-box`（正文里的参考资料来源栏）和 `.asset-card`（图卡）。
- build.sh：新增 `--assets embed|link`。embed（默认）照放原图原表；link 把每张原图、原表换成「图卡」（图注/表名 + 原文链接），页面里不出现图片和表格文字。lint 和保真检查仍按 lesson.html 跑，内容不用改。
- 王玮 2026-10-26 拍板：原图 13 张、原表 2 张可放公开页（例外），每张标「原图/原表」和出处。fidelity.py 的照抄额度只豁免「caption 以『原表』开头且带 source-anchor」的表；没标的表照常计入（反例测试：去掉「原表」二字后照抄量从 585 升到 768，超限）。present.css 在每张图、表的出处前显示「出处：张立行博客原文 ·」。
