"""Thin HTTP routes for trace and golden test-case operations."""

import secrets

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import SecretStr

from ..schemas import (
    ConversationTrace,
    ExecutionTrace,
    EvaluationRequest,
    EvaluationResult,
    GoldenTestCase,
    RegressionReport,
    RegressionRequest,
    BatchReport,
    BatchRequest,
    FlakyTestReport,
    FlakyTestRequest,
    ScenarioRunRequest,
    ScenarioRunResult,
)
from ..services.golden_tests import GoldenTestGenerator
from ..services.scenario_runner import ScenarioRunner, TestCaseNotFoundError
from ..services.evaluation import EvaluationService, ExecutionNotFoundError
from ..services.regression import RegressionService
from ..services.operations import BatchEvaluationService, FlakyTestService, InvalidBatchRequestError
from ..storage.repositories import (
    DuplicateTraceError,
    ExecutionTraceRepository,
    EvaluationRepository,
    TestCaseRepository,
    TraceRepository,
    RegressionRepository,
    BatchRepository,
    FlakyRepository,
)


def create_router(
    trace_repository: TraceRepository,
    test_case_repository: TestCaseRepository,
    execution_repository: ExecutionTraceRepository | None = None,
    evaluation_repository: EvaluationRepository | None = None,
    regression_repository: RegressionRepository | None = None,
    batch_repository: BatchRepository | None = None,
    flaky_repository: FlakyRepository | None = None,
    *,
    write_token: SecretStr | str | None = None,
    allow_public_writes: bool = True,
) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["traces"])
    generator = GoldenTestGenerator(test_case_repository)
    execution_repository = execution_repository or ExecutionTraceRepository(trace_repository.database)
    evaluation_repository = evaluation_repository or EvaluationRepository(trace_repository.database)
    regression_repository = regression_repository or RegressionRepository(trace_repository.database)
    batch_repository = batch_repository or BatchRepository(trace_repository.database)
    flaky_repository = flaky_repository or FlakyRepository(trace_repository.database)
    runner = ScenarioRunner(test_case_repository, execution_repository)
    evaluator = EvaluationService(
        execution_repository,
        test_case_repository,
        evaluation_repository,
    )
    regression_service = RegressionService(
        evaluation_repository,
        test_case_repository,
        execution_repository,
        regression_repository,
    )
    batch_service = BatchEvaluationService(test_case_repository, runner, evaluator, batch_repository)
    flaky_service = FlakyTestService(runner, evaluator, flaky_repository)

    def require_write_access(request: Request | None) -> None:
        """Keep production demo data read-only unless a shared token is supplied."""

        if allow_public_writes:
            return
        expected = write_token.get_secret_value() if isinstance(write_token, SecretStr) else write_token
        supplied = request.headers.get("X-A17-Write-Token", "") if request else ""
        if not expected or not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Write access is disabled for this deployment or the write token is invalid",
            )

    @router.post("/traces", response_model=ConversationTrace, status_code=status.HTTP_201_CREATED)
    def ingest_trace(trace: ConversationTrace, request: Request = None) -> ConversationTrace:  # type: ignore[assignment]
        require_write_access(request)
        try:
            return trace_repository.save(trace)
        except DuplicateTraceError as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Trace '{error.args[0]}' already exists",
            ) from error

    @router.get("/traces", response_model=list[ConversationTrace])
    def list_traces(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[ConversationTrace]:
        return trace_repository.list(limit=limit, offset=offset)

    @router.get("/traces/{trace_id}", response_model=ConversationTrace)
    def get_trace(trace_id: str) -> ConversationTrace:
        trace = trace_repository.get(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' was not found")
        return trace

    @router.post(
        "/traces/{trace_id}/generate-test-case",
        response_model=GoldenTestCase,
        status_code=status.HTTP_201_CREATED,
        tags=["test-cases"],
    )
    def generate_test_case(trace_id: str, request: Request = None) -> GoldenTestCase:  # type: ignore[assignment]
        require_write_access(request)
        trace = trace_repository.get(trace_id)
        if trace is None:
            raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' was not found")
        return generator.generate(trace)

    @router.get("/test-cases", response_model=list[GoldenTestCase], tags=["test-cases"])
    def list_test_cases(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[GoldenTestCase]:
        return test_case_repository.list(limit=limit, offset=offset)

    @router.get("/test-cases/{test_case_id}", response_model=GoldenTestCase, tags=["test-cases"])
    def get_test_case(test_case_id: str) -> GoldenTestCase:
        test_case = test_case_repository.get(test_case_id)
        if test_case is None:
            raise HTTPException(
                status_code=404,
                detail=f"Test case '{test_case_id}' was not found",
            )
        return test_case

    @router.post("/runs", response_model=ScenarioRunResult, tags=["runs"])
    def run_scenario(request: ScenarioRunRequest, http_request: Request = None) -> ScenarioRunResult:  # type: ignore[assignment]
        require_write_access(http_request)
        try:
            return runner.run(request)
        except TestCaseNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail=f"Test case '{error.args[0]}' was not found",
            ) from error

    @router.get("/runs", response_model=list[ExecutionTrace], tags=["runs"])
    def list_runs(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[ExecutionTrace]:
        return execution_repository.list(limit=limit, offset=offset)

    @router.get("/runs/{execution_id}", response_model=ExecutionTrace, tags=["runs"])
    def get_run(execution_id: str) -> ExecutionTrace:
        execution = execution_repository.get(execution_id)
        if execution is None:
            raise HTTPException(
                status_code=404,
                detail=f"Execution '{execution_id}' was not found",
            )
        return execution

    @router.post("/evaluations", response_model=EvaluationResult, tags=["evaluations"])
    def evaluate_run(request: EvaluationRequest, http_request: Request = None) -> EvaluationResult:  # type: ignore[assignment]
        require_write_access(http_request)
        try:
            return evaluator.evaluate(request.execution_id)
        except ExecutionNotFoundError as error:
            raise HTTPException(
                status_code=404,
                detail=f"Execution or source test case '{error.args[0]}' was not found",
            ) from error

    @router.get("/evaluations", response_model=list[EvaluationResult], tags=["evaluations"])
    def list_evaluations(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[EvaluationResult]:
        return evaluation_repository.list(limit=limit, offset=offset)

    @router.get("/evaluations/{evaluation_id}", response_model=EvaluationResult, tags=["evaluations"])
    def get_evaluation(evaluation_id: str) -> EvaluationResult:
        evaluation = evaluation_repository.get(evaluation_id)
        if evaluation is None:
            raise HTTPException(status_code=404, detail=f"Evaluation '{evaluation_id}' was not found")
        return evaluation

    @router.get(
        "/runs/{execution_id}/evaluation",
        response_model=EvaluationResult,
        tags=["evaluations"],
    )
    def get_evaluation_for_run(execution_id: str) -> EvaluationResult:
        evaluation = evaluation_repository.get_by_execution(execution_id)
        if evaluation is None:
            raise HTTPException(
                status_code=404,
                detail=f"No evaluation exists for execution '{execution_id}'",
            )
        return evaluation

    @router.post("/regressions", response_model=RegressionReport, tags=["regressions"])
    def create_regression(request: RegressionRequest, http_request: Request = None) -> RegressionReport:  # type: ignore[assignment]
        require_write_access(http_request)
        return regression_service.create(request)

    @router.get("/regressions", response_model=list[RegressionReport], tags=["regressions"])
    def list_regressions(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[RegressionReport]:
        return regression_repository.list(limit=limit, offset=offset)

    @router.get("/regressions/{report_id}", response_model=RegressionReport, tags=["regressions"])
    def get_regression(report_id: str) -> RegressionReport:
        report = regression_repository.get(report_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Regression report '{report_id}' was not found")
        return report

    @router.post("/batches", response_model=BatchReport, tags=["batches"])
    def create_batch(request: BatchRequest, http_request: Request = None) -> BatchReport:  # type: ignore[assignment]
        require_write_access(http_request)
        try:
            return batch_service.run(request)
        except InvalidBatchRequestError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @router.get("/batches", response_model=list[BatchReport], tags=["batches"])
    def list_batches(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[BatchReport]:
        return batch_repository.list(limit, offset)

    @router.get("/batches/{batch_id}", response_model=BatchReport, tags=["batches"])
    def get_batch(batch_id: str) -> BatchReport:
        report = batch_repository.get(batch_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Batch '{batch_id}' was not found")
        return report

    @router.post("/flaky-tests", response_model=FlakyTestReport, tags=["flaky-tests"])
    def create_flaky_test(request: FlakyTestRequest, http_request: Request = None) -> FlakyTestReport:  # type: ignore[assignment]
        require_write_access(http_request)
        return flaky_service.run(request)

    @router.get("/flaky-tests", response_model=list[FlakyTestReport], tags=["flaky-tests"])
    def list_flaky_tests(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> list[FlakyTestReport]:
        return flaky_repository.list(limit, offset)

    @router.get("/flaky-tests/{group_id}", response_model=FlakyTestReport, tags=["flaky-tests"])
    def get_flaky_test(group_id: str) -> FlakyTestReport:
        report = flaky_repository.get(group_id)
        if report is None:
            raise HTTPException(status_code=404, detail=f"Flaky test group '{group_id}' was not found")
        return report

    return router
