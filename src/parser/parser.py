"""递归下降语法分析：按运算符优先级构建 AST，并定位语法错误。"""

from typing import List, Optional

from src.common.ast_nodes import (
    AssignStmt,
    BinaryExpr,
    BlockStmt,
    BoolLiteralExpr,
    Expr,
    IfStmt,
    IntLiteralExpr,
    PrintStmt,
    Program,
    Stmt,
    UnaryExpr,
    VarDeclStmt,
    VarExpr,
    WhileStmt,
)
from src.common.errors import SourceLocation, SyntaxError
from src.common.limits import MAX_NESTING_DEPTH
from src.common.token import Token, TokenType


class Parser:
    def __init__(self, tokens: List[Token], source_code: Optional[str] = None):
        self.tokens = tokens
        self.source_code = source_code
        self.pos = 0
        self._stmt_depth = 0
        self._expr_depth = 0
        self.previous_token: Optional[Token] = None

    def _peek(self, offset: int = 0) -> Token:
        idx = self.pos + offset
        if 0 <= idx < len(self.tokens):
            return self.tokens[idx]
        return self.tokens[-1]  # 越界时返回文件结束 Token

    def _check(self, token_type: TokenType) -> bool:
        return self._peek().type == token_type

    def _match(self, *token_types: TokenType) -> bool:
        for tt in token_types:
            if self._check(tt):
                self._advance()
                return True
        return False

    def _advance(self) -> Token:
        tok = self._peek()
        if not self._is_at_end():
            self.pos += 1
        self.previous_token = tok
        return tok

    def _previous(self) -> Optional[Token]:
        if self.previous_token is not None:
            return self.previous_token
        if self.pos > 0:
            return self.tokens[self.pos - 1]
        return None

    def _is_at_end(self) -> bool:
        return self._peek().type == TokenType.EOF

    def _consume(self, expected_type: TokenType, error_msg: str) -> Token:
        if self._check(expected_type):
            return self._advance()
        tok = self._peek()
        raise SyntaxError(
            f"{error_msg} (got '{tok.value}' [{tok.type.name}])", location=tok.location
        )

    def _consume_semicolon(self, error_msg: str) -> Token:
        if self._check(TokenType.SEMICOLON):
            return self._advance()
        tok = self._peek()
        prev = self._previous()
        # 下一个 Token 在后续行或文件末尾时，将缺失分号定位到上一语句末尾。
        if prev is not None and (
            tok.location.line > prev.location.line or tok.type == TokenType.EOF
        ):
            end_col = prev.location.column + len(str(prev.value))
            err_loc = SourceLocation(prev.location.line, end_col)
            raise SyntaxError(
                f"{error_msg} (missing ';' at end of line {prev.location.line}, before '{tok.value}')",
                location=err_loc,
            )
        else:
            raise SyntaxError(
                f"{error_msg} (missing ';' before '{tok.value}')", location=tok.location
            )

    # 语法分析入口
    def parse(self) -> Program:
        statements: List[Stmt] = []
        loc = self._peek().location
        while not self._is_at_end():
            stmt = self._parse_statement()
            if stmt is not None:
                statements.append(stmt)
        return Program(statements, loc)

    # 语句解析
    def _parse_statement(self, declarations: bool = True) -> Optional[Stmt]:
        self._stmt_depth += 1
        try:
            if self._stmt_depth > MAX_NESTING_DEPTH:
                raise SyntaxError(
                    f"Statement nesting too deep (limit {MAX_NESTING_DEPTH})",
                    location=self._peek().location,
                )
            return self._parse_statement_inner(declarations)
        finally:
            self._stmt_depth -= 1

    def _parse_statement_inner(self, declarations: bool = True) -> Optional[Stmt]:
        tok = self._peek()

        # 变量声明：以 int 或 bool 开头
        if tok.type in (TokenType.KEYWORD_INT, TokenType.KEYWORD_BOOL):
            if not declarations:
                raise SyntaxError("Declaration requires a braced block", location=tok.location)
            return self._parse_var_decl()

        # 代码块：花括号包围的语句序列
        if tok.type == TokenType.LBRACE:
            return self._parse_block()

        # 条件分支：if 以及可选的 else
        if tok.type == TokenType.KEYWORD_IF:
            return self._parse_if()

        # 循环语句：while 条件及循环体
        if tok.type == TokenType.KEYWORD_WHILE:
            return self._parse_while()

        # 扩展输出语句 print
        if tok.type == TokenType.KEYWORD_PRINT:
            return self._parse_print()

        # 单独分号表示空语句
        if tok.type == TokenType.SEMICOLON:
            self._advance()
            return None

        # 赋值语句：标识符后跟等号
        if tok.type == TokenType.IDENTIFIER and self._peek(1).type == TokenType.ASSIGN:
            return self._parse_assignment()

        # 当前 Token 无法开始合法语句
        raise SyntaxError(
            f"Expected statement or declaration, found '{tok.value}' [{tok.type.name}]",
            location=tok.location,
        )

    def _parse_var_decl(self) -> VarDeclStmt:
        type_tok = self._advance()  # 读取类型关键字 int 或 bool
        var_type = type_tok.value

        name_tok = self._consume(TokenType.IDENTIFIER, f"Expected variable name after '{var_type}'")
        init_expr = None
        if self._match(TokenType.ASSIGN):
            init_expr = self._parse_expression()

        self._consume_semicolon("Expected ';' after variable declaration")
        return VarDeclStmt(var_type, name_tok.value, init_expr, type_tok.location)

    def _parse_assignment(self) -> AssignStmt:
        name_tok = self._advance()  # 读取赋值目标标识符
        self._consume(TokenType.ASSIGN, "Expected '=' in assignment")
        expr = self._parse_expression()
        self._consume_semicolon("Expected ';' after assignment")
        return AssignStmt(name_tok.value, expr, name_tok.location)

    def _parse_block(self) -> BlockStmt:
        lbrace = self._consume(TokenType.LBRACE, "Expected '{'")
        stmts: List[Stmt] = []
        while not self._check(TokenType.RBRACE) and not self._is_at_end():
            s = self._parse_statement()
            if s is not None:
                stmts.append(s)
        self._consume(TokenType.RBRACE, "Expected '}' to close block")
        return BlockStmt(stmts, lbrace.location)

    def _parse_if(self) -> IfStmt:
        if_tok = self._consume(TokenType.KEYWORD_IF, "Expected 'if'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'if'")
        cond = self._parse_expression()
        self._consume(TokenType.RPAREN, "Expected ')' after if condition")
        then_branch = self._parse_statement(False)
        if then_branch is None:
            then_branch = BlockStmt([], if_tok.location)

        else_branch = None
        if self._match(TokenType.KEYWORD_ELSE):
            else_branch = self._parse_statement(False)
            if else_branch is None:
                else_branch = BlockStmt([], if_tok.location)

        return IfStmt(cond, then_branch, else_branch, if_tok.location)

    def _parse_while(self) -> WhileStmt:
        while_tok = self._consume(TokenType.KEYWORD_WHILE, "Expected 'while'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'while'")
        cond = self._parse_expression()
        self._consume(TokenType.RPAREN, "Expected ')' after while condition")
        body = self._parse_statement(False)
        if body is None:
            body = BlockStmt([], while_tok.location)
        return WhileStmt(cond, body, while_tok.location)

    def _parse_print(self) -> PrintStmt:
        print_tok = self._consume(TokenType.KEYWORD_PRINT, "Expected 'print'")
        self._consume(TokenType.LPAREN, "Expected '(' after 'print'")
        expr = self._parse_expression()
        self._consume(TokenType.RPAREN, "Expected ')' after print expression")
        self._consume_semicolon("Expected ';' after print statement")
        return PrintStmt(expr, print_tok.location)

    # 表达式解析：从低优先级逐层调用高优先级规则
    def _parse_expression(self) -> Expr:
        self._expr_depth += 1
        try:
            if self._expr_depth > MAX_NESTING_DEPTH:
                raise SyntaxError(
                    f"Expression nesting too deep (limit {MAX_NESTING_DEPTH})",
                    location=self._peek().location,
                )
            return self._parse_logical_or()
        finally:
            self._expr_depth -= 1

    def _parse_logical_or(self) -> Expr:
        expr = self._parse_logical_and()
        while self._match(TokenType.OR):
            op = "||"
            previous = self._previous()
            assert previous is not None
            loc = previous.location
            right = self._parse_logical_and()
            expr = BinaryExpr(op, expr, right, loc)
        return expr

    def _parse_logical_and(self) -> Expr:
        expr = self._parse_equality()
        while self._match(TokenType.AND):
            op = "&&"
            previous = self._previous()
            assert previous is not None
            loc = previous.location
            right = self._parse_equality()
            expr = BinaryExpr(op, expr, right, loc)
        return expr

    def _parse_equality(self) -> Expr:
        expr = self._parse_relational()
        while self._check(TokenType.EQ) or self._check(TokenType.NE):
            op_tok = self._advance()
            right = self._parse_relational()
            expr = BinaryExpr(op_tok.value, expr, right, op_tok.location)
        return expr

    def _parse_relational(self) -> Expr:
        expr = self._parse_additive()
        while (
            self._check(TokenType.LT)
            or self._check(TokenType.LE)
            or self._check(TokenType.GT)
            or self._check(TokenType.GE)
        ):
            op_tok = self._advance()
            right = self._parse_additive()
            expr = BinaryExpr(op_tok.value, expr, right, op_tok.location)
        return expr

    def _parse_additive(self) -> Expr:
        expr = self._parse_multiplicative()
        while self._check(TokenType.PLUS) or self._check(TokenType.MINUS):
            op_tok = self._advance()
            right = self._parse_multiplicative()
            expr = BinaryExpr(op_tok.value, expr, right, op_tok.location)
        return expr

    def _parse_multiplicative(self) -> Expr:
        expr = self._parse_unary()
        while self._check(TokenType.STAR) or self._check(TokenType.SLASH):
            op_tok = self._advance()
            right = self._parse_unary()
            expr = BinaryExpr(op_tok.value, expr, right, op_tok.location)
        return expr

    def _parse_unary(self) -> Expr:
        if self._check(TokenType.NOT) or self._check(TokenType.MINUS):
            op_tok = self._advance()
            self._expr_depth += 1
            try:
                if self._expr_depth > MAX_NESTING_DEPTH:
                    raise SyntaxError(
                        f"Expression nesting too deep (limit {MAX_NESTING_DEPTH})",
                        location=op_tok.location,
                    )
                operand = self._parse_unary()
            finally:
                self._expr_depth -= 1
            return UnaryExpr(op_tok.value, operand, op_tok.location)
        return self._parse_primary()

    def _parse_primary(self) -> Expr:
        tok = self._peek()

        if tok.type == TokenType.INT_CONST:
            self._advance()
            return IntLiteralExpr(tok.value, tok.location)

        if tok.type == TokenType.BOOL_CONST:
            self._advance()
            return BoolLiteralExpr(tok.value, tok.location)

        if tok.type == TokenType.IDENTIFIER:
            self._advance()
            return VarExpr(tok.value, tok.location)

        if self._match(TokenType.LPAREN):
            expr = self._parse_expression()
            self._consume(TokenType.RPAREN, "Expected ')' after grouped expression")
            return expr

        raise SyntaxError(
            f"Expected expression, got '{tok.value}' [{tok.type.name}]", location=tok.location
        )
