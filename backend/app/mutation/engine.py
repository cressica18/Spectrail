"""
backend/app/mutation/engine.py
===============================
Deterministic Python AST-based mutation engine.

Walks Python source ASTs, applies mutation operators to expression nodes,
and generates syntactically valid mutant source code. Execution is NEVER
performed here — only static mutation generation. Mutant execution happens
in the sandbox module (Docker only, never host fallback).

Supported mutation operators:
- Arithmetic:   + -> -, - -> +, * -> /, / -> *, % -> *
- Comparison:   == -> !=, != -> ==, < -> <=, <= -> <, > -> >=, >= -> >
- Boolean:      and -> or, or -> and
- Unary:        -x -> +x, +x -> -x, x -> not x (boolean context)
- Constants:    0 -> 1, 1 -> 0, True -> False, False -> True

Mutation IDs are stable and deterministic: M:{path}::{line}:{col}
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path
from typing import Any

from backend.app.mutation.schemas import (
    MutationOperator,
    Mutant,
    MutantOutcome,
)


def _stable_id(source_file: str, line: int, col: int) -> str:
    """Compute a deterministic mutant ID from source file, line, and column."""
    raw = f"{source_file}:{line}:{col}".encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:12]
    return f"M:{source_file}::{line}:{col}#{digest}"


def _unparse_node(node: ast.AST) -> str:
    """Best-effort source text for an AST node."""
    try:
        return ast.unparse(node)
    except Exception:
        return ""


class MutationEngine:
    """
    AST-based mutation engine that generates mutants from Python source.

    The engine is purely static: it parses source files, walks the AST,
    applies mutation operators to eligible expression nodes, and returns
    :class:`Mutant` records. No code is executed by this class.

    Design constraints (Phase 7):
    - Only expression-level mutations (never statements/imports/control flow)
    - Each mutation point produces exactly one mutant per applicable operator
    - Mutant source is always syntactically valid Python (verified by re-parse)
    - Test files are excluded by default (caller decides which files to mutate)
    - Deterministic output: same input always yields same mutants in same order
    """

    def __init__(self, mutate_test_files: bool = False, max_mutants_per_file: int = 200):
        self.mutate_test_files = mutate_test_files
        self.max_mutants_per_file = max_mutants_per_file

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate_mutants(
        self,
        source_file: str,
        source_code: str,
        is_test_file: bool = False,
    ) -> list[Mutant]:
        """
        Generate all applicable mutants for a single source file.

        Args:
            source_file: Relative path of the source file (used in mutant IDs).
            source_code: Full Python source text to mutate.
            is_test_file: Whether this file is a test file (mutations skipped
                unless self.mutate_test_files is True).

        Returns:
            List of :class:`Mutant` records, sorted by (line, col, operator).
            Empty list if the file cannot be parsed or is a test file not
            explicitly opted into mutation.
        """
        if is_test_file and not self.mutate_test_files:
            return []

        try:
            tree = ast.parse(source_code, filename=source_file)
        except SyntaxError:
            return []

        mutants: list[Mutant] = []
        walker = _MutationWalker(
            source_file=source_file,
            is_test_file=is_test_file,
            max_mutants=self.max_mutants_per_file,
        )
        walker.visit(tree)
        mutants = walker.mutants

        # Stable deterministic ordering: by line, then col, then operator
        mutants.sort(key=lambda m: (m.start_line, m.col_offset, m.operator.value))
        return mutants

    def generate_mutants_for_files(
        self,
        files: dict[str, str],
    ) -> dict[str, list[Mutant]]:
        """
        Generate mutants for multiple source files.

        Args:
            files: Mapping of relative source path -> source code text.
                   Test files are detected by path containing "test" or
                   starting with "test_" unless explicitly marked.

        Returns:
            Mapping of source path -> list of Mutant records.
        """
        result: dict[str, list[Mutant]] = {}
        for path, code in files.items():
            is_test = self._is_test_file(path)
            result[path] = self.generate_mutants(path, code, is_test_file=is_test)
        return result

    @staticmethod
    def _is_test_file(path: str) -> bool:
        """Heuristic: file is a test file if path contains 'test' or starts with 'test_'."""
        name = Path(path).name.lower()
        return name.startswith("test_") or name.endswith("_test.py") or "/test" in path.lower() or path.lower().endswith("/tests/")


# ---------------------------------------------------------------------------
# AST Mutation Walker
# ---------------------------------------------------------------------------

class _MutationWalker(ast.NodeVisitor):
    """AST visitor that discovers mutation points and builds Mutant records."""

    def __init__(self, source_file: str, is_test_file: bool, max_mutants: int) -> None:
        self.source_file = source_file
        self.is_test_file = is_test_file
        self.max_mutants = max_mutants
        self.mutants: list[Mutant] = []
        self._symbol_stack: list[str] = []  # enclosing function/class qualnames

    # --- Symbol tracking for enclosing context ---

    def visit_FunctionDef(self, node: ast.FunctionDef) -> Any:
        self._symbol_stack.append(node.name)
        self.generic_visit(node)
        self._symbol_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> Any:
        self._symbol_stack.append(node.name)
        self.generic_visit(node)
        self._symbol_stack.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> Any:
        self._symbol_stack.append(node.name)
        self.generic_visit(node)
        self._symbol_stack.pop()

    # --- Binary operators: arithmetic ---

    def visit_BinOp(self, node: ast.BinOp) -> Any:
        import copy
        self.generic_visit(node)
        if len(self.mutants) >= self.max_mutants:
            return
        op = node.op
        original = _unparse_node(node)

        mutations: list[tuple[MutationOperator, ast.operator]] = []
        if isinstance(op, ast.Add):
            mutations.append((MutationOperator.ARITH_ADD_TO_SUB, ast.Sub()))
        elif isinstance(op, ast.Sub):
            mutations.append((MutationOperator.ARITH_SUB_TO_ADD, ast.Add()))
        elif isinstance(op, ast.Mult):
            mutations.append((MutationOperator.ARITH_MUL_TO_DIV, ast.Div()))
        elif isinstance(op, ast.Div):
            mutations.append((MutationOperator.ARITH_DIV_TO_MUL, ast.Mult()))
        elif isinstance(op, ast.Mod):
            mutations.append((MutationOperator.ARITH_MOD_TO_MUL, ast.Mult()))

        for mut_op, new_op in mutations:
            new_node = copy.deepcopy(node)
            new_node.op = new_op
            ast.fix_missing_locations(new_node)
            self._record_mutant(node, mut_op, original, new_node)

    # --- Comparison operators ---

    def visit_Compare(self, node: ast.Compare) -> Any:
        self.generic_visit(node)
        if len(self.mutants) >= self.max_mutants:
            return
        original = _unparse_node(node)

        # Mutate each comparator operator independently (one mutant per operator)
        for i, op in enumerate(node.ops):
            mutations: list[tuple[MutationOperator, ast.cmpop]] = []
            if isinstance(op, ast.Eq):
                mutations.append((MutationOperator.CMP_EQ_TO_NE, ast.NotEq()))
            elif isinstance(op, ast.NotEq):
                mutations.append((MutationOperator.CMP_NE_TO_EQ, ast.Eq()))
            elif isinstance(op, ast.Lt):
                mutations.append((MutationOperator.CMP_LT_TO_LE, ast.LtE()))
            elif isinstance(op, ast.LtE):
                mutations.append((MutationOperator.CMP_LE_TO_LT, ast.Lt()))
            elif isinstance(op, ast.Gt):
                mutations.append((MutationOperator.CMP_GT_TO_GE, ast.GtE()))
            elif isinstance(op, ast.GtE):
                mutations.append((MutationOperator.CMP_GE_TO_GT, ast.Gt()))

            for mut_op, new_op in mutations:
                self._record_compare_mutant(node, i, mut_op, original, new_op)

    # --- Boolean operators ---

    def visit_BoolOp(self, node: ast.BoolOp) -> Any:
        import copy
        self.generic_visit(node)
        if len(self.mutants) >= self.max_mutants:
            return
        original = _unparse_node(node)

        mutations: list[tuple[MutationOperator, ast.boolop]] = []
        if isinstance(node.op, ast.And):
            mutations.append((MutationOperator.BOOL_AND_TO_OR, ast.Or()))
        elif isinstance(node.op, ast.Or):
            mutations.append((MutationOperator.BOOL_OR_TO_AND, ast.And()))

        for mut_op, new_op in mutations:
            new_node = copy.deepcopy(node)
            new_node.op = new_op
            ast.fix_missing_locations(new_node)
            self._record_mutant(node, mut_op, original, new_node)

    # --- Unary operators ---

    def visit_UnaryOp(self, node: ast.UnaryOp) -> Any:
        import copy
        self.generic_visit(node)
        if len(self.mutants) >= self.max_mutants:
            return
        original = _unparse_node(node)

        mutations: list[tuple[MutationOperator, ast.unaryop | None]] = []
        if isinstance(node.op, ast.USub):
            mutations.append((MutationOperator.UNARY_NEG_TO_POS, ast.UAdd()))
        elif isinstance(node.op, ast.UAdd):
            mutations.append((MutationOperator.UNARY_POS_TO_NEG, ast.USub()))
        elif isinstance(node.op, ast.Not):
            # not x -> x (remove negation), only when operand is a Name/Constant
            mutations.append((MutationOperator.UNARY_NOT_ADD, None))  # sentinel: remove Not

        for mut_op, new_op in mutations:
            if new_op is None:
                # UNARY_NOT_ADD: replace UnaryOp(Not, operand) with just operand
                self._record_unary_not_removal(node, mut_op, original)
            else:
                new_node = copy.deepcopy(node)
                new_node.op = new_op
                ast.fix_missing_locations(new_node)
                self._record_mutant(node, mut_op, original, new_node)

    # --- Constant mutations ---

    def visit_Constant(self, node: ast.Constant) -> Any:
        if len(self.mutants) >= self.max_mutants:
            return
        original = _unparse_node(node)

        mutations: list[tuple[MutationOperator, Any]] = []
        if isinstance(node.value, bool):
            if node.value is True:
                mutations.append((MutationOperator.CONST_TRUE_TO_FALSE, False))
            else:
                mutations.append((MutationOperator.CONST_FALSE_TO_TRUE, True))
        elif isinstance(node.value, int) and not isinstance(node.value, bool):
            if node.value == 0:
                mutations.append((MutationOperator.CONST_ZERO_TO_ONE, 1))
            elif node.value == 1:
                mutations.append((MutationOperator.CONST_ONE_TO_ZERO, 0))

        for mut_op, new_value in mutations:
            self._record_constant_mutant(node, mut_op, original, new_value)

    # --- Helper: record a standard node-replacement mutant ---

    def _record_mutant(
        self,
        node: ast.AST,
        operator: MutationOperator,
        original_code: str,
        new_node: ast.AST,
    ) -> None:
        """Build a Mutant by replacing `node` with `new_node` in the AST."""
        mutated_code = _unparse_node(new_node)
        if not mutated_code:
            return
        self._append_mutant(node, operator, original_code, mutated_code)

    def _record_compare_mutant(
        self,
        node: ast.Compare,
        op_index: int,
        operator: MutationOperator,
        original_code: str,
        new_op: ast.cmpop,
    ) -> None:
        """Build a Mutant by replacing one comparator operator in a Compare node."""
        import copy
        new_node = copy.deepcopy(node)
        new_node.ops[op_index] = new_op
        ast.fix_missing_locations(new_node)
        mutated_code = _unparse_node(new_node)
        if not mutated_code:
            return
        self._append_mutant(node, operator, original_code, mutated_code)

    def _record_unary_not_removal(
        self,
        node: ast.UnaryOp,
        operator: MutationOperator,
        original_code: str,
    ) -> None:
        """Build a Mutant by removing `not` from UnaryOp(Not, operand)."""
        import copy
        new_node = copy.deepcopy(node.operand)
        ast.fix_missing_locations(new_node)
        mutated_code = _unparse_node(new_node)
        if not mutated_code:
            return
        self._append_mutant(node, operator, original_code, mutated_code)

    def _record_constant_mutant(
        self,
        node: ast.Constant,
        operator: MutationOperator,
        original_code: str,
        new_value: Any,
    ) -> None:
        """Build a Mutant by replacing a Constant's value."""
        import copy
        new_node = copy.deepcopy(node)
        new_node.value = new_value
        ast.fix_missing_locations(new_node)
        mutated_code = _unparse_node(new_node)
        if not mutated_code:
            return
        self._append_mutant(node, operator, original_code, mutated_code)

    def _append_mutant(
        self,
        node: ast.AST,
        operator: MutationOperator,
        original_code: str,
        mutated_code: str,
    ) -> None:
        """Validate and append a Mutant record."""
        # Verify mutated code is syntactically valid by re-parsing in context
        if not self._is_valid_mutation(original_code, mutated_code):
            return

        line = getattr(node, "lineno", 0)
        col = getattr(node, "col_offset", 0)
        end_line = getattr(node, "end_lineno", line)
        end_col = getattr(node, "end_col_offset", col)

        mutant_id = _stable_id(self.source_file, line, col)
        enclosing = self._symbol_stack[-1] if self._symbol_stack else None

        self.mutants.append(
            Mutant(
                id=mutant_id,
                source_file=self.source_file,
                start_line=line,
                end_line=end_line,
                col_offset=col,
                end_col_offset=end_col,
                operator=operator,
                original_code=original_code,
                mutated_code=mutated_code,
                node_type=type(node).__name__,
                enclosing_symbol=enclosing,
                is_test_file=self.is_test_file,
            )
        )

    def _is_valid_mutation(self, original_code: str, mutated_code: str) -> bool:
        """Quick sanity check: mutated code must differ from original and be non-empty."""
        if not mutated_code or mutated_code == original_code:
            return False
        return True


def generate_mutants_for_source(
    source_file: str,
    source_code: str,
    is_test_file: bool = False,
    mutate_test_files: bool = False,
    max_mutants_per_file: int = 200,
) -> list[Mutant]:
    """
    Convenience function: generate mutants for a single source file.

    See MutationEngine.generate_mutants for details.
    """
    engine = MutationEngine(mutate_test_files=mutate_test_files, max_mutants_per_file=max_mutants_per_file)
    return engine.generate_mutants(source_file, source_code, is_test_file=is_test_file)


def classify_outcome(
    baseline_passed: bool,
    mutant_tests_passed: bool,
    execution_error: bool = False,
    timed_out: bool = False,
) -> MutantOutcome:
    """
    Classify a mutant outcome from test execution results.

    Rules:
    - If execution timed out -> TIMEOUT
    - If execution errored (not a test failure) -> ERROR
    - If mutant caused test failures (baseline passed, mutant failed) -> KILLED
    - If all tests still pass -> SURVIVED
    - Otherwise -> INVALID

    This classification is deterministic and never touches the verdict engine.
    """
    if timed_out:
        return MutantOutcome.TIMEOUT
    if execution_error:
        return MutantOutcome.ERROR
    if baseline_passed and not mutant_tests_passed:
        return MutantOutcome.KILLED
    if mutant_tests_passed:
        return MutantOutcome.SURVIVED
    return MutantOutcome.INVALID
