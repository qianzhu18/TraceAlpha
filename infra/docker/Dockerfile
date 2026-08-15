# TraceAlpha demo —— 单容器镜像（方案 §15：评委可从零运行）
# 构建：docker build -f infra/docker/Dockerfile -t tracealpha-demo .
# 运行：docker run -p 8788:8788 tracealpha-demo
FROM python:3.12-slim

WORKDIR /app

# 依赖层（独立缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 应用（模块化单体：packages + apps + 样例包）
COPY bootstrap.py .
COPY packages/ packages/
COPY apps/ apps/
COPY examples/ examples/
COPY evals/ evals/
COPY run_demo.py .

# 非 root 运行
RUN useradd -m tracealpha && chown -R tracealpha /app
USER tracealpha

EXPOSE 8788
ENV TRACEALPHA_PORT=8788

# 容器内自检后启动控制面（make demo 可另行 docker exec 运行）
HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8788/healthz', timeout=2)"

CMD ["python", "-m", "uvicorn", "tracealpha_api.main:app", "--app-dir", "apps/api", "--host", "0.0.0.0", "--port", "8788"]
