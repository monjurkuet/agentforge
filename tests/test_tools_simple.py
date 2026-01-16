#!/usr/bin/env python3
"""
Simple test for tool framework without database dependencies
"""

import asyncio
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tool_framework import tool_registry, tool_executor


async def test_basic_tool_functionality():
    """Test basic tool functionality"""
    print("🧪 Testing Basic Tool Functionality")
    print("=" * 50)

    # Test 1: List available tools
    print("\n📋 Available Tools:")
    for category, tools in tool_registry.categories.items():
        print(f"  {category}: {', '.join(tools)}")

    # Test 2: Test read_file tool
    print("\n🔧 Testing read_file tool:")
    result = await tool_executor.execute_tool("read_file", {"path": "tool_framework.py"})
    print(f"  Success: {result.success}")
    if result.success:
        print(f"  File size: {result.metadata.get('size', 0)} bytes")
        print(f"  Line count: {result.metadata.get('lines', 0)}")

    # Test 3: Test list_directory tool
    print("\n📁 Testing list_directory tool:")
    result = await tool_executor.execute_tool("list_directory", {"path": ".", "recursive": False})
    print(f"  Success: {result.success}")
    if result.success:
        items = result.result
        files = [item for item in items if item["type"] == "file"]
        dirs = [item for item in items if item["type"] == "directory"]
        print(f"  Found {len(files)} files, {len(dirs)} directories")

    # Test 4: Test search_files tool
    print("\n🔍 Testing search_files tool:")
    result = await tool_executor.execute_tool("search_files", {"pattern": "*.py"})
    print(f"  Success: {result.success}")
    if result.success:
        print(f"  Found {len(result.result)} Python files")
        for file in result.result[:5]:  # Show first 5
            print(f"    - {file}")

    # Test 5: Test analyze_code_structure tool
    print("\n🔬 Testing analyze_code_structure tool:")
    result = await tool_executor.execute_tool(
        "analyze_code_structure", {"file_path": "working_planner.py"}
    )
    print(f"  Success: {result.success}")
    if result.success:
        analysis = result.result
        print(f"  Functions: {len(analysis.get('functions', []))}")
        print(f"  Classes: {len(analysis.get('classes', []))}")
        print(f"  Imports: {len(analysis.get('imports', []))}")

        # Show some functions
        functions = analysis.get("functions", [])
        if functions:
            print("  Sample functions:")
            for func in functions[:3]:
                print(f"    - {func['name']} (line {func['line']})")

    # Test 6: Test search_code_patterns tool
    print("\n🎯 Testing search_code_patterns tool:")
    result = await tool_executor.execute_tool(
        "search_code_patterns", {"pattern": r"async def \w+\(", "directory": "."}
    )
    print(f"  Success: {result.success}")
    if result.success:
        total_matches = sum(len(file_data.get("matches", [])) for file_data in result.result)
        print(f"  Found {total_matches} async function definitions")

        # Show some matches
        for file_data in result.result[:2]:
            print(f"    File: {file_data['file']}")
            for match in file_data["matches"][:2]:
                print(f"      Line {match['line']}: {match['content'][:60]}...")

    # Test 7: Test detect_antipatterns tool
    print("\n🚨 Testing detect_antipatterns tool:")
    result = await tool_executor.execute_tool(
        "detect_antipatterns", {"file_path": "working_planner.py"}
    )
    print(f"  Success: {result.success}")
    if result.success:
        issues = result.result.get("issues", [])
        print(f"  Found {len(issues)} potential issues")
        for issue in issues[:3]:
            print(f"    - {issue['type']} at line {issue['line']}: {issue['issue'][:60]}...")

    # Test 8: Test execute_command tool (safe command)
    print("\n💻 Testing execute_command tool:")
    result = await tool_executor.execute_tool(
        "execute_command", {"command": "echo 'Hello from tool framework!'"}
    )
    print(f"  Success: {result.success}")
    if result.success:
        output = result.result.get("stdout", "").strip()
        print(f"  Output: {output}")

    # Show execution summary
    print("\n📈 Tool Execution Summary:")
    history = tool_executor.get_execution_history()
    successful = sum(1 for record in history if record["success"])
    total = len(history)
    print(f"  Total executions: {total}")
    print(f"  Successful: {successful}/{total}")
    print(f"  Success rate: {successful / total * 100:.1f}%")

    print("\n✅ Basic tool functionality test completed!")


async def main():
    """Main test function"""
    print("🚀 Tool Framework Simple Test")
    print("=" * 40)

    await test_basic_tool_functionality()

    print("\n🎉 Test completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())
