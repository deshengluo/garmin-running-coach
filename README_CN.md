# Garmin Running Coach（佳明跑步教练技能）

[English README](./README.md)

一个符合 [Agent Skills](https://agentskills.io) 开放标准的开源跑步教练技能包，适用于 Antigravity、Claude Code、Codex 等 AI Agent。

它能帮助跑者自动采集或导入最近约 90 天的佳明（Garmin Connect）跑步与恢复数据，生成定量评估报告、4–12 周周期化训练计划、单文件可视化 HTML 报告与 ICS/CSV 日历，并支持持续跟进日常训练与延迟反馈记录——**全部 Python 脚本仅依赖标准库，零第三方依赖，且全程剥离 GPS 坐标与账户凭据**。

---

## 核心功能

- **官方 Personal API 一键采集脚本（`fetch_garmin.py`，小白首选）**：使用佳明官方只读 **Personal API Key**（支持国际区 `connect.garmin.com` 与中国区 `connect.garmin.cn`，**无需打开浏览器控制台贴代码，也无需交出账号密码**）。自动换取 24 小时 Bearer Token、按 28 天分片拉取近 90 天跑步活动与每日恢复指标（静息心率、HRV、睡眠、身体电量、压力、VO2 Max），自动剥离所有 GPS 与位置字段，并支持 `--analyze` 一条命令直接出分析报告。
- **纯标准库训练与恢复分析器（`analyze_runner.py`）**：支持解析 `fetch_garmin.py` / `collect_garmin.js` 导出的 JSON、佳明网页导出的活动 CSV（同时兼容英文与中文表头），以及单次跑步 TCX 文件（同样剥离 GPS）。计算 12 周周跑量/次数/最长距离/配速/心率趋势、周环比变化、ACWR（7 天 vs 28 天）、强度/心率区间分布、有氧效率（EF）趋势以及 7 天 vs 28/90 天恢复基线对比。
- **可视化报告与日历导出（`render_report.py`）**：生成不依赖外部 CDN 的单文件 HTML 可视化报告（内嵌 SVG 图表），同时可导出 `.ics` 日历文件与 `.csv` 训练课表。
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
2. **一条命令拉取并分析近 90 天训练与恢复数据**：
   ```bash
   export GARMIN_PERSONAL_API_KEY="粘贴你的Key"
   python3 skills/garmin-running-coach/scripts/fetch_garmin.py \
     --region auto \
     --days 90 \
     --workspace runner-workspace \
     --analyze
   ```
   *（零配置兜底：如不想生成 Key 或中国区 Personal API 临时波动，可在佳明网页端「活动 → 导出 CSV」下载 `Activities.csv`，再运行 `analyze_runner.py --input Activities.csv --out-json runner-workspace/analysis.json --out-md runner-workspace/analysis.md`。）*
3. **生成可视化 HTML 报告与 ICS/CSV 课表**：
   ```bash
   python3 skills/garmin-running-coach/scripts/render_report.py \
     --analysis runner-workspace/analysis.json \
     --plan skills/garmin-running-coach/examples/sample-plan.json \
     --out-html runner-workspace/report.html \
     --out-ics runner-workspace/plan.ics \
     --out-csv runner-workspace/plan.csv
   ```
4. **（可选）初始化并更新日常带训日志**：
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
