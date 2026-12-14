"""Token-cost calculation without inventing unavailable provider data."""

from decimal import Decimal

from ..schemas import LLMJudgeResult, LLMUsageMetadata


def finalize_usage(judge_result: LLMJudgeResult) -> LLMJudgeResult:
    """Calculate a cost only when tokens and both prices are known."""

    usage = judge_result.usage
    if usage is None:
        return judge_result
    if usage.total_tokens is None and usage.input_tokens is not None and usage.output_tokens is not None:
        usage.total_tokens = usage.input_tokens + usage.output_tokens
    if (
        usage.input_tokens is not None
        and usage.output_tokens is not None
        and usage.input_price_per_million is not None
        and usage.output_price_per_million is not None
    ):
        usage.calculated_cost = (
            Decimal(usage.input_tokens) * usage.input_price_per_million / Decimal(1_000_000)
            + Decimal(usage.output_tokens) * usage.output_price_per_million / Decimal(1_000_000)
        ).quantize(Decimal("0.00000001"))
        usage.usage_available = True
        usage.pricing_available = True
    return judge_result
