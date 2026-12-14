"""MiniC 抽象语法树节点定义和访问者接口。"""

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from src.common.errors import SourceLocation

if TYPE_CHECKING:
    from src.common.symbol import Symbol


class ASTNode(ABC):
    def __init__(self, location: SourceLocation):
        self.location = location

    @abstractmethod
    def to_dict(self) -> Dict[str, Any]:
        """将 AST 节点序列化为字典，供 JSON 展示和导出使用。"""
        pass

    @abstractmethod
    def accept(self, visitor: "ASTVisitor") -> Any:
        pass


class Stmt(ASTNode):
    pass


class Expr(ASTNode):
    def __init__(self, location: SourceLocation):
        super().__init__(location)
        self.inferred_type: Optional[str] = None  # 由语义分析阶段填写


class Program(ASTNode):
    def __init__(self, statements: List[Stmt], location: SourceLocation):
        super().__init__(location)
        self.statements = statements

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "Program",
            "location": str(self.location),
            "statements": [s.to_dict() for s in self.statements],
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_program(self)


class VarDeclStmt(Stmt):
    def __init__(
        self, var_type: str, name: str, init_expr: Optional[Expr], location: SourceLocation
    ):
        super().__init__(location)
        self.var_type = var_type
        self.name = name
        self.init_expr = init_expr
        self.symbol: Optional["Symbol"] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "VarDeclStmt",
            "location": str(self.location),
            "var_type": self.var_type,
            "name": self.name,
            "init_expr": self.init_expr.to_dict() if self.init_expr else None,
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_var_decl(self)


class AssignStmt(Stmt):
    def __init__(self, name: str, expr: Expr, location: SourceLocation):
        super().__init__(location)
        self.name = name
        self.expr = expr
        self.symbol: Optional["Symbol"] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "AssignStmt",
            "location": str(self.location),
            "name": self.name,
            "expr": self.expr.to_dict(),
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_assign(self)


class BlockStmt(Stmt):
    def __init__(self, statements: List[Stmt], location: SourceLocation):
        super().__init__(location)
        self.statements = statements

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "BlockStmt",
            "location": str(self.location),
            "statements": [s.to_dict() for s in self.statements],
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_block(self)


class IfStmt(Stmt):
    def __init__(
        self, cond: Expr, then_branch: Stmt, else_branch: Optional[Stmt], location: SourceLocation
    ):
        super().__init__(location)
        self.cond = cond
        self.then_branch = then_branch
        self.else_branch = else_branch

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "IfStmt",
            "location": str(self.location),
            "cond": self.cond.to_dict(),
            "then_branch": self.then_branch.to_dict(),
            "else_branch": self.else_branch.to_dict() if self.else_branch else None,
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_if(self)


class WhileStmt(Stmt):
    def __init__(self, cond: Expr, body: Stmt, location: SourceLocation):
        super().__init__(location)
        self.cond = cond
        self.body = body

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "WhileStmt",
            "location": str(self.location),
            "cond": self.cond.to_dict(),
            "body": self.body.to_dict(),
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_while(self)


class PrintStmt(Stmt):
    def __init__(self, expr: Expr, location: SourceLocation):
        super().__init__(location)
        self.expr = expr

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "PrintStmt",
            "location": str(self.location),
            "expr": self.expr.to_dict(),
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_print(self)


class BinaryExpr(Expr):
    def __init__(self, op: str, left: Expr, right: Expr, location: SourceLocation):
        super().__init__(location)
        self.op = op
        self.left = left
        self.right = right

    def left_chain(self) -> List["BinaryExpr"]:
        """按原结合顺序展开连续二元运算，遇到短路子树时交还给条件求值逻辑。"""
        chain = [self]
        while isinstance(left := chain[-1].left, BinaryExpr) and left.op not in ("&&", "||"):
            chain.append(left)
        chain.reverse()
        return chain

    def to_dict(self) -> Dict[str, Any]:
        chain = self.left_chain()
        value = chain[0].left.to_dict()
        for part in chain:
            value = {
                "node_type": "BinaryExpr",
                "location": str(part.location),
                "inferred_type": part.inferred_type,
                "op": part.op,
                "left": value,
                "right": part.right.to_dict(),
            }
        return value

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_binary(self)


class UnaryExpr(Expr):
    def __init__(self, op: str, operand: Expr, location: SourceLocation):
        super().__init__(location)
        self.op = op
        self.operand = operand

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "UnaryExpr",
            "location": str(self.location),
            "inferred_type": self.inferred_type,
            "op": self.op,
            "operand": self.operand.to_dict(),
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_unary(self)


class VarExpr(Expr):
    def __init__(self, name: str, location: SourceLocation):
        super().__init__(location)
        self.name = name
        self.symbol: Optional["Symbol"] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "VarExpr",
            "location": str(self.location),
            "inferred_type": self.inferred_type,
            "name": self.name,
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_var(self)


class IntLiteralExpr(Expr):
    def __init__(self, value: int, location: SourceLocation):
        super().__init__(location)
        self.value = value
        self.inferred_type = "int"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "IntLiteralExpr",
            "location": str(self.location),
            "inferred_type": "int",
            "value": self.value,
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_int_literal(self)


class BoolLiteralExpr(Expr):
    def __init__(self, value: bool, location: SourceLocation):
        super().__init__(location)
        self.value = value
        self.inferred_type = "bool"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_type": "BoolLiteralExpr",
            "location": str(self.location),
            "inferred_type": "bool",
            "value": self.value,
        }

    def accept(self, visitor: "ASTVisitor") -> Any:
        return visitor.visit_bool_literal(self)


class ASTVisitor(ABC):
    @abstractmethod
    def visit_program(self, node: Program) -> Any:
        pass

    @abstractmethod
    def visit_var_decl(self, node: VarDeclStmt) -> Any:
        pass

    @abstractmethod
    def visit_assign(self, node: AssignStmt) -> Any:
        pass

    @abstractmethod
    def visit_block(self, node: BlockStmt) -> Any:
        pass

    @abstractmethod
    def visit_if(self, node: IfStmt) -> Any:
        pass

    @abstractmethod
    def visit_while(self, node: WhileStmt) -> Any:
        pass

    @abstractmethod
    def visit_print(self, node: PrintStmt) -> Any:
        pass

    @abstractmethod
    def visit_binary(self, node: BinaryExpr) -> Any:
        pass

    @abstractmethod
    def visit_unary(self, node: UnaryExpr) -> Any:
        pass

    @abstractmethod
    def visit_var(self, node: VarExpr) -> Any:
        pass

    @abstractmethod
    def visit_int_literal(self, node: IntLiteralExpr) -> Any:
        pass

    @abstractmethod
    def visit_bool_literal(self, node: BoolLiteralExpr) -> Any:
        pass
