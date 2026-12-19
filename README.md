# 今天干啥

每天一批大白话机会：**今天做啥、为什么现在能火、钱从哪来、做成啥样、要花多少多久**，每个点子有来源、有“值得做指数”，还有一段能直接复制给反重力的话。

- 线上（每天自动更新）：**https://falonmottermozu-beep.github.io/today-daily/**
- 本地（能「换一批」+ 行/不行反馈）：**http://127.0.0.1:8765/**
- 桌面快捷方式：**`D:\桌面\今天干啥.lnk`**（走 `pythonw.exe launch.pyw`：本地服务没起就先起，再打开网页）
- 页面是纯静态站点：直接双击 `site/index.html` 也能看；但**「换一批」要本地服务**，`file://` 下点只会提示用桌面快捷方式打开。

当前一期：**2026-12-19 · 主推「小站隐私体检」**（小工具，值得做指数 88），共 18 个点子 = 1 个主推 + 17 个其它。
按形式分：视频 3、小工具 3（含主推）、服务 3、小生意 3、资料包 3、玩法 3——六类每类至少 3 个点子。
今天抓了 15 个热榜源、180 条信号。

## 怎么用

1. 打开页面从上往下看：今天最推荐什么、为什么是现在、谁会掏钱、做成什么样、要多久。
2. 觉得能干，点深色区块里的「复制这段话，粘给反重力」；其它点子卡片上是「复制这段，粘给反重力」。
3. 打开反重力的对话框，粘贴、发送；公司做完你来验收、发布。
4. 想换方向：点顶部的 **「按形式逛」** 标签或「按形式挑 · 还有 N 个点子」里的 **分类 tab**（视频 / 小工具 / 服务 / 小生意 / 资料包 / 玩法），看这一类的多条构思。卡片里点「看怎么做 · 来源」能展开做法和出处。
5. 今天这批都不满意：点 **「都不满意？换一批」**。会重新翻热榜、重选，约半分钟，好后页面自动刷新并提示「换好了，今天给你换了一批新点子」。
6. 往期在右上角「往期」；地址栏 `?date=YYYY-MM-DD` 可直达某一天。
7. 每个点子都有独立页面（`site/ideas/`，页面上是「有独立页 · 可搜可转 ↗」），可以单独转发，也能被搜索引擎收录。
8. 每个主推 / 其它点子上都有 **「这个点子行吗？ 行 / 不行」**；本地服务会记到 `state/feedback.json`，生成下一批时会作为口语化偏好参考（同等条件下多给点过“行”的形式、避开点过“不行”的）。
9. 页脚「数据小报」→ 本机 `http://127.0.0.1:8765/analytics.html`：看今天被浏览、复制、点开独立页和投票的汇总（只在这台电脑的 8765 上有数据）。

## 每天自动更新（云端，电脑不开也跑）

- 仓库：`https://github.com/falonmottermozu-beep/today-daily`（公开）；线上：`https://falonmottermozu-beep.github.io/today-daily/`
- 工作流：`.github/workflows/daily.yml`
  - `schedule: cron: '30 23 * * *'` = **北京时间每天 07:30**；也可手动 `workflow_dispatch`（可填 `date`）。
  - 流程：装 Python 3.11 + `requests` → `python radar.py --date ...` → 提交并推送 `daily: {date}` → 上传 `site/` 产物 → 部署 GitHub Pages。
  - `Generate today's issue` 自动重试：最多 3 次，失败间隔 20 秒、40 秒；三次都不行才判失败并进入下一步的失败 issue。
  - `DEEPSEEK_API_KEY` 存在仓库 Actions secrets 里（用 GitHub public key + PyNaCl 加密写入）；页面/代码里不出现 key。
  - 任何一步失败：工作流会自动开一个 GitHub issue，标题 `⚠️ 今天干啥生成失败 · {date}`，正文带 run 链接。
  - 已实测：run 50483728883（首次生成）、50484594138（打分质量版生成）、50485551754、50486162728 与 50488657734（skip_generate 只部署）均 success。50488657734 上线了「小站隐私体检」18 件、六类各至少 3 个、18 个独立页和 B站关注入口；自动重试逻辑本身尚未在云端遇到真实失败；下一次定时：2026-12-20 07:30 Asia/Shanghai。
- 本地这边：`python serve.py` 起 8765；`python launch.pyw` 给桌面快捷方式用（没服务先拉起来，再开浏览器）。
- 说明：**云端每日自动覆盖网页 / 数据 / 独立页**；B站成片 + 草稿上传由本机计划任务 `TodayDailyVideoDraft` 每天 08:15 接着跑（见下面 B站一节）；GitHub Pages 是纯静态的，「换一批」和行/不行口味记忆只在本地 8765 或浏览器 localStorage 里生效。
- 导流入口：首页页脚和每个独立页底部都有 `B站关注 ↗`，指向 `https://space.bilibili.com/3747586290748226`；`make_video.py` 生成的 `upload.md`（简介 + 置顶评论）已经带上当天独立页链接、网站地址和 B站关注链接。

## 发布包

- `dist/today-daily-2026-12-19.zip`：最新 `site/` 的打包（95,998 字节 / 28 个文件；含 `index.html`、`styles.css`、`app.js`、`data.js`、`data.json`、`favicon.svg`、`analytics.html`、`idea.css`、`ideas/` 18 页、`sitemap.xml`、`robots.txt`）。解压上传任意静态托管即可。
- `preview-desktop.png`（线上首屏）、`preview-mobile.png`（手机首屏）、`preview-categories.png`（按形式逛）、`preview-idea-page.png`（独立页整页）、`preview-analytics.png`（本机数据小报）。

## 这一份怎么来的

- `sources.py`：**15 个公开热榜 / 趋势源**——Hacker News、HN Show、GitHub Trending、Product Hunt、B站热门、百度热榜、Google Trends US、V2EX 热门、少数派、IT之家、爱范儿、App Store 免费榜、知乎热榜、贴吧热议、什么值得买。今天抓了 **180 条信号，15 个源全部成功**。
- `radar.py`：DeepSeek（`deepseek-chat`）流水线：
  1. 从信号里初选候选（6 种形式各一份，视频必须真能拍）；
  2. **证据核对**：逐候选只留 0–2 条直接支撑的信号，顺手重写 `why_now`；实在没有信号的方向留空当灵感，主推必须有真实信号；
  3. **主编打分 / 去重**：`curate_candidates` 给每个候选 0–100 “值得做指数”和理由，同需求/同人群只留最好；某类留下的不足 3 个时，从同类候补按信号数补到 3 个（页面按形式每类至少 3 个点子）。模型失败时有按信号数粗排的兜底。
  4. 定 1 个主推，写大白话字段、为什么是现在、谁掏钱、对手情况 `competitors`、最快怎么验证 `validate`，再写一段口语 brief；主推外的每个候选由 `write_picks` 写一段能粘给反重力的话（picks，各带 `competition`、`validate`、`score`、`score_reason`）。
- 今天主推「小站隐私体检」的证据：HN15 Hacker News “Reject all” didn’t stop tracking on popular websites where the click worked（299 分、147 评论）。机会判断是 AI 对热榜信号的解读，商业数字（定价、市场规模）只是 AI 建议，不是市场调查；发布前请自己点开原帖看一眼。

### 「换一批」怎么做

- 当天已给用户看过的名字和信号编号记在 `state/shown-{date}.json`。
- 再点换一批时：提示词要求模型不重复已推名字、不换皮同一个方向、不用已用过的信号编号；初选后还会按名字 / 信号过滤出「全新候选」。
- 为了保证**六类每天都有**：全新候选不够时，用同类候选补位到每类 3 个；完全没有全新候选才整体回退。
- 注意：同一天反复点很多次，热榜里合适的点子是有限的，后面会越来越多复用当天早先的候选。
- 换一批在本地 8765 已验证（`POST /api/refresh`，约 30 秒后页面自动刷新）；云端 GitHub Pages 暂不能换一批。

## 质量字段和用户反馈

- 每条主推 / 其它点子：`score`（0–100 值得做指数）+ `score_reason`，页面显示“值得做指数 N”+ 理由；主推有 `competitors`（别人在做没）与 `validate`（最快怎么验证），其它点子有 `competition` 与 `validate`。
- 反馈：页面「这个点子行吗？行/不行」→ 本地 `POST /api/feedback` 写入 `state/feedback.json`（date/name/kind/vote/at），同时写浏览器 localStorage。`GET /api/feedback?date=YYYY-MM-DD` 可读。
- `radar.py` 里的 `_feedback_hint()` 会读最近 200 条投票，按形式统计 likes/dislikes，把“同等条件下多给点过行的形式、避开点过不行的”拼进候选和主编的提示词。
- 边界：在 GitHub Pages（纯静态）上投票只会存在你的浏览器 localStorage，不能回传服务器；只有本地 8765 的 `serve.py` 能落盘并影响下一次生成。

## 点子独立页 / 可被搜索

- `build_pages.py`：读 `site/data.json`，生成 `site/ideas/{date}-{no:02d}.html`（主推 01、picks 02 起），每页有独立 `<title>`、meta description、canonical、og 标签、schema.org Article JSON-LD、kind 徽章、值得做指数、各章节、证据链接、深色复制区、回本期链接。
- 同时生成 `site/sitemap.xml`（首页 + 每页）和 `site/robots.txt`（Sitemap 指向）。
- `radar.py` 的 `rebuild_site_data()` 写完结果后会自动调用 `build_idea_pages(data)`，本地生成与 GitHub Actions 云跑都会自动重建独立页。
- 页面入口：首屏主推的「这个点子有独立页 · 可搜可转 ↗」；每张其它点子卡的「有独立页 · 可搜可转 ↗」。

## 传播数据小报（本机）

- 首页会自动记动作并 `POST /api/events`：`view`（打开页面/切往期）、`copy`（复制主推或某个点子的口令，带 `item` 名字）、`idea_click`（点独立页链接）、`refresh`（换一批成功）、`vote`（行/不行，带 `vote`）。同时写一份浏览器 localStorage（最多 300 条）。
- `GET /api/analytics?date=YYYY-MM-DD` 汇总 `views / copies / ideaClicks / refreshes / votesUp / votesDown / byKindVotes / topItems`；`analytics.html`（noindex）显示 4 张卡、被复制/点开的点子排行、按形式投票。
- 事件写在本机 `state/events.json`（最多 5000 条，已在 `.gitignore`）；只有本地 8765 记录，GitHub Pages 纯静态没有 `/api`，线上打开小报只显示说明。
- B站数据：`python bili_stats.py` 用现有 `.bili-ai` 登录只读拉一次创作中心数据，写 `state/bili-stats.json`；小报的「B站那边怎么样？」区显示总粉丝 / 总播放 / 稿件数 / 获赞 + 每条已发布稿件的播放和「平均看到 %」+ 近一周播放 / 点赞 / 评论 / 分享 / 新增粉丝。`平均看到` 是 B站后台 `playanalysis.rate ÷ 100`，口径是平均播放进度，不是看完人数占比；平台数据是结算值、晚一天。

## B站日更视频（今天这条已升级）

- 成片：`video/2026-12-19/2026-12-19.mp4`（1920×1080，**93.2 秒，3.8 MB**，H.264 + AAC 30fps，口播 8 段；今天主推「小站隐私体检」）
- 画面：第 5 段有**产品流程示意动画**（浏览器窗口、自动输入网址、体检进度条、红黄绿三张报告卡依次出现，明确标注“示意动画 · 不是实拍录屏”）；其余页 **Ken Burns 缓慢推近** + **ASS 小句字幕已烧录**（底部深色描边，不压内容）+ **很轻的合成和弦背景音乐**（numpy 自合成，无版权素材，混在成片里）；另附 `2026-12-19.srt`（小句级时间轴）、`script.md`（口播稿）、`upload.md`（3 个标题候选 / 简介 / 标签 / 置顶评论 / 上传提示）。
- 封面上传用 `video/2026-12-19/cover.png`（1146×717），另有 `cover-16x9.png`（1920×1080）。
- 运行：`python make_video.py`（默认最新一期）或 `python make_video.py --date 2026-12-19`；`--tts-only` 只重做口播和文案。需要 `edge-tts` 联网、`playwright` + 系统 Chrome、`ffmpeg/ffprobe`、Pillow、numpy；音色 `zh-CN-YunxiNeural`、语速 `+8%`。
- 已用 ffprobe 核对：h264 1920×1080 30fps + aac，93.245898 秒，3,967,880 字节；音量 mean −27.6 dB / max −4.7 dB；抽查第 5 段 44.5 / 50.7 秒帧（frame_demo_final2.jpg / frame_demo_final.jpg）与示意帧 contact sheet（.cache/verify/demo_contact.jpg），流程动画、字幕正常、不挡内容。
- **草稿箱自动上传（本机）**：用 `@deluxebear/bilibilicli@0.1.0`（Node 版 Playwright 依赖已装到 `tools/bilibilicli/package/node_modules`）+ 本机 `bili-cli` 的登录 cookie，**今天这条（带流程示意动画的新版）已经上传到 B站草稿箱（未公开）**：draft id `4293696`、cid `44590304469`，标题「小站隐私体检：你的弹窗真拒绝追踪了吗？｜每天一个能落地的点子」，分区 科技 → 软件应用（tid 230），封面、8 个标签和 425 字简介都带上了。旧的无动画草稿 `4293598` 已删除。
- 每日自动化：Windows 计划任务 `TodayDailyVideoDraft` 每天 **08:15** 调 `pythonw.exe E:\DSH\opportunity-radar\run_video_draft.py`：`git pull --ff-only` 拉云端当天最新一期 → `make_video.py --date 今天` 出成片/封面/文案 → `bili_upload_draft.py` 把 `.bili-ai/credentials.json` 同步为 `~/.bilibilicli/profiles/default/auth.json` 后调用 `bilibilicli video draft` 存草稿 → `bili_stats.py --quiet` 刷新创作中心数据。`state/bili-uploads.json` 记录每天是否已上传（一天只传一次；`--force` 才重传）。日志：`logs/video-draft-task.log`。**只进草稿箱，不自动公开发布**；发布前请在 B站创作中心 → 稿件管理 → 草稿箱 过目后点发布。
- 手动补传：`python bili_upload_draft.py --date 2026-12-19`（或 `python run_video_draft.py` 手动跑整套）。电脑要开着 + 联网；若 B站登录 cookie 过期，需要重新登录 `bili-cli`，脚本会报上传失败。

## 手动命令

```powershell
cd E:\DSH\opportunity-radar
python serve.py              # 起本地服务（桌面快捷方式会自动起）
python radar.py              # 抓当天信号、出一份新的日报、更新网页数据 + 独立页
python radar.py --date 2026-12-19
python radar.py --rerender   # 不调模型，用 raw + llm 缓存重新渲染
python radar.py --digest-only # 只看抓到的信号
python build_pages.py        # 只重建点子独立页 + sitemap + robots
python bili_stats.py         # 拉 B站创作中心数据，更新小报里的 B站区
python make_video.py --date 2026-12-19   # 重做 B站视频
python run_video_draft.py    # 手动跑整套：拉取 → 出片 → 上传 B站草稿箱
python bili_upload_draft.py --date 2026-12-19   # 只把已有成片传草稿箱（已传过会跳过）
python tools/gh_client.py ... # 本地 GitHub 调用 helper（tools/ 不进 git）
```

- 需要 Python 3.11；`requirements.txt` 为 `requests>=2.31`；额外视频依赖按上面。
- 本地服务接口：`GET /api/health`、`GET /api/refresh/status`、`POST /api/refresh`（只接受 localhost，同一时间只跑一个，最长 600 秒）、`GET /api/feedback?date=...`、`POST /api/feedback`、`POST /api/events`（埋点）、`GET /api/analytics?date=...`（汇总，含 `bili` 字段）。服务日志 `logs/server-access.log`，每次换一批日志 `logs/refresh-*.log`。
- 每次生成会更新 `reports/{date}.md`、`reports/latest.md`、`state/issue-{date}.json`、`state/shown-{date}.json`、`state/history.json`、`site/data.js` / `site/data.json`，并自动重建 `site/ideas/`、`site/sitemap.xml`、`site/robots.txt`。
- 云端网页由 GitHub Actions 的 `daily.yml` 负责，每天北京时间 07:30 一次；本机视频草稿由 Windows 计划任务 `TodayDailyVideoDraft` 每天 08:15 接着跑。

## 目录

```
opportunity-radar/
├── radar.py                  # 抓取 → 候选 → 证据核对 → 主编打分去重 → 主推 + 各形式点子 → 网页数据 + 独立页
├── sources.py                # 15 个热榜源
├── build_pages.py            # 点子独立页 + sitemap.xml + robots.txt
├── serve.py                  # 本地静态服务 + /api/refresh + /api/feedback
├── launch.pyw                # 桌面快捷方式入口：没服务就起 serve.py，再开浏览器
├── make_video.py             # B站视频：动态画面 + TTS 口播 + ASS 烧录字幕 + 轻 BGM + 封面/文案
├── run_video_draft.py        # 本机每日任务：git pull → make_video → bili_upload_draft
├── bili_upload_draft.py      # 上传成片到 B站草稿箱（不公开；state/bili-uploads.json 记录）
├── bili_stats.py             # 只读拉 B站创作中心数据（粉丝/播放/平均看到），写 state/bili-stats.json
├── requirements.txt
├── .github/workflows/daily.yml  # 云端每日生成 + 提交 + Pages 部署 + 失败 issue
├── tools/                    # 本地辅助（Cf MCP / GitHub helper），不进 git
├── reports/{date}.md、latest.md
├── state/{raw,llm,issue,shown}-2026-12-19.json、history.json、feedback.json、events.json、bili-uploads.json、bili-stats.json
├── site/                     # 「今天干啥」线上静态站
│   ├── index.html、styles.css、app.js、data.js、data.json、favicon.svg
│   ├── analytics.html        # 本机传播数据小报（noindex）
│   ├── idea.css、ideas/2026-12-19-01..18.html
│   └── sitemap.xml、robots.txt
├── logs/                     # 生成 / 服务 / 换一批 / 视频 / 云端失败日志
├── video/2026-12-19/         # B站样片：mp4 / cover / srt / script / upload / slides / audio / parts
├── dist/today-daily-2026-12-19.zip
├── preview-desktop.png / preview-mobile.png / preview-categories.png / preview-idea-page.png
├── .cache/verify/            # 测试脚本、截图、日志（不进 git）
├── skill-nav/                # 旧版技能导航站，仅保留，不再是首页
└── README.md
```

## 验收记录（2026-12-19）

- 语法：`python -m py_compile radar.py serve.py launch.pyw build_pages.py make_video.py` 通过；bundled node `--check site/app.js` 通过。
- 界面：`test4.py` **34/34 passed**（分类 tab、默认视频、展开、复制到剪贴板、手机 390 无溢出等；最新本地数据 18 件、六类每类至少 3 个，主推独占分类提示分支不再触发）；`test5.py` **30/30 passed**（值得做指数、别人在做没、最快怎么验证、行/不行投票、reload 保留）；`test_seo.py` **22/22 passed**（18 个独立页、title 唯一、canonical、JSON-LD、sitemap 19 loc、robots、复制、手机）；`test_analytics.py` **33/33 passed**（首页 view/copy/idea_click/vote/refresh 埋点、analytics 汇总、小报渲染、手机、非法输入 400、file:// 不发 API；加 B站区后复跑仍 33/33）。
- B站数据小报：`python bili_stats.py` 实测写入 `state/bili-stats.json`：粉丝 2、稿件 4、总播放 51、累计获赞 9；4 条已发布稿件的「平均看到」29.6% / 26.2% / 42.9% / 42.8%；近一周（结算日 20261218）播放 0 / 点赞 7 / 评论 0 / 分享 0 / 新增粉丝 1；小报桌面 + 手机截图目检正常（`.cache/verify/analytics_bili_final.png`）。
- 更早阶段：`test2.py` 104/104、`test3.py` 47/47、`test_refresh.py` 真实点换一批 30.4 秒成功；分类改进后重跑 `test4` 多次均通过。
- 云端：run 50484594138（打分质量版生成）与 50488657734（只部署最新一轮）均 **success**；Pages `https://falonmottermozu-beep.github.io/today-daily/` HTTP 200，Playwright 打开 title 为「今天干啥 · 小站隐私体检 等 18 件 · 2026-12-19」，6 个分类 tab、footer 的「B站关注 ↗」、主推独立页链接都有；18 个独立页 200，sitemap 19 loc。失败重试 run 50484446947 的失败 issue 已由 GitHub Actions 自动创建（验证了失败提醒）。
- B站视频：`make_video.py --date 2026-12-19` 退出 0，8 段口播 9.29 + 7.46 + 12.17 + 11.78 + 16.51 + 9.86 + 12.46 + 13.70 秒，成片 93.245898 秒、3,967,880 字节；第 5 段流程示意动画帧生成、抽帧目检（小句字幕、缩放、封面、示意动画）正常；日志 `logs/make-video-20261219-demo.log`。
- B站草稿上传：`bilibilicli doctor` 确认账号 `吃Y-token的大肥鱼`（mid 3747586290748226）isLogin=true；`bilibilicli video draft` 返回 ok=true、草稿箱列表里已看到新版 draft id `4293696` / cid `44590304469`（标题、分区 230、8 个标签、封面 URL、425 字简介都在），旧草稿 4293598 已删除；上传返回里没有 draft id，id 是由 `listDrafts` 查到的。`buvid3` 在凭据里可能为空，`sync_auth()` 已改为空则跳过（只强制 SESSDATA、bili_jct）。`run_video_draft.py` 端到端跑通（拉取→出片→发现今天已传则跳过）；Windows 计划任务 `TodayDailyVideoDraft` 已注册并手动触发：LastTaskResult=0，NextRunTime 2026-12-20 08:15。
- 截图在 `.cache/verify/`：`md_desktop_top.png`、`md_desktop_full.png`、`md_desktop_picks.png`、`md_mobile_top.png`、`md_mobile_full.png`、`md_mobile_picks.png`、`cat_desktop_video.png`、`cat_desktop_pack.png`、`cat_desktop_tool.png`、`cat_mobile_video.png`、`cat_mobile_play.png`、`idea_desktop_top.png`、`idea_desktop_full.png`、`idea_mobile_top.png` 等。

## 已知边界

- 目前只有 1 期真实内容（2026-12-19）；往期功能之前用测试数据验证过，列表结构没变。
- 云端 GitHub Pages 是静态托管：它没有本地 `/api`，所以「换一批」和口味落盘只在本地 8765 有效；线上「换一批」会提示连不上，投票只存浏览器 localStorage。
- 传播数据（浏览 / 复制 / 独立页点击 / 投票 / 换一批）也只记在本地 8765 的 `state/events.json` 与 `state/feedback.json`；线上小报没有云端数据，要统计线上的访问得另外接统计服务或云函数（未做）。
- B站创作中心数据为平台结算值（`log_date` 晚一天），「平均看到」是平均播放进度，不是完播人数占比；只读本人账号，且需要手动跑 `python bili_stats.py` 刷新 `state/bili-stats.json` 后重启/已有 `serve.py` 直接读文件即可。
- 云端工作流只运行网页生成；B站成片与草稿上传靠本机计划任务（08:15，电脑要开着）。只上传草稿箱，不自动发布；cookie 过期时需要重新登录。
- 「换一批」当天反复点很多次后会复用当天已出过的候选（热榜里合适的点子有限）。
- 快捷方式点了会调 `pythonw.exe launch.pyw`；若 8765 已有别的进程占用、或 Python 环境变动，需要手动重启 `serve.py`。
- 旧技能导航站没有删，留在 `skill-nav/`；8765 首页已经是《今天干啥》。
- 机会判断和商业数字都是 AI 依据热榜的推断，没有逐条核实，发布前自己看原帖。
