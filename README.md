# 日漫汉化工作室 · Codex 版

## 快速开始

把漫画图片拖进 Codex，或粘贴本机图源文件夹的路径，再复制下面这段话一起发送。

```text
https://github.com/Cyrita/wish-manga-translation-skill

请用这个项目的 Codex 版 Skill 把我提供的漫画翻译成简体中文。
首次使用请按项目说明检查环境并安装 Skill。
按原有页序翻译，保留原始文件，另存中文 PNG 和日中对照。
```

装好后，再翻译其他漫画时，附上图源并说「用 $manga-zh-studio 汉化这个文件夹」就行。

这个 Fork 在 [QGuevera 的原项目](https://github.com/QGuevera/wish-manga-translation-skill) 基础上增加了独立的 Codex 工作流。Codex 负责读图、翻译和审稿，本机工具负责校对、嵌字和导出。无需单独配置翻译 API 或下载 OCR 模型。

## 彩页对照

点图放大，可以对照竖排书名的分色、渐变宣传语和右下角署名后的浅灰网点。

| 日文原版 | 简体中文 · Codex 版 |
| :---: | :---: |
| [![日文彩页，原版竖排标题和署名](docs/examples/002-ja.png)](docs/examples/002-ja.png) | [![同一彩页的中文排版，保留标题分色和署名底纹](docs/examples/002-zh.png)](docs/examples/002-zh.png) |

《わたしで童貞捨てたくせに》第 4 话扉页。原作 雲雀湯，漫画 霧崎秀征，角色原案 U35。中文为非官方试译。两张图仅作排版对照，作品权利归原权利人，图片不适用本项目的 MIT 许可。如有侵权，联系删除。

## 安装

需要能看图并访问本机文件的 Codex、Python 3.9 或更高版本、Chrome / Edge / Chromium 和简体中文字体。可以直接把下面这段话发给 Codex。

> 请从 https://github.com/Cyrita/wish-manga-translation-skill 获取项目，阅读根目录 README，运行 bootstrap.py 安装或更新 manga-zh-studio。用自带的合成样图验证环境，保留已有的本地修改。

也可以下载 [ZIP](https://github.com/Cyrita/wish-manga-translation-skill/archive/refs/heads/main.zip) 并解压，在仓库根目录选择一种方式运行。

| 系统 | 安装入口 | 命令行 |
| --- | --- | --- |
| macOS | 双击 `Install.command` | `python3 -B bootstrap.py` |
| Windows | 双击 `Install.cmd` | `py -3 -B bootstrap.py` |
| Linux | 在终端运行 | `python3 -B bootstrap.py` |

安装器会用「你好」测试浏览器、字体和透明文字层。通过后才写入用户的 Codex 技能目录。安装完成后新开会话，若未识别技能，可重启 Codex。字体取自本机，缺少指定字款时会改用可用字体，并在 `report.json` 里标记 `fallback`。

## 第一次试译

在 Codex 里选中图源文件夹，或在消息里给出路径。

> 用 $manga-zh-studio 试译这个文件夹的前三张。跨页先读右页，保留人物介绍里的括注。请给我完整中文 PNG 和日中对照。

翻译前，Codex 会逐页进行[漫画图源边界审查](SKILL.md#漫画图源边界审查)。只在能确认阅读器背景或界面位于漫画页面之外时才裁切。边界不清就保留整页。

看完成品，可以指定单页修改。

> 第 2 张右下角的署名有白边。请保留浅灰网点，只修这一块，另存新版。

- **译文**　按人物关系和上下文区分称谓，核对固定译名、漏译和括号。可以把指定译法写进词表。
- **排字**　竖排对白从右往左读，连体气泡可以分开定位。人名、小注、标题和署名可以单独设定字体、分色和字距。
- **修图**　纯白气泡可保留与框边连通的线条。复杂背景可以另备修复素材，沿选区内侧柔化接缝。上方示例的署名底纹经过局部补绘。
- **校对**　单页直接看 PNG。需要比较多个版本时，可生成本地对比页，用 J、A、B 切换原版和两个译版，按 T 同屏查看。

排字和导出在本机完成。使用在线 Codex 读图时，输入会按所用服务的会话设置处理。请使用有权处理的图源，并将漫画和工作文件保存在仓库外。

## 开发与来源

[排字稿格式与校对规则](SKILL.md) · [本机工具与测试](studio/) · [原项目文档](wish/README.md) · [第三方声明](THIRD_PARTY_NOTICES.md)

运行 `python3 -B -m unittest discover -s studio -p "test_*.py"` 检查核心功能。设置环境变量 `STUDIO_TEST_BROWSER=auto` 后再运行同一命令，可同时验证浏览器排字和图片导出。

本版从上游 [cc03f34](https://github.com/QGuevera/wish-manga-translation-skill/commit/cc03f349021c19c7af26a89824e2710421e43835) 分出，保留原项目的提交历史和 [MIT 许可](LICENSE)。上游程序、[工作流原文](wish/WORKFLOW.md) 与示例保存在 [wish/](wish/)。根目录安装器只安装 Codex 版运行文件、技能说明和许可文件。
