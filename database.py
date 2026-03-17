import os
from sqlalchemy import create_engine, Column, Integer, String, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv

load_dotenv()

# Use the "Connection String" from Supabase settings
DATABASE_URL = os.getenv("SUPABASE_DB_URL")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    summary = Column(String)
    skills = Column(JSON)
    duration = Column(String)
    team_breakdown = Column(JSON)
    status = Column(String, default="active") # active, completed, or archived

# Create the table in Supabase if it doesn't exist
Base.metadata.create_all(bind=engine)