# GitHub 协作开发说明书

这份文档适合这样一种团队：一个仓库，每人负责一个模块。它假设你已经在自己的电脑上 clone、commit、push 过，但对分支和 PR 还不熟。

下面从规矩讲到具体操作，再讲到出问题怎么查。第一次上手建议按顺序读一遍，之后日常工作回看第五到第八节就够了。

## 一、五条规矩

1. `main` 是唯一的正式版本，谁都不要往上直接改代码、直接推送。
2. 你的代码只放 `modules/<你的模块名>/`，别人的模块目录不要动。
3. 干活在自己的分支上，做完提 PR（Pull Request）合进 `main`。
4. 开工先同步（pull），收工先提交（commit + push）。
5. 小步合并：一个功能能跑通就提 PR，不要攒着整个模块到最后一次性合。

## 二、仓库结构

```
仓库/
├─ README.md          项目说明：做什么、怎么跑起来、模块负责人表
├─ .gitignore         不上传的文件（依赖包、密钥、临时文件）
├─ docs/              共享文档：需求、接口约定
├─ shared/            共享资源：公共代码、工具、素材
└─ modules/
   ├─ user/           用户模块
   │  └─ README.md    负责人、功能、怎么运行、对外接口
   ├─ order/          订单模块
   └─ ...
```

模块负责人表写在根目录的 README.md 里，格式如下：

| 模块 | 目录 | 负责人 |
|---|---|---|
| 用户 | `modules/user/` | 张三 |
| 订单 | `modules/order/` | 李四 |

- 自己的东西放自己的模块目录，公共的东西放 `shared/` 或 `docs/`。
- 要调用别人的模块，先在 `docs/` 里把接口约定写清楚，再各自开发。约定没写就先动手，最后两边对不上，返工的是两个人。

## 三、第一次上手（只做一次）

1. 让管理员把你加为协作者。入口在仓库 Settings → 左侧 Collaborators（新界面叫 Collaborators & teams）→ Add people，角色选 Write。加完你的邮箱会收到一封邀请邮件，点里面的接受按钮。
2. 装好 Git，在终端按顺序执行：

```bash
git clone <仓库地址>
cd <仓库名>
git config --global user.name "你的名字"
git config --global user.email "你的 GitHub 邮箱"
```

邮箱要填 GitHub 账号绑定的那个。填错了，提交记录不会算到你头上。

## 四、分支是什么

`main` 是大家共用的稳定版本。分支是从 `main` 复制出来的一条独立线：你在自己的分支上改代码，不影响别人；改好之后再合回 `main`。

```
main      ──●──────●───────────●──
            \                   /
你的分支      ●──●──●──●──●───
```

分支命名沿用 `feat/<模块名>-<做了什么>` 的形式，例如 `feat/order-create-api`、`fix/user-login-error`。前缀按事情的性质选：新功能用 `feat`，修 bug 用 `fix`，只改文档用 `docs`。

## 五、开始一个新功能

```bash
git switch main                        # 回到 main
git pull origin main                   # 拿最新代码
git switch -c feat/<模块名>-<做了什么>   # 建分支并切过去
```

先 `pull` 再建分支，是为了让你的分支从最新的 `main` 出发。从旧的 `main` 建分支，别人已经修好的问题会被你重新带回来，合并时又得再解决一次。

之后的改动都在这条分支上做。

## 六、每天的循环

```bash
git pull origin main       # 开工：把 main 的新内容合进你的分支
# ……改代码……
git add .
git commit -m "feat(order): 新增下单接口"
git push                   # 第一次推送用：git push -u origin <分支名>
```

- 提交说明的格式是 `类型(模块): 做了什么`。类型只用 `feat`（新功能）、`fix`（修 bug）、`docs`（文档）三种。这个格式以后要用来查改动来源，别随手写。
- `-u` 的作用是把本地分支和远端分支关联起来，关联过之后直接 `git push` 就行。
- pull 之前先 commit。否则可能报错 `Your local changes to the following files would be overwritten by merge`，提示你的改动会被覆盖。

## 七、做完一个功能：提 PR 合进 main

1. 推送后打开仓库页面，顶部会出现 **Compare & pull request**，点它。没看到就点 **Pull requests** → **New pull request**，再选你的分支。
2. 确认方向：`base: main` ← `compare: 你的分支`。方向反了，就是把 `main` 合进了你的分支。
3. 标题写做了什么。说明里写三件事：改了什么、怎么验证的、关联的 Issue。Issue 写成 `Closes #12`，合并后会自动关闭。
4. 右侧 **Reviewers** 选要看的人（组长或队友），点 **Create pull request**。
5. 审查通过后，由组长点 **Merge pull request** → **Confirm merge**。
6. 合并后在 PR 页面底部点 **Delete branch** 删掉远程分支，本地也清理：

```bash
git switch main
git pull origin main
git branch -d <分支名>
```

按钮名以英文界面为准，中文界面是同样的意思。管理员可以在 Settings → General → Pull Requests 里打开 Automatically delete head branches，合并后自动删掉远程分支，这一步就能省掉。

## 八、出现冲突怎么办

两个人改了同一个文件的同一处，Git 不知道留谁的，就会在文件里插上标记：

```
<<<<<<< HEAD
版本：B          ← 你分支上的内容
=======
版本：A          ← main 上的内容
>>>>>>> a1b2c3d
```

`<<<<<<<` 到 `=======` 之间是你这边的，`=======` 到 `>>>>>>>` 之间是 `main` 上的，`a1b2c3d` 是那次提交的编号。

解决步骤：

```bash
git pull origin main        # 提示 CONFLICT
# 打开冲突文件：删掉 <<<<<<<、=======、>>>>>>> 三行标记，
# 留下最终想要的内容，保存
git add <冲突文件>
git commit -m "merge main"
git push
```

推送后 PR 页面会自动更新，冲突提示消失，这时就能合并了。

- 用 VS Code 打开冲突文件会快很多，文件里会出现 Accept Current Change（保留你这边的）、Accept Incoming Change（保留 main 那边的）、Accept Both（两边都留）三个按钮。点完记得通读一遍，机器选的不一定是你想要的结果。
- 冲突基本只会出现在公共文件（README、`shared/`、`docs/`）。要改公共文件，先在群里说一声。

## 九、共享资源放哪

- 公共代码、工具、素材 → `shared/`
- 需求、接口约定、说明 → `docs/`
- 不要放进个人模块目录，也不要用微信、网盘传文件。仓库里才有版本记录，出了问题能查。
- 大文件（视频、压缩包、设计源文件）不提交，把链接写进 `docs/`。二进制文件进了仓库，以后每个人 clone 都要跟着下载。

## 十、任务管理（Issues / Projects）

- 任务和 bug 都开 Issue。标题一句话，说明写清要什么、现在是什么现象。
- 自己在 Issue 右侧 **Assignees** 认领，别人一看就知道这件事有人在做。
- PR 说明里写 `Closes #编号`，合并后 Issue 自动关闭。
- Projects 看板分 Todo / Doing / Done 三列，把 Issue 拖进去，整体进度一眼就能看出来。

## 十一、常见问题

| 现象 | 原因 | 怎么办 |
|---|---|---|
| `! [rejected] ... (fetch first)` 或 `(non-fast-forward)` | 远程分支上有你没有的提交 | 在自己的分支上先 `git pull origin main`，再 `git push`。如果你在 `main` 上，不要直接推 `main`，先把提交挪到分支再提 PR |
| `Your local changes ... would be overwritten by merge` | 有没提交的修改 | 先 `git commit`，再 `git pull` |
| `Please tell me who you are` | 没配身份 | 按第三节配置 |
| PR 页面提示有冲突 | 别人先合了同一处改动 | 按第八节解决 |
| 改乱了想撤销（还没 commit） | | `git restore <文件>` |
| 黄色警告 `LF will be replaced by CRLF` | Windows 换行符转换 | 正常，不用管 |

## 十二、绝对不要做

- 不在 `main` 上直接改代码、直接 push。
- 不改别人的模块目录。
- 不用 `git push -f`。强制推送拿你本地的历史覆盖远端，别人已经合进去的提交会被抹掉。
- 不提交密码、密钥、`.env`、依赖包目录。

## 十三、命令速查

| 目的 | 命令 |
|---|---|
| 拿最新 main | `git pull origin main` |
| 建分支并切过去 | `git switch -c <分支名>` |
| 切换分支 | `git switch <分支名>` |
| 看当前状态 | `git status` |
| 看改了什么 | `git diff` |
| 提交 | `git add .` 再 `git commit -m "说明"` |
| 推送 | `git push`（首次 `git push -u origin <分支名>`） |
| 撤销未提交的修改 | `git restore <文件>` |
| 删除本地分支 | `git branch -d <分支名>` |

以上命令在 Windows PowerShell 和 Git Bash 里写法相同。如果你装的 Git 低于 2.23，把 `git switch` 换成 `git checkout`，其余参数不变：`git switch -c <分支名>` 写成 `git checkout -b <分支名>`，`git switch <分支名>` 写成 `git checkout <分支名>`。

## 十四、让 agent 代劳（技能）

仓库的 `.agents/skills/` 里放了 8 个技能。它是纯文本说明，不绑定某一个 agent 工具，只要组员用的工具能读到这个目录就能用。

命令就是 `/` 加技能名，后面可以带参数，例如 `/open-pr 12`。

技能只认命令。组员必须敲 `/技能名` 才会触发，只用平常的话描述需求，agent 不会自动套用这些技能，所以该敲还是得敲。

如果组员用的工具读不到 `.agents/skills/`，让他直接发一句"按 `.agents/skills/<技能名>/SKILL.md` 执行"，效果一样。

| 技能 | 敲什么命令 | 不做 |
|---|---|---|
| 开工 | `/start-feature` | 不在 main 上改 |
| 提交推送 | `/commit-push` | 不推 main、不强制推送、不提交密钥和依赖目录 |
| 提 PR | `/open-pr` | 不批准、不合并 |
| 解决冲突 | `/resolve-conflict` | 不替你选 |
| PR 初审 | `/review-pr` | 不批准、不打回 |
| 拆 Issue | `/create-issues` | 没确认不创建 |
| 进度汇总 | `/progress-report` | 不改动任何东西 |
| 报错诊断 | `/git-diagnose` | 只诊断，不乱执行 |

### 每个技能具体做什么

**开工 `/start-feature`**

- 先看工作区有没有没提交的改动。有就停下来问组员：先提交，还是先放着。带着改动切分支，改动会跟到新分支上，之后就分不清属于哪个功能。
- 切回 `main` 并执行 `git pull origin main`，从最新的 `main` 建分支。从旧的 `main` 建分支，会把别人已经修好的问题再带一遍。
- 按 `feat/<模块名>-<做了什么>` 生成分支名，修 bug 用 `fix/`、改文档用 `docs/`，例如 `feat/order-下单接口`。
- 同名分支已存在时，问组员是继续用旧的，还是换个名字。
- 最后告诉组员分支名和它基于哪个提交，组员就可以开始改代码了。

**提交推送 `/commit-push`**

- 确认当前分支不是 `main`。如果在 `main` 上就停下，让组员先建分支。
- 读一遍真实改动（`git status`、`git diff`）再写提交说明，不凭记忆写。格式是 `类型(模块): 做了什么`，类型只用 `feat`、`fix`、`docs`。
- 检查待提交清单里有没有 `.env`、密钥文件（`*.pem`、`*.key`、`id_rsa`）、依赖目录（`node_modules` 等），发现就停下来告诉组员。
- 分支第一次推送用 `git push -u origin <分支名>`，之后用 `git push`。
- 推送失败时给出原始报错和下一条命令，不自己改历史、不强推。
- 最后告诉组员分支名、提交说明和推送结果。

**提 PR `/open-pr`**

- 确认不在 `main` 上、没有未提交改动；有未提交改动就先走 `/commit-push`。
- 读这条分支相对 `main` 的真实改动（`git log main..HEAD`、`git diff main...HEAD`），标题和说明按真实 diff 写，不凭印象。
- 分支还没推送就先执行 `git push -u origin <分支名>`。
- 标题一句话；说明写三件事：改了什么、怎么验证的、关联的 Issue（`Closes #编号`）。组员没给验证方式时，它从改动里推断并标"未验证"，不编。
- 审查人固定填组长，账号从根 README 的模块负责人表里读，读不到就问组员。
- 把 PR 链接、base 和 head 分支、审查人告诉组员，并说明"等组长合并"。
- 组员说"合并完了"时做本地清理：`git switch main`、`git pull origin main`、`git branch -d <分支名>`。

**解决冲突 `/resolve-conflict`**

- 先确认除冲突文件外没有别的未提交改动，避免提交时混进去。
- 执行 `git pull origin main`，列出所有 `UU` 冲突文件。一次 pull 可能产生多个，不要漏。
- 逐处把两边的改动讲给组员听，给三个选项：保留你的、保留 `main` 的、两边合并成新的内容。选哪个是业务决定，它不替组员选。
- 删掉 `<<<<<<<`、`=======`、`>>>>>>>` 三行标记后 `git add <冲突文件>`，全部处理完再 `git commit -m "merge main"`、`git push`，PR 页面自动更新。
- 组员想放弃时，用 `git merge --abort` 回到 pull 之前的状态。

**PR 初审 `/review-pr`**

- 读 PR 的作者、分支和改动文件列表，再读根 README 的模块负责人表，确认作者负责哪个模块目录。
- 读实际 diff，按清单逐项检查：改动是否只在作者自己的模块目录里；有没有改 `shared/`、`docs/`、根 README（改了要提醒先在群里说）；有没有带进 `.env`、密钥、依赖目录；提交说明是否符合格式；有没有明显错误。
- 发现密钥时会提醒：删掉文件不等于没泄露，凭据已经进了提交历史，必须轮换；历史清理由组长处理，不要自己 `git push -f`。
- 把结论写成一条结构化评论，先说符合还是不符合，再逐条列问题并给出文件位置。先给组员过目，确认后才贴到 PR 上。
- 只用 `gh pr review --comment`，不批准、不打回、不合并。

**拆 Issue `/create-issues`**

- 读根 README 的模块负责人表，拿到"模块 → 负责人"的对应关系。
- 一条 Issue 只做一件事，标题一句话，说明写清"要什么、做到什么算完成"。
- 逐条查重（`gh issue list --state open --search "<关键词>"`），避免两个人做同一件事。
- 把清单给组员确认，包括标题、负责人、标签、是否重复，得到确认后才创建。
- 创建后返回每条 Issue 的编号和链接。README 里查不到负责人时标"待定"，不填 Assignee，并提醒补 README。

**进度汇总 `/progress-report`**

- 拉出未关闭的 PR 和 Issue（`gh pr list`、`gh issue list`），只看不改。
- 按人分组：PR 按作者，Issue 按 Assignee；模块从分支名或 Issue 标题里读。
- 标出三类卡住的：超过 3 天没更新的 PR、没有任何 Assignee 的 Issue、带 `blocked` 标签的。
- 输出一张分组表，再加一句总结，不改动任何 Issue 或 PR。

**报错诊断 `/git-diagnose`**

- 先读当前状态（`git status`、当前分支）。同一句报错在不同状态下原因不一样，不先看状态容易诊断错。
- 对照团队常见报错表给出中文原因和下一条命令，覆盖推送被拒、有未提交改动、没带 `-u`、没配身份、有冲突、不在仓库目录、没有提交可推送、换行符警告、网络不通这几种情况。
- 表里没有的报错会说明判断依据；判断不了就直说，让组员把完整报错和 `git status` 一起交给组长，不编原因。
- 组员在 `main` 上推被拒时，它会说明别推 `main`：先把提交挪到分支再提 PR。
- 只诊断。要执行命令时先问组员同不同意。

前提：每台机器装好 git 和 gh，各自执行一次 `gh auth login`。

技能不会做的事：批准 PR、合并进 main、决定需求、强制推送。这些仍然由人来做。

把组长的 GitHub 账号写进根 README 的模块负责人表，提 PR 技能就会自动填好审查人。

### 例子

- 组员敲 `/start-feature`，再说"做订单模块的下单接口"：agent 确认工作区干净，切回 `main` 拉最新，建好 `feat/order-下单接口`，告诉组员可以开始改代码。
- 组员敲 `/commit-push`：agent 确认不在 `main` 上、没带进密钥文件，把提交说明写成 `feat(order): 新增下单接口`，首次推送带 `-u`，然后把结果告诉组员。
- 组员敲 `/open-pr 12`：agent 推送分支，PR 说明里带上 `Closes #12`，审查人选组长，返回 PR 链接，并说明要等组长合并。
- 组员敲 `/resolve-conflict`：README 冲突，agent 把"组员加的那行"和"组长新增的那行"分别讲清楚，给三个选项，等组员选完再提交推送。
- 组员敲 `/review-pr 12`：PR 里带了 `.env`，agent 写好"不符合：带进密钥文件，请删掉并轮换凭据"的评论，先给组员看，点头后才贴上去。
- 组员敲 `/create-issues` 并粘贴会议记录：agent 拆成几条 Issue、填好负责人、查重，清单给组员确认后才创建。
- 组长敲 `/progress-report`：agent 列出谁的 PR 停了 3 天、哪个 Issue 没人认领、哪个带 `blocked`，只看不改。
- 组员敲 `/git-diagnose` 并贴上报错 `! [rejected] main -> main (fetch first)`：agent 说明"远程有你没有的提交，而且你在 `main` 上，别推 `main`，先把提交挪到分支再提 PR"，并给出命令。
