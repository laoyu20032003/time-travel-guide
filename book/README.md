# book/ · 书稿源文件

`index.html` 是构建产物，不要直接改；改这里，再运行：

```powershell
python tools/build_book.py
```

## 目录

```text
book/
├── manifest.json          卷组（name + 章节顺序）与附录取放顺序
├── chapters/<uuid>.html   章节正文（不写卷号、章号、节号）
├── volumes/<uuid>.html    卷首横幅与卷首语（`{{VOLLABEL}}` 由构建填充）
├── pages/                 封面、凡例、索引、附录、技能卡页面
├── keywords.json          关键词速查（词条 -> 稳定 ID）
└── template.html          页面外壳（样式与脚本）
```

## 编号规则

- 卷号：按 `manifest.json` 中 `volumes` 数组顺序生成“卷一、卷二……”，卷名取自 `name`；合并、拆分、插入卷只改数组。
- 章号：按 `manifest.json` 中所有卷的章节顺序，全书从 1 连续编号。
- 节号：按章节文件内 `[data-sec-id]` 出现顺序，写成 `章号.节号`，如 `36.1`。
- 索引表、左侧目录、`.secs` 提要、`正文 第 X.Y 节` 范围、交叉引用、卷首标签和封面统计都由 `tools/build_book.py` 生成。
- 卷首文件里的标签统一写 `<span class="vol-tag">{{VOLLABEL}}</span>`，不要手写“卷N”。

## 临时卷

`manifest.json` 末尾有一个 `"provisional": true` 的临时卷「待归位（临时）」，用于存放暂时不容易归类、或同类还不足以单独成卷的章节：

- 章节数组为空时，它不会出现在目录、索引和卷数统计里；
- 放入第一章后，它自动作为「卷二十二 · 待归位（临时）」出现；
- 某一类攒够章节后，把对应章节从临时卷的 `chapters` 移到新卷或目标卷的 `chapters` 即可；章节 UUID、正文和交叉引用都不用改。

## 新增一章

1. 复制一个章节文件并换一个 UUID 文件名，例如 `book/chapters/<new-uuid>.html`；
2. 在 `manifest.json` 对应卷的 `chapters` 数组里加入一行 `{"id": "<new-uuid>", "file": "chapters/<new-uuid>.html"}`；
3. 把新章节里的 `data-chapter-id` 改成同一个 UUID；
4. 运行 `python tools/build_book.py`。

后续章节的章号、节号、目录、索引和正文引用会全部自动更新，不需要手工重排。

## 稳定 ID

- 章节：`data-chapter-id="<uuid>"`；旧页内锚点写在 `data-legacy-id`，构建时会生成兼容锚点。
- 小节：`<div class="art" data-sec-id="<uuid>" data-sec-title="标题">`，标题栏由构建脚本填充。
- 引用：正文里写 `{{ref:<section-uuid>}}`（渲染为“第 X.Y 节”）、`{{sec:<section-uuid>}}`（只渲染 `X.Y`）、`{{ch:<chapter-uuid>}}`（渲染为“第 N 章”）、`{{vol:<volume-uuid>}}`（渲染为“卷N”）、`{{vollabel:<volume-uuid>}}`（渲染为“卷N · 卷名”）。
- 交叉引用不要手写卷号、章号、节号。卷首标题在 `manifest.json` 的 `name` 里，不要在正文和卷首图里重复写“卷N”。