# MiniC 编译器标准化工程任务面板
PYTHON ?= $(shell command -v python 2>/dev/null || command -v python3)
STREAMLIT_PORT ?= 8501
VERIFY_ARTIFACTS_DIR ?= /tmp/minic-artifacts

.DEFAULT_GOAL := help

.PHONY: help install install-ui lint format typecheck check test ui artifacts docker-up docker-down clean

help: ## 显示所有可用的工程化命令说明
	@echo "======================================================================"
	@echo "  MiniC Compiler — 工程化构建、质量门禁与交付命令面板"
	@echo "======================================================================"
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'
	@echo "======================================================================"

install: ## 安装完整开发依赖并以可编辑模式注册 minic 命令行入口
	$(PYTHON) -m pip install -r requirements-dev.txt
	$(PYTHON) -m pip install --no-deps -e . || $(PYTHON) -m pip install --no-build-isolation --no-deps -e .

install-ui: ## 仅安装 Streamlit 可视化工作台运行依赖
	$(PYTHON) -m pip install -r requirements-ui.txt

lint: ## 执行 Ruff 代码规范检查、格式校验与中文注释门禁
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	$(PYTHON) scripts/check_comments.py

format: ## 自动整理代码格式与导入排序
	$(PYTHON) -m ruff check . --select I --fix
	$(PYTHON) -m ruff format .

typecheck: ## 执行 Mypy 静态类型检查
	$(PYTHON) -m mypy

test: ## 运行全量单元测试与正反例端到端集成测试
	$(PYTHON) run_tests.py

artifacts: ## 校验全部正例并重新导出 submission_artifacts 标准验收归档
	$(PYTHON) scripts/export_examples.py

check: ## 一键运行 CI 全套质量门禁（Lint + Typecheck + 中文注释 + 测试 + 产物校验）
	$(PYTHON) -m ruff check .
	$(PYTHON) -m ruff format --check .
	$(PYTHON) -m mypy
	$(PYTHON) scripts/check_comments.py
	$(PYTHON) run_tests.py
	$(PYTHON) scripts/export_examples.py --output-dir $(VERIFY_ARTIFACTS_DIR)

ui: ## 启动 Streamlit 交互式全流程可视化工作台
	$(PYTHON) -m streamlit run visualizer/app.py --server.port=$(STREAMLIT_PORT)

docker-up: ## 构建精简镜像并在后台启动容器化可视化工作台
	docker compose up -d --build

docker-down: ## 停止并移除容器化服务
	docker compose down

clean: ## 清理本地缓存、构建临时目录与测试导出产物
	rm -rf .mypy_cache .ruff_cache .pytest_cache .coverage htmlcov build dist *.egg-info $(VERIFY_ARTIFACTS_DIR)
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
	find . -type f \( -name "*.pyc" -o -name "*.pyo" \) -delete
