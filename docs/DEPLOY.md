# 部署 Runbook（对外 Demo）

> 目标：评委打开一个 URL 就能操作 TraceAlpha 工作台。
> 架构匹配：单常驻容器（内存态 + MockBroker），无需数据库，无需任何 API 密钥。

## 一、平台选择（结论先行）

| 平台 | 适配度 | 说明 |
|---|---|---|
| **阿里云/腾讯云轻量服务器（香港区域）** | ★★★★★ 推荐 | 大陆访问快、免 ICP 备案、常驻容器完美匹配当前架构 |
| 境内区域（北京/上海/杭州） | ★★★★ | 最快，但自定义域名需 ICP 备案（1–2 周，赶不上赛程）；可直接用 `IP:8788` 演示规避备案 |
| Railway / Render / Fly.io | ★★★ | 常驻容器架构匹配，但境外节点大陆访问慢，适合自测 |
| Hugging Face Spaces | ★★★ | 免费、Docker 支持，hf.space 大陆可达性不稳定 |
| Vercel | ★ | **不推荐**：Serverless 无状态 vs 本 Demo 跨请求内存态；`*.vercel.app` 大陆时通时断 |

> 复赛规则接受「可运行 Demo **或** Demo 视频」+ 运行说明。在线 Demo 是加分项；
> `make demo` / `docker compose up` 的本地可复现才是红线项，两者都备好。

## 二、服务器部署（香港轻量服务器为例）

### 1. 购机与初始化

- 规格：1 核 1G 起（评委级流量足够）；系统 Ubuntu 22.04/24.04
- 防火墙/安全组：放行 `22`（SSH）、`80/443`（Web）；应用走 8788 由反代转发

```bash
ssh root@<SERVER_IP>
apt update && apt install -y docker.io docker-compose-v2 git
systemctl enable --now docker
```

### 2. 上传代码并启动

```bash
# 方式 A：git（推荐先推到私有仓库）
git clone <你的仓库地址> tracealpha && cd tracealpha

# 方式 B：本机打包上传
# rsync -av --exclude .venv --exclude demo_output ../tracealpha/ root@<SERVER_IP>:~/tracealpha/

docker compose up -d --build
docker compose ps          # healthy 即可
curl http://127.0.0.1:8788/healthz
```

### 3. HTTPS + 反向代理（Caddy，自动证书）

```bash
apt install -y caddy
# /etc/caddy/Caddyfile：
#   demo.tracealpha.example.com {
#       reverse_proxy 127.0.0.1:8788
#   }
systemctl reload caddy
```

无域名时直接用 `http://<SERVER_IP>:8788`（演示够用；评委时间短，不必强上 HTTPS）。

### 4. 演示前检查清单

- [ ] 打开 `http://<host>:8788/`，五屏可切换，字体正常（服务器需能访问 Google Fonts，
      不通则自动回落系统宋体/苹方——设计已按回落优化）
- [ ] 创建任务 → 时间线/证据/决策包正常
- [ ] Reviewer 批准 → 下单 FILLED；`重置演示` 可清态
- [ ] `docker compose logs -f` 观察无报错
- [ ] 演示数据为合成样例，页脚与 README 已声明

### 5. 常用运维

```bash
docker compose restart          # 重启（内存态清空 = 自动重置演示）
docker compose logs -f          # 日志
docker compose down             # 下线
docker exec tracealpha-demo python run_demo.py   # 容器内跑无头演示产出证据
```

## 三、本地复现（评委路径，写进复赛 README）

```bash
cd tracealpha
make setup && make test && make demo   # 或：docker compose up
```

## 四、安全与边界（对外暴露前）

- Demo 无鉴权（角色仅为演示开关），**只跑合成样例 + MockBroker**，无真实资金路径
- 不要在对外容器里放置任何 `.env` 密钥；demo 模式零密钥
- 如需限流：Caddy 层加 `rate_limit` 或只对评委时段开放安全组
- 展示页面页脚已带"仅供研究与模拟，不构成投资建议"声明（合规边界 §12）
