# MiniC 语言规范

输入采用 UTF-8，允许文件头 BOM。空格、Tab、CR 和 LF 分隔单词。// 到行末，/* 到首个 */，块注释不嵌套。名称区分大小写，以 Unicode 字母或下划线开始，后续为字母、数字或下划线。保留字为 int、bool、true、false、if、else、while、print。十进制整数不带符号，负号由一元规则处理。数字紧接名称、非法字符、无法转换的整数和未闭合注释会触发词法错误。优先匹配双字符运算符。

## EBNF

双引号内是终结符，方括号表示可选，花括号表示零次或多次。id 和 integer 分别表示非保留名称与整数。

```ebnf
program = { item }, EOF ;
item = declaration | statement ;
declaration = ("int" | "bool"), id, [ "=", expr ], ";" ;
statement = "{", { item }, "}"
          | id, "=", expr, ";"
          | "if", "(", expr, ")", statement, [ "else", statement ]
          | "while", "(", expr, ")", statement
          | "print", "(", expr, ")", ";" | ";" ;
expr = conjunction, { "||", conjunction } ;
conjunction = equality, { "&&", equality } ;
equality = relation, { ("==" | "!="), relation } ;
relation = sum, { ("<" | "<=" | ">" | ">="), sum } ;
sum = product, { ("+" | "-"), product } ;
product = unary, { ("*" | "/"), unary } ;
unary = ("!" | "-"), unary | primary ;
primary = id | integer | "true" | "false" | "(", expr, ")" ;
```

## 静态规则与执行

表达式从上到下优先级升高，二元左结合，一元右结合。else 匹配最近尚未配对的 if。控制体允许空语句，声明只能作为顶层或块内项目。声明右值在新名字加入前解析，允许读取可见的同名外层变量。同层禁止重名，块内遮蔽在退出时结束。

初始化和赋值必须同型。算术与一元负号只接受 int，整数除法向零截断。大小关系只比较整数，相等比较要求两侧同型，比较产生 bool。逻辑、if 和 while 的条件使用 bool。逻辑与左假、逻辑或左真时跳过右侧。while 每轮先检查条件。print 每次输出一行，布尔值输出 1 或 0。

可达读取要求所有可达入口均已赋值。纯常量和确定短路可以排除路径，普通变量条件保守处理。未知条件的单分支包含空路径，循环不能保证执行一次。不可达部分仍检查名字和类型。符号表记录各作用域退出时的状态。

缺分号、括号失配和非法表达式由语法阶段报告。编译遇错停止后续阶段；除零及超过执行预算由虚拟机报告。位置从 1 开始，列按字符计。没有隐式类型转换、数组、函数定义、返回、for、break、continue 或赋值表达式。
