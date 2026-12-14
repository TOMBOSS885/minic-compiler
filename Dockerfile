# MiniC 编译器与可视化工作台容器镜像
FROM python:3.12-slim

LABEL org.opencontainers.image.title="minic-compiler" \
      org.opencontainers.image.description="MiniC 简化编译器与交互式全流程可视化工作台" \
      org.opencontainers.image.version="1.0.0"

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# 安装 Graphviz（支持 AST/CFG/干扰图渲染）与 curl（支持容器健康检查）
RUN apt-get update && apt-get install -y --no-install-recommends \
    graphviz \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 优先复制依赖清单，充分利用 Docker 构建层缓存
COPY requirements.txt requirements-ui.txt ./
RUN pip install -r requirements-ui.txt -i https://pypi.tuna.tsinghua.edu.cn/simple || \
    pip install -r requirements-ui.txt

# 按白名单复制运行所需源码与案例并注册 minic 命令行入口
COPY pyproject.toml README.md minic_compiler.py run_tests.py ./
COPY src ./src
COPY visualizer ./visualizer
COPY scripts ./scripts
COPY tests ./tests
RUN pip install --no-deps -e . -i https://pypi.tuna.tsinghua.edu.cn/simple || \
    pip install --no-deps -e .

RUN useradd --create-home --uid 10001 minic && chown -R minic:minic /app
USER minic

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "visualizer/app.py", "--server.port=8501", "--server.address=0.0.0.0"]
