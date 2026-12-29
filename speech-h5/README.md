# 演讲 H5

把一句主题、一份定稿或一组作品素材做成可现场演讲、可在手机浏览的 H5。首页按章节找路，进入分支后可逐步展示案例、细节和作品。讲者台显示当前讲稿、计时和下一步。

## 第一次安装

**复制这段话给 Codex 即可。** 已下载 ZIP 的用户也可以让 AI 直接读取解压目录里的 [安装指南](references/install.md)。

> 请按 https://github.com/meta-xucong/skill_hub/blob/master/speech-h5/references/install.md 给我安装 speech-h5 完整版。先检查，缺什么自动补什么，包括 Motion Atlas、Product Design、Remotion 和浏览器验收环境。保留已有安装和改动，完成后跑示例，告诉我哪些已通过、哪些还需要我授权。

只想先检查，复制下面这句。

> 请按 https://github.com/meta-xucong/skill_hub/blob/master/speech-h5/references/install.md 检查本机依赖，列出缺项和可选项，暂不下载或安装。

打开别人发来的成品只需浏览器。

| 想做什么 | 先检查什么 |
| --- | --- |
| 从材料生成演讲 | 支持本地技能和命令的 AI、完整的 `speech-h5`、Python 3.10+ |
| 为每个主题独立设计 | [Motion Atlas](https://github.com/meta-xucong/motion-atlas) 和配套的 Grill Me、Node.js 20+、npm。首次自动拉取工作台使用 Git |
| 自动检查桌面、手机和翻页 | Playwright 与它能启动的 Chromium。已有 Chrome 仍需实测 |
| 设计审查、视频与复杂动效 | 完整版再检查 Product Design、Remotion 两个 Codex 插件。普通 H5 可独立生成 |

从本目录可以自行运行以下命令。第一行只检查，第二行按需补装浏览器验收工具、Motion Atlas 和配套技能，再重新检查。基础运行时和官方插件由 AI 按[安装指南](references/install.md)单独核对和补装。

```sh
python -B -X utf8 scripts/setup.py --check
python -B -X utf8 scripts/setup.py --install
```

## 在 Codex 中使用

装好后在新会话里直接说出主题、受众和想保留的内容。

> 用 $speech-h5 把这份稿子做成一场 12 分钟的演讲。保留原句和案例顺序，按听众与内容设计画面，做完后走查翻页笔和手机操作。

每次新作先比较不同的构图与动效。已安装 [Motion Atlas](https://github.com/meta-xucong/motion-atlas) 时可用于选材。视觉设计、项目样式与素材随讲稿保存。演讲成品可在浏览器中独立打开。

## 运行最小示例

从当前目录执行，使用 Python 3.10 或更高版本。示例来自[制作接口](references/format.md)，演示一次按键如何从主画面展开细节，再进入下一个画面。试音由现场演示者完成，示例没有内置音轨。

```sh
python -B -X utf8 scripts/build.py examples/string/talk.json --designed --out demo-output
```

用浏览器打开 `demo-output/演讲.html`。按右方向键或 PageDown 前进，左方向键或 PageUp 后退，Home 回全图。手机点底部的前进与后退按钮。切换主题后可继续刚才的步骤。

| 输出 | 用途 |
| --- | --- |
| `演讲.html` | 离线主讲文件，包含讲者提示。 |
| `site/` | 对外分享时复制整个目录。生成器会移除私有提词，发布前仍需核对可见文字和素材。 |
| `build.json`、`qa/` | 留在工作区核对顺序、文件和走查结果。 |

## 走查与维护

安装后在技能根目录执行。记录与成品可用 `--out` 另存到工作目录。

```sh
python -B -X utf8 scripts/selftest.py
python -B -X utf8 scripts/build.py examples/string/talk.json --designed --out demo-output --verify
```

通过走查后打开 `demo-output/qa/art.html` 查看实屏。可加 `--compare` 及另一份已获准、已验收的成品目录，检查不同题材是否沿用了相同构图。视觉质量、论证方向和拖放等场景内操作仍需单独审看。

[技能入口](SKILL.md) · [内容判断](references/argument.md) · [页面结构](references/direction.md) · [独立美术](references/studio.md) · [验收](references/qa.md)
