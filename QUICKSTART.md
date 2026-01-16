# Quick Start Guide

## Setup (2 minutes)

```bash
cd /home/administrator/dev/customLLM/autonomous-planner

# Create virtual environment with uv
uv venv
source .venv/bin/activate

# Install dependencies (includes psycopg2 for PostgreSQL)
uv pip install httpx pydantic python-dotenv psycopg2-binary

# Configure API (optional - defaults work for localhost:8317)
cp .env.example .env
```

## Run Your First Task

```bash
source .venv/bin/activate

# Simple task
python3 working_planner.py "Plan a weekend trip to Tokyo"

# Complex task
python3 working_planner.py "Research renewable energy options for home"

# Or use the run script
./run.sh "Plan a weekend trip to Tokyo"
```

## What Happens

1. **Planner** (qwen3-max) generates initial structured plan (JSON)
2. **Debate Cycle** starts (2-5 adaptive rounds):
   - 4 critics analyze from different perspectives (parallel):
     - Risk Analysis (deepseek-v3.2)
     - Logic Verification (gemini-2.5-pro)
     - Ethics (qwen3-max)
     - Pragmatism (deepseek-v3.2)
   - **Synthesizer** calculates consensus score
   - **Refiner** creates improved plan
   - Cycle repeats until convergence or max rounds

3. **Adaptive Termination**:
   - Stops if consensus >= 0.6
   - Stops if diminishing returns detected (< 5% improvement)
   - Stops after max 5 rounds (safety)

4. **VIGIL Self-Healing Execution**:
   - Runs plan step-by-step
   - Tracks failures in EmotionalBank
   - Diagnoses error patterns (timeout, auth, validation, etc.)
   - Generates repair strategies
   - Re-enters debate on critical failures
   - All data stored in PostgreSQL

5. **Persistent Storage** (PostgreSQL):
   - Sessions, plans, critiques, syntheses
   - Execution logs with retry counts
   - Failure patterns for learning
   - Model performance metrics

## Example Output

```
======================================================================
 AUTONOMOUS PLAN-CRITIQUE-REFINE SYSTEM (PostgreSQL + VIGIL)
======================================================================

📋 Task: Plan a weekend trip to Tokyo
🤖 Models: 5 unique (heterogeneous)
🔄 Adaptive termination enabled
🛡 VIGIL Self-Healing enabled
💾 PostgreSQL persistence enabled
======================================================================

🆔 Session ID: 749e669d-ed53-4cc0-9020-7f48caedafc0

📝 Phase 1: Planning
✓ Plan generated with 3 steps

💬 Phase 2: Multi-Agent Debate

--- Round 1 ---
  Consensus: 0.85
  ✓ Plan refined

--- Round 2 ---
  Consensus: 0.85
  🎯 Consensus reached (0.85)!

🚀 Executing 2 steps with VIGIL self-healing...
📍 Step 1/2: Confirm arrival by early Friday afternoon...
  ✓ Completed
📍 Step 2/2: Use a Suica or Pasmo IC card for transit...
  ✓ Completed

✅ Completed: 2/2 steps
   Failed: 0 steps

======================================================================
📊 Session ID: 749e669d-ed53-4cc0-9020-7f48caedafc0
Plan executed successfully!
======================================================================
```

## PostgreSQL Verification

```bash
# Check stored sessions
PGPASSWORD="" psql -h localhost -U agentzero -d autonomous_planner -c "SELECT * FROM sessions;"

# Check model performance
PGPASSWORD="" psql -h localhost -U agentzero -d autonomous_planner -c "SELECT * FROM model_performance;"

# View all critiques
PGPASSWORD="" psql -h localhost -U agentzero -d autonomous_planner -c "SELECT * FROM critiques;"
```

## Troubleshooting

**API not responding?**
```bash
# Check API is running
curl http://localhost:8317/v1/models

# Should return list of models including:
# - qwen3-max
# - deepseek-v3.2
# - gemini-2.5-pro
```

**Getting timeouts?**
```bash
# Increase timeout in working_planner.py line 26
async with httpx.AsyncClient(timeout=120.0) as client:
```

**Models not found?**
```bash
# Check available models
curl http://localhost:8317/v1/models | python3 -c "import sys,json; print(json.load(sys.stdin)['data'][0]['id'] for i in range(5))"

# Update MODELS dict in working_planner.py if needed
```

**Need to adjust debate rounds?**
```bash
# Edit working_planner.py lines 146-148
max_rounds = 3      # Change to 3 rounds for faster execution
min_rounds = 1      # Minimum rounds
consensus_threshold = 0.7  # Higher threshold for more debate
```

## Next Steps

1. ✅ Run first test task (working now!)
2. Monitor debate convergence in output
3. Try different types of tasks
4. Adjust model selection based on performance
5. Extend executor with actual tools

## Architecture Details

**Start Here**: [MASTER_PLAN.md](MASTER_PLAN.md) - Central hub for easy resumption

**Full Docs**: [README.md](README.md) - Complete architecture documentation

**Progress**: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) - Detailed progress tracker

**Current Status**: [STATUS_REPORT.md](STATUS_REPORT.md) - System metrics

**Future Ideas**: [NEXT_STEPS.md](NEXT_STEPS.md) - 10 enhancement ideas

## Status

**System**: ✅ FULLY OPERATIONAL
- ✅ Plan generation with JSON parsing
- ✅ Multi-agent critique with heterogeneous models
- ✅ Adaptive termination (consensus + diminishing returns)
- ✅ Plan refinement
- ✅ Step-by-step execution
- ✅ Self-healing on failure

**Ready for**: Production use, customization, extension
