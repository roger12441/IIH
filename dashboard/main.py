import os
import json
import uuid as uuid_module
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from groq import Groq
from dotenv import load_dotenv
from typing import List, Optional

from database import (
    SessionLocal,
    Employee, Skill, EmployeeSkill,
    Project, ProjectAssignment, RolePathway
)

# .env is in the project root (one level up from dashboard/)
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
api_key = os.getenv("GROQ_API_KEY")

if not api_key:
    raise ValueError("GROQ_API_KEY not found in environment or .env file")

app = FastAPI()
client = Groq(api_key=api_key)

from api.routes import resume, analysis

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(resume.router, prefix="/resume", tags=["Resume"])
app.include_router(analysis.router, prefix="/analysis", tags=["Analysis"])


# ── Static File Serving ─────────────────────────────────
@app.get("/")
async def serve_frontend():
    index_path = os.path.join(os.path.dirname(__file__), "..", "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "index.html not found"}


# ── Dependency ─────────────────────────────────────────
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Pydantic Schemas ───────────────────────────────────
class LoginRequest(BaseModel):
    email: str

class ProjectRequest(BaseModel):
    description: str

class AssignRequest(BaseModel):
    employee_id: str
    role_on_project: str

class SkillEntry(BaseModel):
    skill_name: str
    proficiency_level: int
    years_of_experience: int = 0

class BulkSkillsRequest(BaseModel):
    skills: List[SkillEntry]

class PasswordUpdateRequest(BaseModel):
    new_password: str


# ═══════════════════════════════════════════════════════
#  AUTH
# ═══════════════════════════════════════════════════════

@app.post("/login")
async def login(req: LoginRequest, db: Session = Depends(get_db)):
    email_lower = req.email.lower().strip()
    emp = db.query(Employee).filter(func.lower(Employee.email) == email_lower).first()

    if not emp:
        # Check if they exist in auth.users but haven't been synced to employees yet
        try:
            auth_user = db.execute(
                text("SELECT id, email FROM auth.users WHERE LOWER(email) = :email"),
                {"email": email_lower}
            ).first()
        except Exception as e:
            print(f"Auth query error: {e}")
            raise HTTPException(status_code=500, detail="Database error while looking up user")

        if not auth_user:
            raise HTTPException(status_code=404, detail="User not found in system")

        # Auto-create employee record from auth.users
        try:
            role = "admin" if email_lower == "sanjaypc5678@gmail.com" else "employee"
            new_emp = Employee(
                id=auth_user.id,
                email=auth_user.email,
                full_name=auth_user.email.split('@')[0].capitalize(),
                role=role
            )
            db.add(new_emp)
            db.commit()
            db.refresh(new_emp)
            emp = new_emp
        except Exception as e:
            db.rollback()
            print(f"Sync error: {e}")
            raise HTTPException(status_code=500, detail="Failed to create employee record")

    return {
        "id": str(emp.id),
        "full_name": emp.full_name,
        "email": emp.email,
        "role": emp.role,
        "current_job_title": emp.current_job_title,
        "onboarding_completed": emp.onboarding_completed,
    }


# ═══════════════════════════════════════════════════════
#  EMPLOYEE ENDPOINTS
# ═══════════════════════════════════════════════════════

@app.get("/employee/{employee_id}/dashboard")
async def employee_dashboard(employee_id: str, db: Session = Depends(get_db)):
    try:
        emp_uuid = uuid_module.UUID(employee_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid employee ID format")
    emp = db.query(Employee).filter(Employee.id == emp_uuid).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Current skills
    emp_skills = db.query(EmployeeSkill).filter(EmployeeSkill.employee_id == emp_uuid).all()
    current_skills = []
    upskilling_targets = []
    for es in emp_skills:
        skill = db.query(Skill).filter(Skill.id == es.skill_id).first()
        entry = {
            "skill_name": skill.skill_name if skill else "Unknown",
            "category": skill.category if skill else None,
            "proficiency_level": es.proficiency_level,
        }
        if es.is_upskilling_target:
            upskilling_targets.append(entry)
        else:
            current_skills.append(entry)

    # Current project (active assignments)
    active_assignments = (
        db.query(ProjectAssignment)
        .join(Project)
        .filter(
            ProjectAssignment.employee_id == emp_uuid,
            Project.status.in_(["active", "planning"])
        )
        .all()
    )
    current_projects = []
    for a in active_assignments:
        proj = db.query(Project).filter(Project.id == a.project_id).first()
        current_projects.append({
            "project_id": proj.id,
            "project_name": proj.name,
            "role_on_project": a.role_on_project,
            "progression_percentage": a.progression_percentage,
            "status": proj.status,
        })

    # Promotion pathway
    pathways = []
    if emp.target_promotion_title:
        reqs = (
            db.query(RolePathway)
            .filter(
                RolePathway.current_title == emp.current_job_title,
                RolePathway.target_title == emp.target_promotion_title,
            )
            .all()
        )
        for r in reqs:
            skill = db.query(Skill).filter(Skill.id == r.required_skill_id).first()
            # Check employee's current proficiency
            es = (
                db.query(EmployeeSkill)
                .filter(
                    EmployeeSkill.employee_id == emp_uuid,
                    EmployeeSkill.skill_id == r.required_skill_id,
                )
                .first()
            )
            pathways.append({
                "skill_name": skill.skill_name if skill else "Unknown",
                "min_required": r.min_proficiency_required,
                "current_level": es.proficiency_level if es else 0,
                "met": (es.proficiency_level >= r.min_proficiency_required) if es else False,
            })

    return {
        "id": str(emp.id),
        "full_name": emp.full_name,
        "email": emp.email,
        "current_job_title": emp.current_job_title,
        "target_promotion_title": emp.target_promotion_title,
        "attrition_risk_score": emp.attrition_risk_score,
        "success_rate": emp.success_rate,
        "current_skills": current_skills,
        "upskilling_targets": upskilling_targets,
        "current_projects": current_projects,
        "promotion_pathway": pathways,
    }


@app.get("/employee/{employee_id}/projects")
async def employee_projects(employee_id: str, db: Session = Depends(get_db)):
    try:
        emp_uuid = uuid_module.UUID(employee_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid employee ID format")
    assignments = (
        db.query(ProjectAssignment)
        .filter(ProjectAssignment.employee_id == emp_uuid)
        .all()
    )
    results = []
    for a in assignments:
        proj = db.query(Project).filter(Project.id == a.project_id).first()
        results.append({
            "project_id": proj.id,
            "project_name": proj.name,
            "summary": proj.summary,
            "status": proj.status,
            "duration_estimate": proj.duration_estimate,
            "role_on_project": a.role_on_project,
            "contribution_summary": a.contribution_summary,
            "hours_worked": a.hours_worked,
            "progression_percentage": a.progression_percentage,
            "assigned_at": str(a.assigned_at) if a.assigned_at else None,
        })
    return results


# ═══════════════════════════════════════════════════════
#  ADMIN ENDPOINTS
# ═══════════════════════════════════════════════════════

@app.get("/admin/dashboard")
async def admin_dashboard(db: Session = Depends(get_db)):
    total_employees = db.query(Employee).count()
    avg_attrition = db.query(func.avg(Employee.attrition_risk_score)).scalar() or 0
    active_projects = db.query(Project).filter(Project.status == "active").count()
    total_projects = db.query(Project).count()

    # Skill distribution
    skill_counts = (
        db.query(Skill.category, func.count(EmployeeSkill.skill_id))
        .join(EmployeeSkill, Skill.id == EmployeeSkill.skill_id)
        .group_by(Skill.category)
        .all()
    )
    skill_distribution = {cat or "Uncategorized": count for cat, count in skill_counts}

    # Avg success rate
    avg_success = db.query(func.avg(Employee.success_rate)).scalar() or 0

    return {
        "total_employees": total_employees,
        "avg_attrition_risk": round(float(avg_attrition), 3),
        "avg_success_rate": round(float(avg_success), 1),
        "active_projects": active_projects,
        "total_projects": total_projects,
        "skill_distribution": skill_distribution,
    }


@app.get("/admin/employees")
async def admin_list_employees(db: Session = Depends(get_db)):
    employees = db.query(Employee).all()
    results = []
    for emp in employees:
        emp_skills = db.query(EmployeeSkill).filter(EmployeeSkill.employee_id == emp.id).all()
        skills_list = []
        for es in emp_skills:
            skill = db.query(Skill).filter(Skill.id == es.skill_id).first()
            skills_list.append({
                "skill_name": skill.skill_name if skill else "Unknown",
                "proficiency_level": es.proficiency_level,
            })
        results.append({
            "id": str(emp.id),
            "full_name": emp.full_name,
            "email": emp.email,
            "role": emp.role,
            "current_job_title": emp.current_job_title,
            "success_rate": emp.success_rate,
            "attrition_risk_score": emp.attrition_risk_score,
            "skills": skills_list,
        })
    return results


@app.get("/admin/projects")
async def admin_list_projects(db: Session = Depends(get_db)):
    projects = db.query(Project).order_by(Project.id.desc()).all()
    results = []
    for p in projects:
        assignments = db.query(ProjectAssignment).filter(ProjectAssignment.project_id == p.id).all()
        team = []
        for a in assignments:
            emp = db.query(Employee).filter(Employee.id == a.employee_id).first()
            team.append({
                "employee_id": str(emp.id) if emp else None,
                "name": emp.full_name if emp else "Unknown",
                "role_on_project": a.role_on_project,
                "progression_percentage": a.progression_percentage,
            })
        results.append({
            "id": p.id,
            "name": p.name,
            "description": p.description,
            "summary": p.summary,
            "duration_estimate": p.duration_estimate,
            "status": p.status,
            "predicted_success_rate": p.predicted_success_rate,
            "created_at": str(p.created_at) if p.created_at else None,
            "team": team,
        })
    return results


@app.post("/admin/projects")
async def admin_create_project(request: ProjectRequest, db: Session = Depends(get_db)):
    try:
        prompt = f"""
        You are an expert Technical Project Manager. Analyze the following project description and extract structured data.
        
        Description: "{request.description}"
        
        Rules:
        1. "name": Create a professional, catchy title.
        2. "summary": Provide a high-level 2-sentence business summary.
        3. "skills_needed": List exactly 4 primary technologies/skills required.
        4. "duration_estimate": Estimate the timeline (e.g., "3 Months", "6 Weeks").
        
        Return ONLY a JSON object.
        """

        completion = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"}
        )

        data = json.loads(completion.choices[0].message.content)

        new_project = Project(
            name=data.get("name", "Untitled"),
            description=request.description,
            summary=data.get("summary", ""),
            duration_estimate=data.get("duration_estimate", "TBD"),
            status="planning",
        )

        db.add(new_project)
        db.commit()
        db.refresh(new_project)

        return {
            "id": new_project.id,
            "name": new_project.name,
            "summary": new_project.summary,
            "duration_estimate": new_project.duration_estimate,
            "status": new_project.status,
            "skills_needed": data.get("skills_needed", []),
        }

    except Exception as e:
        print(f"Error: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/admin/projects/{project_id}/assign")
async def admin_assign_employee(project_id: int, req: AssignRequest, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    employee = db.query(Employee).filter(Employee.id == req.employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    # Check if already assigned
    existing = (
        db.query(ProjectAssignment)
        .filter(
            ProjectAssignment.project_id == project_id,
            ProjectAssignment.employee_id == req.employee_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=400, detail="Employee already assigned to this project")

    assignment = ProjectAssignment(
        project_id=project_id,
        employee_id=req.employee_id,
        role_on_project=req.role_on_project,
    )
    db.add(assignment)

    # Recalculate predicted success rate based on team
    db.commit()
    team_assignments = db.query(ProjectAssignment).filter(ProjectAssignment.project_id == project_id).all()
    if team_assignments:
        rates = []
        for a in team_assignments:
            emp = db.query(Employee).filter(Employee.id == a.employee_id).first()
            if emp:
                rates.append(emp.success_rate or 100.0)
        if rates:
            project.predicted_success_rate = round(sum(rates) / len(rates), 1)
            db.commit()

    db.refresh(assignment)
    return {
        "message": f"{employee.full_name} assigned as {req.role_on_project}",
        "predicted_success_rate": project.predicted_success_rate,
    }


# ── Legacy endpoint (keep for backwards compat) ──────
@app.get("/projects")
async def list_projects(db: Session = Depends(get_db)):
    return db.query(Project).order_by(Project.id.desc()).all()


# ═══════════════════════════════════════════════════════
#  ONBOARDING ENDPOINTS
# ═══════════════════════════════════════════════════════

@app.get("/skills")
async def get_all_skills(db: Session = Depends(get_db)):
    """Return all skills. If table is empty, seed from skill_list.json."""
    skills = db.query(Skill).order_by(Skill.skill_name).all()
    if not skills:
        data_path = os.path.join(os.path.dirname(__file__), "data", "skill_list.json")
        if os.path.exists(data_path):
            with open(data_path) as f:
                roles_data = json.load(f)
            seen = set()
            for item in roles_data:
                if not isinstance(item, dict):
                    continue
                category = item.get("industry", "General")
                for sk in item.get("skills", []):
                    if not isinstance(sk, str):
                        continue
                    sk_clean = sk.strip()
                    sk_lower = sk_clean.lower()
                    if sk_lower in seen or not sk_clean:
                        continue
                    seen.add(sk_lower)
                    db.add(Skill(skill_name=sk_clean, category=category))
            db.commit()
            skills = db.query(Skill).order_by(Skill.skill_name).all()
    return [
        {"id": s.id, "skill_name": s.skill_name, "category": s.category}
        for s in skills
    ]


@app.post("/employee/{employee_id}/skills/bulk")
async def save_employee_skills(
    employee_id: str, req: BulkSkillsRequest, db: Session = Depends(get_db)
):
    """Save multiple skills for an employee (upsert)."""
    try:
        emp_uuid = uuid_module.UUID(employee_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid employee ID format")

    emp = db.query(Employee).filter(Employee.id == emp_uuid).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    saved = []
    for entry in req.skills:
        skill = db.query(Skill).filter(
            func.lower(Skill.skill_name) == entry.skill_name.lower().strip()
        ).first()
        if not skill:
            skill = Skill(skill_name=entry.skill_name.strip(), category="General")
            db.add(skill)
            db.flush()

        existing = db.query(EmployeeSkill).filter(
            EmployeeSkill.employee_id == emp_uuid,
            EmployeeSkill.skill_id == skill.id,
        ).first()

        proficiency = max(1, min(5, entry.proficiency_level))

        if existing:
            existing.proficiency_level = proficiency
            existing.years_of_experience = entry.years_of_experience
        else:
            db.add(EmployeeSkill(
                employee_id=emp_uuid,
                skill_id=skill.id,
                proficiency_level=proficiency,
                years_of_experience=entry.years_of_experience,
            ))

        saved.append(entry.skill_name)

    db.commit()
    return {"message": f"Saved {len(saved)} skills", "skills": saved}


@app.post("/employee/{employee_id}/update-password")
async def update_employee_password(
    employee_id: str, req: PasswordUpdateRequest, db: Session = Depends(get_db)
):
    """Update password in Supabase auth.users using pgcrypto."""
    try:
        emp_uuid = uuid_module.UUID(employee_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid employee ID format")

    if len(req.new_password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")

    try:
        result = db.execute(
            text(
                "UPDATE auth.users SET encrypted_password = crypt(:password, gen_salt('bf')) "
                "WHERE id = :uid"
            ),
            {"password": req.new_password, "uid": str(emp_uuid)},
        )
        db.commit()

        if result.rowcount == 0:
            raise HTTPException(status_code=404, detail="User not found in auth system")

        return {"message": "Password updated successfully"}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        print(f"Password update error: {e}")
        raise HTTPException(status_code=500, detail="Failed to update password")


@app.post("/employee/{employee_id}/complete-onboarding")
async def complete_onboarding(employee_id: str, db: Session = Depends(get_db)):
    """Mark employee onboarding as completed."""
    try:
        emp_uuid = uuid_module.UUID(employee_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid employee ID format")

    emp = db.query(Employee).filter(Employee.id == emp_uuid).first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")

    emp.onboarding_completed = True
    db.commit()
    return {"message": "Onboarding completed"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)