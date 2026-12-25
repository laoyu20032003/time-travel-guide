# TimeTravelGuide · 穿越指南

一部用现代科学、生存技能和历史常识写给普通人的“穿越”百科手册。

当前版本：**v0.4**  
规模：**二十一卷 · 一百一十章 · 七百二十一节**  
正文：约 36 万字，另有短剧数据报告、技能卡与附录。

编者：**穿越仙人（715131524@qq.com）**

## 在线阅读

开启 GitHub Pages 后：

<https://laoyu20032003.github.io/time-travel-guide/>

如果页面还没上线，进入仓库 **Settings → Pages**，选择 `Deploy from a branch`，分支选 `main`，目录选 `/ (root)` 即可。

## 本地阅读

下载仓库后，直接用浏览器打开 `index.html`。

`index.html` 由 `book/` 源文件构建生成；修改书稿请改 `book/`，然后运行：

```powershell
pip install -r requirements.txt
python tools/build_book.py
```

卷、章、节都使用固定 UUID，卷组与顺序只由 `book/manifest.json` 决定；插入、移动章节或并卷、拆卷只改清单，卷号、章号、节号、目录、索引和交叉引用会自动重算。详见 `book/README.md`。

## 内容范围

- 穿越前的物理与理论准备：相对论、时间膨胀、虫洞、时序保护；
- 穿越后的保命知识：公共卫生、医疗急救、水与火、制盐制糖、农业、建筑；
- 古代生存细节：衣裳、饮食、住宿、出行、盘炕、木作、舟车；
- 短剧套路拆解：穿越、重生、囤货、古今交易等题材的来源与叙事结构；
- 每条正文附三题自测，部分章节配技能卡和案例报告。

## 目录结构

```text
.
├── index.html              # 全书正文入口（由 book/ 构建生成）
├── book/                   # 书稿源文件：manifest、章节、页面、模板
├── assets/                 # 书稿插图
├── skills/                 # 39 篇技能卡
├── 短剧穿越库/
│   └── 穿越短剧类型学报告.html
├── tools/
│   ├── build_book.py       # 从 book/ 生成 index.html
│   ├── build_pdf.py        # 生成 A4 打印版 PDF 的脚本
│   └── LICENSE             # MIT License
├── LICENSE                 # 书稿正文 CC BY-NC-SA 4.0
├── NOTICE.md               # 图片、引用内容与权利范围说明
└── README.md
```

## 许可

**文字部分**采用 [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans)：

- 允许非商业性转载、改编、二次创作；
- 必须署名、注明是否修改；
- 改编后的文字须以相同许可共享。

**代码部分** `tools/build_book.py`、`tools/build_pdf.py` 采用 MIT License，见 `tools/LICENSE`。

**图片与第三方引用内容不在 CC 授权范围内。** 具体见 `NOTICE.md`。

## 说明

- 书中的历史制度、技术条件、数据与引文均按“给读者一个可操作的参照”来整理，不构成专业医疗、法律或考古意见。
- PDF 文件不纳入 Git 历史，后续放在 GitHub Releases 提供下载。
- 书稿仍在修订中；发现事实错误、失效链接或有侵权疑虑的内容，请开 Issue。