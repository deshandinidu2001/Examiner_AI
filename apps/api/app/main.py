from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.routers.admin import router as admin_router
from app.routers.agent import router as agent_router
from app.routers.auth import router as auth_router
from app.routers.billing import router as billing_router
from app.routers.booklet import router as booklet_router
from app.routers.exam import router as exam_router
from app.routers.grading import router as grading_router
from app.routers.learning import router as learning_router
from app.routers.lesson_admin import router as lesson_admin_router
from app.routers.offline import router as offline_router
from app.routers.planner import router as planner_router
from app.routers.practice import router as practice_router
from app.routers.progress import router as progress_router
from app.routers.readiness import router as readiness_router
from app.routers.skills import router as skills_router
from app.routers.study import router as study_router
from app.routers.tuition import router as tuition_router
from app.routers.voice import router as voice_router


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    api_cors_origins: list[str] = [
        "http://127.0.0.1:3000", "http://localhost:3000",
        "http://127.0.0.1:3300", "http://localhost:3300",
    ]


app = FastAPI(title="Examiner AI")
app.state.voice_origins = ApiSettings().api_cors_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=ApiSettings().api_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type", "Range"],
)
app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(admin_router)
app.include_router(agent_router)
app.include_router(exam_router)
app.include_router(booklet_router)
app.include_router(grading_router)
app.include_router(learning_router)
app.include_router(lesson_admin_router)
app.include_router(offline_router)
app.include_router(practice_router)
app.include_router(planner_router)
app.include_router(progress_router)
app.include_router(readiness_router)
app.include_router(skills_router)
app.include_router(study_router)
app.include_router(tuition_router)
app.include_router(voice_router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": [
                {"loc": entry["loc"], "msg": entry["msg"], "type": entry["type"]}
                for entry in error.errors()
            ]
        },
    )


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/health")
def health() -> HealthResponse:
    return HealthResponse(status="ok")
