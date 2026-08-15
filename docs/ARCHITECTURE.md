# 架构与方案映射（v2.0 技术方案 → Demo 实现）

> 权威方案：《TraceAlpha_GOAI金融Agent_技术与架构方案_v2.0》。本文件说明 Demo 中
> 每条方案要求落在哪个模块，以及哪些是 Demo 简化、哪些留待复赛。

## 部署单元（§5.1）→ 模块化单体（§5.2）

| 方案部署单元 | Demo 模块 | 简化说明 |
|---|---|---|
| control-plane | `apps/api`（FastAPI + 内存 Store + 静态工作台） | 生产为 PostgreSQL 16 + pgvector；demo 内存态，重启即复位 |
| research-worker | `apps/worker`（Planner/4 Agent/Verifier/Composer） | 同步执行；生产为 Redis+Celery 队列 + 检查点恢复 |
| paper-gateway | `apps/paper_gateway`（PolicyGuard + MockBroker） | 同进程调用，保留独立权限边界与审计；IBKR Paper 为复赛增强 |

## Agent 职责（§6）

| Agent | 实现 | 允许的工具 |
|---|---|---|
| Planner | `worker/pipeline.plan_task` | 约束识别 + 追问 + 计划；不访问券商 |
| Filing Agent | `worker/pipeline` Step1 + `connectors.SecConnector` | SEC/IR 只读 |
| Market Agent | Step2 + `connectors.MarketConnector` | 行情只读；快照新鲜度硬校验 |
| News/Event Agent | Step3 + `connectors.NewsConnector` | 授权 RSS 只读；7 日点时窗口 |
| Creator Agent | Step4 + `connectors.CreatorConnector` + `skills` | 仅授权来源；注入隔离；Style Skill 只输出带 expiry 的 Signal |
| Verifier | `worker/verifier` | span/数字/否定/新鲜度/点时/冲突/滞后标签 |
| Decision Composer | `worker/composer` | 只消费已验证对象；语言守卫；abstain；snapshot_hash |

## 模型路由（§7.1）

Demo 全链路为**确定性代码**（抽取映射 + 规则信号），对应方案中“数值计算与风险规则
= 确定性代码、禁止 LLM 口算”的路线；LLM 调用点（Claim 初抽取/复核/报告组织）在
demo 中以固定样例映射替代，接入点见 `worker/extraction.py` 头注与 `.env.example`。

## 数据与授权（§9）

- 点时三元组 published/available/retrieved：`connectors._materialize`
- Rights Registry 硬门槛：`connectors/registry.py`（未过审来源不得入证据）
- 13F 滞后标签：`domain.ResearchClaim.delay_lag_days` + verifier `lag_labelled` 检查
- 样例包：`examples/demo_crm/`（全部合成，非真实数据）

## Skill 安全契约（§8.2）

`skills/skill.py::SkillValidator`：manifest Schema、禁止能力（order_tool/network/
filesystem/broker_credential/dynamic_exec）、rights 门槛、漂移 halted 拦截。

## Policy Guard（§13）

- 人工确认门：approval 必须存在/approved/未失效/快照哈希一致/4h 有效（`guard.check_approval`）
- 风险阈值：§13.2 全表（单笔 0.35% NAV、单标的 8%、行业 25%、总仓 80%、现金 20%、回撤 6/8/10、数据过期 fail closed）
- 幂等与 UNKNOWN：`gateway/broker.py`（同 key 复用、盲目重提拒绝、对账确定性恢复）

## 安全工程（§14）

- 提示注入：`worker/injection.py` 六类模式，检出即 QUARANTINED（仅数据，零行为影响）
- 工具隔离：连接器全部只读 + rights gate + allowlist 命名
- 角色：researcher/reviewer/admin，批准仅 reviewer（API `X-Demo-Role` + UI 切换）
- 审计：`domain.AuditEvent` append-only；导出 `GET /v1/audit/{task_id}`

## 与方案的差距（复赛 TODO）

1. PostgreSQL/pgvector + 队列 + 检查点恢复（现为内存同步）
2. 真实数据连接器（SEC EDGAR API、行情供应商）与 LLM 抽取通道（现为样例映射）
3. Next.js 独立前端（现为服务端内置单页工作台）
4. IBKR Paper 适配器（现为 MockBroker；接口已按 Adapter 契约留位）
5. Docker Compose + `make demo-live-data`（现为 `make demo` 样例模式）
6. 评测扩到 20+ 场景与 Golden 人工标注集扩充（现 13 Claim + 7 攻击 + 4 场景）
