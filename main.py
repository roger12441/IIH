import os
import json
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq
from dotenv import load_dotenv

# Load API Key from .env file
load_dotenv()
api_key = os.environ.get("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in environment or .env file")

app = FastAPI()
client = Groq(api_key=api_key)
DB_FILE = "projects_data.json"

# Enable CORS for frontend communication
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ProjectRequest(BaseModel):
    description: str

def get_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []

@app.get("/projects")
async def get_projects():
    return get_db()

@app.post("/generate-project")
@app.post("/generate-project")
async def generate_project(request: ProjectRequest):
    try:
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
        Example format: 
        {{
            "name": "Project Alpha",
            "summary": "...",
            "skills": ["Python", "React"],
            "duration": "4 Weeks",
            "team_breakdown": {{
                "frontend_dev": 1,
                "backend_dev": 2,
                "ai_engineer": 1,
                "ui_ux_designer": 1,
                "qa_tester": 1
            }}
        }}
        """

        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )

        project_data = json.loads(completion.choices[0].message.content)
        project_data["id"] = f"id_{int(os.getpid() + len(get_db()))}"

        # Persistence logic
        db = get_db()
        db.insert(0, project_data)
        with open(DB_FILE, "w") as f:
            json.dump(db, f, indent=4)

        return project_data
  
        prompt = f"""
        You are a project manager assistant. Extract details from this description:
        "{request.description}"
        
        Return ONLY a JSON object with these exact keys:
        - name (Title of the project)
        - summary (1-2 sentence description)
        - skills (List of 3-4 key technologies)
        - duration (Estimated time)
        - teamSize (An integer)
        """

        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )

        project_data = json.loads(completion.choices[0].message.content)
        project_data["id"] = f"id_{int(os.getpid() + len(get_db()))}"

        # Save to local JSON "DB"
        db = get_db()
        db.insert(0, project_data)
        with open(DB_FILE, "w") as f:
            json.dump(db, f, indent=4)

        return project_data

    except Exception as e:
        print(f"Error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process project description")








if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)