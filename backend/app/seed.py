#!/usr/bin/env python3
"""Standalone seed script to load problems from problems.json into the database.

Usage:
    cd backend
    python -m app.seed
"""

import json
from pathlib import Path

from app.database import SessionLocal, init_db
from app.models.problem import Problem


def seed_problems():
    """Load problems from problems.json and insert into the database."""
    init_db()

    db = SessionLocal()
    try:
        # Clear existing problems
        db.query(Problem).delete()
        db.commit()

        # Load from JSON
        problems_path = Path(__file__).parent / "data" / "problems.json"
        if not problems_path.exists():
            print(f"Error: {problems_path} not found.")
            return

        with open(problems_path, "r") as f:
            problems_data = json.load(f)

        count = 0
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
            count += 1

        db.commit()
        print(f"Successfully seeded {count} problems.")

    except Exception as e:
        db.rollback()
        print(f"Error seeding problems: {e}")
    finally:
        db.close()


if __name__ == "__main__":
    seed_problems()
