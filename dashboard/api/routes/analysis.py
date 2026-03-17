from fastapi import APIRouter
from pydantic import BaseModel
from typing import List
from services.ai_engine import analyze_employee

router = APIRouter()


class AnalysisRequest(BaseModel):
    skills: List[str]
    target_role: str


@router.post("/analyze")
def analyze(data: AnalysisRequest):
    result = analyze_employee(data.skills, data.target_role)
    return result