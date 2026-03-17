from fastapi import APIRouter, UploadFile, File
import os

from services.resume_parser import extract_text_from_pdf, extract_skills

router = APIRouter()

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "temp")
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.post("/upload")
async def upload_resume(file: UploadFile = File(...)):
    file_path = os.path.join(UPLOAD_DIR, file.filename)

    with open(file_path, "wb") as f:
        f.write(await file.read())

    text = extract_text_from_pdf(file_path)
    skills = extract_skills(text)

    return {
        "skills": skills,
        
    }