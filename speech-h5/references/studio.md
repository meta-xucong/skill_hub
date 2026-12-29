# 独立美术接口

新作将同名 talk.design.json 与 talk.json 并列，运行 build.py 带 --designed。缺文件、引用错位、远程样式及未知版式会报错。重建旧作时有设计文件会自动加载。旧作无此文件则保留它原有的舞台。每场的设计文件和样式均放在讲稿目录，绝不为单一话题改播放器。

## 设计文件

- name 是内部美术方向名称。dark 和 light 是各自独立的对象，必填 paper、ink、accent、secondary，可加 muted、surface。每项使用六位十六进制色值。它们生成同名 CSS 变量。界面沿用 --ink、--dim、--edge、--copy、--tone，--tone 默认取强调或次色。
- home 取 index（标题下目录）、poster（主画面与目录并排）、branches（有中心的分支图）或 custom（自排）。不自动叠加旧版轨道。cover 仍放 talk.json，省略则首页无图标。可在设计文件另加 backdrop 为 talk.json 的素材代号或 dark/light 代号对，支持图片或自制本地 HTML。首页场景可随明暗切换并接收暂停。画面勿占用导航点击区域。
- style 填项目内的相对 CSS 文件路径，额外规则最后加载。只用可信的自写 CSS。不要导入外部样式或脚本。图片、场景用 assets 管理，纹理可用渐变或内嵌 data 图。允许配置项目内获准嵌入的字体数据，备好中文系统回退。定义 --display、--title-font 和 --radius 等，按本题重排。
- lettering 可选 plain、line、glyph。line 按原文换行提供 .type-line，glyph 另有 .glyph 和 --i 序号、[data-char]、.mark、.highlight。用 CSS 做重排和强调，保持原文及朗读顺序。复杂书写系统或连字无需拆分。variants 是可选字典，以 home 或实际停顿 id 为键、字母开头的短英文标识为值，多个步骤可共用一套构图。
- 首页 .mapField 内 .graph 包含 .wing.west、.core、.wing.east。主标题在 .core h1，章在 .group，入口为 .gate 和 .leaf。可在 custom 下用 CSS grid 及 display:contents 把各章单独安排。只有一章时第二翼为空。别靠写死章节总数或列表顺序确定交互。
- 每屏 #root 暴露 data-step、data-from、data-variant、data-chapter、data-branch、data-view、data-page。html 暴露 data-theme、data-layout。顶栏 #tools，底栏 #rail，正文 .slide、.words、.media，弹层 #layer。用 [data-variant] 在本次样式中落实多个场景；相邻状态可根据 data-from 区分前进、后退、跳入。转场不能改写演讲顺序。首页按钮和正文导航布局必须保持可点击，不用移动整个点击区入场。
- 新版默认关闭预置环境光效。若要使用旧有某一种动作，在对应页明确填 effect。自定义动作通过项目样式、真实媒体或沙箱 HTML 实现。后者收到 {speaker:"stage",theme,paused,step,variant}。CSS 动画随 .held 暂停，.still 保持静态终态。暂停场景保存累计时间，动画不能截获按键。资料与素材语法见 format.md。

先用真实首页、普通页、关键变化、收尾在明暗两版试排。检查正文与界面底色、字号、控件、字体、布局和主题特有动作是否与本次设计一致。美术方向、检索日志和创作建议不写进观众端。

前景 art 中的 HTML 场景允许 Tab 进入，纯装饰场景可设 interactive 为 false。背景不聚焦。同一 HTML 地址在设计模式切换主题或转屏时保留图窗，自写场景收到新消息或 resize 时仅重绘，勿清空选择。两版用不同文件时会重载。要保存操作结果优先用同一文件处理两种画风。

交互图窗里，按操作要求给可拖放区域及必要的祖先元素设置 touch-action，按下时捕获指针，处理取消与释放。页面其他区域保留滚动与可访问的缩放。不要全局禁用触摸手势。非拖动用户可点选再点目标，或键盘完成。按 qa.md 对实际结果补测。
