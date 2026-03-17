from groq import Groq
import json
import re
import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))
api_key = os.getenv("GROQ_API_KEY")
if not api_key:
    raise ValueError("GROQ_API_KEY not found in environment")
client = Groq(api_key=api_key)


def extract_json(text):
    text = text.replace("```json", "").replace("```", "").strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    return match.group(0) if match else text


def analyze_employee(skills=None, target_role=""):

    # 🔥 fallback if no skills
    if not skills:
        return {
            "error": "No skills provided"
        }

    prompt = f"""
    Analyze employee skills.

    Skills: {skills}
    Target Role: {target_role}

    Return ONLY valid JSON:
    {{
      "skill_score": number,
      "skill_gap": [],
      "future_skills": [],
      "roadmap": [],
      "summary": ""
    }}
    """

    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",  # safer model
        messages=[
            {"role": "system", "content": "Return only JSON. No markdown."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.3
    )

    text = response.choices[0].message.content.strip()
    clean_text = extract_json(text)

    try:
        return json.loads(clean_text)
    except:
        return {
            "error": "Invalid JSON",
            "raw_output": text
        }