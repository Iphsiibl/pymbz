# GitHub 协作开发说明书

只做三件事：在自己的分支上改代码 → 改完一个功能提交并推送 → 做完了提 PR（拉取请求）让仓库所有者（组长）合并。

## 一、常用名词

| 英文 | 中文 | 意思 |
|---|---|---|
| repository | 仓库 | 整个项目的代码都放在这里 |
| clone | 克隆 | 把仓库下载到自己电脑 |
| branch | 分支 | 你自己的一条独立线，改代码不影响别人 |
| main | 主分支 | 大家共用的正式版本 |
| commit | 提交 | 把改动存成一个版本 |
| push | 推送 | 把本地的提交上传到 GitHub |
| pull | 拉取 | 把 GitHub 上的新内容同步到自己电脑 |
| Pull Request（PR） | 拉取请求 | 请组长把你的分支合进 main |
| merge | 合并 | 把一个分支的内容并进另一个分支 |
| conflict | 冲突 | 两个人改了同一处，Git 不知道留谁的 |

## 二、四条规矩

1. 不在 main 上改代码，只在自己的分支上改。
2. 只改自己的模块目录，别人的目录不动。
3. 每次开工先拉取（pull），收工先提交并推送（commit + push）。
4. 一个功能能跑通就提 PR，不要攒到最后，攒到最后合并必然出现很多bug。

## 三、代码和文件放哪

```
仓库/
├─ docs/          共享文档：需求、接口约定
├─ shared/        共享资源：公共代码、工具、素材
└─ modules/
   ├─ user/       ← 别人的模块，不要动
   └─ order/      ← 你的模块，代码放这里
```

- 公共代码、工具、素材放 `shared/`；需求、接口约定、说明放 `docs/`。
- 不要把公共的东西放进自己的模块目录。
- 大文件（视频、压缩包）不要提交（写进.gitignore文件里），链接写到 `docs/`。
- 要调用别人的模块，先在 `docs/` 里把约定写清楚，再各自开发。

## 四、第一次上手（只做一次）

1. 组长把你加进仓库后，你的邮箱会收到一封邀请，点里面的接受按钮。
2. 打开仓库页面，文件列表上方有个 **Code** 按钮，点它 → 选 **HTTPS** → 点右边的复制图标，把地址复制出来。
3. 打开终端（Windows 上用 PowerShell 或 Git Bash 都一样），执行：

```bash
git clone <刚才复制的地址>               # 把仓库下载到本地
cd <仓库名>                              # 进入仓库文件夹

# 如果之前已经配置过用户名和邮箱，下面可以不用做
git config --global user.name "你的名字"
git config --global user.email "你的邮箱"   # 填 GitHub 账号的邮箱
```

## 五、开始做一个新功能

```bash
git switch main                        # 切回主分支
git pull origin main                   # 拉取最新内容
git switch -c feat/<模块名>-<做了什么>   # 建一个新分支并切过去
```

分支名里的 `feat` 表示新功能；修 bug 用 `fix`，改文档用 `docs`。例：`feat/order-下单接口`。

## 六、每天干活：开工一步，收工三步

开工，先拉取：

```bash
git pull origin main     # 把别人昨天合进 main 的内容同步过来
```

然后正常写代码。

收工，提交并推送：

```bash
git add .                                   # 把所有改动加入待提交
git commit -m "feat(order): 新增下单接口"    # 提交，写清楚做了什么
git push                                    # 推送，上传到 GitHub
```

- 提交说明的写法：`类型(模块): 做了什么`。类型只有三个：`feat` 新功能、`fix` 修 bug、`docs` 文档。
- 这个分支第一次推送时用 `git push -u origin <分支名>`，之后直接 `git push`。
- 拉取之前先提交，否则可能报错。

## 七、做完了：提 PR

1. 推送后打开仓库页面，文件列表上方会出现一条黄色提示，点 **Compare & pull request**（比较并创建拉取请求）。没看到就点上方的 **Pull requests** → **New pull request**（新建拉取请求），再选你的分支。
2. 看一眼方向：`base: main` ← `compare: 你的分支`，意思是你要把自己的分支合进 main。
3. 标题写一句话说明做了什么；下面的大框写三件事：改了什么、怎么试过、关联的任务编号（写 `Closes #12`，合并后那个任务自动关闭）。
4. 右边 **Reviewers**（审查人）选组长，然后点 **Create pull request**（创建拉取请求）。
5. 等组长合并。合并后页面底部会出现 **Delete branch**（删除分支），点一下。然后本地也清理：

```bash
git switch main
git pull origin main
git branch -d <分支名>      # 删除本地分支
```

## 八、遇到冲突

两个人改了同一个文件的同一处，Git 不知道留谁的，会在文件里插上这种标记：

```
<<<<<<< HEAD
版本：B      ← 你的内容
=======
版本：A      ← main 上的内容
>>>>>>> a1b2c3d
```

四步解决：

```bash
git pull origin main        # 会提示 CONFLICT
# 用编辑器打开冲突文件，删掉 <<<<<<< ======= >>>>>>> 这三行标记，留下最终想要的内容，保存
git add <冲突文件>           # 例如 git add README.md
git commit -m "merge main"
git push
```

推送后 PR 页面会自动更新，冲突提示消失，组长就能合并了。

- 用 VS Code 打开冲突文件会出现三个按钮：Accept Current Change（保留你的）、Accept Incoming Change（保留别人的）、Accept Both（两个都留），点一下更快。
- 冲突基本只会出现在公共文件（README、`shared/`、`docs/`）。要改公共文件，先在群里说一声。

## 九、任务（Issues）

- 任务和 bug 都开 Issue：标题一句话，下面写清楚要什么、什么现象。
- 自己在右边的 **Assignees**（负责人）里认领。
- 提 PR 时写 `Closes #编号`，合并后任务自动关闭。

## 十、常见报错对照

| 你看到的英文 | 中文意思 | 怎么办 |
|---|---|---|
| `! [rejected] ... (fetch first)` 或 `(non-fast-forward)` | 远程有你本地没有的提交，推不上去 | 在自己的分支上：先 `git pull origin main`，再 `git push`。如果你在 main 上，别直接推 main：先 `git switch -c feat/<模块名>-<做了什么>` 把提交带到新分支，再提 PR |
| `Your local changes ... would be overwritten by merge` | 你有没提交的修改，会被覆盖 | 先 `git commit`，再 `git pull` |
| `The current branch ... has no upstream branch` | 这个分支第一次推送，忘了加 `-u` | 用 `git push -u origin <分支名>` |
| `Please tell me who you are` | 没配置名字和邮箱 | 按第四节配置 |
| `CONFLICT (content): Merge conflict in ...` | 有冲突 | 按第八节解决 |
| `fatal: not a git repository` | 你不在仓库文件夹里 | 先 `cd <仓库名>` |
| `error: src refspec ... does not match any` | 还没有提交可以推送 | 先 `git add .` 和 `git commit` |
| 黄色警告 `LF will be replaced by CRLF` | Windows 换行符提示 | 正常，不用管 |

## 十一、绝对不要做

- 不在 main 上直接改代码、直接推送。
- 不改别人的模块目录。
- 不用 `git push -f`（强制推送，会覆盖别人的提交）。
- 不提交密码、密钥、`.env`、依赖包目录。

## 十二、命令速查

| 目的 | 命令 |
|---|---|
| 拉取最新 main | `git pull origin main` |
| 建分支并切过去 | `git switch -c <分支名>` |
| 切换分支 | `git switch <分支名>` |
| 看当前状态 | `git status` |
| 看改了什么 | `git diff` |
| 提交 | `git add .` 再 `git commit -m "说明"` |
| 推送 | `git push`（首次 `git push -u origin <分支名>`） |
| 撤销没提交的修改 | `git restore <文件>` |
| 删除本地分支 | `git branch -d <分支名>` |

卡住了：把终端里 `git status` 的输出截图发给组长，不要自己乱试 `git push -f`。

Git 版本低于 2.23 时，把 `git switch` 换成 `git checkout`：`git switch -c <分支名>` 写成 `git checkout -b <分支名>`，`git switch <分支名>` 写成 `git checkout <分支名>`。

## 十三、让 agent 帮你干活（技能）

仓库里装了 8 个技能。你在输入框敲一条命令，它就照团队规矩帮你做。

命令就是 `/` 加命令名，比如 `/commit-push`，敲完发送就行。记不住英文就照着下表抄。

| 命令 | 中文意思 | 不做 |
|---|---|---|
| `/start-feature` | 开工 | 不在 main 上改代码 |
| `/commit-push` | 提交推送 | 不推 main、不强制推送、不提交密钥和依赖目录 |
| `/open-pr` | 提 PR | 不批准、不合并 |
| `/resolve-conflict` | 解决冲突 | 不替你选留哪边 |
| `/review-pr` | PR 初审 | 不批准、不打回 |
| `/create-issues` | 拆 Issue | 没确认不创建 |
| `/progress-report` | 进度汇总 | 不改动任何东西 |
| `/git-diagnose` | 报错诊断 | 只诊断，不乱执行 |

命令后面可以带参数，例如 `/open-pr 12`。技能只认命令：不敲命令、只用自己的话说，它不会自动套用技能。

### 每个技能具体做什么

**开工 `/start-feature`**

- 先看你有没有没提交的改动，有就先问你：先提交，还是先放着。
- 切回 main，拉取最新内容，从最新的 main 建一个新分支。
- 分支名按规矩生成，比如 `feat/order-下单接口`；修 bug 用 `fix/`，改文档用 `docs/`。
- 告诉你分支名，你就可以开始改代码了。

**提交推送 `/commit-push`**

- 先确认你不在 main 上；在 main 上它会停下来，让你先建分支。
- 看你实际改了什么，再按格式写提交说明：`类型(模块): 做了什么`。
- 检查有没有把 `.env`、密钥文件、依赖包目录带进去，发现了就停下来告诉你。
- 这个分支第一次推送会带 `-u`，之后直接 `git push`。
- 推送失败时把原始报错和下一条命令给你，不会自己改历史、不会强制推送。
- 做完告诉你分支名、提交说明和推送结果。

**提 PR `/open-pr`**

- 确认你不在 main 上，也没有没提交的改动；有的话先走 `/commit-push`。
- 推送分支，然后按这个分支的真实改动写标题和说明。
- 说明里写三件事：改了什么、怎么验证的、关联的任务编号（`Closes #12`）。你没写验证方式时它会标"未验证"，不替你编。
- 审查人（Reviewers）固定填组长。
- 把 PR 链接给你，并说明"等组长合并"。
- 组长合并后你再说一声，它帮你清理本地：`git switch main`、`git pull origin main`、`git branch -d <分支名>`。

**解决冲突 `/resolve-conflict`**

- 先确认除了冲突文件没有别的改动。
- 拉取 main，把所有冲突文件列出来（一次可能有多个）。
- 把两边各改了什么讲给你听，给你三个选择：留你的、留 main 的、两边合成新的。它不替你选。
- 你选完，它删掉冲突标记、提交（说明写 `merge main`）并推送，PR 页面自动更新。
- 想反悔可以用 `git merge --abort` 回到拉取之前。

**PR 初审 `/review-pr`**

- 读这个 PR 改了哪些文件，再对照根 README 的负责人表，看是不是只改了自己的模块目录。
- 检查有没有动公共文件（`shared/`、`docs/`、根 README）、有没有带进 `.env` 或密钥、提交说明格式对不对。
- 发现密钥会提醒你：删掉文件不等于没泄露，密码已经进了提交历史，必须换掉。
- 把意见写成一条评论，先给你看，你同意后才贴到 PR 上。
- 只贴意见，不批准、不打回、不合并。

**拆 Issue `/create-issues`**

- 读根 README 的负责人表，把每条任务派给对应的人。
- 一条 Issue 只做一件事，标题一句话，说明写清"要什么、做到什么算完成"。
- 先查有没有重复的 Issue，避免两个人做同一件事。
- 把清单给你看（标题、负责人、标签、重复情况），你确认后它才创建。
- 创建完把每条 Issue 的编号和链接给你。

**进度汇总 `/progress-report`**

- 拉出所有还没关闭的 PR 和 Issue，只看不改。
- 按人分组，模块从分支名或 Issue 标题里读。
- 标出卡住的：超过 3 天没更新的 PR、没人认领的 Issue、带 `blocked` 标签的。
- 给你一张表加一句总结。

**报错诊断 `/git-diagnose`**

- 先看当前状态，再对照团队常见报错表，给你中文原因和下一条命令。
- 表里没有的报错，它会说明判断依据；判断不了就直说，让你把完整报错和 `git status` 截图发给组长。
- 你在 main 上推送被拒时，它会告诉你别推 main，先把提交挪到自己的分支再提 PR。
- 只诊断，要执行命令会先问你。

前提：你的电脑装了 git 和 gh，并登录过一次（`gh auth login`）；你用的 agent 工具要能读取仓库里的 `.agents/skills/` 目录。

技能不会替你批准 PR、合并代码、决定需求。这些要人来。

### 例子

- 敲 `/start-feature`，再说"做订单模块的下单接口"：它确认没有没提交的改动，切回 main 拉最新，建好 `feat/order-下单接口`，告诉你可以开始改代码。
- 敲 `/commit-push`：它先看你在哪个分支、有没有把密钥文件带进去，再按格式写好提交说明并推送，最后告诉你结果。
- 敲 `/open-pr 12`：它把分支推上去，PR 说明里自动写 `Closes #12`，审查人选组长，然后给你链接。
- 敲 `/resolve-conflict`：README 冲突，它把"你改的那行"和"组长新加的那行"分别讲清楚，给三个选择，等你选完再提交推送。
- 敲 `/review-pr 12`：PR 里带了 `.env`，它写好"不符合：带进密钥文件，请删掉并换密码"的评论，先给你看，你同意后才贴上去。
- 敲 `/create-issues` 再把会议记录贴给它：它拆成几条任务、填好负责人、查重，清单给你确认后才创建。
- 敲 `/progress-report`：它列出谁的 PR 停了 3 天、哪个任务没人认领、哪个被标了 `blocked`，只看不改。
- 敲 `/git-diagnose` 再把报错贴给它：它说"远程有你没有的提交，先 pull 再 push"，并给出命令。
