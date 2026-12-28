# 画面对照与接戏

先看用户给的原件和已经认可的场景。弄清观众凭什么认出主体，什么变化符合这场戏。把要保留的特征和允许变化的部分写成一句自然的话，放进项目或镜头的 `visual_note`，镜头说明优先。比如“斜光下能看见布面细密的经纬，袖口受压时可以起褶，手松开后自然回弹”。按本次题材重写。参考图留在 `references`，标清各自作用。抽帧单独存，不能覆盖原始依据。

在 OpenMontage 的画面意图、单帧任务、编译器和实际发出的正文核对这句话。它是画面说明，不能混进台词。只有单图入口时，把外观和姿态先统一在一张通过的首帧上。每次续拍都回到原件对照，上一镜只负责告诉你动作接在哪里。

## 怎么判断

从观众能察觉的变化入手。打开原图，按相近的主体大小比较同一局部。先看整段的动作，再找转身、抬手、变焦、接触、解除接触或遮挡前后的对应画面。区分合理的受力、景深、光线与持续走样。跨镜慢慢变化时，把当前镜头直接和起始画面对照。没有足够依据就补看，不设统一锐度、颜色或相似度分数。

找出变化最先出现在哪一版。首帧就偏了，回到原图改首帧。回片才偏，先试用可靠区间或改接点，必要时只补问题镜。原片正常而导出异常，先查裁切缩放、调色和编码，保留好的表演与原声。分别看修复前后和实际交付文件。

## 本机操作

沿用 [运行指南](run.md) 的 `$d` 和 `$p`。下面的帧号、文件名、版本和观察变量都要换成本次实际值。每条 `visual` 输出本机对照页和原尺寸图片路径。由执行制作的 AI 打开看图、听看实际动作后，再单独执行标记。不要串成自动通过的脚本。每次新检查用新版本号。

有原图、接戏链或外观说明时，首帧审批、直连回片通过和最终交付各绑定自己的检查版本。独立、无参考且无特殊视觉要求的镜头可以简化。Studio 自行生成的片段也按同样原则看图，在外部工具中执行的操作需核对实际回传，下面的本地命令无法替外部服务拦单。

```powershell
python -B $d $p visual still01 --shot P01 --image stills/P01-b01.png
```

确实相符后用 `visual-mark still01 keep "$observation"`，写出实际可见的依据。随后在 `approve` 命令附上 `--visual still01`。有疑问先补看，确认偏离用 `drift` 并说明差异。

```powershell
python -B $d $p visual take01 --take T01 --at 23 72 107
```

默认提供首、中、尾样本。`--at` 追加容易出问题的时刻和实际交接点，回片用原片帧号，成片用输出帧号，均从零起。看过整段再决定全部保留、只用一段还是淘汰。例如只用原片第 23 到 107 帧，两个端点都已看过，执行 `visual-mark take01 keep "$observation" --use 23 108`。出帧不含。整体合格省略 `--use`。传 `review T01 accepted ... --visual take01`，对白镜另带 `--listening`。仅画面通过不能替代听审。整条淘汰同样记清理由，按真实原单处理。

## 选接点或重建

```powershell
python -B $d $p frame takes/T01.mp4 72 stills/pose.png
python -B $d $p visual join02 --shot P02 --image stills/pose.png --frame 72
```

先核对 `P02.after` 指向已验收的 P01。合格就标记并用 `approve ... --frame 72 --visual join02`。接点落在允许区间外时换接点。姿态有价值但外观偏离时，保留原件和来源记录，标明偏离，再从原始依据起稿。

```powershell
python -B $d $p visual-mark join02 drift "$difference"
python -B $d $p visual-rebuild join02 new02
```

`visual-rebuild` 仅整理本地生图参数、目标文件及下一次对照的参数。检查输入的顺序和各图用途，特别是原始外观与姿态图的区别。按现有权限决定是否生图。遇到 `pending_or_kept` 先核对原单，不能盲目重发。重建图另存新文件，不能伪造抽帧来源。重新检查时把真实动作帧交给 `--join`。

```powershell
python -B $d $p visual fixed02 --shot P02 --image stills/new02.png --frame 72 --join stills/pose.png
```

看过后标记合格，执行 `approve P02 stills/new02.png $sha "$observation" "$provider" --frame 72 --visual fixed02`。核对新图摘要和真实来源，送拍时使用新图。

## 最终导出

```powershell
python -B $d $p visual export01 --edit v01 --video edits/v01/motion.mp4 --at 72
```

对照原始参考、实际首帧、入剪原片和实际导出，重采样帧位带近似标识。实际播放后记录观察，交付附 `--visual export01`。换图、换片、调整剪点或更换导出文件后重新检查有关版本，保留项目里的审看片和记录。不要替历史订单补造通过记录。已归档作品可在独立副本上复盘。

程序核对的是材料、判断与操作对象能否对应。它不判断审美，抽样也不能证明帧间绝无问题。
