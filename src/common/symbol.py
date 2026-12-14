"""符号、作用域树和符号表管理。"""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from src.common.errors import SemanticError, SourceLocation


@dataclass
class Symbol:
    name: str
    type_name: str  # 类型仅为 int 或 bool
    scope_id: int
    location: SourceLocation
    is_initialized: bool = False  # 当前作用域退出时的确定初始化快照

    @property
    def storage_name(self) -> str:
        """返回供 TAC 和虚拟机使用的作用域存储名。"""
        if self.scope_id == 0:
            return self.name
        # MiniC 标识符不含 $，因此内部作用域名不会与用户变量冲突。
        return f"$scope{self.scope_id}:{self.name}"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "storage_name": self.storage_name,
            "type": self.type_name,
            "scope_id": self.scope_id,
            "location": str(self.location),
            "is_initialized": self.is_initialized,
        }


class Scope:
    def __init__(self, scope_id: int, parent: Optional["Scope"] = None):
        self.scope_id = scope_id
        self.parent = parent
        self.children: List["Scope"] = []
        self.symbols: Dict[str, Symbol] = {}

    def define(self, symbol: Symbol) -> None:
        """向当前作用域添加符号，并拒绝同一作用域内的重复声明。"""
        if symbol.name in self.symbols:
            prev = self.symbols[symbol.name]
            raise SemanticError(
                f"Redeclaration of variable '{symbol.name}' (previously declared at line {prev.location.line}, col {prev.location.column})",
                location=symbol.location,
            )
        self.symbols[symbol.name] = symbol

    def lookup(self, name: str) -> Optional[Symbol]:
        """从当前作用域开始，沿父作用域链查找符号。"""
        if name in self.symbols:
            return self.symbols[name]
        if self.parent:
            return self.parent.lookup(name)
        return None

    def lookup_current(self, name: str) -> Optional[Symbol]:
        return self.symbols.get(name)


class SymbolTable:
    def __init__(self) -> None:
        self.next_scope_id = 0
        self.root_scope = Scope(self._alloc_scope_id())
        self.current_scope = self.root_scope
        self.all_scopes: List[Scope] = [self.root_scope]

    def _alloc_scope_id(self) -> int:
        sid = self.next_scope_id
        self.next_scope_id += 1
        return sid

    def enter_scope(self) -> Scope:
        new_scope = Scope(self._alloc_scope_id(), parent=self.current_scope)
        self.current_scope.children.append(new_scope)
        self.all_scopes.append(new_scope)
        self.current_scope = new_scope
        return new_scope

    def exit_scope(self) -> None:
        if self.current_scope.parent is not None:
            self.current_scope = self.current_scope.parent

    def define(self, symbol: Symbol) -> None:
        self.current_scope.define(symbol)

    def lookup(self, name: str) -> Optional[Symbol]:
        return self.current_scope.lookup(name)

    def format_tabular(self) -> str:
        """将各作用域的符号格式化为文本表格，供报告与导出使用。"""
        lines = [
            f"{'Scope':<8} | {'Name':<12} | {'Type':<8} | {'Init':<6} | {'Location':<10}",
            "-" * 55,
        ]
        for scope in self.all_scopes:
            for sym in scope.symbols.values():
                lines.append(
                    f"Scope {sym.scope_id:<2} | {sym.name:<12} | {sym.type_name:<8} | {str(sym.is_initialized):<6} | {str(sym.location):<10}"
                )
        return "\n".join(lines)
