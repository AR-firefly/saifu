# 赛赋 SaiFu · 技术全貌文档

> **写给另一个写代码能力强的 AI 看**。本文档包含赛赋（SaiFu）项目的完整技术信息、设计思路、版本差异、运维细节。读完本文档你就能理解整个项目并开始优化。

---

## 目录

1. [项目概述](#一项目概述)
2. [部署架构（当前运行状态）](#二部署架构)
3. [项目文件结构](#三项目文件结构)
4. [前端技术细节](#四前端技术细节)
5. [后端技术细节](#五后端技术细节)
6. [两套版本：开发者版 vs 用户版](#六两套版本开发者版-vs-用户版)
7. [本地开发 → 推送生产的完整流程](#七本地开发--推送生产的完整流程)
8. [管理员体系 &amp; 用量追踪](#八管理员体系--用量追踪)
9. [免费试用 + 用户自带Key 机制](#九免费试用--用户自带key-机制)
10. [邀请码系统（已设计待实现）](#十邀请码系统已设计待实现)
11. [运维操作速查](#十一运维操作速查)
12. [开发历程 &amp; 设计思路](#十二开发历程--设计思路)
13. [踩坑记录 &amp; 开发复盘](#十三踩坑记录--开发复盘)
14. [已知待优化点](#十四已知待优化点)
15. [重要密码/密钥速查](#十五重要密码密钥速查)

---

## 一、项目概述

**赛赋 SaiFu** 是一个 AI 驱动的竞赛全流程辅助平台，帮助大学生找到最适合自己的学科竞赛。

### 核心功能


| 功能      | 说明                                                 |
| ------- | -------------------------------------------------- |
| 🎯 智能匹配 | 用户填写画像（9段表单，覆盖6大学科40+技能），AI 搜索+DeepSeek匹配，推荐最合适的竞赛 |
| 🎯 定向调研 | 用户知道比赛名称，AI 查找比赛详情+生成个性化备赛规划                       |
| 📋 导入调研 | 粘贴用户微信发来的匹配报告，AI 二次深度调研                            |
| 📊 数据看板 | 管理员查看 API 消费统计、调用明细                                |


### 核心数据

- **正式域名**：[https://saifu.asia](https://saifu.asia)（阿里云购买 ¥8/年，DNS 解析到 Vercel）
- **Vercel 直接地址**：[https://saifu.vercel.app](https://saifu.vercel.app)
- **后端API**：[https://saifu-backend-pk86.onrender.com](https://saifu-backend-pk86.onrender.com)
- **数据看板**：[https://saifu-backend-pk86.onrender.com/admin](https://saifu-backend-pk86.onrender.com/admin)
- **GitHub仓库**：[https://github.com/guolei95/saifu](https://github.com/guolei95/saifu)
- **已试用人数**：20人（截至0511）
- **AI模型**：DeepSeek chat（可切换豆包/OpenAI）
- **每次匹配成本**：约 ¥0.35（服务端Key）或 ¥0.02（用户自带Key）

---

## 二、部署架构

### 当前部署拓扑

```
用户浏览器
    │
    ├─ 打开 → Vercel CDN（前端静态文件）
    │           https://saifu.vercel.app
    │           ├── index.html（入口页面）
    │           ├── js/app.js（前端逻辑）
    │           └── css/style.css（样式）
    │
    └─ API请求 → Render 云端（后端 FastAPI）
                  https://saifu-backend-pk86.onrender.com
                  │
                  ├── DuckDuckGo + Bing（搜索竞赛信息）
                  ├── DeepSeek API（AI匹配/调研）
                  └── 内置84项A类竞赛知识库
```

### 平台详情


| 组件     | 平台       | 免费额度                         | 部署方式            | 费用       |
| ------ | -------- | ---------------------------- | --------------- | -------- |
| 前端     | Vercel   | 100GB带宽/月                    | GitHub push自动部署 | ¥0       |
| 后端     | Render   | 750h/月，15分钟无请求休眠             | GitHub push自动部署 | ¥0       |
| AI API | DeepSeek | 按量付费 ¥1/百万token入 ¥2/百万token出 | 环境变量注入          | ~¥0.35/次 |
| 代码仓库   | GitHub   | 免费                           | git push        | ¥0       |


### 自动部署流程

```
本地改代码 → git commit → git push origin main
                               ↓
                   GitHub Actions 自动触发
                   ├── Vercel 部署前端（~30秒）
                   └── Render 部署后端（~2分钟）
```

> ⚠️ Vercel 免费版有部署频率限制，短时间内 push 太多次会被限速 24 小时。不影响已上线服务。

---

## 三、项目文件结构

```
saifu/
├── index.html                    # 前端主页（~1167行，含9段表单+双模式+API Key弹窗+维护遮罩）
├── js/
│   └── app.js                    # 前端全部逻辑（~2203行，表单收集/API调用/卡片渲染/导出/缓存）
├── css/
│   └── style.css                 # 样式（卡片/导航/加载/结果展示）
├── admin.html                    # 管理员数据看板（独立页面，由Render后端直接托管）
├── images/
│   └── wechat-qr.jpg             # 微信二维码
│
├── backend/                      # 后端代码
│   ├── main.py                   # FastAPI入口（~580行，6个API端点+提交轮询+并发控制+维护守卫）
│   ├── config.py                 # 配置（环境变量读取API Key、模型、预算等）
│   ├── Dockerfile                # Render自动构建用
│   ├── Procfile                  # Render启动命令
│   ├── requirements.txt          # Python依赖
│   ├── .env                      # 本地开发用环境变量（不提交Git）
│   │
│   ├── match/
│   │   └── engine.py             # 匹配引擎（搜索→LLM匹配→常识库校验→交叉验证→自审查）
│   │
│   ├── services/
│   │   ├── ai_client.py          # DeepSeek API调用封装（支持多平台+预算追踪+用户自带Key）
│   │   ├── search.py             # DuckDuckGo + Bing 双引擎搜索
│   │   ├── knowledge_base.py     # 84项A类竞赛知识库 + 匹配/评坑/分类函数
│   │   ├── research.py           # 个性化调研（AI+知识库双引擎）
│   │   ├── validation.py         # 交叉验证
│   │   └── budget.py             # 预算管理（5元上限+消耗追踪+破产检测）
│   │
│   └── data/
│       ├── 84项A类竞赛知识库.json  # 内置竞赛数据
│       └── usage_log.jsonl       # API调用日志（每行一条JSON，数据看板实时读取）
│
├── vercel.json                   # Vercel部署配置
├── .vercelignore                 # Vercel忽略文件
├── .github/workflows/
│   └── keep-alive.yml            # GitHub Actions 保活（防Render休眠）
├── static-form/                  # 独立表单页（备用）
├── README.md                     # 项目说明
├── 技术文档-赛赋全貌-给AI看.md     # 👈 本文档，项目完整说明书
├── 需求文档-邀请码系统.md         # 邀请码系统设计（待实现）
├── Q&A-顾虑与解决方案.md          # 用户顾虑Q&A
├── 提示词-导入调研功能.md         # 导入调研的提示词设计
└── 提示词-调研结果转文档.md       # 调研结果转文档提示词
```

---

## 四、前端技术细节

### 技术栈

- **纯原生 HTML/CSS/JS**（无框架，零依赖）
- 单页面应用，Tab切换实现多视图
- localStorage 做数据持久化（草稿/历史/Key/用量计数）

### app.js 架构（2203行）

```
app.js 核心模块：
├── 配置区（API_BASE_URL、ADMIN_HASH、FREE_LIMIT）
├── 免费试用次数限制模块（~295行）
│   ├── 使用计数（localStorage saifu_usage_count）
│   ├── 多平台密钥配置（DeepSeek/豆包/OpenAI/自定义）
│   ├── 管理员后门（URL ?admin=xiaolei0207 → SHA256验证 → 设标记）
│   ├── API Key弹窗（平台选择+Key输入+BaseURL+Model+注册入口+信任保障）
│   └── checkUsageAndPrompt()：3次免费→弹窗输Key
├── 表单区块折叠 toggleFormSection()
├── 模式切换 switchMode()（discover发现模式 / target定向模式）
├── 进度条 updateProgress()（根据表单填写率计算）
├── 自动保存 & 恢复草稿（localStorage saifu_profile_draft）
├── 技能标签搜索过滤 filterSkillTags()
├── 条件字段切换（"其他"输入框、报名费过高金额、作品集链接）
├── collectProfile()：9段表单→ProfileInput JSON
├── collectTargetProfile()：简化表单→TargetResearchInput JSON
├── startMatch()：提交+轮询模式（POST /api/match → 轮询 GET /api/match/{task_id}）
├── startTargetResearch()：定向调研（POST /api/target-research → 轮询）
├── startResearch()：导入调研（POST /api/import-and-research → 轮询）
├── 排队状态展示 updateQueueStatus()
├── 结果渲染 renderResults()：卡片+资源+建议+风险+总结
├── buildCard()：竞赛卡片HTML（折叠展开+匹配分+标签+星级）
├── 调研历史（localStorage saifu_results_history，最多20条）
├── 导出功能：printToPDF() + saveAsHTML()（桌面下载/手机新窗口）
├── 维护模式遮罩（检测 /api/health → public_enabled=false → 显示维护页）
└── 联系开发者弹窗（微信二维码）
```

### 页面关键元素


| 元素        | 说明                                                  |
| --------- | --------------------------------------------------- |
| 导航栏       | 🏆 logo + 👑管理员标识（仅管理员可见）+ 🔑设置密钥按钮 + 📩联系我按钮（呼吸动画） |
| Tab切换     | 📝填写画像 / 📋导入报告                                     |
| 模式选择器     | 🔍不知道能参加什么（9段表单）/ 🎯知道比赛名称（4段简化表单）                  |
| 进度条       | 实时显示表单完成度                                           |
| 维护遮罩      | 全屏紫色渐变，仅在 SAIFU_ENABLED=false 且非管理员时显示              |
| API Key弹窗 | 含3个平台注册入口+3条信任保障+模型档位推荐+费用参考                        |


### 管理员前端后门

用户访问 `https://saifu.vercel.app?admin=xiaolei0207`，前端会：

1. 对输入做 SHA256
2. 与硬编码的 ADMIN_HASH 比对
3. 匹配 → localStorage 设 `saifu_is_admin=1` → 重定向回首页
4. 后续所有请求自动带 `x-saifu-admin` 请求头，后端识别后跳过限制

---

## 五、后端技术细节

### 技术栈

- **FastAPI**（Python 3.11+）
- **OpenAI SDK**（兼容 DeepSeek/豆包/OpenAI 等所有 OpenAI 格式 API）
- **DuckDuckGo + Bing** 双引擎搜索
- **Uvicorn** ASGI 服务器
- **Render Docker** 自动构建部署

### API 端点一览


| 方法   | 路径                                   | 说明                             | 鉴权                    |
| ---- | ------------------------------------ | ------------------------------ | --------------------- |
| GET  | `/api/health`                        | 健康检查（含public_enabled、budget状态） | 无                     |
| GET  | `/api/budget`                        | 查询服务器API预算状态                   | 无                     |
| GET  | `/api/competitions`                  | 84项A类竞赛知识库列表                   | 无                     |
| GET  | `/admin`                             | 管理员数据看板页面                      | 无（页面渲染），但数据API需admin头 |
| GET  | `/api/admin/analytics`               | 管理员用：完整使用分析数据                  | `x-saifu-admin` 请求头   |
| POST | `/api/match`                         | 智能匹配（提交task_id→轮询）             | SAIFU_ENABLED检查       |
| GET  | `/api/match/{task_id}`               | 查询匹配结果                         | 无                     |
| POST | `/api/target-research`               | 定向调研                           | SAIFU_ENABLED检查       |
| GET  | `/api/target-research/{task_id}`     | 查询定向调研结果                       | 无                     |
| POST | `/api/import-and-research`           | 导入报告+调研                        | SAIFU_ENABLED检查       |
| GET  | `/api/import-and-research/{task_id}` | 查询导入调研结果                       | 无                     |


### 提交+轮询架构（重要设计决策）

**问题**：匹配需要30-60秒，直接同步返回会超时断连。

**方案**：所有耗时操作采用「提交→返回task_id→轮询」模式：

```
前端 POST /api/match → 后端立即返回 {task_id, status:"queued"}
前端 每2秒 GET /api/match/{task_id} → 查询状态
     status="queued"    → 显示排队位置
     status="processing"→ 显示处理中
     status="done"      → 渲染结果
     status="error"     → 显示错误
```

- 并发控制：`asyncio.Semaphore(5)`，最多同时5个任务
- 任务超时清理：每5分钟清理超过30分钟的任务
- 排队透明：前端显示"前面还有N人"

### 匹配流程（engine.py）

```
1. generate_search_queries()  → 根据用户画像动态生成搜索关键词
2. search_competitions()      → DuckDuckGo + Bing 双引擎搜索
3. call_deepseek_json()       → 将搜索结果发给DeepSeek做匹配
4. enrich_with_facts()        → 用内置84项竞赛知识库补充/修正
5. cross_source_verify()      → 多源交叉验证
6. self_review_results()      → AI自审查（挑毛病+修正）
7. 返回 open/closed 两类竞赛列表
```

### AI Client 设计（ai_client.py）

支持三种调用模式：

1. **服务端Key模式**：用环境变量中的 DeepSeek Key，走预算追踪
2. **用户自带Key模式**：用户在前端弹窗输入自己的Key，浏览器 localStorage 存储，每次请求携带
3. **多平台兼容**：支持 DeepSeek / 豆包(火山引擎) / OpenAI / 自定义 OpenAI 兼容平台

Key 安全措施：

- `user_data.pop("user_api_key", None)` — 后端存盘前删除用户的Key
- 日志不打印 API Key
- `.gitignore` 排除 `backend/data/`
- HTTPS 传输加密
- 用户Key仅存浏览器 localStorage，服务器不落盘

预算管理：

- 服务器预算上限 ¥5（可调）
- 每次调用统计 token 消耗
- 预算耗尽 → 抛出 `ServerAPIExhausted` → 前端弹窗「小雷已破产」
- 管理员调用也统计但不限制（前端不弹窗）

### 维护模式架构

```
环境变量 SAIFU_ENABLED = false
        │
        ├── 前端：加载时调 /api/health，public_enabled=false → 显示全屏维护遮罩
        │        （管理员通过 ?admin= 后门可绕过）
        │
        └── 后端：所有写入API（match/research）检查 SAIFU_ENABLED
                  false → 拒绝非管理员请求（HTTP 503）
                  管理员通过 x-saifu-admin 请求头绕过
```

---

## 六、两套版本：开发者版 vs 用户版

### 开发者（小雷）的使用方式


| 特性      | 说明                                                               |
| ------- | ---------------------------------------------------------------- |
| 访问入口    | `https://saifu.vercel.app?admin=xiaolei0207`                     |
| 导航栏     | 显示 👑管理员 标识                                                      |
| API调用   | 走服务器Key，不消耗免费次数，不弹窗要求输Key                                        |
| 数据看板    | `https://saifu-backend-pk86.onrender.com/admin`，密码 `xiaolei0207` |
| 用量查看    | 数据看板实时显示：总调用/总费用/管理员vs用户消费/按类型/每日趋势/最近20次                        |
| 维护模式    | 可随时关闭公开访问（设 SAIFU_ENABLED=false），自己仍可通过 ?admin= 访问               |
| 后端API分析 | GET `/api/admin/analytics` 需带 `x-saifu-admin` 头                  |


### 普通用户的使用方式


| 特性     | 说明                                           |
| ------ | -------------------------------------------- |
| 访问入口   | `https://saifu.vercel.app`                   |
| 免费次数   | 前3次免费（计数器存 localStorage `saifu_usage_count`） |
| 3次后    | 弹窗要求输入自己的 API Key（DeepSeek/豆包/OpenAI 三选一）    |
| 服务器破产时 | 弹窗「😭小雷已破产」，必须输自己的Key                        |
| 维护模式时  | 看到全屏紫色维护页面「网站维护中」                            |
| 调研历史   | 自动缓存最近20次匹配结果（localStorage）                  |
| 导出     | 支持打印PDF + 保存HTML                             |


### 关键区别对照


|       | 开发者           | 普通用户              |
| ----- | ------------- | ----------------- |
| 费用    | 开发者出（走服务器Key） | 前3次免费，之后自备Key     |
| 次数限制  | 无限            | 3次（可改 FREE_LIMIT） |
| 维护模式  | 可访问（?admin=）  | 看到维护遮罩            |
| 数据看板  | 可访问（密码）       | 不可访问              |
| API分析 | 可调用           | 403拒绝             |


---

## 七、本地开发 → 推送生产的完整流程

> 这是小雷的实际开发工作流。你需要理解这个流程才能安全地改代码。

### 核心原则

**小雷有两个"版本"其实是同一个 Git 仓库的两条路径，而不是两套代码：**

```
本地工作区（D:\我的竞赛项目-AI赋能竞赛系统\saifu\）
    │
    ├─ 修改代码 → 本地测试（浏览器直接打开 index.html）
    │               │
    │               ├─ 前端测试：直接用 file:// 打开看效果
    │               └─ 后端测试：本机运行 python main.py，改 app.js 中 API_BASE_URL 指向 localhost:8000
    │
    ├─ 测试通过 → git commit → git push origin main
    │
    └─ GitHub 自动触发部署
        ├── Vercel 部署前端 → https://saifu.vercel.app + https://saifu.asia
        └── Render 部署后端 → https://saifu-backend-pk86.onrender.com
```

### 详细流程

| 步骤 | 做什么 | 具体操作 |
|------|--------|---------|
| 1 | 本地改代码 | 在 `saifu/` 文件夹改 HTML/JS/CSS/Python |
| 2 | 本地测试 | 浏览器打开 `index.html`（前端）+ `python -m uvicorn backend.main:app`（后端），把 `API_BASE_URL` 临时改成 `http://localhost:8000` |
| 3 | 确认无误 | 把 `API_BASE_URL` 改回 `https://saifu-backend-pk86.onrender.com` |
| 4 | 提交推送 | `git add . && git commit -m "描述" && git push origin main` |
| 5 | 等待部署 | 前端 ~30秒（Vercel），后端 ~2分钟（Render） |
| 6 | 验证上线 | 打开 https://saifu.asia 测试功能是否正常 |

### 关键注意事项

1. **API_BASE_URL 切换**：本地测试时指向 `localhost:8000`，推送前必须改回 Render 地址。这是最容易忘的一步。
2. **后端环境变量**：Render 上的环境变量（API Key 等）本地没有，本地测试需要 `backend/.env` 文件（已在 `.gitignore` 中排除）。
3. **Vercel 部署限速**：短时间内 push 太多次会被 Vercel 限速 24 小时。不影响已上线服务，但不能更新前端。建议攒一批改动一起 push。
4. **Render 冷启动**：后端 15 分钟无请求会休眠，首次唤醒有 ~30 秒延迟。GitHub Actions 有 keep-alive 定时任务缓解。

### 历史上的"真·两套版本"时期

在部署架构稳定之前，小雷确实经历过"本地一套、线上另一套"的混乱期：

| 时期 | 本地开发版 | 线上用户版 | 问题 |
|------|-----------|-----------|------|
| 5/8-5/11（隧道期） | 后端跑在本机 localhost:8000，Cloudflare Tunnel 暴露临时 URL | Vercel 前端指向 Tunnel URL | 每次重启电脑 Tunnel URL 就变，得手动改 app.js 再 push。三天内 URL 换了 20+ 次 |
| 5/11 以后（全云端） | 代码在本地改，测试通过后 push | GitHub Pages / Vercel + Render 全自动部署 | 稳定，不再有两套 URL 的问题 |
| 5/12 以后（域名） | 同上 | saifu.asia + saifu.vercel.app 都指向同一套 | 加了自定义域名，更专业 |

> **现在已经是全云端自动部署，不存在两套独立代码的问题。** 本地只是编辑和测试环境，push 后自动同步到线上。

### 当前域名解析链路

```
saifu.asia（阿里云 DNS）
    │
    ├─ A 记录 → 216.198.79.1（Vercel IP）
    └─ CNAME → df25d1397964af62.vercel-dns-017.com（Vercel DNS）
                    │
                    └─ Vercel 代理 → saifu.vercel.app
```

---

## 八、管理员体系 &amp; 用量追踪

### 管理员密码

```
密码：xiaolei0207
SHA256：fea2b9dcfc927a0c9d6fad5781f64b60754dce0ea76bbeca9eac202c553b049f
```

使用位置：

- 数据看板登录框（admin.html 前端做 SHA256 后放请求头）
- URL后门 `?admin=xiaolei0207`（前端SHA256比对）
- 后端维护模式 `x-saifu-admin` 请求头（后端比对 HASH）

### 用量追踪系统

**数据看板** (`/admin` 页面) 显示：


| 指标               | 说明                                                     |
| ---------------- | ------------------------------------------------------ |
| 💰 预算余额 + 消耗百分比  | ¥5上限，实时百分比                                             |
| 📊 总调用次数 + 总消费金额 | 含 token 级别精确统计                                         |
| 👑 管理员 / 👥 用户   | 分别消费多少                                                 |
| 📋 按类型统计         | match/personal_summary/import_research/target_research |
| 📅 每日消费趋势        | 最近30天                                                  |
| 🕐 最近20次调用明细     | 时间/类型/角色/token消耗/费用                                    |


**底层存储**：`backend/data/usage_log.jsonl`，每行一条JSON，数据看板实时读取。

### Render 环境变量一览


| 变量名                                | 说明         | 当前值                                                        |
| ---------------------------------- | ---------- | ---------------------------------------------------------- |
| `LLM_API_KEY` 或 `DEEPSEEK_API_KEY` | DeepSeek密钥 | sk-xxx（私密）                                                 |
| `LLM_BASE_URL`                     | API地址      | [https://api.deepseek.com/v1](https://api.deepseek.com/v1) |
| `LLM_MODEL`                        | 模型名        | deepseek-chat                                              |
| `SAIFU_ENABLED`                    | 公开访问开关     | true                                                       |
| `FRONTEND_URL`                     | CORS允许     | *                                                          |
| `SAIFU_BUDGET_CAP`                 | 预算上限（元）    | 5                                                          |


---

## 九、免费试用 + 用户自带Key 机制

### 使用流程

```
用户首次访问 → localStorage saifu_usage_count = 0
第1次匹配 → 免费（count→1）
第2次匹配 → 免费（count→2）
第3次匹配 → 免费（count→3）
第4次匹配 → 弹窗「免费次数已用完」→ 要求输入自己的API Key
输入Key后 → 后续所有请求带 user_api_key/user_api_base_url/user_api_model
```

### 弹窗设计

弹窗包含：

1. 标题：「免费次数已用完」（服务器破产时标题变为「😭小雷已破产」）
2. 平台选择：DeepSeek / 豆包(火山引擎) / OpenAI / 自定义
3. Key输入框（带 👁️ 显示/隐藏切换）
4. Base URL + 模型名（选平台自动填充，自定义可手改）
5. 三个平台注册入口卡片（含免费额度提示）
6. 费用参考（约¥0.02/次）
7. 三条信任保障：Key只在浏览器/即用即弃/自己控制账号

### 安全设计


| 防护层 | 做法                                            |
| --- | --------------------------------------------- |
| 后端  | `user_data.pop("user_api_key", None)` — 存盘前删除 |
| 后端  | 日志不打印 API Key                                 |
| 仓库  | `.gitignore` 包含 `backend/data/`               |
| 传输  | HTTPS 加密                                      |
| 存储  | 用户浏览器 localStorage                            |


### 如何调整/删除该功能

- 调整免费次数：改 `app.js` 中的 `const FREE_LIMIT = 3`
- 删除整个功能：删 `app.js` 前10行（FREE_LIMIT相关）+ modal HTML
- 换付费模式：只改弹窗 + 后端校验，匹配引擎不动

---

## 十、邀请码系统（已设计待实现）

需求文档：`需求文档-邀请码系统.md`

核心设计：

- 管理员码：环境变量 `ADMIN_CODE`，无限次
- 普通邀请码：存在 `backend/data/invite_codes.json`，每个码限制次数
- 总开关：`SAIFU_ENABLED` 环境变量
- 访问控制层与匹配引擎完全解耦，方便后续改登录系统

---

## 十一、运维操作速查

### 关闭公开访问（停业维护）

Render Dashboard → `saifu-backend` → Environment → 加 `SAIFU_ENABLED=false` → Save → 等1分钟重启

### 恢复公开

删 `SAIFU_ENABLED` 或改为 `true`

### 更换 API Key

Render Dashboard → Environment → 更新 `LLM_API_KEY` → 同步更新 `LLM_BASE_URL` 和 `LLM_MODEL`（如换平台）

### 调整预算

Render Dashboard → Environment → 改 `SAIFU_BUDGET_CAP`

### 改管理员密码

1. 生成新密码的 SHA256
2. 更新 `config.py` 中的 `ADMIN_HASH`
3. 更新 `app.js` 中的 `ADMIN_HASH`
4. 更新 `admin.html` 中的 `PWD`
5. 更新本文档第十五章密码速查表

### 更新部署

```bash
git add . && git commit -m "描述" && git push origin main
```

前端 ~30秒部署，后端 ~2分钟部署。

---

## 十二、开发历程 &amp; 设计思路

### 演进路线

```
V1 CLI原型（Python match_competitions.py）
    │ 本地命令行，手动输入参数
    │
    ▼
V1.5 架构优化
    │ API迁移：中转站→DeepSeek官方
    │ 搜索方案切换：Tavily→DuckDuckGo
    │ 常识库校验+交叉验证+AI自审查
    │
    ▼
V2 Web MVP（当前版本）
    │ FastAPI后端（6模块）
    │ 原生HTML/CSS/JS前端（9段通用表单）
    │ 部署上线（Vercel+Render）
    │
    ├── 提交+轮询模式（根治长请求断连）
    ├── 搜索词动态化（删硬编码→按专业方向动态生成）
    ├── 匹配去重升级（名称归一化+URL三重去重）
    ├── 用户画像表单通用化（覆盖6大学科40+技能领域）
    ├── 免费试用+用户自带Key（多平台）
    ├── 双模式（发现/定向调研）
    ├── 导入调研（粘贴微信报告→二次深度分析）
    └── 管理员体系（数据看板+维护模式+用量追踪）
```

### 关键设计决策


| 决策                  | 为什么                                    |
| ------------------- | -------------------------------------- |
| 纯原生HTML/CSS/JS，不用框架 | 部署简单（Vercel直接托管静态文件），零构建步骤，另一个AI也能直接看懂 |
| 提交+轮询而非WebSocket    | Render免费版不支持WebSocket长连接，轮询更稳定         |
| 用户Key存浏览器不落服务器      | 安全+合规，避免存储他人密钥的法律风险                    |
| 访问控制层与匹配引擎解耦        | 后续改登录系统只需换access_check()，引擎不动          |
| 多平台AI兼容（非仅DeepSeek） | 用户可选择自己已有的平台Key，降低使用门槛                 |
| 服务端5元预算上限           | 防止被刷爆，超限后自动引导用户用自己的Key                 |
| 管理员后门 ?admin=       | 开发者自己随时可用，不受任何限制                       |
| DuckDuckGo+Bing双搜索  | 免费的搜索方案，避免付费搜索API                      |


### 项目当前状态（0518）

- ✅ 前端/后端代码完整，线上运行正常
- ✅ 16人试用反馈良好
- ✅ 免费试用+多平台Key机制运行正常
- ✅ 数据看板+用量追踪运行正常
- ✅ 维护模式可正常开关
- ⏳ 邀请码系统已设计完成，待实现

---

## 十三、踩坑记录 &amp; 开发复盘

> 以下是小雷从零搭建这个网站过程中踩过的所有坑。每个坑都花了至少 1-2 小时排查。**如果你要改代码，先看这一章，能省很多时间。**

---

### 🔥 致命级（导致网站完全不可用）

#### 坑1：本地跑后端 + Tunnel 暴露 = 噩梦架构

**现象**：5/9-5/11 三天内，网站反复挂掉。每次电脑重启、休眠、断网后，用户就无法访问。

**根因**：后端跑在本地 `localhost:8000`，通过 Cloudflare Quick Tunnel 暴露临时 URL 给前端。Tunnel URL 每次重启都变，需要手动改 `app.js` 再 push。

**日志里 Tunnel/URL/重启 出现了 20+ 次。**

**教训**：
- 能放云端就放云端，Render 免费 750h/月够用
- 不要依赖临时隧道做生产环境
- 最终方案：后端迁到 Render → 固定域名 → 一劳永逸

---

#### 坑2：DeepSeek API Key 泄露到 GitHub

**现象**：5/11 发现 API Key `sk-6dfb...` 明文出现在 GitHub 仓库的 README.md 历史中。

**根因**：早期测试时把 Key 硬编码在代码里，commit 后 push 到了公开仓库。

**解决**：
1. 去 DeepSeek 平台删除旧 Key，创建新 Key
2. 新 Key 存在 Render 环境变量，代码里只读环境变量
3. `.gitignore` 加 `backend/.env` 和 `backend/data/`
4. 旧 Key 已失效，即使有人翻 Git 历史也没用

**教训**：API Key 永远放环境变量，永远不进 Git。一旦泄露，立刻换 Key（不是删 commit，是换 Key）。

---

#### 坑3：匹配接口长请求频繁超时断连

**现象**：匹配需要 60-180 秒，前端直接 POST 同步等待，Tunnel 对长连接不稳定，频繁断开返回 `Failed to fetch`。

**根因**：单次长请求模式 + Cloudflare Tunnel 长连接不稳定。

**解决（架构级修复）**：把匹配接口从「单次长请求」改为「提交 + 轮询」模式：
```
POST /api/match → 立即返回 {task_id, status:"queued"}
GET /api/match/{task_id} → 前端每2秒轮询
  status: "queued" → "processing" → "done"
```
同时加了并发控制（`asyncio.Semaphore(5)`）、任务超时清理（30分钟）、排队透明显示。

**教训**：任何超过 10 秒的操作都不要用同步等待，提交+轮询更稳定。

---

### ⚠️ 严重级（功能异常但网站不挂）

#### 坑4：换 API Key 时改了本地 .env，网站不生效

**现象**：在本地 `backend/.env` 改了新 Key，重启本地进程，网站还是报 401。

**根因**：后端跑在 Render 云端，不读本地的 `.env` 文件。Render 读的是它自己的 Environment 面板里的变量。

**正确操作**：Render Dashboard → saifu-backend → Environment → 更新 `LLM_API_KEY` → Save → 等重启。

**教训**：这就是另一个 AI 犯的错误——改本地文件对云端服务完全没用。

---

#### 坑5："年级/时间合适度"始终显示"待确认"

**现象**：用户明明填了年级和每周可用时间，匹配结果里的「年级/时间合适度」始终显示"待确认"。

**根因（双源）**：
1. **LLM 匹配**：`engine.py` 提示词缺少年级/时间评估框架，8 个画像字段没传给 LLM
2. **知识库匹配**：`knowledge_base.py` 硬编码了 `"待确认"` 字符串，完全没读用户画像

**修复**：
1. `engine.py` 新增规则 4a（年级/时间评估框架 + 禁止"待确认"）+ 补传 8 个缺失字段
2. `knowledge_base.py` 新增 `_evaluate_grade_time()` 函数，根据年级+每周时间+空闲月份动态生成评估文本

**教训**：硬编码"待确认"是偷懒做法，用户看到会不信任产品。每个字段都要有真实逻辑支撑。

---

#### 坑6：搜索词硬编码导致匹配结果不精准

**现象**：不管用户是什么专业，搜索词都是固定的 8 条 STEM 关键词（数学建模、电子设计、机械创新...），导致商科/艺术/医学专业的学生匹配结果全是理工科比赛。

**根因**：`search.py` 硬编码了 8 条搜索词，没有根据用户专业方向动态生成。

**修复**：改为按 6 个专业方向（人文/理科/工科/商科/艺术/医学）动态生成搜索查询，修复后商科 STEM 占比 29%→0%，艺术 50%→17%。

**教训**：不要把测试数据当生产逻辑，硬编码会随着用户多样化而暴露问题。

---

#### 坑7：去重逻辑太保守，匹配结果有重复比赛

**现象**：同一个比赛（如"挑战杯"），因为名称里多一个括号缩写或多一个标点，就被当成两个不同比赛推荐。

**根因**：原名归一化函数 `_normalize_name` 太保守——不删括号内容、不删年份的"年"字、不删中间点。

**修复**：激进重写归一化函数（删括号+年份+标点+前后缀），加三层去重（registration_url / official_url / source_url），resources 列表也去重。

**教训**：去重不能只靠名称，URL 是更强的唯一标识。

---

### ⚡ 中等级（功能可用但有困扰）

#### 坑8：一键清空按钮没真正清空数据

**现象**：用户点「🔑 设置密钥」弹窗里的清除按钮，只清空了界面显示，localStorage 里的 Key 还在。

**修复**：清除按钮改为真正清空所有相关字段（apiKey + baseURL + model + localStorage），加 👁️ 显示/隐藏密码切换，用 toast 替代 alert。

---

#### 坑9：401 鉴权失败时前端只显示"错误"，没引导用户自备 Key

**现象**：服务端 Key 余额不足返回 401，前端只显示泛化的"服务器错误"，用户不知道可以输入自己的 Key 继续用。

**修复**：401 鉴权失败纳入"破产提示"关键词，触发弹窗引导用户走自带密钥通道。

---

#### 坑10：Vercel 频繁 push 被限速 24 小时

**现象**：5/10-5/11 频繁改代码频繁 push，Vercel 触发部署频率限制，24 小时内不能更新前端。

**教训**：攒一批改动一起 push，不要改一行就 push 一次。被限速不影响已上线的网站，只是不能部署新代码。

---

#### 坑11：导出 PDF/HTML 文件名缺少用户名

**现象**：导出文件统一叫 `赛赋-调研报告.pdf`，用户下载后不知道是谁的。

**修复**：从调研结果中自动读取用户名，文件名变为 `赛赋-调研报告-小雷.pdf`。

---

#### 坑12：Windows CMD GBK 编码不支持 emoji

**现象**（开发早期）：CLI 原型输出 emoji 时报编码错误。

**修复**：加 `sys.stdout.reconfigure(encoding="utf-8")`。

---

### 💡 经验总结（给接手的 AI）

1. **部署先做对，再做多**——小雷在隧道救火上花的时间够部署 10 次 Render 了
2. **API Key 三角原则**：只在平台创建 → 只在环境变量存储 → 只在代码里读环境变量
3. **长请求必须轮询**——不要试图用 WebSocket 或超长超时，提交+轮询最稳
4. **改环境变量前先确认服务跑在哪**——改本地 `.env` 对 Render 云端没用
5. **不要硬编码用户会看到的内容**——"待确认""未知"这种占位符早晚会被用户发现
6. **多平台 AI 并行开发效率爆炸**——三个聊天窗口同时改搜索引擎/知识库/前端，一个人当三个人用
7. **免费服务够用但有限制**——Render 15分钟休眠、Vercel 限速、DuckDuckGo 搜索不稳定，都是已知边界

---

## 十四、已知待优化点

以下是开发者（小雷）提出的可能需要优化的方向：

1. **前端代码过长**：`app.js` 2203行单文件，可拆分模块化
2. **邀请码系统**：已设计但未实现（需求文档在 `需求文档-邀请码系统.md`）
3. **匹配速度**：30-60秒较长，可考虑并行搜索+流式返回
4. **错误处理**：部分异常场景的提示不够友好
5. **移动端体验**：表单在手机上交互可以更流畅
6. **代码重复**：匹配/定向调研/导入调研三个流程有大量重复代码
7. **安全性**：管理员Hash硬编码在前后端代码中，可考虑全走环境变量
8. **Render休眠**：15分钟无请求会休眠，首次唤醒有冷启动延迟（已配 GitHub Actions keep-alive 缓解）
9. **Vercel部署限速**：频繁push会被限速24小时

---

## 十五、重要密码/密钥速查


| 项目               | 值/位置                                                                                           |
| ---------------- | ---------------------------------------------------------------------------------------------- |
| 正式域名            | [https://saifu.asia](https://saifu.asia)（阿里云 ¥8/年，DNS→Vercel）                                |
| 管理员密码            | `xiaolei0207`                                                                                  |
| 管理员Hash          | `fea2b9dcfc927a0c9d6fad5781f64b60754dce0ea76bbeca9eac202c553b049f`                             |
| DeepSeek API Key | Render环境变量 `LLM_API_KEY`（不在代码中）                                                                |
| GitHub用户名        | guolei95                                                                                       |
| 前端地址             | [https://saifu.vercel.app](https://saifu.vercel.app)                                           |
| 后端地址             | [https://saifu-backend-pk86.onrender.com](https://saifu-backend-pk86.onrender.com)             |
| 数据看板             | [https://saifu-backend-pk86.onrender.com/admin](https://saifu-backend-pk86.onrender.com/admin) |
| Render控制台        | [https://dashboard.render.com](https://dashboard.render.com) → saifu-backend                   |
| Vercel控制台        | [https://vercel.com/guolei95](https://vercel.com/guolei95)                                     |
| 阿里云DNS控制台      | [https://dns.console.aliyun.com](https://dns.console.aliyun.com) → saifu.asia                |
| 预算上限             | ¥5（环境变量 SAIFU_BUDGET_CAP=5）                                                                    |
| 免费试用次数           | 3次（app.js const FREE_LIMIT=3）                                                                  |


---

*文档创建：2026-05-18 | 项目：赛赋 SaiFu 智能竞赛匹配平台*
*本文档为 AI 可读的技术全貌，写给另一个写代码能力强的 AI 用于理解和优化项目。*