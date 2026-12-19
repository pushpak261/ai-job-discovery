"""Runnable local FastAPI demonstration; no network calls or stored applicant data."""
from fastapi import FastAPI
from pydantic import BaseModel, Field
from typing import Annotated
from .pipeline import shortlist

Skill = Annotated[str, Field(min_length=1, max_length=100)]
class Profile(BaseModel):
    skills: list[Skill] = Field(max_length=100)
    preferred_locations: list[Skill] = Field(default_factory=list, max_length=20)
    total_experience_years: float | None = Field(default=None, ge=0, le=80)

class Listing(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    location: str = Field(default="", max_length=200)
    description: str = Field(default="", max_length=10000)
    skills: list[Skill] = Field(default_factory=list, max_length=100)
    experience: str = Field(default="", max_length=100)
    application_status: str | None = Field(default=None, max_length=100)

class ShortlistRequest(BaseModel):
    profile: Profile
    jobs: list[Listing] = Field(min_length=1, max_length=100)

app = FastAPI(title="AI Job Discovery — public portfolio demo", version="0.1.0")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/api/shortlist")
def rank(request: ShortlistRequest):
    return shortlist([j.model_dump() for j in request.jobs], request.profile.model_dump())
