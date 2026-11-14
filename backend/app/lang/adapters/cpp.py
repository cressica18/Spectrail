"""
backend/app/lang/adapters/cpp.py
================================
C++ language adapter using tree-sitter with C++ grammar.
"""

from __future__ import annotations

import hashlib
import logging
import os
from pathlib import Path

try:
    import tree_sitter
    import tree_sitter_cpp
    TREE_SITTER_AVAILABLE = True
    CPP_LANGUAGE = tree_sitter.Language(tree_sitter_cpp.language())
    PARSER = tree_sitter.Parser(CPP_LANGUAGE)
except Exception as e:
    tree_sitter = None
    tree_sitter_cpp = None
    TREE_SITTER_AVAILABLE = False
    CPP_LANGUAGE = None
    PARSER = None

from backend.app.lang.adapter import LanguageAdapter, LanguageInfo
from backend.app.lang.ir import (
    RepositoryIR, ModuleIR, FunctionIR, ClassIR, TestCaseIR, AssertionIR,
    CallIR, ImportIR, Location, Range, SymbolKind
)

logger = logging.getLogger(__name__)


class CppAdapter(LanguageAdapter):
    def get_language_info(self) -> LanguageInfo:
        return LanguageInfo(
            name="cpp",
            extensions=[".cpp", ".cc", ".cxx", ".hpp", ".h", ".hh"],
            display_name="C++",
            supports_semantics=False,
        )
    
    def can_handle(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in [".cpp", ".cc", ".cxx", ".hpp", ".h", ".hh"]
    
    def get_dependencies(self) -> list[str]:
        return ["tree-sitter", "tree-sitter-cpp"]
    
    def _get_text(self, node, content: str) -> str:
        return content[node.start_byte:node.end_byte]
    
    def _get_line_col(self, node, rel_path: str):
        return Location(file_path=rel_path, line=node.start_point[0] + 1, column=node.start_point[1])
    
    def analyze_file(self, file_path: Path, repo_root: Path) -> ModuleIR | None:
        if not TREE_SITTER_AVAILABLE or PARSER is None:
            logger.warning("tree-sitter not available for C++ parsing")
            return None
        try:
            content = file_path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Failed to read {file_path}: {e}")
            return None
        try:
            tree = PARSER.parse(bytes(content, "utf-8"))
        except Exception as e:
            logger.warning(f"Failed to parse {file_path}: {e}")
            return None
        
        rel_path = file_path.relative_to(repo_root).as_posix()
        is_test_file = (
            'test' in rel_path.lower() or 
            file_path.name.startswith('test_') or
            'gtest' in content or 'catch' in content.lower() or 'doctest' in content.lower()
        )
        
        module = ModuleIR(
            path=rel_path,
            language="cpp",
            content_hash=hashlib.sha256(content.encode()).hexdigest(),
        )
        
        self._visit_node(tree.root_node, content, module, rel_path, is_test_file, [])
        return module
    
    def _visit_node(self, node, content: str, module: ModuleIR, rel_path: str, is_test_file: bool, namespace_stack: list, current_class=None):
        node_type = node.type
        
        # Includes
        if node_type == 'preproc_include':
            for child in node.children:
                if child.type in ('string_literal', 'system_lib_string'):
                    include_path = self._get_text(child, content).strip('"<>')
                    module.imports.append(ImportIR(module=include_path, imported_symbols=[]))
            return
        
        # Namespace
        if node_type == 'namespace_definition':
            name_node = None
            for child in node.children:
                if child.type in ('namespace_identifier', 'identifier'):
                    name_node = child
                    break
            ns_name = self._get_text(name_node, content) if name_node else ''
            new_stack = namespace_stack + ([ns_name] if ns_name else [])
            for child in node.children:
                self._visit_node(child, content, module, rel_path, is_test_file, new_stack, current_class)
            return
        
        # Class/struct
        if node_type in ('class_specifier', 'struct_specifier'):
            name_node = None
            for child in node.children:
                if child.type == 'type_identifier':
                    name_node = child
                    break
            if name_node:
                class_name = self._get_text(name_node, content)
                qualified = '::'.join(namespace_stack + [class_name]) if namespace_stack else class_name
                base_classes = []
                for child in node.children:
                    if child.type == 'base_class_clause':
                        for gc in child.children:
                            if gc.type == 'type_identifier':
                                base_classes.append(self._get_text(gc, content))
                loc = self._get_line_col(node, rel_path)
                cls = ClassIR(
                    name=class_name,
                    qualified_name=qualified,
                    kind=SymbolKind.CLASS,
                    file_path=rel_path,
                    location=Range(start=loc, end=loc),
                    base_classes=base_classes,
                    methods=[],
                )
                module.classes.append(cls)
                for child in node.children:
                    if child.type == 'field_declaration_list':
                        for member in child.children:
                            self._visit_node(member, content, module, rel_path, is_test_file, namespace_stack, cls)
                return
        
        # Function definition
        if node_type == 'function_definition':
            declarator = None
            for child in node.children:
                if child.type in ('function_declarator', 'pointer_declarator', 'reference_declarator'):
                    declarator = child
                    break
            if declarator:
                func_name = self._extract_function_name(declarator, content)
                if func_name and func_name not in ['if', 'for', 'while']:
                    # TEST / TEST_F / TEST_P macros are parsed by tree-sitter as
                    # function_definition; extract the real test name (2nd arg).
                    test_macros = {'TEST', 'TEST_F', 'TEST_P', 'TYPED_TEST'}
                    if func_name in test_macros:
                        test_name = self._extract_test_macro_name(declarator, content)
                        if test_name:
                            loc = self._get_line_col(node, rel_path)
                            qualified = '::'.join(namespace_stack + [test_name]) if namespace_stack else test_name
                            test_case = TestCaseIR(name=test_name, qualified_name=qualified, file_path=rel_path, location=loc)
                            self._extract_calls(node, test_case, content, rel_path)
                            self._extract_assertions(node, test_case, content, rel_path)
                            module.test_cases.append(test_case)
                        # Do not register the macro itself as a regular function.
                        for child in node.children:
                            self._visit_node(child, content, module, rel_path, is_test_file, namespace_stack, current_class)
                        return
                    if current_class:
                        qualified = f"{current_class.qualified_name}::{func_name}"
                    else:
                        qualified = '::'.join(namespace_stack + [func_name]) if namespace_stack else func_name
                    loc = self._get_line_col(node, rel_path)
                    is_test = is_test_file and ('TEST' in content[max(0,node.start_byte-200):node.end_byte] or func_name.startswith('test'))
                    func = FunctionIR(
                        name=func_name,
                        qualified_name=qualified,
                        kind=SymbolKind.METHOD if current_class else SymbolKind.FUNCTION,
                        file_path=rel_path,
                        location=Range(start=loc, end=loc),
                        is_test=is_test,
                    )
                    self._extract_calls(node, func, content, rel_path)
                    self._extract_assertions(node, func, content, rel_path)
                    module.functions.append(func)
                    if current_class and qualified not in current_class.methods:
                        current_class.methods.append(qualified)
                    if is_test:
                        test_case = TestCaseIR(
                            name=func_name,
                            qualified_name=qualified,
                            file_path=rel_path,
                            location=loc,
                            assertions=func.assertions,
                            calls=func.calls,
                        )
                        module.test_cases.append(test_case)
            for child in node.children:
                self._visit_node(child, content, module, rel_path, is_test_file, namespace_stack, current_class)
            return
        
        # Function declaration
        if node_type == 'declaration':
            for child in node.children:
                if child.type == 'function_declarator':
                    func_name = self._extract_function_name(child, content)
                    if func_name and not any(f.qualified_name.endswith('::' + func_name) or f.name == func_name for f in module.functions):
                        if current_class:
                            qualified = f"{current_class.qualified_name}::{func_name}"
                        else:
                            qualified = '::'.join(namespace_stack + [func_name]) if namespace_stack else func_name
                        loc = self._get_line_col(node, rel_path)
                        func = FunctionIR(
                            name=func_name,
                            qualified_name=qualified,
                            kind=SymbolKind.METHOD if current_class else SymbolKind.FUNCTION,
                            file_path=rel_path,
                            location=Range(start=loc, end=loc),
                            is_test=False,
                        )
                        module.functions.append(func)
                        if current_class and qualified not in current_class.methods:
                            current_class.methods.append(qualified)
            for child in node.children:
                self._visit_node(child, content, module, rel_path, is_test_file, namespace_stack, current_class)
            return
        
        # GoogleTest/Catch2/Doctest macros
        if node_type == 'expression_statement':
            expr_text = self._get_text(node, content)
            import re
            test_name = None
            m = re.search(r'TEST\w*\s*\(\s*([^,]+)\s*,\s*([^)]+)\s*\)', expr_text)
            if m:
                test_name = m.group(2).strip()
            elif 'TEST_CASE(' in expr_text or 'SECTION(' in expr_text:
                m = re.search(r'TEST_CASE\s*\(\s*"([^"]+)"', expr_text)
                if not m:
                    m = re.search(r'SECTION\s*\(\s*"([^"]+)"', expr_text)
                if m:
                    test_name = m.group(1)
            if test_name:
                loc = self._get_line_col(node, rel_path)
                qualified = '::'.join(namespace_stack + [test_name]) if namespace_stack else test_name
                test_case = TestCaseIR(name=test_name, qualified_name=qualified, file_path=rel_path, location=loc)
                self._extract_calls(node, test_case, content, rel_path)
                self._extract_assertions(node, test_case, content, rel_path)
                module.test_cases.append(test_case)
        
        for child in node.children:
            self._visit_node(child, content, module, rel_path, is_test_file, namespace_stack, current_class)
    
    def _extract_function_name(self, node, content: str) -> str:
        if node.type in ('identifier', 'field_identifier', 'type_identifier'):
            return self._get_text(node, content)
        for child in node.children:
            name = self._extract_function_name(child, content)
            if name and name not in ['(', ')', '*', '&', 'const', '[', ']']:
                if 'operator' in name:
                    continue
                return name
        return ''

    def _extract_test_macro_name(self, declarator, content: str) -> str:
        """Extract the test name (2nd identifier arg) from a TEST(...) macro declarator."""
        idents = []
        for node in self._walk_cpp_nodes(declarator):
            if node.type in ('identifier', 'type_identifier'):
                nm = self._get_text(node, content)
                if nm and nm not in {'TEST', 'TEST_F', 'TEST_P', 'TYPED_TEST'}:
                    idents.append(nm)
        if len(idents) >= 2:
            return idents[1]
        return idents[0] if idents else ''

    def _walk_cpp_nodes(self, node):
        if node is None:
            return
        yield node
        for child in node.children:
            yield from self._walk_cpp_nodes(child)

    
    def _extract_calls(self, node, target, content: str, rel_path: str):
        if node.type == 'call_expression':
            for child in node.children:
                if child.type == 'identifier':
                    callee = self._get_text(child, content)
                    loc = self._get_line_col(child, rel_path)
                    target.calls.append(CallIR(callee_name=callee, location=loc))
                elif child.type in ('field_expression', 'qualified_identifier'):
                    callee = self._get_text(child, content)
                    loc = self._get_line_col(child, rel_path)
                    target.calls.append(CallIR(callee_name=callee, location=loc))
        for child in node.children:
            self._extract_calls(child, target, content, rel_path)
    
    def _extract_assertions(self, node, target, content: str, rel_path: str):
        if node.type == 'call_expression':
            call_text = self._get_text(node, content)
            if any(a in call_text for a in ['EXPECT_', 'ASSERT_', 'CHECK', 'REQUIRE']):
                loc = self._get_line_col(node, rel_path)
                for a in ['EXPECT_EQ', 'ASSERT_EQ', 'EXPECT_TRUE', 'ASSERT_TRUE', 'EXPECT_FALSE', 'ASSERT_FALSE', 'EXPECT_NE', 'EXPECT_THROW', 'ASSERT_THROW']:
                    if a in call_text:
                        target.assertions.append(AssertionIR(assertion_type=a, expression=a, quote=call_text[:120], location=loc))
                        break
                else:
                    for a in ['CHECK_EQ', 'REQUIRE_EQ', 'CHECK', 'REQUIRE']:
                        if a in call_text:
                            target.assertions.append(AssertionIR(assertion_type=a, expression=a, quote=call_text[:120], location=loc))
                            break
                    else:
                        target.assertions.append(AssertionIR(assertion_type='EXPECT', expression=call_text[:60], quote=call_text[:120], location=loc))
        for child in node.children:
            self._extract_assertions(child, target, content, rel_path)
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(repo_path=str(repo_root), languages=["cpp"])
        for dirpath, dirnames, filenames in os.walk(repo_root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fn in filenames:
                if not fn.endswith(('.cpp', '.cc', '.cxx', '.hpp', '.h', '.hh')):
                    continue
                file_path = Path(dirpath) / fn
                module_ir = self.analyze_file(file_path, repo_root)
                if module_ir:
                    repo_ir.modules[module_ir.path] = module_ir
                    for func in module_ir.functions:
                        repo_ir.functions[func.qualified_name] = func
                    for cls in module_ir.classes:
                        repo_ir.classes[cls.qualified_name] = cls
                    repo_ir.test_cases.extend(module_ir.test_cases)
        return repo_ir


def create_cpp_adapter() -> CppAdapter:
    return CppAdapter()
