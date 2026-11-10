"""
TypeScript Compiler API based adapter for semantic analysis.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path

from backend.app.lang.ir import (
    RepositoryIR, ModuleIR, FunctionIR, ClassIR, TestCaseIR, AssertionIR,
    CallIR, ImportIR, Location, Range, SymbolKind
)

logger = logging.getLogger(__name__)


class TypeScriptCompilerAdapter:
    def __init__(self):
        self.node_available = self._check_node()
    
    def _check_node(self) -> bool:
        try:
            result = subprocess.run(['node', '--version'], capture_output=True, timeout=5)
            return result.returncode == 0
        except Exception:
            return False
    
    def analyze_repository(self, repo_root: Path) -> RepositoryIR:
        repo_root = repo_root.resolve()
        repo_ir = RepositoryIR(repo_path=str(repo_root), languages=["typescript"])
        
        if not self.node_available:
            return repo_ir
        
        script = """
const ts = require('typescript/unstable/ast');
const astUtils = require('typescript/unstable/ast/utils');
const factory = require('typescript/unstable/ast/factory');
const fs = require('fs');
const path = require('path');

const repoRoot = process.argv[2];
const result = { modules: [], functions: [], classes: [], testCases: [] };

function getAllFiles(dir, files = []) {
  try {
    const entries = fs.readdirSync(dir, { withFileTypes: true });
    for (const entry of entries) {
      if (entry.name.startsWith('.') || entry.name === 'node_modules' || entry.name === 'dist' || entry.name === 'build') continue;
      const fullPath = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        getAllFiles(fullPath, files);
      } else if (entry.name.endsWith('.ts') || entry.name.endsWith('.tsx')) {
        files.push(fullPath);
      }
    }
  } catch(e) {}
  return files;
}

const files = getAllFiles(repoRoot);
if (files.length === 0) {
  console.log(JSON.stringify(result));
  process.exit(0);
}

for (const fileName of files) {
  try {
    const sourceText = fs.readFileSync(fileName, 'utf8');
    const relPath = path.relative(repoRoot, fileName).replace(/\\\\/g, '/');
    const isTestFile = relPath.includes('test') || relPath.includes('spec') || 
                       relPath.endsWith('.test.ts') || relPath.endsWith('.spec.ts') ||
                       relPath.endsWith('.test.tsx') || relPath.endsWith('.spec.tsx');
    
    const module = { path: relPath, imports: [], functions: [], classes: [], testCases: [] };
    
    // Use scanner approach - fallback to regex-based extraction for TS 7
    // Try to parse with scanner
    try {
      const scanner = require('typescript/unstable/ast/scanner');
      // Basic extraction via regex as fallback for TS 7 API changes
    } catch(e) {}
    
    // Regex-based extraction for classes, functions, imports, tests
    const importRe = /import\s+(?:[\{\\w\s,*]+from\s+)?['"]([^'"]+)['"]/g;
    let m;
    while ((m = importRe.exec(sourceText)) !== null) {
      module.imports.push(m[1]);
    }
    
    // Classes
    const classRe = /(?:export\s+)?(?:abstract\s+)?class\s+(\w+)(?:\s+extends\s+(\w+))?(?:\s+implements\s+([^{]+))?\s*\{/g;
    while ((m = classRe.exec(sourceText)) !== null) {
      const clsName = m[1];
      const lineStart = sourceText.substring(0, m.index).split('\\n').length;
      const cls = { name: clsName, methods: [], line: lineStart, column: 0, base: m[2] || null };
      // Find methods in class
      const classBodyStart = m.index + m[0].length;
      // Simple method extraction
      const methodRe = /(?:public|private|protected|readonly|static|async|\s)*(\w+)\s*\([^)]*\)\s*[:{]/g;
      methodRe.lastIndex = classBodyStart;
      const classEnd = sourceText.indexOf('\\n}\\n', classBodyStart);
      const searchEnd = classEnd > classBodyStart ? classEnd : classBodyStart + 2000;
      let mm;
      while ((mm = methodRe.exec(sourceText)) !== null && mm.index < searchEnd) {
        if (mm[1] !== 'if' && mm[1] !== 'for' && mm[1] !== 'while' && mm[1] !== 'catch' && mm[1] !== 'switch') {
          cls.methods.push(mm[1]);
          const mline = sourceText.substring(0, mm.index).split('\\n').length;
          const func = {
            name: mm[1],
            qualifiedName: relPath.replace(/\\.tsx?$/, '').replace(/\\//g, '.') + ':' + clsName + '.' + mm[1],
            kind: 'method',
            isTest: isTestFile,
            line: mline,
            column: 0,
            calls: [],
            assertions: []
          };
          // Extract calls/assertions in nearby context
          const ctxStart = mm.index;
          const ctxEnd = Math.min(mm.index + 500, searchEnd);
          const ctx = sourceText.substring(ctxStart, ctxEnd);
          const callRe = /(\w+)\s*\(/g;
          let cm;
          while ((cm = callRe.exec(ctx)) !== null) {
            if (cm[1] !== mm[1]) func.calls.push({ name: cm[1], line: mline, column: 0 });
          }
          const assertRe = /expect\s*\(|toBe|toEqual|toThrow/g;
          if (assertRe.test(ctx)) {
            func.assertions.push({ type: 'expect', line: mline, column: 0 });
          }
          module.functions.push(func);
        }
      }
      module.classes.push(cls);
    }
    
    // Standalone functions
    const funcRe = /(?:export\s+)?(?:async\s+)?function\s+(\w+)\s*\(/g;
    while ((m = funcRe.exec(sourceText)) !== null) {
      const name = m[1];
      const lineStart = sourceText.substring(0, m.index).split('\\n').length;
      const func = {
        name: name,
        qualifiedName: relPath.replace(/\\.tsx?$/, '').replace(/\\//g, '.') + ':' + name,
        kind: 'function',
        isTest: isTestFile || name.startsWith('test'),
        line: lineStart,
        column: 0,
        calls: [],
        assertions: []
      };
      const ctxEnd = Math.min(m.index + 800, sourceText.length);
      const ctx = sourceText.substring(m.index, ctxEnd);
      const callRe = /(\w+)\s*\(/g;
      let cm;
      while ((cm = callRe.exec(ctx)) !== null) {
        if (cm[1] !== name) func.calls.push({ name: cm[1], line: lineStart, column: 0 });
      }
      if (/expect\s*\(|assert/i.test(ctx)) {
        func.assertions.push({ type: 'expect', line: lineStart, column: 0 });
      }
      module.functions.push(func);
      if (func.isTest) {
        module.testCases.push({ name: name, qualifiedName: func.qualifiedName, line: lineStart, column: 0, assertions: func.assertions, calls: func.calls });
      }
    }
    
    // Arrow functions assigned to const
    const arrowRe = /(?:export\s+)?const\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>/g;
    while ((m = arrowRe.exec(sourceText)) !== null) {
      const name = m[1];
      const lineStart = sourceText.substring(0, m.index).split('\\n').length;
      const func = {
        name: name,
        qualifiedName: relPath.replace(/\\.tsx?$/, '').replace(/\\//g, '.') + ':' + name,
        kind: 'function',
        isTest: isTestFile || name.startsWith('test'),
        line: lineStart,
        column: 0,
        calls: [],
        assertions: []
      };
      const ctxEnd = Math.min(m.index + 800, sourceText.length);
      const ctx = sourceText.substring(m.index, ctxEnd);
      const callRe = /(\w+)\s*\(/g;
      let cm;
      while ((cm = callRe.exec(ctx)) !== null) {
        if (cm[1] !== name) func.calls.push({ name: cm[1], line: lineStart, column: 0 });
      }
      if (/expect\s*\|assert/i.test(ctx)) {
        func.assertions.push({ type: 'expect', line: lineStart, column: 0 });
      }
      module.functions.push(func);
    }
    
    // Test cases with it/test
    const testRe = /(?:it|test)\s*\(\s*['"]([^'"]+)['"]/g;
    while ((m = testRe.exec(sourceText)) !== null && isTestFile) {
      const testName = m[1];
      const lineStart = sourceText.substring(0, m.index).split('\\n').length;
      const testCase = { name: testName, qualifiedName: relPath.replace(/\\.tsx?$/, '').replace(/\\//g, '.') + ':' + testName, line: lineStart, column: 0, assertions: [], calls: [] };
      const ctxEnd = Math.min(m.index + 1000, sourceText.length);
      const ctx = sourceText.substring(m.index, ctxEnd);
      const callRe = /(\w+)\s*\(/g;
      let cm;
      while ((cm = callRe.exec(ctx)) !== null) {
        testCase.calls.push({ name: cm[1], line: lineStart, column: 0 });
      }
      const assertRe = /expect|toBe|toEqual|toThrow|assert/g;
      if (assertRe.test(ctx)) {
        testCase.assertions.push({ type: 'expect', line: lineStart, column: 0 });
      }
      module.testCases.push(testCase);
    }
    
    if (module.functions.length > 0 || module.classes.length > 0 || module.testCases.length > 0 || module.imports.length > 0) {
      result.modules.push(module);
    }
  } catch (e) {
    // skip file
  }
}

console.log(JSON.stringify(result));
"""
        
        try:
            with tempfile.NamedTemporaryFile(mode='w', suffix='.js', delete=False) as f:
                f.write(script)
                script_path = f.name
            
            result = subprocess.run(
                ['node', script_path, str(repo_root)],
                cwd=str(repo_root),
                env={**os.environ, 'NODE_PATH': '/Users/dell/Documents/Spectrail/node_modules'},
                capture_output=True,
                timeout=60
            )
            
            os.unlink(script_path)
            
            if result.returncode != 0:
                logger.warning(f"TS analysis failed: {result.stderr[:200]}")
                return repo_ir
            
            data = json.loads(result.stdout)
            return self._build_ir(repo_root, data)
        except Exception as e:
            logger.warning(f"TS analysis error: {e}")
            return repo_ir
    
    def _build_ir(self, repo_root: Path, data: dict) -> RepositoryIR:
        repo_ir = RepositoryIR(repo_path=str(repo_root), languages=["typescript"])
        for mod_data in data.get('modules', []):
            module = ModuleIR(
                path=mod_data['path'],
                language='typescript',
                content_hash='',
            )
            for imp in mod_data.get('imports', []):
                module.imports.append(ImportIR(module=imp, imported_symbols=[]))
            for cls_data in mod_data.get('classes', []):
                cls = ClassIR(
                    name=cls_data['name'],
                    qualified_name=f"{mod_data['path'].replace('.ts','').replace('.tsx','').replace('/','.')}:{cls_data['name']}",
                    kind=SymbolKind.CLASS,
                    file_path=mod_data['path'],
                    location=Range(
                        start=Location(file_path=mod_data['path'], line=cls_data.get('line', 1), column=cls_data.get('column', 0)),
                        end=Location(file_path=mod_data['path'], line=cls_data.get('line', 1), column=cls_data.get('column', 0)),
                    ),
                    methods=cls_data.get('methods', []),
                )
                module.classes.append(cls)
                repo_ir.classes[cls.qualified_name] = cls
            for func_data in mod_data.get('functions', []):
                func = FunctionIR(
                    name=func_data['name'],
                    qualified_name=func_data['qualifiedName'],
                    kind=SymbolKind.METHOD if func_data.get('kind') == 'method' else SymbolKind.FUNCTION,
                    file_path=mod_data['path'],
                    location=Range(
                        start=Location(file_path=mod_data['path'], line=func_data.get('line', 1), column=func_data.get('column', 0)),
                        end=Location(file_path=mod_data['path'], line=func_data.get('line', 1), column=func_data.get('column', 0)),
                    ),
                    is_test=func_data.get('isTest', False),
                )
                for c in func_data.get('calls', []):
                    func.calls.append(CallIR(callee_name=c['name'], location=Location(file_path=mod_data['path'], line=c['line'], column=c['column'])))
                for a in func_data.get('assertions', []):
                    func.assertions.append(AssertionIR(assertion_type=a['type'], expression=a['type'], quote=a['type'], location=Location(file_path=mod_data['path'], line=a['line'], column=a['column'])))
                module.functions.append(func)
                repo_ir.functions[func.qualified_name] = func
            for tc_data in mod_data.get('testCases', []):
                tc = TestCaseIR(
                    name=tc_data['name'],
                    qualified_name=tc_data['qualifiedName'],
                    file_path=mod_data['path'],
                    location=Location(file_path=mod_data['path'], line=tc_data.get('line', 1), column=tc_data.get('column', 0)),
                )
                for a in tc_data.get('assertions', []):
                    tc.assertions.append(AssertionIR(assertion_type=a['type'], expression=a['type'], quote=a['type'], location=Location(file_path=mod_data['path'], line=a['line'], column=a['column'])))
                for c in tc_data.get('calls', []):
                    tc.calls.append(CallIR(callee_name=c['name'], location=Location(file_path=mod_data['path'], line=c['line'], column=c['column'])))
                module.test_cases.append(tc)
                repo_ir.test_cases.append(tc)
            repo_ir.modules[module.path] = module
        return repo_ir


def create_typescript_compiler_adapter():
    return TypeScriptCompilerAdapter()
