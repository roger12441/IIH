import os
import json
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from groq import Groq
from dotenv import load_dotenv

# Import the SQLAlchemy setup from your database.py
from database import SessionLocal, Project

# Load environment variables
load_dotenv()
api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in environment or .env file")

app = FastAPI()
client = Groq(api_key=api_key)

# Enable CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic model for incoming requests
class ProjectRequest(BaseModel):
    description: str

# Dependency to get Supabase DB session
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@app.get("/projects")
async def list_projects(db: Session = Depends(get_db)):
    # Fetches all projects directly from Supabase
    return db.query(Project).order_by(Project.id.desc()).all()

@app.post("/generate-project")
async def generate_project(request: ProjectRequest, db: Session = Depends(get_db)):
    try:
        # 1. Advanced AI Extraction Prompt
        prompt = f"""
        You are an expert Technical Project Manager. Analyze the following project description and extract structured data.
        
        Description: "{request.description}"
        
        Rules:
        1. "name": Create a professional, catchy title.
        2. "summary": Provide a high-level 2-sentence business summary.
        3. "skills": List exactly 4 primary technologies required.
        4. "duration": Estimate the timeline (e.g., "3 Months", "6 Weeks").
        5. "team_breakdown": Based on the complexity and description, estimate the number of:
           - frontend_dev
           - backend_dev
           - ai_engineer
           - ui_ux_designer
           - qa_tester
        
        Return ONLY a JSON object.
        """

        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )

        # Parse the AI response
        project_data = json.loads(completion.choices[0].message.content)

        # 2. Save to Supabase via SQLAlchemy
        new_project = Project(
            name=project_data["name"],
            summary=project_data["summary"],
            skills=project_data["skills"],
            duration=project_data["duration"],
            team_breakdown=project_data["team_breakdown"],
            status="active"
        )

        db.add(new_project)
        db.commit()
        db.refresh(new_project)

        return new_project

    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)