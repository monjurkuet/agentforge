#!/usr/bin/env python3
"""
Real Tool Framework for Autonomous Planner
Replaces simulation with actual tool execution capabilities
"""

import asyncio
import os
import json
import ast
import subprocess
import re
from pathlib import Path
from typing import Dict, List, Optional, Any, Union, Callable
from dataclasses import dataclass, field
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


@dataclass
class Tool:
    """Base tool definition"""

    name: str
    description: str
    parameters: Dict[str, Any]
    function: Callable[..., Any]
    category: str = "general"


@dataclass
class ToolCallResult:
    """Result of tool execution"""

    success: bool
    result: Any
    error: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class ToolRegistry:
    """Central registry for all available tools"""

    def __init__(self):
        self.tools: Dict[str, Tool] = {}
        self.categories: Dict[str, List[str]] = {}
        self._register_default_tools()

    def register_tool(self, tool: Tool):
        """Register a new tool"""
        self.tools[tool.name] = tool
        if tool.category not in self.categories:
            self.categories[tool.category] = []
        self.categories[tool.category].append(tool.name)
        logger.info(f"Registered tool: {tool.name} in category {tool.category}")

    def get_tool(self, name: str) -> Optional[Tool]:
        """Get tool by name"""
        return self.tools.get(name)

    def list_tools_by_category(self, category: str) -> List[str]:
        """List all tools in a category"""
        return self.categories.get(category, [])

    def _register_default_tools(self):
        """Register all default analysis tools"""

        # Filesystem Tools
        self.register_tool(
            Tool(
                name="read_file",
                description="Read contents of a file at given path",
                parameters={"path": "string", "encoding": "string (optional)"},
                function=self._read_file,
                category="filesystem",
            )
        )

        self.register_tool(
            Tool(
                name="list_directory",
                description="List contents of a directory",
                parameters={"path": "string", "recursive": "boolean (optional)"},
                function=self._list_directory,
                category="filesystem",
            )
        )

        self.register_tool(
            Tool(
                name="search_files",
                description="Search for files matching patterns",
                parameters={
                    "pattern": "string",
                    "path": "string (optional)",
                    "file_type": "string (optional)",
                },
                function=self._search_files,
                category="filesystem",
            )
        )

        # Code Analysis Tools
        self.register_tool(
            Tool(
                name="analyze_code_structure",
                description="Analyze Python code structure, functions, classes, imports",
                parameters={"file_path": "string"},
                function=self._analyze_code_structure,
                category="code_analysis",
            )
        )

        # Pattern Detection Tools
        self.register_tool(
            Tool(
                name="search_code_patterns",
                description="Search for specific code patterns using regex",
                parameters={
                    "pattern": "string",
                    "file_path": "string (optional)",
                    "directory": "string (optional)",
                },
                function=self._search_code_patterns,
                category="pattern_analysis",
            )
        )

        self.register_tool(
            Tool(
                name="detect_antipatterns",
                description="Detect common anti-patterns in Python code",
                parameters={"file_path": "string", "checks": "list (optional)"},
                function=self._detect_antipatterns,
                category="pattern_analysis",
            )
        )

        # Execution Tools
        self.register_tool(
            Tool(
                name="execute_command",
                description="Execute shell command safely (whitelisted: ls, pwd, date, uv, pytest, ruff, python)",
                parameters={
                    "command": "string",
                    "cwd": "string (optional)",
                    "timeout": "integer (optional)",
                },
                function=self._execute_command,
                category="execution",
            )
        )

    # Filesystem Tool Implementations
    async def _read_file(self, path: str, encoding: str = "utf-8") -> ToolCallResult:
        """Read file contents"""
        try:
            file_path = Path(path)
            if not file_path.exists():
                return ToolCallResult(False, None, f"File not found: {path}")

            content = file_path.read_text(encoding=encoding)
            return ToolCallResult(
                True, content, metadata={"size": len(content), "lines": content.count("\n") + 1}
            )
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    async def _list_directory(self, path: str, recursive: bool = False) -> ToolCallResult:
        """List directory contents"""
        try:
            dir_path = Path(path)
            if not dir_path.exists():
                return ToolCallResult(False, None, f"Directory not found: {path}")

            if recursive:
                items = list(dir_path.rglob("*"))
            else:
                items = list(dir_path.iterdir())

            result = []
            for item in items:
                result.append(
                    {
                        "path": str(item),
                        "type": "directory" if item.is_dir() else "file",
                        "size": item.stat().st_size if item.is_file() else 0,
                    }
                )

            return ToolCallResult(True, result)
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    async def _search_files(
        self, pattern: str, path: str = ".", file_type: Optional[str] = ""
    ) -> ToolCallResult:
        """Search for files matching pattern"""
        try:
            search_path = Path(path)
            results = []

            search_pattern = pattern
            if file_type:
                search_pattern = f"{pattern}.{file_type}"

            for file_p in search_path.rglob(search_pattern):
                results.append(str(file_p))

            return ToolCallResult(True, results)
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    # Code Analysis Tool Implementations
    async def _analyze_code_structure(self, file_path: str) -> ToolCallResult:
        """Analyze Python code structure"""
        try:
            content = Path(file_path).read_text()
            tree = ast.parse(content)

            analysis = {"imports": [], "functions": [], "classes": [], "constants": []}

            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        analysis["imports"].append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    for alias in node.names:
                        analysis["imports"].append(f"{module}.{alias.name}")
                elif isinstance(node, ast.FunctionDef):
                    analysis["functions"].append(
                        {
                            "name": node.name,
                            "line": node.lineno,
                            "args": [arg.arg for arg in node.args.args],
                            "docstring": ast.get_docstring(node),
                        }
                    )
                elif isinstance(node, ast.ClassDef):
                    analysis["classes"].append(
                        {
                            "name": node.name,
                            "line": node.lineno,
                            "methods": [
                                n.name for n in node.body if isinstance(n, ast.FunctionDef)
                            ],
                            "docstring": ast.get_docstring(node),
                        }
                    )

            return ToolCallResult(True, analysis)
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    # Pattern Analysis Tools
    async def _search_code_patterns(
        self, pattern: str, file_path: Optional[str] = "", directory: Optional[str] = ""
    ) -> ToolCallResult:
        """Search for code patterns using regex"""
        try:
            regex = re.compile(pattern, re.MULTILINE)
            results = []

            files_to_search: List[Path] = []
            if file_path:
                files_to_search = [Path(file_path)]
            elif directory:
                files_to_search = list(Path(directory).rglob("*.py"))
            else:
                files_to_search = list(Path(".").rglob("*.py"))

            for f_p in files_to_search:
                try:
                    content = f_p.read_text()
                    lines = content.split("\n")

                    matches = []
                    for line_num, line in enumerate(lines, 1):
                        match_obj = regex.search(line)
                        if match_obj:
                            matches.append(
                                {
                                    "line": line_num,
                                    "content": line.strip(),
                                    "match": match_obj.group(),
                                }
                            )

                    if matches:
                        results.append({"file": str(f_p), "matches": matches})
                except Exception:
                    continue  # Skip files that can't be read

            return ToolCallResult(True, results)
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    async def _detect_antipatterns(
        self, file_path: str, checks: Optional[List[str]] = None
    ) -> ToolCallResult:
        """Detect common anti-patterns"""
        used_checks = checks if checks is not None else ["long_functions", "bare_except"]

        try:
            content = Path(file_path).read_text()
            tree = ast.parse(content)
            issues = []

            for node in ast.walk(tree):
                if "long_functions" in used_checks and isinstance(node, ast.FunctionDef):
                    if len(node.body) > 20:
                        issues.append(
                            {
                                "type": "long_function",
                                "line": node.lineno,
                                "function": node.name,
                                "issue": f"Function '{node.name}' is too long ({len(node.body)} lines)",
                            }
                        )

                if "bare_except" in used_checks and isinstance(node, ast.ExceptHandler):
                    if node.type is None:
                        issues.append(
                            {
                                "type": "bare_except",
                                "line": node.lineno,
                                "issue": "Bare except clause detected",
                            }
                        )

            return ToolCallResult(True, {"issues": issues, "total": len(issues)})
        except Exception as e:
            return ToolCallResult(False, None, str(e))

    # Execution Tools
    async def _execute_command(
        self, command: str, cwd: Optional[str] = "", timeout: int = 30
    ) -> ToolCallResult:
        """Execute shell command safely using a whitelist approach"""
        try:
            # Security: Whitelist approach
            allowed_base_commands = ["ls", "pwd", "date", "uv", "pytest", "ruff", "python"]
            base_cmd = command.split()[0]
            if base_cmd not in allowed_base_commands:
                return ToolCallResult(False, None, f"Command '{base_cmd}' is not in the whitelist")

            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=cwd if cwd else None,
            )

            return ToolCallResult(
                success=result.returncode == 0,
                result={
                    "stdout": result.stdout,
                    "stderr": result.stderr,
                    "returncode": result.returncode,
                },
            )
        except subprocess.TimeoutExpired:
            return ToolCallResult(False, None, f"Command timed out after {timeout} seconds")
        except Exception as e:
            return ToolCallResult(False, None, str(e))


class ToolExecutor:
    """Executes tools and manages tool calls"""

    def __init__(self, registry: ToolRegistry):
        self.registry = registry
        self.execution_history: List[Dict[str, Any]] = []

    async def execute_tool(self, tool_name: str, parameters: Dict[str, Any]) -> ToolCallResult:
        """Execute a tool with given parameters"""
        print(f"\n🛠️ [TOOL CALL] {tool_name}({parameters})")
        tool = self.registry.get_tool(tool_name)
        if not tool:
            print(f"❌ [TOOL ERROR] Tool not found: {tool_name}")
            return ToolCallResult(False, None, f"Tool not found: {tool_name}")

        start_time = datetime.now()
        try:
            result = await tool.function(**parameters)
            execution_time = (datetime.now() - start_time).total_seconds()

            if result.success:
                print(f"✅ [TOOL SUCCESS] {tool_name} ({execution_time:.2f}s)")
                # Print a preview of the result if it's not too huge
                res_str = str(result.result)
                if len(res_str) > 500:
                    res_str = res_str[:500] + "... (truncated)"
                print(f"📄 [RESULT]: {res_str}")
            else:
                print(f"⚠️ [TOOL FAILED] {tool_name} ({execution_time:.2f}s): {result.error}")

            self.execution_history.append(
                {
                    "tool": tool_name,
                    "parameters": parameters,
                    "success": result.success,
                    "execution_time": execution_time,
                    "timestamp": start_time.isoformat(),
                }
            )

            logger.info(f"Executed {tool_name} in {execution_time:.2f}s: {result.success}")
            return result

        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            self.execution_history.append(
                {
                    "tool": tool_name,
                    "parameters": parameters,
                    "success": False,
                    "error": str(e),
                    "execution_time": execution_time,
                    "timestamp": start_time.isoformat(),
                }
            )
            logger.error(f"Tool {tool_name} failed: {e}")
            return ToolCallResult(False, None, str(e))

    def get_execution_history(self) -> List[Dict[str, Any]]:
        """Get execution history"""
        return self.execution_history.copy()


# Global tool registry instance
tool_registry = ToolRegistry()
tool_executor = ToolExecutor(tool_registry)
