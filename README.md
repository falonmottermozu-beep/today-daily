# 今天干啥

每天一批大白话机会：**今天做啥、为什么现在能火、钱从哪来、做成啥样、要花多少多久**，还有一段能直接复制给反重力的话。

- 本地地址：**http://127.0.0.1:8765/**
- 桌面快捷方式：**`D:\桌面\今天干啥.lnk`**（走 `pythonw.exe launch.pyw`：本地服务没起就先起，再打开网页）
- 页面是纯静态站点：直接双击 `site/index.html` 也能看；但**「换一批」要本地服务**，`file://` 下点只会提示用桌面快捷方式打开。

当前一期：**2026-12-19 · 主推「考研英语二估分器」**，共 18 个点子 = 1 个主推 + 17 个其它。
按形式分：视频 4、小工具 1（今天的主推也属于小工具，在上方）、服务 3、小生意 3、资料包 3、玩法 3。

## 怎么用

1. 打开页面从上往下看：今天最推荐什么、为什么是现在、谁会掏钱、做成什么样、要多久。
2. 觉得能干，点深色区块里的「复制这段话，粘给反重力」；其它点子卡片上是「复制这段，粘给反重力」。
3. 打开反重力的对话框，粘贴、发送；公司做完你来验收、发布。
4. 想换方向：点顶部的 **「按形式逛」** 标签或「还有 N 个点子」里的 **分类 tab**（视频 / 小工具 / 服务 / 小生意 / 资料包 / 玩法），看这一类的多条构思。卡片里点「看怎么做 · 来源」能展开做法和出处。
5. 今天这批都不满意：点 **「都不满意？换一批」**。会重新翻热榜、重选，约半分钟，好后页面自动刷新并提示「换好了，今天给你换了一批新点子」。
6. 往期在右上角「往期」；地址栏 `?date=YYYY-MM-DD` 可直达某一天。

## 发布

`dist/today-daily-2026-12-19.zip` 里是 `site/` 的 6 个文件：`index.html`、`styles.css`、`app.js`、`data.js`、`data.json`、`favicon.svg`。解压上传到任意静态托管即可，目前**没有部署到公网**。

> 注意：纯静态托管没有本地服务，「换一批」按钮不能用（其余浏览、分类、复制都能用）。

预览图：`preview-desktop.png`（首屏）、`preview-mobile.png`（手机首屏）、`preview-categories.png`（按形式逛）。

## 这一份怎么来的

- `sources.py`：**15 个公开热榜 / 趋势源**——Hacker News、HN Show、GitHub Trending、Product Hunt、B站热门、百度热榜、Google Trends US、V2EX 热门、少数派、IT之家、爱范儿、App Store 免费榜、知乎热榜、贴吧热议、什么值得买。今天抓了 **180 条信号，15 个源全部成功**。
- `radar.py`：DeepSeek（`deepseek-chat`）三步：
  1. 从信号里初选 **24 个候选：6 种形式各 4 个**（视频必须真能拍）；
  2. **证据核对**：逐候选只留 0–2 条直接支撑的信号，顺手重写 `why_now`；实在没有信号的方向留空当灵感，主推必须有真实信号；
  3. 定 1 个主推，写大白话字段和一段口语 brief；再给主推外的所有候选各写一段能粘给反重力的话（`picks`）。
- 今天的主推「考研英语二估分器」的证据是 **ZH10 · 知乎热榜** 与 **BD11 · 百度热榜** 的考研英语相关话题。机会判断是 AI 对热榜信号的解读，商业数字（例如 39–69 元定价）只是 AI 的建议，不是市场调查数据。

### 「换一批」怎么做

- 当天已给用户看过的名字和信号编号记在 `state/shown-{date}.json`。
- 再点换一批时：提示词要求模型不重复已推名字、不换皮同一个方向、不用已用过的信号编号；初选后还会按名字 / 信号再过滤出「全新候选」。
- 为了保证**六类每天都有**：全新候选不够每类 3 个时，用同一类里初选剩下的补位；一个全新候选都没有才整体回退。
- 实测（日志 `logs/generate-cat2-20261219-1910.log`）：11 个全新 + 7 个同形式补位，六类齐全，共 18 个点子，覆盖 34→52 个 shown 名字。
- 注意：同一天反复点很多次，热榜里合适的点子是有限的，后面会越来越多复用当天早先的候选。

## B站日更视频（已出今天这一条样片）

- 成片：`video/2026-12-19/2026-12-19.mp4`（1920×1080，97.5 秒，3.0 MB，H.264 + AAC，口播 8 段）
- 封面上传用 `video/2026-12-19/cover.png`（1146×717），另有 `cover-16x9.png`（1920×1080）
- 字幕 `video/2026-12-19/2026-12-19.srt`；口播稿 `script.md`；B站标题 / 简介 / 标签见 `upload.md`
- 每天按今天的主推重新生成：`python make_video.py`（默认最新一期）或 `python make_video.py --date 2026-12-19`；`--tts-only` 只重做口播和文案。
- 需要 `edge-tts` 联网、`playwright` + 系统 Chrome、`ffmpeg/ffprobe`、Pillow；脚本在 `make_video.py`，音色 `zh-CN-YunxiNeural`、语速 `+8%`、30fps、8 页画面。
- 成片已用 ffprobe 检查（h264 1920×1080 / aac / 97.52s / 3.0MB）并抽帧目检；音量 mean -27.9dB、max -5.6dB。没有配背景音乐。
- 没有自动上传 B站；登录、封面和投稿由用户自己来。

## 每天怎么出下一份（目前只有手动 / 网页换一批）

```powershell
cd E:\DSH\opportunity-radar
python serve.py              # 起本地服务（桌面快捷方式会自动起）
python radar.py              # 抓当天信号、出一份新的日报、更新 site/data.js
python radar.py --date 2026-12-19
python radar.py --rerender   # 不调模型，用 raw + llm 缓存重新渲染
python radar.py --digest-only # 只看抓到的信号
```

- 需要 Python 3.11、`requests`；`DEEPSEEK_API_KEY` 从环境变量或 Windows 用户环境变量里读（脚本不会打印 Key）。
- 本地服务接口：`GET /api/health`、`GET /api/refresh/status`、`POST /api/refresh`（只接受 localhost 来源，同一时间只跑一个，最长 600 秒）。服务日志在 `logs/server-access.log`，每次换一批日志在 `logs/refresh-*.log`。
- 每次生成会更新 `reports/{date}.md`、`reports/latest.md`、`state/issue-{date}.json`、`state/shown-{date}.json`、`state/history.json`，并重建 `site/data.js` / `site/data.json`。
- **目前没有创建任何计划任务 / 自启动**。不会自己到点跑；要每天早上自动更新，等用户点头再加。

## 目录

```
opportunity-radar/
├── radar.py                  # 抓取 → 24 候选 → 证据核对 → 主推 + 各形式点子 → 报告 / 网页数据
├── sources.py                # 15 个热榜源
├── serve.py                  # 本地静态服务 + /api/refresh（调用 radar.py）
├── launch.pyw                # 桌面快捷方式入口：没服务就起 serve.py，再开浏览器
├── make_video.py             # 把当天主推做成 B站口播视频（画面 + TTS + 字幕 + 封面）
├── reports/
│   ├── 2026-12-19.md         # 今天的《今天干啥》文字版
│   └── latest.md
├── state/
│   ├── raw-2026-12-19.json   # 今天抓到的原始信号
│   ├── llm-2026-12-19.json   # 候选 + 核对后的终稿
│   ├── issue-2026-12-19.json # 网页用的结构化日报（main + picks）
│   ├── shown-2026-12-19.json # 今天已展示的名字 / 信号编号（换一批去重用）
│   └── history.json          # 每天的 主推 + 其它点子，避免以后重复推
├── site/                     # 「今天干啥」网站
│   ├── index.html            # 页面骨架
│   ├── styles.css            # 暖纸底编辑日报风 + 分类 tab / 点子卡 / 换一批
│   ├── app.js                # 渲染、分类切换、往期切换、复制、换一批
│   ├── data.js / data.json   # 自动生成的所有期数据
│   └── favicon.svg
├── logs/                     # 生成 / 服务 / 换一批日志
├── video/2026-12-19/         # B站样片：2026-12-19.mp4 / cover.png / cover-16x9.png / srt / script / upload / slides / audio
├── dist/today-daily-2026-12-19.zip  # 静态发布包
├── preview-desktop.png / preview-mobile.png / preview-categories.png
├── .cache/verify/            # 测试脚本、截图、日志（不是页面依赖）
├── skill-nav/                # 旧版技能导航站，仅保留，不再是首页、没有链接入口
└── README.md
```

## 验收记录（2026-12-19）

- `python -m py_compile radar.py serve.py launch.pyw` 通过；bundled node `--check site/app.js` 通过。
- Playwright + 系统 Chrome headless：分类版 `test4.py` **34/34 passed, 0 failed**（最新 18 件数据，日志 `.cache/verify/test4.log`）：
  - 6 个形式 tab 都有内容；默认视频 4 个；逐个 tab 点开数量与小结正确；所有 tab 合起来 17 个无重复无漏；
  - 展开详情、卡片 brief 正确、复制到剪贴板 + 按钮/toast 反馈；hero 形式条跳到小工具并提示主推同类；
  - 手机 390×844 无横向溢出、6 个 tab 都在视口内、切到玩法 3 个；桌面 / 手机无 console error、无 page error、无 4xx/5xx 请求。
- 之前的阶段检查：`test2.py` 104/104（首版《今天干啥》）、`test3.py` 47/47（多机会 + 换一批第一版）、`test_refresh.py` 真实点击换一批 30.4 秒后自动刷新且名称/信号零重叠（分类改版前）。
- 分类改版后换一批后端实测：`logs/generate-cat2-20261219-1910.log` 完成，exit 0，180 条信号 / 15 源，11 个全新 + 7 个同形式补位，六类齐全；之后重拍截图并重跑 test4。
- B站视频：`make_video.py --date 2026-12-19` 退出 0，8 段口播时长 9.19 + 6.74 + 13.01 + 11.98 + 18.96 + 9.55 + 12.70 + 15.41 秒，成片 97.52 秒；ffprobe 检查 h264/aac/1920×1080/30fps；抽 6 帧和 8 页画面目检无溢出；`logs/make-video-20261219-1925.log`。
- 截图在 `.cache/verify/`：`md_desktop_top.png`、`md_desktop_full.png`、`md_desktop_picks.png`、`md_mobile_top.png`、`md_mobile_full.png`、`md_mobile_picks.png`、`cat_desktop_video.png`、`cat_desktop_pack.png`、`cat_desktop_tool.png`、`cat_mobile_video.png`、`cat_mobile_play.png`。

## 已知边界

- 目前只有 1 期真实内容（2026-12-19）；往期功能之前用测试数据验证过，列表结构没变。
- 「换一批」当天反复点多次后会复用当天已出过的候选（热榜里合适的点子有限）。
- 快捷方式点了会调 `pythonw.exe launch.pyw`；若 8765 已有别的进程占用、或 Python 环境变动，需要手动重启 `serve.py`。
- 纯静态托管没有本地服务，「换一批」按钮会提示连不上；静态包只保证浏览 / 分类 / 复制。
- 旧技能导航站没有删，留在 `skill-nav/`；8765 首页已经是《今天干啥》。
