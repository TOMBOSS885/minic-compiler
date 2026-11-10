"""
Symbol and Scope management for MiniC semantic analysis.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Any
from src.common.errors import SourceLocation, SemanticError


@dataclass
class Symbol:
    name: str
    type_name: str  # "int" or "bool"
    scope_id: int
    location: SourceLocation
    is_initialized: bool = False

    @property
    def storage_name(self) -> str:
        """Return a collision-free name used by TAC and the virtual machine."""
        if self.scope_id == 0:
            return self.name
        # '$' cannot appear in a MiniC identifier, so a nested storage name
        # cannot collide with a user-declared root or nested identifier.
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
        """Define a symbol in the current scope. Disallow redeclaration in same scope."""
        if symbol.name in self.symbols:
            prev = self.symbols[symbol.name]
            raise SemanticError(
                f"Redeclaration of variable '{symbol.name}' (previously declared at line {prev.location.line}, col {prev.location.column})",
                location=symbol.location,
            )
        self.symbols[symbol.name] = symbol

    def lookup(self, name: str) -> Optional[Symbol]:
        """Lookup a symbol walking up the scope tree."""
        if name in self.symbols:
            return self.symbols[name]
        if self.parent:
            return self.parent.lookup(name)
        return None

    def lookup_current(self, name: str) -> Optional[Symbol]:
        return self.symbols.get(name)


class SymbolTable:
    def __init__(self):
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
        """Format the symbol table across all scopes for reports and submission files."""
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
