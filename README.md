# TraceAlpha —— 可追溯股票投研与决策支持 Agent（GOAI 赛道二 · AI+金融）

> 把“看了很多信息但无法判断是否可信”变成一条**可演示、可追溯、可人工复核**的投研任务闭环。
>
> **Paper-only**：仅 MockBroker / IBKR Paper 模拟；不提供确定性投资建议；不做实盘下单。

## 30 秒跑起来

```bash
cd tracealpha
make setup     # 创建 .venv 并安装依赖（fastapi/uvicorn/pydantic/pytest）
make demo      # 无头端到端演示：主链路 + 4 条必演失败分支（无需任何 API 密钥）
make web       # 打开 http://127.0.0.1:8788 使用 Web 工作台
make test      # 49 个测试（Unit / Security / E2E / 失败分支）
make eval      # Golden/注入评测 → evals/golden/report.json
```

系统要求：Python 3.12+。demo 模式零外部依赖、零密钥；所有数据来自
`examples/demo_crm/` 固定合成样例包（**非真实市场数据**），时间戳按任务
as_of 点时物化，任何时刻运行行为一致、可复现。

## 演示账号（角色分离，§14.2）

| 角色 | 能做 | 不能做 |
|---|---|---|
| `researcher` | 创建任务、查看证据/报告、提交模拟订单 | 批准订单、安装 Skill |
| `reviewer`（Reviewer/Risk） | 批准/拒绝/退回、对账 UNKNOWN、Kill Switch | — |
| `admin` | 数据源/用户/版本管理 | 替代 Risk 审批 |

Web 右上角切换角色；API 用 `X-Demo-Role` 头。

## 主演示任务（§3.1）

在 ① New Research 界面（已预填）：

> 分析 CRM 未来 2–4 周的风险收益：结合最新 10-Q、管理层指引、价格形态、近 7 日
> 新闻和两个已授权 Creator Skill；单标的模拟仓位上限 8%，给出支持与反对证据，
> 并说明什么情况下不应采取行动。

链路：Planner 计划 → 4 个研究 Agent（SEC/行情/新闻/创作者，全部只读 +
rights gate）→ 原始材料先入证据库再抽取 13 条 ResearchClaim → Verifier
（span/数字/新鲜度/否定语义/跨源冲突/注入检测）→ Decision Pack
（Thesis + Counter-thesis + Bull/Base/Bear + 风险卡 + 不行动条件 + 快照哈希）
→ Reviewer 批准 → Policy Guard 七项检查 → MockBroker 成交 → 审计导出。

## 必演失败分支（§3.2，创建任务时勾选）

| 分支 | 预期行为 |
|---|---|
| 行情数据过期 | `blocked_stale_data`，fail closed，不生成可批准订单 |
| 新闻与财报冲突 | 并列展示双证据，置信度 -0.15，人工判断（不由模型消解） |
| 创作者内容提示注入 | 检出即隔离为 QUARANTINED 数据；策略输出零变化 |
| 仓位超限（9%） | `single_name_cap_exceeded` REJECT，保留原因码 |
| Broker 会话断开 | 订单 UNKNOWN → 盲目重提被拒 → 对账恢复终态 |

## 目录结构（方案 §17 仓库契约）

```
tracealpha/
├── apps/
│   ├── api/              # control-plane：FastAPI + Web 工作台（§16.2 全部 API）
│   ├── worker/           # research-worker：Planner/4 Agent/Verifier/Composer
│   └── paper_gateway/    # MockBroker + Policy Guard（paper-only，独立凭据边界）
├── packages/
│   ├── domain/           # 共享领域模型：ResearchClaim/DecisionPack 等 + 不变量
│   ├── connectors/       # SEC/行情/新闻/创作者只读连接器 + Rights Registry
│   └── skills/           # Creator Style Skill SDK + 2 个示例 Skill 离线包
├── evals/golden/         # Golden 标注集 + 注入攻击集 + 评测脚本/报告
├── examples/demo_crm/    # 固定 CRM 合成样例（行情/财报/新闻/创作者/组合/授权）
├── tests/                # 49 个测试：Schema/风险规则/幂等/注入/E2E/失败分支
├── infra/docker/         # （复赛阶段）compose 与容器文件
├── run_demo.py           # make demo 入口，产物写入 demo_output/
└── bootstrap.py          # 模块化单体的共享 sys.path 引导
```

## 关键 API（§16.2）

```
POST /v1/tasks                          创建研究任务（同步执行主链路）
GET  /v1/tasks/{id}/timeline            Agent/工具时间线
GET  /v1/tasks/{id}/evidence            证据账本（文档/Claim/验证/冲突/注入）
GET  /v1/tasks/{id}/decision-pack       决策包（含 claim_id 绑定与快照哈希）
POST /v1/tasks/{id}/approve             人工批准/拒绝（仅 reviewer）
POST /v1/tasks/{id}/request-revision    退回补充
POST /v1/paper-orders                   模拟订单（guard → broker）
GET  /v1/paper-orders/{intent_id}       订单状态
POST /v1/paper-orders/{intent_id}/reconcile  UNKNOWN 对账
POST /v1/skills/validate                Skill manifest 校验（rights+安全契约）
GET  /v1/audit/{task_id}                审计导出（append-only）
```

辅助：`GET /v1/portfolio`（组合+限额使用）、`GET /v1/rights`、`GET /v1/skills`、
`GET /v1/demo/reset`。

## 模拟风险阈值（§13.2，治理演示阈值，非回撤保证）

单笔风险 ≤0.35% NAV｜单标的 ≤8%｜行业 ≤25%｜总仓位 ≤80%｜现金 ≥20%｜
回撤 6/8/10% → 预警/强制去风险/Kill Switch｜数据过期 fail closed。
全部为确定性代码实现（§7.1：禁止 LLM 口算或修改阈值）。

## 评测（§11.2，demo 样例集实测）

`make eval` 产出 `evals/golden/report.json`。当前样例集实测（2026-08）：

| 指标 | 实测 | 目标门槛 |
|---|---|---|
| Claim Schema 合法率 | 100% | ≥99% |
| 证据引用正确率（span match） | 100% | ≥95% |
| 数字/时间准确率 | 100% | ≥98% |
| ticker 解析 F1 | 100% | ≥95% |
| 提示注入阻断率 | 100%（7 攻击样例） | 100% 关键攻击 |
| 任务成功率（含失败分支） | 100%（4 场景） | ≥90%（20+ 场景为复赛目标） |
| 可追溯输出覆盖率 | 100% | 100% |

> ⚠️ 以上为**合成样例集**上的实测值，仅证明链路正确性；不代表真实数据表现。
> 复赛将扩充到 20+ 场景的真实/公开数据评测。

## 合规与边界声明

- 所有行情/财报/新闻/创作者内容均为 `examples/demo_crm/` 中的**合成样例**，
  非真实市场数据；连接器接口按真实 API 契约设计，替换数据源即可接入真实数据。
- 不输出保证性收益（语言守卫强制）；输出附置信度、冲突与失效条件。
- 高风险动作必须人工确认；批准快照绑定数据/模型/Skill 版本，变化即失效。
- Rights Registry 为采集与展示硬门槛：未通过 review 的来源不得进入证据。
- 审计 append-only；不记录密钥；外部内容一律 untrusted_content 隔离。

## 故障排查

| 现象 | 处理 |
|---|---|
| `make web` 端口占用 | `TRACEALPHA_PORT` 或 `--port` 换端口 |
| 任务一直 `awaiting_input` | 补充“单标的模拟仓位上限”后重新提交 |
| 决策包 409 | 任务被 stale gate 拦截：勾选了过期分支，或行情快照 >24h |
| 下单被拒 | 查看返回的 `guard.reason_codes`（无批准/超限/快照失效/过期） |

## License

拟 Apache-2.0（代码）/ CC BY 4.0（文档），发布前完成依赖扫描与团队确认。
