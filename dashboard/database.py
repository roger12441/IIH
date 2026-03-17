import os
import socket
from dotenv import load_dotenv

# Force IPv4 over IPv6 for all connections
_orig_getaddrinfo = socket.getaddrinfo
def _ipv4_getaddrinfo(*args, **kwargs):
    results = _orig_getaddrinfo(*args, **kwargs)
    ipv4 = [r for r in results if r[0] == socket.AF_INET]
    return ipv4 if ipv4 else results
socket.getaddrinfo = _ipv4_getaddrinfo

# .env is in the project root (one level up from dashboard/)
_env_path = os.path.join(os.path.dirname(__file__), "..", ".env")
load_dotenv(_env_path)
print(f"DEBUG: Connecting to host -> {os.getenv('SUPABASE_DB_URL')}") 

from sqlalchemy import (
    create_engine, Column, Integer, String, Text, Float, Boolean,
    DateTime, ForeignKey, Enum, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSON
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
import enum
from datetime import datetime, timezone

DATABASE_URL = os.getenv("SUPABASE_DB_URL")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ── Enums ──────────────────────────────────────────────
class UserRole(str, enum.Enum):
    admin = "admin"
    employee = "employee"

class ProjectStatus(str, enum.Enum):
    planning = "planning"
    active = "active"
    completed = "completed"
    on_hold = "on_hold"


# ── Employees ──────────────────────────────────────────
class Employee(Base):
    __tablename__ = "employees"

    id = Column(UUID(as_uuid=True), primary_key=True)
    full_name = Column(Text, nullable=False)
    email = Column(Text, unique=True, nullable=False)
    role = Column(
        Enum("admin", "employee", name="user_role", create_type=False),
        default="employee"
    )
    current_job_title = Column(Text)
    target_promotion_title = Column(Text)
    attrition_risk_score = Column(Float, default=0.0)
    success_rate = Column(Float, default=100.0)
    joined_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    onboarding_completed = Column(Boolean, default=False)

    # Relationships
    skills = relationship("EmployeeSkill", back_populates="employee", cascade="all, delete-orphan")
    assignments = relationship("ProjectAssignment", back_populates="employee", cascade="all, delete-orphan")


# ── Skills ─────────────────────────────────────────────
class Skill(Base):
    __tablename__ = "skills"

    id = Column(Integer, primary_key=True, autoincrement=True)
    skill_name = Column(Text, unique=True, nullable=False)
    category = Column(Text)

    # Relationships
    employee_skills = relationship("EmployeeSkill", back_populates="skill")
    role_pathways = relationship("RolePathway", back_populates="skill")


# ── Employee Skills (Junction) ─────────────────────────
class EmployeeSkill(Base):
    __tablename__ = "employee_skills"

    employee_id = Column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    skill_id = Column(Integer, ForeignKey("skills.id", ondelete="CASCADE"), primary_key=True)
    proficiency_level = Column(Integer)
    is_upskilling_target = Column(Boolean, default=False)
    years_of_experience = Column(Integer, default=0)

    __table_args__ = (
        CheckConstraint("proficiency_level BETWEEN 1 AND 5", name="ck_proficiency_range"),
    )

    # Relationships
    employee = relationship("Employee", back_populates="skills")
    skill = relationship("Skill", back_populates="employee_skills")


# ── Projects ──────────────────────────────────────────
class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(Text, nullable=False)
    description = Column(Text)
    summary = Column(Text)
    duration_estimate = Column(Text)
    status = Column(
        Enum("planning", "active", "completed", "on_hold", name="project_status", create_type=False),
        default="planning"
    )
    predicted_success_rate = Column(Float)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relationships
    assignments = relationship("ProjectAssignment", back_populates="project", cascade="all, delete-orphan")


# ── Project Assignments (Junction) ────────────────────
class ProjectAssignment(Base):
    __tablename__ = "project_assignments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"))
    employee_id = Column(UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"))
    role_on_project = Column(Text)
    contribution_summary = Column(Text)
    hours_worked = Column(Integer, default=0)
    progression_percentage = Column(Integer, default=0)
    assigned_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relationships
    project = relationship("Project", back_populates="assignments")
    employee = relationship("Employee", back_populates="assignments")


# ── Role Pathways ─────────────────────────────────────
class RolePathway(Base):
    __tablename__ = "role_pathways"

    id = Column(Integer, primary_key=True, autoincrement=True)
    current_title = Column(Text)
    target_title = Column(Text)
    required_skill_id = Column(Integer, ForeignKey("skills.id"))
    min_proficiency_required = Column(Integer)

    # Relationships
    skill = relationship("Skill", back_populates="role_pathways")


# ── Create tables if they don't exist ─────────────────
# NOTE: Since you already created tables via Supabase SQL,
# this is a safe no-op for existing tables.
Base.metadata.create_all(bind=engine)