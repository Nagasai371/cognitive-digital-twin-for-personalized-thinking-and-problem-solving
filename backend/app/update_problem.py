import json
from pathlib import Path

from app.database import SessionLocal
from app.models.problem import Problem


def update_problem():
    db = SessionLocal()

    try:
        problems_path = Path(__file__).parent / "data" / "problems.json"

        with open(problems_path, "r", encoding="utf-8") as f:
            problems_data = json.load(f)

        updated_data = next(
            p for p in problems_data if p["title"] == "Two Sum"
        )

        problem = db.query(Problem).filter(
            Problem.title == "Two Sum"
        ).one_or_none()

        if problem is None:
            print("Two Sum problem not found.")
            return

        problem.test_cases = updated_data["test_cases"]

        db.commit()

        print("Two Sum test cases updated successfully!")

    except Exception as e:
        db.rollback()
        print(f"Error: {e}")

    finally:
        db.close()


if __name__ == "__main__":
    update_problem()