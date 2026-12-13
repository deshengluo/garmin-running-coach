# Garmin Running Coach（佳明跑步教练技能）

[English README](./README.md)

一个符合 [Agent Skills](https://agentskills.io) 开放标准的开源跑步教练技能包，适用于 Antigravity、Claude Code、Codex 等 AI Agent。

它能帮助跑者自动采集或导入最近约 90 天的佳明（Garmin Connect）跑步与恢复数据，生成定量评估报告、4–12 周周期化训练计划、单文件可视化 HTML 报告与 ICS/CSV 日历，并支持持续跟进日常训练与延迟反馈记录——**全部 Python 脚本仅依赖标准库，零第三方依赖，且全程剥离 GPS 坐标与账户凭据**。

---

## 核心功能

- **只读网页采集脚本（`collect_garmin.js`）**：在用户自行登录的 `connect.garmin.com`（国际区）或 `connect.garmin.cn`（中国区）浏览器会话中运行。采集近 90 天跑步活动与每日恢复指标（静息心率、HRV、睡眠、身体电量、压力、训练状态/负荷、VO2 Max），对个别接口缺失做优雅降级，按 `activityId`/日期去重，并**自动剥离所有 GPS 经纬度、轨迹与地理位置字段**。
- **纯标准库训练与恢复分析器（`analyze_runner.py`）**：支持解析 `collect_garmin.js` 导出的 JSON、佳明网页导出的活动 CSV（同时兼容英文与中文表头），以及单次跑步 TCX 文件（同样剥离 GPS）。计算 12 周周跑量/次数/最长距离/配速/心率趋势、周环比变化、ACWR（7 天 vs 28 天）、强度/心率区间分布、有氧效率（EF）趋势以及 7 天 vs 28/90 天恢复基线对比。
- **可视化报告与日历导出（`render_report.py`）**：生成不依赖外部 CDN 的单文件 HTML 可视化报告（内嵌 SVG 图表），同时可导出 `.ics` 日历文件与 `.csv` 训练课表。
- **滚动带训工作区（`update_logs.py`）**：维护本地 `current-status.md`、`running-log.csv`（按 `activity_id` 或开始时间去重，支持原行补录 24–48 小时延迟体感而不重复累计跑量）与 `recovery-log.csv`（按佳明日期每日一行 upsert）。
- **安全与科学执教规范**：严格区分测量数据、跑者自述与教练推测；内置红旗安全阈值（刺痛/代偿、HRV 骤降+静息心率反弹、严重睡眠不足、异常心率/胸闷头晕）；使用配速 + 心率/RPE 双锚定处方；遵守不补课与降级规则。

---

## 安装方式

提供 **脚本安装**（终端一键安装）与 **AI 提示词安装**（直接发给你的 AI 助手自动安装）两种方式。

### 方式一：脚本安装

#### 1) 一行远程脚本安装（macOS / Linux）

默认同时安装到 Antigravity、Claude Code 和 Codex 的全局技能目录：

```bash
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach
```

也可以按需指定单个 Agent 或项目级目录：

```bash
# 仅安装到指定 Agent 的全局目录（antigravity | claude | codex | all）
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --target antigravity --scope global

# 仅安装到当前项目目录
curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- --repo deshengluo/garmin-running-coach --target antigravity --scope project --project-dir "$(pwd)"
```

#### 2) 克隆仓库后运行 `./install.sh`（或使用 `npx skills`）

```bash
git clone https://github.com/deshengluo/garmin-running-coach.git
cd garmin-running-coach
./install.sh --target all --scope global
```

如果你使用通用 Agent Skills CLI，也可以一行安装：

```bash
npx skills add deshengluo/garmin-running-coach
```

#### 脚本默认安装路径

- **Antigravity**：`~/.gemini/config/skills/garmin-running-coach`（全局）或 `<项目>/.agents/skills/garmin-running-coach`（项目级）
- **Claude Code**：`~/.claude/skills/garmin-running-coach`（全局）或 `<项目>/.claude/skills/garmin-running-coach`（项目级）
- **Codex**：`~/.codex/skills/garmin-running-coach`（全局）或 `<项目>/.codex/skills/garmin-running-coach`（项目级）

### 方式二：使用提示词让 AI 自动安装

直接复制下面这段提示词，发送给你的 AI 助手（Antigravity、Claude Code、Codex 等）即可完成安装与自检：

```text
请帮我从 https://github.com/deshengluo/garmin-running-coach 安装 `garmin-running-coach` 这个 skill（默认安装到当前 AI 工具的全局 skills 目录；如果我指定了当前项目，就安装到项目级 skills 目录）：
1. 拉取该仓库（或执行其中的 `install.sh` 脚本），将 `skills/garmin-running-coach` 安装到对应的技能目录（例如 Antigravity 的 `~/.gemini/config/skills/garmin-running-coach`、Claude Code 的 `~/.claude/skills/garmin-running-coach` 或 Codex 的 `~/.codex/skills/garmin-running-coach`）。
2. 检查安装目录下是否存在 `SKILL.md` 和 `scripts/analyze_runner.py`，并运行 `python3 <安装路径>/scripts/analyze_runner.py --help` 确认零依赖可正常执行。
3. 不要向我索要佳明账号密码，也不要改动我已有的个人文件。完成后告诉我安装路径以及如何开始使用。
```

---

## 快速上手

1. **获取数据**：
   - **浏览器方式**：由你自己在浏览器中登录 [connect.garmin.com](https://connect.garmin.com) 或 [connect.garmin.cn](https://connect.garmin.cn)，随后在开发者工具 Console 中运行 [`skills/garmin-running-coach/scripts/collect_garmin.js`](./skills/garmin-running-coach/scripts/collect_garmin.js)（或由 Agent 在你已登录的浏览器标签页中执行）。
   - **手动导出兜底**：在佳明网页端手动导出活动 CSV。
2. **分析近 90 天训练与恢复**：
   ```bash
   python3 skills/garmin-running-coach/scripts/analyze_runner.py \
     --input path/to/garmin-export.json \
     --out-json runner-workspace/analysis.json \
     --out-md runner-workspace/analysis.md
   ```
3. **生成可视化 HTML 报告与 ICS/CSV 课表**：
   ```bash
   python3 skills/garmin-running-coach/scripts/render_report.py \
     --analysis runner-workspace/analysis.json \
     --plan skills/garmin-running-coach/examples/sample-plan.json \
     --out-html runner-workspace/report.html \
     --out-ics runner-workspace/plan.ics \
     --out-csv runner-workspace/plan.csv
   ```
4. **初始化并更新日常带训日志**：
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
