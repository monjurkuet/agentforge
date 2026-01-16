#!/usr/bin/env python3
"""
Test script for real tool calling functionality
"""

import asyncio
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from tool_framework import tool_registry, tool_executor
from working_planner import generate_plan, execute_with_healing, DatabaseManager, healer
import uuid


async def test_tool_framework():
    """Test the tool framework with real codebase analysis"""
    print("🧪 Testing Tool Framework")
    print("=" * 50)

    # Test 1: List available tools
    print("\n📋 Available Tools:")
    for category, tools in tool_registry.categories.items():
        print(f"  {category}: {', '.join(tools)}")

    # Test 2: Test filesystem tools
    print("\n🔧 Testing Filesystem Tools:")
    result = await tool_executor.execute_tool("read_file", {"path": "tool_framework.py"})
    print(f"  read_file result: {result.success}")
    if result.success:
        print(f"    File size: {result.metadata.get('size', 0)} bytes")

    result = await tool_executor.execute_tool("list_directory", {"path": ".", "recursive": False})
    print(f"  list_directory result: {result.success}")
    if result.success:
        print(f"    Found {len(result.result)} items")

    # Test 3: Test code analysis tools
    print("\n🔍 Testing Code Analysis Tools:")
    result = await tool_executor.execute_tool(
        "analyze_code_structure", {"file_path": "working_planner.py"}
    )
    print(f"  analyze_code_structure result: {result.success}")
    if result.success:
        analysis = result.result
        print(f"    Functions: {len(analysis.get('functions', []))}")
        print(f"    Classes: {len(analysis.get('classes', []))}")
        print(f"    Imports: {len(analysis.get('imports', []))}")

    # Test 4: Test pattern detection
    print("\n🎯 Testing Pattern Detection:")
    result = await tool_executor.execute_tool(
        "search_code_patterns", {"pattern": r"async def \w+\(", "directory": "."}
    )
    print(f"  search_code_patterns result: {result.success}")
    if result.success:
        total_matches = sum(len(file_data.get("matches", [])) for file_data in result.result)
        print(f"    Found {total_matches} async function definitions")

    print("\n✅ Tool framework test completed!")


async def test_codebase_analysis_planning():
    """Test generating and executing a codebase analysis plan"""
    print("\n🎯 Testing Codebase Analysis Plan")
    print("=" * 50)

    # Generate a plan for codebase analysis
    session_id = str(uuid.uuid4())
    goal = "Analyze the autonomous planner codebase and identify improvement opportunities"

    print(f"📝 Goal: {goal}")
    print("\n🤖 Generating plan...")

    # Initialize database manager
    db = DatabaseManager()

    try:
        plan_result = await generate_plan(session_id, goal)
        print(f"✅ Plan generated successfully")

        # Extract plan from result
        if isinstance(plan_result, dict) and "plan" in plan_result:
            plan = plan_result["plan"]
        else:
            # Try to parse as JSON
            import json

            plan = json.loads(plan_result) if isinstance(plan_result, str) else plan_result

        print(f"📋 Plan has {len(plan.get('steps', []))} steps")
        print("\n🚀 Executing plan with real tools...")

        # Execute with real tools
        execution_result = await execute_with_healing(session_id, plan, 1)

        print(f"\n📊 Execution Results:")
        print(f"  ✅ Completed: {len(execution_result.get('completed', []))} steps")
        print(f"  ❌ Failed: {len(execution_result.get('failed', []))} steps")
        print(f"  🔄 Needs Refine: {execution_result.get('needs_refine', False)}")

        # Show execution history
        history = tool_executor.get_execution_history()
        print(f"\n📈 Tool Execution History:")
        for record in history:
            status = "✅" if record["success"] else "❌"
            print(f"  {status} {record['tool']} ({record['execution_time']:.2f}s)")

    except Exception as e:
        print(f"❌ Error during analysis: {e}")
        import traceback

        traceback.print_exc()


async def main():
    """Main test function"""
    print("🚀 Autonomous Planner Real Tool Test")
    print("=" * 60)

    await test_tool_framework()
    await test_codebase_analysis_planning()

    print("\n🎉 Test completed!")


if __name__ == "__main__":
    asyncio.run(main())
