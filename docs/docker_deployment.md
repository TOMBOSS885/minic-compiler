# MiniC 编译器 Docker 部署与运维指南

本项目已完全容器化封装，支持在任何支持 Docker 的 Linux / macOS / Windows 环境（包括 x86_64 和 ARM64/aarch64 架构）上一键部署与运行。

---

## 一、服务访问与端口说明

- **宿主机服务地址**：`http://100.77.243.98:8501`
- **容器内端口**：`8501`
- **服务类型**：MiniC 交互式全流程可视化工作台（基于 Streamlit）

---

## 二、常用管理命令（在服务器端执行）

进入项目部署目录：
```bash
cd /opt/minic-compiler
```

### 1. 启动服务（后台守护进程运行）
```bash
docker compose up -d
```

### 2. 查看服务状态与健康检查
```bash
docker compose ps
```

### 3. 查看容器实时运行日志
```bash
docker compose logs -f minic-compiler
```

### 4. 停止并移除容器
```bash
docker compose down
```

### 5. 重新构建镜像并启动
```bash
docker compose up -d --build
```

---

## 三、在容器内执行命令行编译与测试

### 1. 运行全部单元测试与集成测试
```bash
docker compose exec minic-compiler python3 run_tests.py
```

### 2. 运行单个 MiniC 源文件编译与执行
```bash
docker compose exec minic-compiler python3 minic_compiler.py tests/correct/03_while_loop_sum.mc --run
```

### 3. 开启进阶优化并导出全套产物
```bash
docker compose exec minic-compiler python3 minic_compiler.py tests/correct/05_optimization_benchmark.mc -O --all
```
