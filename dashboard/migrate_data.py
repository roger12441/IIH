import json
import os
from database import SessionLocal, Project

def migrate():
    # projects_data.json is in the project root (one level up from dashboard/)
    DB_FILE = os.path.join(os.path.dirname(__file__), "..", "projects_data.json")
    if not os.path.exists(DB_FILE):
        print("No local projects data found.")
        return

    with open(DB_FILE, "r") as f:
        try:
            data = json.load(f)
        except json.JSONDecodeError:
            print("Local projects data is empty or invalid.")
            return

    if not isinstance(data, list) or len(data) == 0:
        print("No projects to migrate.")
        return

    db = SessionLocal()
    count = 0
    for item in data:
        # Check if project already exists by name
        exists = db.query(Project).filter(Project.name == item["name"]).first()
        if not exists:
            project = Project(
                name=item["name"],
                summary=item["summary"],
                duration_estimate=item["duration"],
                status=item.get("status", "active")
            )
            db.add(project)
            count += 1
    
    db.commit()
    db.close()
    print(f"Successfully migrated {count} projects to Supabase.")

if __name__ == "__main__":
    migrate()
