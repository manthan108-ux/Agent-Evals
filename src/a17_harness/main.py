"""FastAPI entry point for the A17 evaluation harness."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .config import Settings, get_settings
from .logging_config import configure_logging
from .api.routes import create_router
from .storage.database import SQLiteDatabase
from .storage.repositories import (
    EvaluationRepository,
    ExecutionTraceRepository,
    RegressionRepository,
    BatchRepository,
    FlakyRepository,
    TestCaseRepository,
    TraceRepository,
)


class ServiceInfo(BaseModel):
    """Response returned by the service root endpoint."""

    name: str
    version: str
    message: str


class HealthResponse(BaseModel):
    """Minimal machine-readable health response."""

    status: str
    environment: str


def service_info(settings: Settings) -> ServiceInfo:
    """Build the root response from validated settings."""

    return ServiceInfo(
        name=settings.app_name,
        version="0.1.0",
        message="A17 Agent Evals API is running.",
    )


def health_info(settings: Settings) -> HealthResponse:
    """Build the health response from validated settings."""

    return HealthResponse(status="ok", environment=settings.environment)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API application, allowing tests to inject settings."""

    app_settings = settings or get_settings()
    configure_logging(app_settings.log_level)

    database = SQLiteDatabase(app_settings.database_url)
    database.initialize()
    trace_repository = TraceRepository(database)
    test_case_repository = TestCaseRepository(database)
    execution_repository = ExecutionTraceRepository(database)
    evaluation_repository = EvaluationRepository(database)
    regression_repository = RegressionRepository(database)
    batch_repository = BatchRepository(database)
    flaky_repository = FlakyRepository(database)

    app = FastAPI(
        title=app_settings.app_name,
        version="0.1.0",
        description="Trace ingestion, golden test generation, and scenario execution for A17.",
    )

    @app.get("/", response_model=ServiceInfo, tags=["service"])
    async def root() -> ServiceInfo:
        return service_info(app_settings)

    @app.get("/health", response_model=HealthResponse, tags=["service"])
    async def health() -> HealthResponse:
        return health_info(app_settings)

    app.include_router(
        create_router(
            trace_repository,
            test_case_repository,
            execution_repository,
            evaluation_repository,
            regression_repository,
            batch_repository,
            flaky_repository,
            write_token=app_settings.public_write_token,
            allow_public_writes=app_settings.environment.lower() != "production",
        )
    )

    frontend_directory = Path(__file__).resolve().parents[2] / "frontend"
    app.mount("/dashboard", StaticFiles(directory=frontend_directory, html=True), name="dashboard")

    @app.get("/dashboard", include_in_schema=False)
    async def dashboard_redirect() -> FileResponse:
        return FileResponse(frontend_directory / "index.html")

    return app


app = create_app()
