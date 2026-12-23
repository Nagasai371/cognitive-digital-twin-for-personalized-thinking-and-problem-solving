import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routes import auth, problems, workspace, cognitive, dashboard


app = FastAPI(
    title="Cognitive Digital Twin API",
    description="A cognitive digital twin system for adaptive programming problem solving. "
    "Tracks behavior, builds cognitive profiles, and provides personalized interventions.",
    version="1.0.0",
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api")
app.include_router(problems.router, prefix="/api")
app.include_router(workspace.router, prefix="/api")
app.include_router(cognitive.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")


@app.on_event("startup")
def on_startup():
    """Initialize database tables and seed data if needed."""
    init_db()
    _seed_problems_if_empty()


def _seed_problems_if_empty():
    """Seed problems from problems.json if the database has no problems."""
    from app.database import SessionLocal
    from app.models.problem import Problem

    db = SessionLocal()
    try:
        count = db.query(Problem).count()
        if count > 0:
            return

        problems_path = Path(__file__).parent / "data" / "problems.json"
        if not problems_path.exists():
            return

        with open(problems_path, "r") as f:
            problems_data = json.load(f)

        for p_data in problems_data:
            problem = Problem(
                title=p_data["title"],
                difficulty=p_data["difficulty"],
                category=p_data["category"],
                description=p_data["description"],
                starter_code=p_data["starter_code"],
                test_cases=p_data["test_cases"],
                solution=p_data["solution"],
                time_limit=p_data.get("time_limit", 5),
                memory_limit=p_data.get("memory_limit", 256),
            )
            db.add(problem)

        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


@app.get("/api/health")
def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "Cognitive Digital Twin API"}
