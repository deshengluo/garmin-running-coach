# Garmin Running Coach（佳明跑步教练技能）

[English README](./README.md)

一个符合 [Agent Skills](https://agentskills.io) 开放标准的开源跑步教练技能包，适用于 Antigravity、Claude Code、Codex、WorkBuddy 等 AI Agent。

与市面上死板的“16 周固定 PDF/Excel 模板”不同，**本 Skill 最大的特点就是「根据真实数据灵活调整计划」**：首次读取跑者近 **1 年（365 天）** 的佳明数据摸清耐力底子与个人恢复基线，默认生成未来 **3 周的滚动推荐训练计划**，并支持**每天起床后定时任务用昨晚睡眠/HRV 决定当天课表要不要调整**，以及**每次跑后拉取最新数据决定 3 周计划要不要变更**——**全部 Python 脚本仅依赖标准库，零第三方依赖，全程剥离 GPS 坐标与账户凭据**。

---

## 核心特色：根据数据灵活调整计划

- **看 1 年底子，默认排 3 周滚动计划**：读取近 **1 年（365 天）** 的跑步与恢复历史（全年 12 个月连续性、季节波动、历史最长距离、365 天/90 天/28 天个人基线），默认只精细推荐未来 **3 周** 课表，不把远期计划写死，始终留出动态调整空间。
- **每天起床后定时晨检（决定当天这堂课要不要调整）**：强烈建议将其配置为**每日定时任务**（例如每天起床后 15–30 分钟、手表同步完昨晚睡眠后自动运行）。AI 自动拉取最新数据，结合**昨晚睡眠时长/得分、夜间 HRV、晨起静息心率（RHR）**，直接给出今日决策：
  - 🟢 **照常执行**：恢复达标，按配速 + 心率/RPE 双锚定开跑；
  - 🟡 **降级调整**：昨晚睡差或恢复略降，自动把强度课改为轻松跑或缩短距离；
  - 🔴 **改休息（不补课）**：严重缺觉、HRV 骤降 + 静息心率反弹或身体不适，直接改休息并平滑调整后续安排。
- **每次跑后拉数据复盘（决定 3 周计划要不要变更）**：跑完步同步佳明后，一键拉取最新数据，结合本趟实测配速、心率漂移、ACWR 负荷比以及跑后 24–48 小时延迟体感，动态判断未来 **3 周推荐训练计划** 是维持原节奏、小幅进阶，还是提前减量/切入无痛试跑期。

---

## 核心功能

- **官方 Personal API 一键采集脚本（`fetch_garmin.py`，小白首选）**：使用佳明官方只读 **Personal API Key**（支持国际区 `connect.garmin.com` 与中国区 `connect.garmin.cn`，**无需打开浏览器控制台贴代码，也无需交出账号密码**）。支持首次拉取 **1 年（365 天）** 完整底子，也支持每日晨检/跑后复盘的 **14 天极速拉取**；自动换取 24 小时 Bearer Token、按 28 天分片拉取跑步活动与每日恢复指标（静息心率、HRV、睡眠、身体电量、压力、VO2 Max），自动剥离所有 GPS 与位置字段，并支持 `--analyze` 一条命令直接出分析报告。
- **纯标准库训练与恢复分析器（`analyze_runner.py`）**：支持解析 `fetch_garmin.py` / `collect_garmin.js` 导出的 JSON、佳明网页导出的活动 CSV（同时兼容英文与中文表头），以及单次跑步 TCX 文件（同样剥离 GPS）。计算 **1 年（12 个月）** 与 **近 90 天（12 周）** 跑量/次数/最长距离/配速/心率趋势、周环比变化、ACWR（7 天 vs 28 天）、强度/心率区间分布、有氧效率（EF）趋势以及 7 天 vs 28/90/365 天恢复基线对比。
- **身高体重自动校验（30 天时效门控）**：自动读取佳明个人资料身高与称重记录（`/userprofile-service/userprofile/settings` 与 `/weight-service/weight/range/...`）；如缺少身高/体重，或最新体重记录**早于 1 个月（> 30 天）前**，会自动提示跑者输入当前身高和体重，重算 BMI 并用于评估关节负荷。
- **详细单文件 HTML 当前情况分析报告（`report.html`）**：当前情况评估默认产出不依赖外部 CDN、支持打印的**详细 HTML 文档**（包含身高/体重/BMI 卡片、近 12 个月与近 12 周 SVG 趋势图、80/20 强度分布、有氧效率趋势、7/28/90/365 天完整恢复基线对比表、事实分层诊断、红旗警报与 3 周逐日课表），同时 `.ics` 日历、`.csv` 课表和滚动日志等其他产物保持不变。
- **佳明日历一键导入（`export_garmin_workouts.py` + `sync_garmin_calendar.js`）**：将生成的 3 周课表（`plan.json`）转为标准佳明结构化跑步课程（含热身/主课/冷身步骤及心率或配速目标），经用户二次确认后安全导入佳明网页日历（兼容中国区 `.cn` 与国际区 `.com`）；内置 `dryRun` 冲突预检（默认跳过已有课表不覆盖）与写后自动复查日期和次数，同步手表即可带目标提醒开跑。
- **滚动带训工作区（`update_logs.py`）**：维护本地 `current-status.md`、`running-log.csv`（按 `activity_id` 或开始时间去重，支持原行补录 24–48 小时延迟体感而不重复累计跑量）与 `recovery-log.csv`（按佳明日期每日一行 upsert）。
- **安全与科学执教规范**：严格区分测量数据、跑者自述与教练推测；内置红旗安全阈值（刺痛/代偿、HRV 骤降+静息心率反弹、严重睡眠不足、异常心率/胸闷头晕）；使用配速 + 心率/RPE 双锚定处方；遵守不补课与降级规则。
- **进阶浏览器脚本备选（`collect_garmin.js`）**：仅作高级可选方案保留，供具备浏览器自动化能力的 Agent 或需要补采网页专属指标（如 Training Status / Training Readiness）的进阶用户使用。

---

## 安装方式

提供 **脚本安装**（终端一键安装）与 **AI 提示词安装**（直接发给你的 AI 助手自动安装）两种方式。

### 方式一：脚本安装

#### 1) 一行远程脚本安装（macOS / Linux）

在你的目标项目根目录运行，默认安装到**当前项目目录**（同时适配 Antigravity、Claude Code、Codex 和 WorkBuddy）：

```bash
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach
```

也可以按需指定单个 Agent 或改为全局安装：

```bash
# 仅安装到当前项目的指定 Agent 目录（antigravity | claude | codex | workbuddy | all）
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --target antigravity

# 可选：安装到全局技能目录（跨所有项目生效）
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --scope global
```

#### 2) 克隆仓库后运行 `./install.sh`（或使用 `npx skills`）

```bash
git clone https://github.com/deshengluo/garmin-running-coach.git
./garmin-running-coach/install.sh --project-dir /path/to/your-project
```

如果你使用通用 Agent Skills CLI，也可以一行安装：

```bash
npx skills add deshengluo/garmin-running-coach
```

#### 脚本默认安装路径

- **Antigravity**：`<项目>/.agents/skills/garmin-running-coach`（默认）或 `~/.gemini/config/skills/garmin-running-coach`（`--scope global`）
- **Claude Code**：`<项目>/.claude/skills/garmin-running-coach`（默认）或 `~/.claude/skills/garmin-running-coach`（`--scope global`）
- **Codex**：`<项目>/.codex/skills/garmin-running-coach`（默认）或 `~/.codex/skills/garmin-running-coach`（`--scope global`）
- **WorkBuddy**：`<项目>/.workbuddy/skills/garmin-running-coach`（默认）或 `~/.workbuddy/skills/garmin-running-coach`（`--scope global`）

### 方式二：使用提示词让 AI 自动安装

直接复制下面这段提示词，发送给你的 AI 助手（Antigravity、Claude Code、Codex、WorkBuddy 等）即可完成安装与自检：

```text
请帮我从 https://github.com/deshengluo/garmin-running-coach 安装 `garmin-running-coach` 这个 skill（默认安装到当前项目目录下的 skills 目录；只有我明确要求全局安装时才装到用户全局目录）：
1. 拉取该仓库（或执行其中的 `install.sh` 脚本），将 `skills/garmin-running-coach` 安装到当前项目对应的技能目录（例如 Antigravity 的 `.agents/skills/garmin-running-coach`、Claude Code 的 `.claude/skills/garmin-running-coach`、Codex 的 `.codex/skills/garmin-running-coach` 或 WorkBuddy 的 `.workbuddy/skills/garmin-running-coach`）。
2. 检查安装目录下是否存在 `SKILL.md`、`scripts/fetch_garmin.py` 和 `scripts/analyze_runner.py`，并运行 `python3 <安装路径>/scripts/analyze_runner.py --help` 确认零依赖可正常执行。
3. 不要向我索要佳明账号密码，也不要改动我已有的个人文件。完成后告诉我安装路径以及如何开始使用。
```

---

## 快速上手（小白 3 步）

1. **生成佳明官方只读 Personal API Key（约 30 秒）**：
   - 打开 [中国区 Personal API Key 设置页](https://connect.garmin.cn/app/settings/personalApiToken) 或 [国际区 Personal API Key 设置页](https://connect.garmin.com/app/settings/personalApiToken)。
   - 点击 **创建密钥（Create Key）**，选择有效期并复制密钥（仅完整显示一次）。
2. **一条命令拉取并分析近 1 年（365 天）数据**（首次建档用 `--days 365`，日常晨检或跑后复盘用 `--days 14`）：
   ```bash
   export GARMIN_PERSONAL_API_KEY="粘贴你的Key"

   # 首次建档：拉取近 1 年（365 天）数据 -> 生成默认 3 周推荐训练计划
   python3 skills/garmin-running-coach/scripts/fetch_garmin.py \
     --region auto \
     --days 365 \
     --workspace runner-workspace \
     --analyze

   # 每日起床晨检 / 跑后复盘：极速拉取近 14 天最新数据
   python3 skills/garmin-running-coach/scripts/fetch_garmin.py \
     --region auto \
     --days 14 \
     --details-limit 5 \
     --workspace runner-workspace \
     --analyze
   ```
   *（零配置兜底：如不想生成 Key 或中国区 Personal API 临时波动，可在佳明网页端「活动 → 导出 CSV」下载 `Activities.csv`，再运行 `analyze_runner.py --input Activities.csv --out-json runner-workspace/analysis.json --out-md runner-workspace/analysis.md`。）*
3. **生成可视化 HTML 报告与 ICS/CSV 课表（默认 3 周滚动计划）**：
   ```bash
   python3 skills/garmin-running-coach/scripts/render_report.py \
     --analysis runner-workspace/analysis.json \
     --plan skills/garmin-running-coach/examples/sample-plan.json \
     --out-html runner-workspace/report.html \
     --out-ics runner-workspace/plan.ics \
     --out-csv runner-workspace/plan.csv
   ```
4. **配置「每日起床定时晨检」与「跑后动态调课」（强烈推荐）**：
   - **每天起床后定时任务**（可在支持的 AI 工具中通过 `/schedule`、WorkBuddy 定时任务或系统 cron 设在起床后 15–30 分钟自动执行）：
     ```text
     每天早上起床后执行一次晨检：使用 `garmin-running-coach` 拉取我最近 14 天的佳明数据，重点结合昨晚睡眠时长/得分、夜间 HRV 和晨起静息心率，对照 `runner-workspace/current-status.md` 中的今日课表，明确告诉我今天这堂课是照常执行、降级调整还是改休息（不补课），并更新恢复日志和近况。
     ```
   - **跑后拉数据决定 3 周计划要不要变更**（每次跑完同步手表后发给 AI）：
     ```text
     我刚跑完步并同步好佳明数据了。请用 `garmin-running-coach` 拉取我最近 14 天的数据，记录本次跑步并结合配速、心率漂移、近期负荷与我的体感，评估未来 3 周的推荐训练计划是否需要调整。
     ```
5. **将生成课表导入佳明日历（同步到手表）**：
   ```bash
   python3 skills/garmin-running-coach/scripts/export_garmin_workouts.py \
     --plan runner-workspace/plan.json \
     --out-json runner-workspace/garmin-workouts.json \
     --out-md runner-workspace/garmin-import-preview.md
   ```
   核对预览表后，由具备浏览器能力的 Agent 在你已登录的佳明网页端运行 `scripts/sync_garmin_calendar.js`（先 `dryRun: true` 查冲突 → 确认后写入且不覆盖已有课表 → 自动复查日期和次数 → 打开佳明 App 同步至手表）。
6. **（可选）初始化并更新日常带训日志**：
   ```bash
   python3 skills/garmin-running-coach/scripts/update_logs.py init --workspace runner-workspace
   python3 skills/garmin-running-coach/scripts/update_logs.py log-run --workspace runner-workspace --from-analysis runner-workspace/analysis.json
   python3 skills/garmin-running-coach/scripts/update_logs.py log-recovery --workspace runner-workspace --from-analysis runner-workspace/analysis.json
   ```

---

## 运行单元测试

仅需 Python 3.9+ 标准库：

```bash
python3 -m unittest discover -s tests -v
```

---

## 隐私、安全与免责声明

- **医疗免责声明**：本技能基于运动科学常识提供一般性的跑步训练规划与数据整理，**不构成医疗建议、诊断或治疗**。如在跑步或休息时出现胸痛、头晕、黑矇、异常呼吸困难、心律异常或持续加重的关节/肌腱疼痛，请立即停跑并就医。
- **隐私与凭据安全**：切勿向 AI 提供佳明账号密码、Cookie 或验证码；请始终由本人完成登录。所有脚本在导出与分析前都会自动剥离 GPS 经纬度与位置信息。
- **非官方声明**：本项目为独立开源社区项目，与 Garmin Ltd. 及其子公司没有任何从属、合作或官方背书关系。Garmin 和 Garmin Connect 为 Garmin Ltd. 的注册商标。
