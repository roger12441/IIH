"""
Migration script to align the Supabase tables with the new schema.
Run this ONCE to add missing columns and tables.
"""
import os
from dotenv import load_dotenv
import psycopg2

# .env is in the project root (one level up from dashboard/)
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
url = os.getenv("SUPABASE_DB_URL")
conn = psycopg2.connect(url, connect_timeout=15)
conn.autocommit = True
cur = conn.cursor()

migrations = [
    # ── Fix projects table ──
    # Add missing columns (IF NOT EXISTS prevents errors if already present)
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS description TEXT",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS duration_estimate TEXT",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS predicted_success_rate FLOAT",
    "ALTER TABLE projects ADD COLUMN IF NOT EXISTS created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()",

    # Copy data from old columns to new ones if the old columns exist
    # duration -> duration_estimate
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name='projects' AND column_name='duration') THEN
            UPDATE projects SET duration_estimate = duration WHERE duration_estimate IS NULL;
        END IF;
    END $$;
    """,

    # ── Ensure enums exist ──
    "DO $$ BEGIN CREATE TYPE user_role AS ENUM ('admin', 'employee'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;",
    "DO $$ BEGIN CREATE TYPE project_status AS ENUM ('planning', 'active', 'completed', 'on_hold'); EXCEPTION WHEN duplicate_object THEN NULL; END $$;",

    # ── Ensure employees table exists with all columns ──
    """
    CREATE TABLE IF NOT EXISTS employees (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        full_name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        role user_role DEFAULT 'employee',
        current_job_title TEXT,
        target_promotion_title TEXT,
        attrition_risk_score FLOAT DEFAULT 0.0,
        success_rate FLOAT DEFAULT 100.0,
        joined_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    )
    """,

    # ── Ensure skills table exists ──
    """
    CREATE TABLE IF NOT EXISTS skills (
        id SERIAL PRIMARY KEY,
        skill_name TEXT UNIQUE NOT NULL,
        category TEXT
    )
    """,

    # ── Ensure employee_skills table exists ──
    """
    CREATE TABLE IF NOT EXISTS employee_skills (
        employee_id UUID REFERENCES employees(id) ON DELETE CASCADE,
        skill_id INTEGER REFERENCES skills(id) ON DELETE CASCADE,
        proficiency_level INTEGER CHECK (proficiency_level BETWEEN 1 AND 5),
        is_upskilling_target BOOLEAN DEFAULT FALSE,
        PRIMARY KEY (employee_id, skill_id)
    )
    """,

    # ── Ensure project_assignments table exists ──
    """
    CREATE TABLE IF NOT EXISTS project_assignments (
        id SERIAL PRIMARY KEY,
        project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
        employee_id UUID REFERENCES employees(id) ON DELETE CASCADE,
        role_on_project TEXT,
        contribution_summary TEXT,
        hours_worked INTEGER DEFAULT 0,
        progression_percentage INTEGER DEFAULT 0,
        assigned_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
    )
    """,

    # ── Onboarding & skill experience tracking ──
    "ALTER TABLE employees ADD COLUMN IF NOT EXISTS onboarding_completed BOOLEAN DEFAULT FALSE",
    "ALTER TABLE employee_skills ADD COLUMN IF NOT EXISTS years_of_experience INTEGER DEFAULT 0",

    # ── Ensure role_pathways table exists ──
    """
    CREATE TABLE IF NOT EXISTS role_pathways (
        id SERIAL PRIMARY KEY,
        current_title TEXT,
        target_title TEXT,
        required_skill_id INTEGER REFERENCES skills(id),
        min_proficiency_required INTEGER
    )
    """,
]

print("Running migrations...")
for i, sql in enumerate(migrations):
    try:
        cur.execute(sql)
        print(f"  [{i+1}/{len(migrations)}] OK")
    except Exception as e:
        print(f"  [{i+1}/{len(migrations)}] WARN: {e}")

# Show final schema
print("\n=== Final table columns ===")
for t in ['projects', 'employees', 'skills', 'employee_skills', 'project_assignments', 'role_pathways']:
    cur.execute(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
        (t,)
    )
    cols = [r[0] for r in cur.fetchall()]
    print(f"  {t}: {cols}")

cur.close()
conn.close()
print("\nDone!")
