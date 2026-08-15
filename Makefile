# TraceAlpha demo —— 一键运行契约（方案 §17.1）
PYTHON ?= .venv/bin/python

.PHONY: setup web demo test eval clean help

help: ## 显示帮助
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "} {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup: ## 创建虚拟环境并安装依赖
	python3 -m venv .venv
	$(PYTHON) -m pip install -q -r requirements.txt

web: ## 启动 Web 工作台（http://127.0.0.1:8788）
	$(PYTHON) -m uvicorn tracealpha_api.main:app --app-dir apps/api --port 8788

demo: ## 无头端到端演示（主链路 + 4 失败分支，无需任何密钥）
	$(PYTHON) run_demo.py

test: ## 运行全部测试（Unit / Security / E2E / 失败分支）
	$(PYTHON) -m pytest tests/ -q

eval: ## 运行 Golden/注入评测并生成报告
	$(PYTHON) evals/golden/run_eval.py

clean: ## 清理演示产物与缓存
	rm -rf demo_output .pytest_cache **/__pycache__ 2>/dev/null; true
