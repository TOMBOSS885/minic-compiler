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

# 2026-12-14 合并后复核整改

合并上游主分支与本地短路、分支折叠及数据流逐步推演后复核，发现以下问题。修复后本地运行 111 项测试全部通过，12 组正例重新导出的归档与仓库内容一致。

|问题及原因|修改位置与处理|验证|
|---|---|---|
|联合迭代达到轮数上限时仍声明已达不动点|optimizer/pass_manager.py 记录 joint_converged，上限调为 64 轮，只有相邻两轮指令完全相同才确认收敛，否则提示“尚未确认收敛”|test_joint_fixed_point_requires_an_unchanged_pass、test_joint_iteration_budget_does_not_imply_convergence|
|不可达分支中互相引用的标号与自环被保留|optimizer/cfg.py 新增 reachable_blocks，peephole.optimize_tac 先删除入口不可达的基本块|test_entry_reachability_removes_only_unreachable_cycles；if (false) 内的 while (true) 优化后只剩 k = 0 与 print k|
|死代码消除批次与活跃分析轮数混在一起统计|optimizer/trace.py 新增 record_batch，按批记录来源阶段和当次扫描轮数，初次消除与联合迭代分开累计|test_deletion_totals_cover_initial_and_joint_phases、test_demo_identifies_which_pass_removed_each_batch|
|超出 int64 的寄存器值导致界面表格渲染失败|visualizer/adapters/backend.py 十进制终值改为文本，views/backend.py 的 JSON 快照把超过 2^53 的值转为字符串|test_register_table_preserves_large_signed_integers|
|超长连加触发 Python 递归上限|ast_nodes.BinaryExpr.left_chain 展开左结合链，语义分析、中间代码生成和 to_dict 改为循环处理；ast_printer 遇到深树改用显式栈，工作台超过 256 层只显示统计|test_long_left_chain_keeps_associativity_and_condition_value、test_long_expression_can_be_executed_and_exported、test_deep_tree_keeps_execution_and_diagnostics_available；550 项与 3000 项连加两种模式均输出正确|
|同名程序切换模式后导出目录残留上次的可选产物|pipeline/artifacts.py 在未生成优化 TAC 或未执行时删除同名的 .opt.tac 与 .result.txt|test_export_replaces_only_the_same_programs_optional_output、test_compile_only_export_drops_previous_vm_result|
|个人报告沿用旧分工与 85 项测试|报告按课堂展示分工改写（四人各 25%），数字同步到 111 项；仓库版本去除成员姓名与文档作者属性，以成员 A～D 标注，正式提交时由本人填写|四份报告的全部 XML 部件均不含成员姓名，Word 打开后封面与分工表排版正常|

括号嵌套极深时，递归下降解析仍受 Python 递归上限约束。
