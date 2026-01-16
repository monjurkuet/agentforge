# AgentLens - AI Development Observability Platform

## Overview
AgentLens is an AI development observability platform that provides real-time monitoring, analysis, and visualization of multi-agent system sessions. It integrates seamlessly with agent runtime systems through a standardized FastAPI backend interface.

## Architecture
```
Agent Runtime System → FastAPI Backend → AgentLens Dashboard
     (Any agent system)    (Standardized API)    (Streamlit UI)
```

### Key Features
- **Real-time Session Monitoring**: Live WebSocket streaming of agent activities
- **Multi-tab Interface**: Overview, Agent Debate, Execution, and Technical Details
- **Dark Mode Compatible**: Professional UI that works in both light and dark themes  
- **Auto-refresh Logic**: Intelligent session state detection with visual heartbeat
- **Session Navigation**: Easy browsing and selection of historical sessions
- **API-First Design**: Decoupled from specific agent implementations

### Technology Stack
- **Frontend**: Streamlit (Python)
- **Backend**: FastAPI (Python) 
- **Database**: PostgreSQL (managed by agent runtime system)
- **Real-time**: WebSocket protocol
- **Package Management**: uv (Python)

## Installation

### Prerequisites
- Python 3.9+
- PostgreSQL database (managed by your agent system)
- uv package manager

### Setup
```bash
# Clone and navigate to project
cd /path/to/agentlens

# Create virtual environment
uv venv
source .venv/bin/activate

# Install dependencies
uv pip install -e .

# Install dashboard dependencies
uv pip install streamlit pandas plotly
```

## Usage

### Running the Dashboard
```bash
# Method 1: Direct run
streamlit run src/agentlens/visualization/streamlit_dashboard.py --server.port=8501

# Method 2: Using launcher (recommended)
python launcher_agentlens.py
```

### Integration Requirements
Your agent system must provide a FastAPI backend with these endpoints:

#### Required API Endpoints
- `GET /api/sessions` - List all sessions
- `GET /api/session/{session_id}` - Get session details  
- `GET /api/session/{session_id}/events` - Get session events
- `POST /api/start_planner` - Start new planning session
- `WebSocket /ws/{session_id}` - Real-time event streaming

#### Expected Data Structure
Sessions should include:
- `id`: Unique session identifier
- `task`: Original task description  
- `status`: Current status (running, completed, failed)
- `created_at`: Timestamp of session creation
- `plans`: Array of plan objects with round_num, steps, rationale

Events should include:
- `event_type`: Type of event (thought, critique, tool_call, etc.)
- `agent_name`: Name of the agent generating the event
- `content`: Event content/message
- `timestamp`: When the event occurred

## Dashboard Features

### Welcome Screen
- Clean, centered interface for starting new tasks
- Task input area with placeholder examples
- Primary "Start Planning" button

### Session Dashboard
- **Header**: Task title, session ID, status badge, and visual heartbeat
- **Live Agent Activity**: Collapsible expander showing real-time events (newest at top)
- **Four Tabs**:
  1. **Overview & Plan**: Current plan with rationale and steps
  2. **Agent Debate**: Chat-style view of agent interactions and critiques  
  3. **Execution**: Tool calls, outputs, and execution results
  4. **Technical Details**: Raw session data and event logs

### Real-time Updates
- WebSocket connection automatically established when viewing sessions
- Visual heartbeat indicator shows active sessions
- Auto-refresh logic prevents unnecessary reloads
- Queue-based threading ensures smooth UI performance

## Configuration

### Environment Variables
- `API_URL`: Base URL of your FastAPI backend (default: `http://localhost:5000`)
- `STREAMLIT_SERVER_PORT`: Port for Streamlit dashboard (default: `8501`)

### Example .env file
```env
API_URL=http://localhost:5000
```

## Development

### Project Structure
```
src/
└── agentlens/
    ├── visualization/          # Streamlit dashboard components
    │   └── streamlit_dashboard.py
    ├── ingestion/              # Data ingestion (future)
    ├── analysis/               # Analytics (future)  
    ├── reporting/              # Report generation (future)
    └── shared/                 # Shared utilities (future)
```

### Testing
```bash
# Test Streamlit dashboard import
python -c "from agentlens.visualization.streamlit_dashboard import main; print('✅ Import successful')"

# Run with development server
streamlit run src/agentlens/visualization/streamlit_dashboard.py --server.port=8501
```

## Deployment

### Docker
```dockerfile
FROM python:3.12-slim

WORKDIR /app
COPY . .
RUN pip install -e .
RUN pip install streamlit pandas plotly

EXPOSE 8501
CMD ["streamlit", "run", "src/agentlens/visualization/streamlit_dashboard.py", "--server.port=8501"]
```

### Streamlit Cloud
1. Push code to GitHub repository
2. Connect to share.streamlit.io
3. Configure `API_URL` secret in Streamlit Cloud settings
4. Deploy automatically

## Future Enhancements

### Planned Features
- **Multi-source Ingestion**: Support various agent platforms
- **Advanced Analytics**: Performance metrics and trend analysis  
- **Custom Dashboards**: User-configurable visualization panels
- **Export Capabilities**: Multiple report formats (CSV, JSON, PDF)
- **Alerting System**: Notifications for critical events

### Integration Examples
- LangChain agent sessions
- AutoGen workflow monitoring  
- Custom LLM agent systems
- Multi-agent debate platforms

## Troubleshooting

### Common Issues

**"Connection refused" errors**
- Ensure your FastAPI backend is running on the correct port
- Verify `API_URL` environment variable is set correctly
- Check firewall/network settings if running on different machines

**WebSocket connection failures**  
- Ensure CORS is properly configured in your FastAPI backend
- Verify WebSocket endpoint path matches expected format
- Check browser console for detailed error messages

**Missing session data**
- Confirm your agent system is populating the required API endpoints
- Verify session IDs are consistent between API and WebSocket
- Check database connectivity in your agent system

### Debugging Tips
- Enable debug logging in your FastAPI backend
- Use browser developer tools to inspect network requests
- Check Streamlit logs in the terminal for detailed error messages

---

**Note**: AgentLens is designed to be agent-system agnostic. As long as your system provides the required FastAPI endpoints with the expected data structure, AgentLens will work seamlessly.