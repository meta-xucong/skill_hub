# 安装与环境检查

## 直接交给 AI

> 请按 https://github.com/meta-xucong/skill_hub/blob/master/speech-h5/references/install.md 给我安装 speech-h5 完整版。先检查，缺什么自动补什么，包括 Motion Atlas、Product Design、Remotion 和浏览器验收环境。保留已有安装和改动，完成后跑示例，告诉我哪些已通过、哪些还需要我授权。

已经装过、只想体检时，用下面这句。

> 请对照 https://github.com/meta-xucong/skill_hub/blob/master/speech-h5/references/install.md 只检查这台机器上的 speech-h5，列出已就绪、缺失、需授权和可选项。先不要安装、更新或发布。

**以下由有本机文件和命令权限的 AI 执行。** 单纯打开成品不需要安装工具。“完整版”包括标准制作环境和两个插件。“标准版”包括主技能、选材工具和自动走查。安装前先盘点，已可用的直接复用。只检查时不写入技能目录，不拉取依赖，不执行安装命令。若主技能已在本地，还要运行第三节的 `--check`，列出结果后结束。

## 一、先列出缺口

| 组件 | 用途和判断方法 |
| --- | --- |
| [Python](https://www.python.org/downloads/) 3.10+ | 构建使用标准库。检查 `python --version`，也可以用 `python3` 或 Windows 的 `py -3`。下文统一写作 `python`。 |
| [Node.js](https://nodejs.org/en/download) 20+ 与 npm | 工作台和走查。检查 `node --version`、`npm --version`。新装选满足要求的 LTS。 |
| [Git](https://git-scm.com/downloads) | 检查 `git --version`。自动拉取 Motion Atlas 时用到，已经能用的本地工作台不要求重装。 |
| [speech-h5](https://github.com/meta-xucong/skill_hub/tree/master/speech-h5) | 核对技能目录与当前会话，至少有 `SKILL.md`、`agents/`、`assets/`、`references/`、`scripts/`、`examples/`。只复制入口文件无法运行。 |
| [Motion Atlas](https://github.com/meta-xucong/motion-atlas) 与 Grill Me | Motion Atlas 负责选材，配套的 Grill Me 用于需求访谈。核对同级技能、工作台目录、依赖和两次检索。 |
| [Playwright 与 Chromium](https://playwright.dev/docs/browsers) | 自动走查。必须实际启动浏览器并打开测试页面，不能仅凭安装列表判为可用。 |
| [Codex 插件](https://developers.openai.com/codex/plugins/) | 完整版检查 **Product Design** 和 **Remotion**。前者辅助构图与设计审查，后者用于动画时间轴、视频和渲染。标准安装可以跳过这两项。 |

先检查当前会话列出的技能与插件，再查看用户技能目录。Codex 的安装器默认使用 `$CODEX_HOME/skills`，未设置时为 `~/.codex/skills`。另查 `~/.agents/skills`。插件目录只作线索，缓存文件无法证明插件当前已启用。

## 二、安装主技能

缺少基础运行时且用户已要求安装时，由 AI 通过当前系统的可信包管理器或上表官方来源安装缺项，优先用户级。装完重查版本，必要时刷新当前进程的 PATH。对受限的系统改动、登录或管理员授权，保留已完成的项，只请用户完成实际需要的步骤。

还未安装主技能时，优先用 Codex 内置的 `$skill-installer`。仓库默认分支为 **master**。从安装器目录运行以下命令，或直接指定这个 GitHub 子目录让安装器处理。

```sh
python -B -X utf8 scripts/install-skill-from-github.py --repo meta-xucong/skill_hub --ref master --path speech-h5
```

已下载 ZIP 时，解压并只复制其中完整的 `speech-h5` 目录。发现同名目录时先比对，保护用户改动，缺文件可从核对过的版本补入。旧版没有 `setup.py` 时可在新下载的目录先检查，不要直接覆盖。不要把整个 `skill_hub` 或第二层同名目录装进技能目录。

## 三、补齐制作和走查环境

进入 **speech-h5 根目录**。如果下载时浏览器进入 ZIP 预览，先完整解压。先运行第一条并查看输出。需要安装且已获授权时运行第二条。发现缺项时第一条会返回非零，不要用 `&&` 把它与补装串起来。

```sh
python -B -X utf8 scripts/setup.py --check
python -B -X utf8 scripts/setup.py --install
```

- `--check` 是默认行为。返回 0 表示标准制作环境通过，1 表示需要处理，2 表示参数或 Python 版本不符合要求。插件另查。
- `--install` 会先检查，再按缺口安装，最后重查。Playwright 复用已有环境，缺失时单独装入用户目录 `$CODEX_HOME/skill-deps/speech-h5/browser`，由对应版本的 Playwright 安装缺失的 Chromium。Linux 若缺系统库，查清启动错误后再按官方文档补。
- Motion Atlas 从[已核对的版本](https://github.com/meta-xucong/motion-atlas/tree/4fcc07109afd2792f07b9b0832f4ca0b0ecd9623)安装，保留工作台到 `skill-deps/speech-h5` 下。按锁文件准备依赖，使用上游安装器将技能装到 `~/.agents/skills`。如果只有一个配套技能缺失，仅补缺项。检查不启动全量预览同步，也不启动常驻服务。
- 若网络中断，重新执行 `--install` 即可。它会复查已有项，npm 对常见的连接中断会复用缓存重试一次。
- 工作台已移动时，核对 `motion-atlas/.workbench.json` 指向的目录，或将当前进程的 `MOTION_ATLAS_ROOT` 指向正确的 Motion Atlas 仓库根目录。存在冲突、损坏目录或手工变更时，保留原件并说明具体缺口。不要强制替换。

## 四、完整安装再补两个插件

检查本次会话是否提供 `product-design:ideate` 或 `product-design:audit`，以及 `remotion:remotion-best-practices`。已有能力就复用。如当前版本支持，可用 `codex plugin list --json` 辅助确认。命令不可用或超时时，转到客户端插件面板核对，不能把超时当作未安装。

用户选完整版或点名插件时，AI 先用 `codex plugin add --help` 核对命令支持。仅对确认缺失且在该客户端官方目录可用的插件执行对应一行。

```sh
codex plugin add product-design@openai-curated-remote
codex plugin add remotion@openai-curated-remote
```

不能命令安装时，使用客户端的插件安装入口或 Codex CLI 的 `/plugins`，按准确名称查找。需要点击、登录或组织批准时再请用户处理。新会话重新核对已加载的技能，未确认的标为“待验证”。不要以安装同名 npm 包替代插件。仅在具体演讲需要渲染视频时，按 Remotion 工作流在该演讲的独立项目中准备渲染依赖。

## 五、验收并交付

在技能目录执行，`--out` 改为本次工作区内新的测试目录。若当前环境尚未重新载入插件，先完成可独立运行的测试。

```sh
python -B -X utf8 scripts/setup.py --check
python -B -X utf8 scripts/selftest.py
python -B -X utf8 scripts/build.py examples/string/talk.json --designed --verify --out demo-output
```

打开 `demo-output/演讲.html`，从全图进入“一根弦”，依次经过先听、看细节、再听。查看 `qa/checks.json` 里的通过状态和警告，以及 `qa/art.html` 的实际截图。把已复用、新安装、未通过和需用户操作的项分开列出，附本地示例入口。若只完成了基础构建，明确尚未验证的功能。无需上传或发布任何演讲。
