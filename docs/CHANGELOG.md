# 2026-12-14 整改记录

整改前工作树无已跟踪修改。系统 Python 执行原始 77 项，11 项失败，其中可视化依赖报告 width 参数类型不兼容。复核使用项目环境和独立安装副本。

|问题及原因|修改位置与处理|验证|
|---|---|---|
|赋值直接修改共享 Symbol，分支回退只更新集合|src/semantic/analyzer.py 的 visit_if、visit_while 只汇合可达出口，_snapshot 在退出前回写 src/common/symbol.py 的状态|test_flow 验证恒假、零次、遮蔽和恒真|
|常量条件和短路右侧按普通路径处理|constant 复用 arithmetic，visit_binary 在不可达路径保留名称、类型检查。原 test_branch_only_initialization_is_not_definite 改用变量条件，原恒真情形改为正例|语义与短路测试通过|
|声明入口同时充当控制体|src/parser/parser.py 的 _parse_statement 增加上下文参数，三个控制体入口禁用裸声明|test_body 三个反例|
|运行异常缺少源码位置|src/ir/ir_generator.py 从 AST 取位置，common/tac 与 codegen/target_instr 保存。reaching_def 与 peephole 重写时复制，CodeGenerator.generate 传到 VM，diagnostic.py 统一格式化并处理宽字符|两种模式定位第 2 行第 8 列；错误案例 14 定位 4 行 17 列|
|关闭优化仍调用默认窥孔，CLI 提前输出动态摘要|pipeline/runner.py 和 visualizer/adapters 下 common、dashboard 显式关闭基线窥孔，cli.py 运行后显示统计，界面标注执行步数|test_assembly 对照 11 个目标程序和原始步数|
|着色时只在化简阶段使用上限|optimizer/reg_allocator.py 的 allocate_with_trace 检查正整数与实际颜色，明确虚拟寄存器语义|九点完全图八色失败|
|重复标号被覆盖，缺失操作数可落入默认零|vm/virtual_machine.py 的 _compile_to_bytecode 校验重名、参数、寄存器和跳转，run 清除旧状态|后端负例、重复标号与缺参通过|
|编码及环境依赖不统一|cli.py 处理 UTF-8 BOM 和重定向，runner 规范换行。四个 BAT 从自身目录调用项目环境，checks.yml 增加 Windows，使用相对路径|中文空格目录独立安装与 85 项回归通过|
|案例包缺少源码及单独语义结果|scripts/export_examples.py 批量复制源文本，pipeline/artifacts.py 保存检查通过结果，统一 LF，单文件导出不覆盖用户源码|两份归档 132 个文件逐字节相同|

测试中的界面文字断言同步为“虚拟寄存器”和“VM 执行步数”，继续精确匹配字段。既有除法保护、活跃冲突边及向零截断实现保留。未引入新语法。
