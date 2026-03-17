import fitz  # PyMuPDF
import json
import re
import os


# 🔥 1. TEXT EXTRACTION (UNCHANGED)
def extract_text_from_pdf(file_path):
    doc = fitz.open(file_path)
    text = ""

    for page in doc:
        text += page.get_text()

    return text


# 🧠 Normalize helper
def normalize(s):
    return s.lower().replace("-", " ").strip()


# ❌ Generic skills to ignore
GENERIC_SKILLS = {
    "programming languages",
    "technical skills",
    "communication",
    "adaptability",
    "problem solving",
    "problem solving skills",
    "analytical skills",
    "soft skills"
}


# 🔥 Extract sub-skills from brackets
def expand_skill(skill):
    matches = re.findall(r"\((.*?)\)", skill)
    sub_skills = []

    for match in matches:
        for p in match.split(","):
            cleaned = p.replace("etc.", "").strip()
            if cleaned:
                sub_skills.append(cleaned)

    return sub_skills


# 🔥 2. SKILL EXTRACTION (UPDATED)
def extract_skills(text):
    data_path = os.path.join(os.path.dirname(__file__), "..", "data", "skill_list.json")
    with open(data_path) as f:   # ✅ FIXED FILE
        roles_data = json.load(f)

    text = normalize(text)
    skill_map = {}   # ✅ removes duplicates

    for item in roles_data:

        # safety check
        if not isinstance(item, dict):
            continue

        skills_list = item.get("skills", [])

        if not isinstance(skills_list, list):
            continue

        for skill in skills_list:

            if not isinstance(skill, str):
                continue

            skill_norm = normalize(skill)

            # ❌ skip generic skills
            if skill_norm in GENERIC_SKILLS:
                continue

            # ✅ direct match
            if skill_norm in text:
                skill_map[skill_norm] = skill

            # ✅ extract specific skills from brackets
            for sub in expand_skill(skill):
                sub_norm = normalize(sub)

                if sub_norm in GENERIC_SKILLS:
                    continue

                if sub_norm in text:
                    skill_map[sub_norm] = sub

    return list(skill_map.values())