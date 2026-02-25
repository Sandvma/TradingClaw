# run_mcp_mql5.ps1
# Script to start the MCP server for MQL5
# Ensures MCP_PORT is set (default 8000) before launching.

$repoPath = "C:\Users\svmal\clawd\mcp-server-mql5"

# Set default port if not already defined
if (-not $env:MCP_PORT) {
    $env:MCP_PORT = "8000"
}

Push-Location $repoPath
python -m mcp_server_mql5
Pop-Location
