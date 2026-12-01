# MiniC 编译器 Docker 容器化部署与运维指南

本项目已完成轻量化容器封装，支持在 Linux / macOS / Windows（兼容 `x86_64` 与 `arm64` 架构）环境中一键构建并运行交互式全流程编译工作台，也可直接在容器内执行命令行编译、自动化测试与产物导出。

---

## 一、容器镜像工程化设计要点

- **极简构建上下文（`< 1 MB`）**：`.dockerignore` 严格排除 `.git`、`.mypy_cache`、`.ruff_cache`、本地虚拟环境、离线规划文档及静态归档目录，避免百兆级本地缓存拖慢镜像构建。
- **分层缓存加速**：`Dockerfile` 优先复制 `requirements.txt` 与 `requirements-ui.txt` 安装运行依赖（内置清华镜像源与官方 PyPI 自动回退机制）；日常修改编译器或界面源码时可直接命中依赖层缓存，实现秒级重构建。
- **内置 Graphviz 与自愈健康检查**：镜像预装轻量 `graphviz` 渲染引擎（支撑 AST、CFG 与着色干扰图矢量化绘制）及 `curl` 探针，每 30 秒自动探测 `/_stcore/health` 端点。
- **安全只读挂载**：`docker-compose.yml` 将宿主机 `./tests` 以只读模式（`:ro`）挂载入容器，防止容器运行期意外篡改标准测试集；`./submission_artifacts` 以读写模式挂载，支持容器内一键导出产物回写宿主机。

---

## 二、快速启动与生命周期管理

### 1. 一键构建并后台启动（推荐）

```bash
make docker-up
# 或直接执行：
docker compose up -d --build
```

启动完成后，在浏览器访问：
- **本机访问**：`http://localhost:8501`
- **局域网 / 云服务器访问**：`http://<服务器IP>:8501`

如需自定义宿主机映射端口（例如改为 `8888`），可通过环境变量指定：

```bash
MINIC_PORT=8888 docker compose up -d
```

### 2. 查看运行状态与健康检查结果

```bash
docker compose ps
```

当 `STATUS` 列显示 `(healthy)` 时，表明 Streamlit 可视化工作台已就绪。

### 3. 查看实时运行日志

```bash
docker compose logs -f minic-compiler
```

### 4. 停止并清理容器

```bash
make docker-down
# 或直接执行：
docker compose down
```

---

## 三、在容器内执行命令行编译与测试验证

容器内已注册标准 `minic` 命令行入口与完整运行环境，无需宿主机安装 Python 即可执行全套验证：

```bash
# 1. 在容器内运行全部单元测试与正反例端到端测试
docker compose exec minic-compiler python run_tests.py

# 2. 使用 minic 命令开启数据流优化并展示全阶段输出
docker compose exec minic-compiler minic tests/correct/05_optimization_benchmark.mc -O --all

# 3. 在容器内批量生成全部正例的标准验收归档（自动同步至宿主机 submission_artifacts/）
docker compose exec minic-compiler python scripts/export_examples.py
```
