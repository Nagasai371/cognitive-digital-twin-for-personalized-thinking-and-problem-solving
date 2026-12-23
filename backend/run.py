"""Entry point to run the Cognitive Digital Twin backend server.

Cross-platform: works on Windows, macOS, and Linux.
Binds to 0.0.0.0:8000 so it's reachable from the Caddy gateway or localhost.
"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
        access_log=True,
    )
