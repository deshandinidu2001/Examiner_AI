from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from app.routers.study import router as study_router

app = FastAPI(title="Examiner AI")
app.include_router(study_router)


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")
