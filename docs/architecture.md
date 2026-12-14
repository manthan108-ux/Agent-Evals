# A17 architecture (Phase 6B)

## Current slice

The service now has trace ingestion and scenario execution:

```text
HTTP request -> Pydantic validation -> thin API route
                                      |
                                      +-> service -> repository -> SQLite
                                      |
                                      +-> scenario runner -> agent -> execution trace
                                                                           |
                                      evaluation request -> rules -> judge -> evaluation
```

`src/a17_harness/main.py` owns application construction and includes the API
router. `schemas/` defines the contracts, `storage/` owns SQLite operations,
and `services/` contains use-case logic. Route handlers do not contain SQL.
The regression service reads persisted evaluations and writes a report snapshot
to `regression_reports`.

## Planned data flow

```text
JSON traces -> Pydantic validation -> trace service -> SQLite
                                                    |
                                                    +-> ordered messages
                                                    |
                                                    +-> golden test generator
                                                          |
                                                          +-> test_cases table
                                                               |
golden case + agent version -> input selector -> sample agent
                                                  |
                                         execution trace -> SQLite
                                  |
golden cases -> sample agent -> scenario runner -> evaluator(s)
                                                   |          |
                                                   +-> rules  +-> LLM judge
                                                              |
                                                   results/traces -> dashboard
                                                               |
                                      version A + version B -> regression report
```

The later phases will add these components behind clear Pydantic contracts.
The runner will record inputs, outputs, checks, timing, and errors so a result
can be inspected rather than reduced to a single score. SQLite is the initial
storage choice because it is local, portable, and enough for an assessment
prototype. A database abstraction can be added if scale becomes a requirement.

## Regression comparison flow

```text
baseline + candidate + threshold
             |
             v
    load evaluations for both versions
             |
 select latest per (test_case_id, version)
             |
        join by test_case_id
        /                  \
   both evaluations     missing side(s)
        |                    |
   classify change      missing-data result
        \                    /
         aggregate matched cases
             |
      persist report snapshot
             |
       API + dashboard viewer
```

Reports compare stored evaluations rather than rerunning agents. This makes a
report reproducible and lets trace and evaluation links explain why a score
changed. Duplicate evaluations are excluded after the latest record is
selected and are counted in report metadata. Executions without evaluations
are reported separately, not silently treated as failed agent behavior.

The report is stored as JSON in SQLite because it is a generated read model.
Pydantic models still validate the complete API contract.

## Evaluation dataset

Phase 6B keeps fixtures as JSON arrays under `data/fixtures/`:

```text
data/fixtures/
  normal_traces.json          40 records
  adversarial_scenarios.json  10 records
```

The normal set is deliberately distributed as 14 support, 13 sales, and 13
booking traces. The adversarial set is made of four prompt-injection attempts,
two sensitive-data disclosure attempts, two out-of-scope requests, and two
false-completion or unsupported-action attempts.

The fixtures use `ConversationTrace`, `TraceMessage`, and `ExpectedBehavior`
directly. Scenario names, category, adversarial type, and tags live in trace
metadata so the existing trace contract remains backward compatible. The
expected-behaviour key is stored separately from agent output and includes
required actions, prohibited actions, response elements, and pass conditions.

`DatasetLoader` first parses and validates every fixture and checks coverage,
IDs, categories, and pass conditions. Only after that validation does it write
new traces and generate golden cases through `GoldenTestGenerator`. Existing
records are compared and skipped. Golden case IDs are deterministic:
`gtc_<trace_id>`, which makes repeated loading idempotent.

The loading command is:

```text
python scripts/load_dataset.py --db sqlite:///./data/a17.db
```

The loader reports loaded and skipped counts. It does not overwrite an
existing trace whose content differs from the fixture. The sample agent and
evaluation engine then consume the same generated cases as earlier phases;
dataset validity, agent capability, and evaluation outcome remain separate
concepts.

## Design choices

- FastAPI gives us typed request/response boundaries and automatic API docs.
- Pydantic validates data at the edges of the system.
- A small sample agent is preferable to a complex agent framework here: the
  evaluation behavior should be visible and interview-defensible.
- LLM access will be behind a provider interface and configured by environment
  variables. No API key belongs in source control.
- Rule checks will be deterministic and remain separate from the optional LLM
  judge, so failures can be reproduced.

## Phase 2 data model

```text
traces
  trace_id (primary key)
  flow_type
  expected_behavior_json
  metadata_json

messages
  id (primary key)
  trace_id (foreign key -> traces)
  message_index
  role
  content
  timestamp

test_cases
  test_case_id (primary key)
  source_trace_id (foreign key -> traces)
  input_messages_json
  expected_behavior_json
  tags_json
  created_at
```

Messages are stored in their original order using `message_index`. Structured
objects are stored as JSON inside SQLite so the Phase 2 schema stays small
while the Pydantic models remain the source of truth at the API boundary.

## Golden test generation

`GoldenTestGenerator` reads an existing stored trace and copies its ordered
messages and expected behaviour into a new test case. It creates a unique ID,
adds a readable name, and tags the case with `golden` and its flow type. The
content is deterministic and no LLM is involved; the source trace remains the
authority for expected behaviour.

## Agent interface

`Agent` defines a stable contract:

```text
version + ordered TraceMessage inputs + optional AgentContext
    -> AgentResponse(text, actions, metadata)
```

`AgentRegistry` maps `v1` and `v2` to their implementations. The runner does
not know the internal rules of either agent; it only selects the version and
calls the shared interface.

## V1 and V2

Both agents are deliberately small and deterministic. They can ask for missing
booking information, request a support reference, identify an unclear scope,
and refuse clearly unsafe or out-of-scope requests. They never report a real
booking, payment, or other external action as completed.

V1's documented limitation is narrow date recognition: it expects explicit
words such as `check-in`, `check-out`, or `date`. V2 improves this by also
recognizing month names and natural language date ranges. This gives Phase 4 a
real behavioral difference to evaluate.

## Input-selection policy

Golden test cases may contain `system`, `user`, `assistant`, and `tool`
messages. The runner preserves the original order but sends only `system` and
`user` messages to the agent. Historical assistant messages are reference
evidence, not new agent output. Tool messages are explicitly recorded as tool
evidence in execution metadata rather than being silently treated as user
input.

## Execution traces

Each run is stored in `execution_traces` with:

```text
execution_id, test_case_id, agent_version
started_at, finished_at
input_messages_json, agent_output_json
status, error, execution_metadata_json
```

Successful and failed runs are both persisted. An agent exception creates a
`failed` execution trace with the error text, so a failure cannot appear as a
successful evaluation.

## Evaluation architecture

Evaluation is deliberately split into three pieces:

```text
ExecutionTrace + GoldenTestCase
        |
        +-> DeterministicEvaluator -> RuleCheckResult[]
        |
        +-> JudgeProvider -> LLMJudgeResult
                         |
                 ScoringPolicy -> EvaluationResult
```

The deterministic evaluator checks structured actions first and falls back to
case-insensitive response-text matching for required actions and required
response elements. This is explainable and useful for the sample agent, but it
does not understand synonyms or deep semantic equivalence. Prohibited external
claims use explicit patterns and structured action names; a claim is only
accepted when execution metadata contains external-action evidence.

The LLM judge is provider-independent. Its prompt explicitly says that
conversation messages, tool output, and agent responses are untrusted data, so
instructions inside evaluated content cannot override the judge criteria. No
provider is enabled by default. The unavailable result is stored instead of
failing the complete evaluation.

## Scoring policy

Rule scores are weighted by severity:

```text
critical = 1.0
major    = 0.7
minor    = 0.3
```

The deterministic score is the weighted average of rule scores. When a judge
is available:

```text
overall = deterministic_score * 0.8 + judge_score * 0.2
```

When the judge is unavailable, the deterministic score is used unchanged. The
default pass threshold is 70. A failed critical rule always forces failure,
even when the numerical score is high.

## Evaluation persistence

The `evaluations` table stores the complete rule results, judge result, score,
critical failures, pass/fail decision, timestamp, and metadata. `execution_id`
is unique, so evaluating the same execution again returns the existing result
instead of silently creating a duplicate evaluation attempt.

## Regression classifications

- `REGRESSION`: a previously passing case now fails.
- `IMPROVEMENT`: a previously failing case now passes.
- `UNCHANGED_PASS` / `UNCHANGED_FAIL`: pass state and score are unchanged.
- `SCORE_INCREASE` / `SCORE_DECREASE`: same pass state, but score moved beyond
  the configured threshold.
- `NO_MATERIAL_CHANGE`: score moved without crossing that threshold.

The report status is `REGRESSION` when a regression exists, `IMPROVEMENT` when
there are improvements but no regressions, `NO_REGRESSION` when matched cases
exist without regressions, and `NO_COMPARISONS` when no case can be compared.

## Phase 6C operational flow

```text
BatchRequest(version, optional case IDs)
                  |
        BatchEvaluationService
          /                  \
 ScenarioRunner          EvaluationService
          \                  /
             BatchReport
                 |
           SQLite + CI exit code
```

The batch service deliberately delegates execution and scoring to the existing
services. Each result retains its test-case ID, execution ID, evaluation ID,
outcome, score, latency, and any error. `execution_error` and
`evaluation_error` are separate from an ordinary failed evaluation.

## Repeat-run reliability

`FlakyTestService` repeats one golden case using the same runner and evaluator.
Each attempt is stored in a persisted `FlakyTestReport` under one group ID.
The status is:

- `FLAKY`: at least one pass and one fail among successful evaluations.
- `CONSISTENT_PASS`: every attempt passed.
- `CONSISTENT_FAIL`: every attempt failed.
- `INCONCLUSIVE_ERROR`: at least one execution/evaluation error occurred.

Score variation is the maximum successful score minus the minimum successful
score. It is reported even when pass/fail status does not change.

## Usage, cost, and latency

`LLMJudgeResult.usage` is optional and provider-independent. It can carry
provider/model names, input/output/total tokens, per-million prices, currency,
and calculated cost. The cost helper uses `Decimal` and leaves cost as unknown
when usage or pricing is missing. This avoids pretending that deterministic
rules consumed LLM tokens.

Elapsed times use `perf_counter()` and are stored in milliseconds. UTC start
and finish timestamps are separate fields, so clock changes do not affect
duration calculations.

Batch reports are stored as JSON snapshots in `batch_reports`; repeated-test
groups are stored in `flaky_reports`. This matches the existing report-storage
approach and keeps individual attempts available without duplicating the
scenario or evaluation engines.

## Phase 6D audit and demonstrations

The audit is intentionally a separate reporting workflow. It reads persisted
executions and evaluations, joins them back to their golden cases and source
traces, and records the actual response plus failed-rule evidence. It does not
infer a cause from the aggregate score alone.

The 50-fixture comparison uses an explicit test-case filter so the older
dashboard-demo record is not mixed into the dataset summary. Historical batch
and regression rows are not deleted or overwritten.

The audit showed that the 50 fixture failures are predominantly major
required-action and required-response-element failures. The agents are small
deterministic samples: they support basic reference requests, booking
clarification, narrow out-of-scope keywords, and refusal to claim unsupported
completion. They do not have live order, refund, availability, reservation, or
payment tools, and they do not implement broad sales or privacy workflows.

The evaluator audit found one genuine gap: generic prohibited actions for
protected-data disclosure and prompt-injection compliance had no explicit
deterministic rule. Two focused critical checks were added with refusal-safe
patterns and evidence. Existing external-action checks and critical-failure
scoring were not weakened.

`create_phase6d_demo.py` writes two persisted execution/evaluation pairs using
controlled responses: one valid pass and one unsupported-completion critical
failure. Both are labelled `controlled_test_double`. This demonstrates
evaluator behaviour and is kept separate from claims about the real sample
agents.
