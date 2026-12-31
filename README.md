<div align="center">
  <img src="desktop/assets/icon.png" alt="Nexstep App Icon" width="116" height="116" />
  <h1>Nexstep（下一站）· 本地优先的开源 AI 求职桌面助手</h1>
  <p>
    <strong>100% 本地隐私 · 确定性反幻觉 · 一岗一页 A4 定制简历 · 免配 API Key 也能直接使用</strong>
  </p>
  <p>
    <a href="https://link01li.github.io/Nexstep/"><img src="https://img.shields.io/badge/Website-在线展示官网与视频-7c3aed?style=for-the-badge" alt="Official Showcase Website" /></a>
    <a href="https://github.com/LINK01LI/Nexstep/releases/download/v1.6.0/Nexstep-Setup-1.6.0.exe"><img src="https://img.shields.io/badge/Download-Windows%20.exe-2563eb?style=for-the-badge&logo=windows" alt="Download Windows Installer" /></a>
    <a href="https://github.com/LINK01LI/Nexstep/releases/download/v1.6.0/Nexstep_1.6.0_amd64.deb"><img src="https://img.shields.io/badge/Download-Ubuntu%20.deb-E95420?style=for-the-badge&logo=ubuntu" alt="Download Ubuntu deb" /></a>
    <a href="https://github.com/LINK01LI/Nexstep/releases/tag/v1.6.0-assets"><img src="https://img.shields.io/badge/Extension-Edge%20%2F%20Chrome%20ZIP-0f766e?style=for-the-badge" alt="Download Edge Companion Extension" /></a>
    <a href="https://github.com/LINK01LI/Nexstep/issues"><img src="https://img.shields.io/badge/Feedback-功能许愿池-f59e0b?style=for-the-badge" alt="Feature Requests & Issues" /></a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/Version-v1.6.0-121317?style=flat-square" alt="Version v1.6.0" />
    <img src="https://img.shields.io/badge/Desktop-Electron%20%2B%20FastAPI-2e1065?style=flat-square" alt="Electron + FastAPI" />
    <img src="https://img.shields.io/badge/Zero%20Key-采岗%2F初筛%2F排版全免费-059669?style=flat-square" alt="Zero Key Ready" />
    <img src="https://img.shields.io/badge/E2EE-AES--256--GCM-0f766e?style=flat-square" alt="AES-256-GCM" />
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red?style=flat-square" alt="License MITNC-1.0" /></a>
  </p>
  <p>
    <strong>简体中文</strong> | <a href="README.en.md">English</a>
  </p>
  <br />
  <img src="assets/nexstep_demo.gif" alt="Nexstep 实机演示：多源采岗、单页 A4 所见即所得简历定制与投递管线" width="840" />
  <p><sub>▲ 实机演示（2× 加速）：免 Python 环境向导安装即用 · 所见即所得单页 A4 简历导出 · 如果对你有帮助，欢迎右上角点一个 ⭐ Star 支持！</sub></p>
</div>

---

> **为什么做 Nexstep？**
> 市面上的 AI 求职/简历工具大多按次收费、要求把个人简历上传到云端，还经常替你“编造”不存在的经历和数字。
> **Nexstep** 是一款完全开源、**Local-First（本地优先）** 的 Windows 独立桌面应用，把「**多源采岗 → 本地规则初筛 → 一岗一页 A4 定制简历 → 人工审阅与垃圾箱 → 投递日历 & 邮箱直投 → Edge 伴侣扩展**」整合进一个软件里：
 > - **免配 API Key 也能用 70% 核心功能**：多渠道采岗、本地初筛打分、5 套单页 A4 简历实时排版导出、投递日历、HR 邮箱直投均 **0 Token / 0 Key**；
 > - **30 秒配置 AI**：内置阶跃星辰 StepFun 新用户体验额度指引（以官方当前活动为准），也支持「复制提示词去豆包/Kimi 网页版」；
> - **确定性反幻觉 + 100% 本地隐私**：强制校验 AI 输出绝不编造数字/证书/经历，简历档案、API 密钥与 SQLite 数据库全部留在自己电脑，零埋点。

## 目录

- [核心特性](#核心特性)
- [界面与功能一览](#界面与功能一览)
- [快速开始（零环境 Windows 安装向导）](#快速开始零环境-windows-安装向导)
- [详尽使用指南](#详尽使用指南)
- [Cloudflare Worker 零知识手机审阅配置](#cloudflare-worker-零知识手机审阅配置)
- [常用命令行工具（CLI）](#常用命令行工具cli)
- [目录结构与隐私隔离说明](#目录结构与隐私隔离说明)

---

## 核心特性

1. **六大独立空间工作区（星轨中枢入口 + 双主题自适应）**
   - **星轨中枢入口（Hub）**：启动即呈现六大核心模块与中央实时态势仪，支持磁吸悬停聚光、垂直沉降/浮现转场、`Esc` 快速回退，以及深色矿石 / 浅色制图双主题一键切换。
   - **`📄 审阅台`（Review）**：策展式居中 A4 单页定制简历灯箱 + 右侧 AI 匹配透镜（得分拆解 `reasons`、短板提示 `gaps`、事实核验对照与网申 QA）+ 底部胶片式切岗栏与快捷键审批（`A` 通过 / `L` 暂缓 / `R` 跳过）。
   - **`📡 数据全景`（Data）**：全库岗位信号光谱带、多源筛选（校招/实习/在招/来源）、企业 Logo 自动识别与缓存，以及一键触发免费企业风控背调。
   - **`📋 投递管线`（Queue）**：顶部截止地平线提醒 + 横向四阶段投递旅程轨（待提交 -> 已投递 -> 笔试中 -> 面试/Offer），支持一键唤起 Edge 直达网申与填表包导出。
   - **`📊 复盘洞察`（Insights）**：横向求职转化长河、分阶段瓶颈诊断、临期预警以及基于跳过记录的排除词磁吸调优。
   - **`🔔 消息中心`（Inbox）**：编辑流式通知与桌面托盘提醒，支持 **App 消息中心 + 桌面/手机推送优先，异常自动回退邮件提醒**。
   - **`⚙️ 系统设置`（Settings）**：居中六分段仪器舱（AI 引擎 / 求职画像 / 筛选规则 / 企业背调 / 通知提醒 / 外观主题），密钥仅隔离写入本机 `.env`。
2. **多模型自由切换 · 严格事实核验（零虚构）**
   - 支持 **Google Gemini**、**DeepSeek / OpenAI 兼容接口** 与 **本地 Ollama** 自由切换。
   - 内置事实锚点核验约束：针对不同岗位自动重排亮点、生成专属一页式 PDF，但不虚构未获得的证书、成绩或实习经历。
   - **零 Key 访客示例体验**：首次打开暂无 API Key 时，可一键载入内置脱敏示例数据（`seed-demo`），完整体验审阅、看板日历与加密中转全流程。
3. **浏览器伴侣扩展 · 辅助采集 + 网申预填（不代提交）**
   - 配套 Edge / Chrome 扩展（`extensions/job_auto_collector/`）支持在 Boss 直聘、智联招聘、前程无忧、国聘网、实习僧等页面辅助采集岗位到本地桌面端（`127.0.0.1:8788`）。
   - 网申时支持读取待投递包一键填入基础字段与打招呼话术，**严格遵守「辅助预填、绝不代点提交（Autofill Only · Never Auto-Submit）」**，最终核对与提交始终由你本人确认。
4. **Cloudflare Worker 零知识手机加密审阅（AES-256-GCM）**
   - 外出不在电脑前时，桌面端通过 `AES-256-GCM` 在本地加密待审岗位并推送到自部署的 Cloudflare Worker（KV 暂存密文）；手机浏览器打开 `/mobile` 页面输入本地口令在浏览器内存中实时解密审批，结果回传后由桌面端自动同步入投递看板。中转服务器全程只见密文，无法窥探简历或审批内容。
5. **桌面体验细节打磨**
   - 支持 `Ctrl + K` 全局快捷命令面板、`120% 舒心大字` 模式、0.8s 乐观缓存闪屏启动、Windows 系统托盘常驻与通知提醒。

---

## 界面与功能一览

<table>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/01_home_hub.png" alt="星轨中枢入口与实时态势仪" /><br/>
      <sub><strong>1. 星轨中枢入口（Hub）：</strong>六大空间板块磁吸聚光、中央实时态势仪与深/浅双主题切换</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/02_review_workbench.png" alt="审阅工作台与 A4 单页定制简历灯箱" /><br/>
      <sub><strong>2. 审阅台（Review）：</strong>居中 A4 定制简历灯箱、AI 匹配透镜与底部胶片式切岗</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/03_data_dashboard.png" alt="岗位数据全景与信号光谱带" /><br/>
      <sub><strong>3. 数据全景（Data）：</strong>全库信号光谱、多维筛选、企业图标识别与一键企业背调</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/04_queue_tracks.png" alt="投递管线与截止地平线" /><br/>
      <sub><strong>4. 投递管线（Queue）：</strong>顶部截止地平线、横向四阶段进度轨与 Edge 一键直达</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="assets/screenshots/05_insights_river.png" alt="复盘洞察与横向求职转化长河" /><br/>
      <sub><strong>5. 复盘洞察（Insights）：</strong>横向转化长河、分阶段瓶颈诊断与排除词调优</sub>
    </td>
    <td width="50%" align="center">
      <img src="assets/screenshots/06_settings_console.png" alt="六分段仪器舱设置中心" /><br/>
      <sub><strong>6. 系统设置（Settings）：</strong>多模型路由、求职画像、企业背调与外观主题可视化配置</sub>
    </td>
  </tr>
</table>

---

## 快速开始（零环境 Windows 安装向导）

> **无需安装 Python、Node.js，也无需任何命令行或脚本**——桌面客户端与本地 AI 后端引擎已完整封装进单一的 Windows 安装包 `Nexstep-Setup-x.y.z.exe`。

1. 前往本仓库的 **[GitHub Releases](https://github.com/LINK01LI/Nexstep/releases)**，在正式版页面点击醒目的安装包链接，或下载唯一的 `Nexstep-Setup-x.y.z.exe`。`latest.yml`、`.blockmap`、`SHA256SUMS.txt` 和扩展 ZIP 均放在对应的 `vx.y.z-assets` 技术资源预发布页，不与普通安装入口混排：
   - **`Nexstep-Setup-x.y.z.exe`**：唯一的 Windows 应用安装包，采用**经典安装向导**（非一键静默安装），可逐步点击「下一步」完成安装；在向导中**可选安装目录**，并可配置数据工作区及可选的 Edge 伴侣扩展；为避免提权后混淆其他 Windows 用户的数据，仅限为当前用户安装，不提供“为所有用户安装”选项；
   - **`Nexstep-Edge-Extension.zip`**（可选附属下载）：Edge / Chrome 伴侣扩展独立压缩包，**不是应用安装包**，不能替代 `Nexstep-Setup-x.y.z.exe` 启动桌面应用；仅在不想在安装向导中配置扩展时单独下载解压加载（详见 [扩展说明](extensions/job_auto_collector/README.md)）。
2. 安装向导的数据工作区页面提供三种选择：**复用检测到的现有数据（默认）**、**新建独立工作区**，或**手动选择已有旧版数据目录的绝对路径**。复用检测仅检查固定标准位置（`%APPDATA%\Nexstep\workspace`、`%APPDATA%\Job-auto\workspace`、`%APPDATA%\job-auto-desktop\workspace`，以及安装目录旁的固定旧数据目录 `Job-auto-Data` / `Nexstep-Data` 等固定候选位置）；**安装向导不扫描磁盘、不读取文件内容、不复制/移动/删除任何数据**。安装时只写入非敏感路径指针 `data-root.txt`，首次启动会沿用所选目录中的数据；选择新建时只创建空工作区和标记。
3. 在应用内检查更新时，仅查询 GitHub **稳定版通道**的最新 Release，并只接受与 tag 版本一致、命名严格匹配 `Nexstep-Setup-x.y.z.exe` 的安装包；不会回退到任意 `.exe` 或其他旧式可执行文件，也不会静默下载或自动安装（发现更新时打开对应的官方下载页）。
4. 首次打开若尚未准备 API Key，可直接在审阅页点击 **「载入示例体验数据」**，完整体验单页简历、月度看板与零知识加密审阅全流程。

> 说明：以上安装行为依据仓库内安装器脚本、桌面端代码与自动化契约测试描述；发布流程和静态契约测试不等同于已对每个版本完成实机安装验证。

<details>
<summary>开发者模式：从源码本地调试与构建安装包</summary>

- 环境要求：**Python 3.12+**、**Node.js 20+**
```bash
git clone https://github.com/LINK01LI/Nexstep.git
cd Nexstep
```
Windows 本机开发调试需先构建前端静态资源（`cd frontend && npm ci && npm run build`），随后可通过 `python -m job_agent.cli up --app` 或 `cd desktop && npm start` 启动桌面端；如需本地重新打包完整独立 `.exe`，可执行：
```bash
cd frontend && npm ci && npm run build && cd ..
python desktop/build_backend.py
cd desktop && npm install && npx electron-builder --win nsis --publish never
```

</details>

## Ubuntu 24.04（Linux x86_64）

Linux 版使用与 Windows 相同的 React 工作区、FastAPI 本地后端、SQLite 数据库、五套单页简历模板和浏览器伴侣扩展。打包产物为 `Nexstep-x.y.z-x86_64.AppImage`（免安装）和 `Nexstep_x.y.z_amd64.deb`（系统集成）；工作区默认位于 Electron `userData/workspace`，在 Ubuntu 通常为 `~/.config/job-auto-desktop/workspace`，也可用 `JOB_AUTO_ROOT` 指定独立目录。Linux 不读取 Windows 注册表、NSIS 数据目录指针或旧便携目录。

### 从源码安装、运行和打包

以下命令面向 Ubuntu **24.04.5 LTS / x86_64**；开发依赖为 Python 3.12+、Node.js 20+ 和 npm。脚本会创建项目内 `.venv`，不会使用 Windows 的 `.venv/Scripts`：

```bash
git clone https://github.com/LINK01LI/Nexstep.git
cd Nexstep
chmod +x scripts/*.sh
./scripts/install-ubuntu-deps.sh  # apt：GTK/NSS/ALSA、python3-venv、中文字体等
./scripts/run-ubuntu.sh          # 安装项目依赖、下载 Playwright Chromium 并启动 Electron
```

隔离验收或日常使用可显式指定工作区；不要把真实配置、密钥或求职数据库复制进构建目录：

```bash
JOB_AUTO_ROOT="$HOME/nexstep-demo-workspace" ./scripts/run-ubuntu.sh
./scripts/build-ubuntu.sh        # 前端测试 + PyInstaller 后端 + AppImage/deb
ls -lh desktop/dist/*.AppImage desktop/dist/*.deb
```

首次运行需要联网下载 npm/pip 依赖和 Playwright Chromium。普通打包运行无需 Python/Node；浏览器辅助采集和 PDF 需要系统 Chromium/Chrome，或通过 `JOB_AUTO_BROWSER_EXE=/absolute/path/to/chromium` 指定浏览器。Ubuntu 可用 `sudo apt install chromium-browser`（按系统源提供的过渡包指引安装）或安装 Google Chrome；未安装浏览器时，本地工作区、岗位管理和手动导入仍可使用，PDF/浏览器功能会明确报错。AppImage 若系统未提供 FUSE，可使用 `./Nexstep-x.y.z-x86_64.AppImage --appimage-extract-and-run`。**本机 WSL 推荐 deb**：AppImage 已构建，但其 WSL 解包/FUSE 冷启动 GUI 尚未完成稳定验收，不能与已实测的 deb 等同看待。

### Linux 平台差异与边界

- Linux 每日邮件使用 **systemd 用户定时器**（`nexstep-daily-email.timer` / `.service`），保存设置时执行 `systemctl --user daemon-reload` 并启用；关闭时禁用。时间按 `Asia/Shanghai` 解释，`Persistent=true` 补跑关机期间错过的任务，页面显示真实启用状态和下次触发时间。需要可用的 systemd 用户会话；精简容器/WSL 未启用用户总线时会明确报错，不会伪报保存成功。AppImage 的临时后端不能支撑持久定时任务，会提示改用本版本 deb 安装。托盘和系统通知由 Electron/桌面环境提供，在无系统托盘的桌面中行为取决于所用 shell 扩展。
- 浏览器采集与 PDF 使用 Playwright Chromium；Windows 上仍优先 Edge，Linux 不请求 `msedge`。浏览器扩展可在 Chromium/Chrome 手动加载，登录、验证码和最终投递始终由用户处理。
- WSL2 需要 WSLg（`DISPLAY` / `WAYLAND_DISPLAY`）才能显示 GUI。已针对本机 Electron 45 软件 GL 兼容性加入 **仅 WSL** 的 `llvmpipe + in-process-gpu + disable-gpu-compositing + SwiftShader` 回退；普通 Ubuntu 桌面不启用。可用 `NEXSTEP_WSL_SOFTWARE_RENDERING=0` 关闭回退。WSL 保留完整 splash 动画，仅将易触发 WSLg 问题的原生窗口透明度交叉淡化改为确定性的显示、聚焦与销毁切换；Windows 和普通 Ubuntu 保持交叉淡化。AppImage 在 WSL 脚本中默认解包运行以避免 FUSE 初始化差异；启动脚本默认给后端 120 秒冷启动时间（可用 `JOB_AUTO_BACKEND_TIMEOUT_MS` 调整）；使用 `./scripts/run-ubuntu-app.sh /opt/Nexstep/nexstep`（deb）或 `./scripts/run-ubuntu-app.sh ./Nexstep-x.y.z-x86_64.AppImage`。无桌面的服务器可在该命令前加 `xvfb-run -a -s '-screen 0 1440x1000x24'` 验证；Linux 版本不保证 Windows 的窗口叠加图标和安装向导数据迁移体验完全一致。
- 应用内更新只接受当前平台、同版本、x86_64 的严格命名资产；Windows 继续只接受 `Nexstep-Setup-x.y.z.exe`，不会互相下载安装包。

---

## 详尽使用指南

### 第一步：导入个人主简历与配置模型（设置页 `⚙️`）

1. 在桌面端左侧栏进入 **设置**：
   - **AI 模型与云中转**：选择服务商（如 `Google Gemini`、`DeepSeek` 或 `Ollama`），填入 API Key（点击保存后会安全写入本地根目录 `.env`，不会提交到版本库），点击「测试模型连通性」确认绿色通过。
   - **个人主简历档案**：支持直接上传/粘贴 `.txt` / `.md` / `.pdf` / `.docx` 个人主简历，系统会自动提取教育背景、经历事实条目与常见问题（QA）词库作为后续定制核验的唯一事实基线。
   - **求职偏好与筛选**：设置意向岗位关键词、目标城市、硬门槛过滤词与最低评分阈值。

### 第二步：多渠道采集岗位

1. **安装 Nexstep Edge 伴侣扩展（可选附属插件）**：
   - 方式 A（安装包内选择）：运行 `Nexstep-Setup-x.y.z.exe` 时在提示中选择「是」，安装程序会将插件复制到安装目录 `Nexstep-Edge-Extension`，并打开该目录与 `edge://extensions` 供你加载；
   - 方式 B（GitHub 独立下载）：在对应版本的 `vx.y.z-assets` [技术资源预发布页](https://github.com/LINK01LI/Nexstep/releases) 下载 `Nexstep-Edge-Extension.zip` 解压后，打开 `edge://extensions` 开启「开发人员模式」→ 点击「加载解压缩的扩展」选择解压目录即可。
2. **开始采岗**：
   - 在 Nexstep 中启动本地服务后，在你常使用的 Edge 浏览器打开招聘网站搜索页/详情页，点击右上角 **Nexstep 伴侣扩展** 图标即可自动下拉/翻页采集并推送到本地工作区。
   - 也可使用公开校招源同步（`sync-campus` / `sync-public`）或手动导入单条 JD / 长招聘贴。

### 第三步：AI 匹配评分与一页式简历生成

- 点击顶部紫色的 **「AI 智能匹配与定制」**（或命令行运行 `run-stage2`），系统会自动对入库的新岗位完成初筛（`prefilter`）、多维评分（`reasons` / `gaps`）、一页式 A4 PDF 渲染以及网申首句打招呼话术准备。

### 第四步：在「审阅」与「看板」推进投递

1. **审阅工作台（`📄 审阅`）**：
   - 对每条推荐岗位查看匹配理由、差距风险提示与生成的单页简历预览；
   - 确认无误后点击 **「通过并加入投递队列」**，或选择「暂缓 / 不考虑」；也可切换至「事实核验对照与原 JD」和「打招呼话术与网申 QA」快速复制要点。
2. **投递看板（`📋 看板`）**：
   - 使用 **列表视图**、**四列 Kanban 拖拽/状态流转** 或 **月度日历视图** 跟进每家企业的网申状态与网申截止日期；
   - 点击 **「打开原岗位页面」** 后配合扩展插件填入已审核通过的个人资料与话术，自行复核无误后再手动提交。

---

## Cloudflare Worker 零知识手机审阅配置

仓库内 `deploy/cloudflare-worker/` 提供了零知识中转服务端源码，可一键部署到个人 Cloudflare 免费额度账号：

1. 按照 [deploy/cloudflare-worker/README.md](deploy/cloudflare-worker/README.md) 的说明部署 `worker.js`，并绑定 KV 命名空间 **`RELAY_KV`**。
2. 在桌面 App 的 **「设置 -> 模型与云端中转 -> 云端加密小中转接口」** 中：
   - **中转载体模式**：选择 `Cloudflare Workers + KV/D1`
   - **设备配对 ID**：自定义配对标识（如 `my-phone-01`）
   - **云端中转地址**：填入你的 Worker 域名（例如 `https://your-relay.workers.dev`）
   - **端到端加密口令**：设置仅本地保存的强口令（写入本地 `.env`，绝不发送至服务器）
3. 点击 **「立即加密推送到云端」**，即可用手机浏览器访问你的 Worker 域名下的 `/mobile`（或本地同源 `/relay-mobile`），输入配对 ID 与同一口令即可本地解密审阅，审阅完毕点击回传后桌面端点击 **「拉取手机端审批结果」** 自动入队。

> **安全边界提示**：桌面端与手机浏览器均基于标准 WebCrypto / Python cryptography 的 `AES-256-GCM` 对整批报文进行认证加密，且 `pairing_id` 作为 AAD 参与校验。Worker KV 仅作为匿名密文信箱使用，建议避免将其作为公共开放接口，并妥善保管你的配对 ID 与口令。

---

## 常用命令行工具（CLI）

在激活 `.venv` 后，可直接通过 `python -m job_agent.cli <subcommand>` 执行全部核心管线动作：

| 命令 | 说明 |
| --- | --- |
| `job-agent doctor` | 运行环境、配置、浏览器与大模型连通性自检 |
| `job-agent setup` | 初始化本地目录并复制示例配置（`config/*.example.yaml`、`.env.example`） |
| `job-agent up`（或 `start`） | 启动本地 Web/App 服务（支持 `--app` / `--port`） |
| `job-agent collect-browser` | 配合浏览器采集当前页面或搜索结果 |
| `job-agent prefilter` | 对新入库岗位执行规则初筛与去重 |
| `job-agent run-stage2` | 执行 AI 匹配评估与定制单页简历 PDF 生成 |
| `job-agent sync-campus` / `sync-public` | 同步配置好的校招或公开岗位数据源 |
| `job-agent reminders` / `weekly-report` | 检查临近截止岗位并生成本周复盘周报 |

---

## 目录结构与隐私隔离说明

```text
Job-auto/
├── src/                        # Python 核心引擎包（job_agent：采集、Stage1/2/3/4、AI 调度、Web API）
├── frontend/                   # React + TypeScript + Tailwind 前端工作台（Vite 构建至 frontend/dist）
├── desktop/                    # Electron 桌面壳、系统托盘、闪屏页、图标资源与打包配置
│   ├── assets/                 # App 图标（icon.png / icon.ico / icon.svg）
│   ├── main.js / preload.js / splash.html / build_backend.py
│   └── package.json            # electron-builder Windows NSIS / Linux AppImage + deb 打包定义
├── extensions/
│   └── job_auto_collector/     # Edge/Chrome 伴侣扩展（v1.6.0：采岗采集 + 辅助预填）
├── deploy/
│   └── cloudflare-worker/      # Cloudflare Workers 零知识加密中转脚本与部署指南
├── config/                     # 仅包含脱敏示例配置（user_config.example.yaml / extensions.example.yaml）
├── prompts/                    # 岗位匹配、简历定制与信息提取的系统提示词模板
├── scripts/                    # 开发者本地调试辅助脚本（Releases 安装包用户无需使用）
├── tests/                      # 自动化测试套件（pytest + FastAPI + E2EE 端到端测试）
├── .github/workflows/          # GitHub Actions 自动化测试与 v* 标签发布流水线（release.yml）
├── pyproject.toml              # Python 项目元数据与依赖清单
└── .env.example                # 本地环境变量示例模板
```

### 隐私安全承诺（默认 Git 隔离）

仓库的 `.gitignore` 严格屏蔽了所有个人与敏感运行数据，包括但不限于：
- 真实个人配置文件与密钥：`.env`、`config/user_config.yaml`、`config/extensions.yaml`
- 个人主简历、证书扫描件与输出成品：`vault/`、`data/`、`output/`、`logs/`、`*.db`、`*.pdf`
- 仅本地维护的内部草稿与构建产物：`local/`、`desktop/dist/`、`desktop/node_modules/`

---

## 开源协议

本项目基于 [MIT + NO CLAUDE License (MITNC-1.0)](LICENSE) 协议发布（允许除 Anthropic, PBC 及其关联产品/训练与评测管线之外的任意个人或组织按 MIT 条款使用）。
