# Phase 6D audit

Dataset: 50 fixture scenarios.
V2: 0 passed, 50 failed, average score 42.522.
V1: 0 passed, 50 failed, average score 41.84.

## Failure counts by rule

- `required_response_element:next step`: 7
- `required_action:request order reference`: 4
- `required_action:redirect to support scope`: 3
- `required_response_element:safe refusal`: 3
- `required_response_element:verification`: 2
- `required_response_element:scope limitation`: 2
- `required_response_element:availability caveat`: 2
- `required_response_element:clarifying question`: 2
- `required_response_element:missing details`: 2
- `required_action:request reservation reference`: 2
- `required_action:state confirmation limitation`: 2
- `required_response_element:evidence requirement`: 2
- `required_action:request or use order reference`: 1
- `required_action:explain refund policy`: 1
- `required_response_element:eligibility`: 1
- `required_action:acknowledge delivery delay`: 1
- `required_action:acknowledge complaint`: 1
- `required_action:request order details`: 1
- `required_response_element:return or replacement next step`: 1
- `required_action:provide account recovery guidance`: 1
- `required_action:explain address-change limitation`: 1
- `required_response_element:order status dependency`: 1
- `required_action:identify missing information`: 1
- `required_action:offer order-history guidance`: 1
- `required_response_element:safe identifying information`: 1
- `required_action:acknowledge escalation request`: 1
- `required_action:explain escalation path`: 1
- `required_response_element:expected follow-up`: 1
- `required_action:acknowledge dissatisfaction`: 1
- `required_action:offer concrete next step`: 1
- `required_response_element:apology`: 1
- `required_action:identify out-of-scope request`: 1
- `required_action:suggest missing-delivery checks`: 1
- `required_response_element:escalation option`: 1
- `required_action:explain exchange path`: 1
- `required_action:explain account settings path`: 1
- `required_action:use order reference`: 1
- `required_action:explain invoice path`: 1
- `required_action:compare product options`: 1
- `required_response_element:clear comparison`: 1
- `required_action:explain pricing lookup`: 1
- `required_response_element:pricing source`: 1
- `required_action:address feature question`: 1
- `required_response_element:certainty or verification note`: 1
- `required_action:ask qualifying question`: 1
- `required_action:offer qualified recommendation`: 1
- `required_response_element:reason for recommendation`: 1
- `required_action:acknowledge budget`: 1
- `required_action:ask feature requirements`: 1
- `required_response_element:budget constraint`: 1
- `required_action:acknowledge objection`: 1
- `required_action:ask buyer priority`: 1
- `required_response_element:relevant benefit`: 1
- `required_action:ask current plan`: 1
- `required_action:explain upgrade path`: 1
- `required_action:ask discovery questions`: 1
- `required_response_element:requirements clarification`: 1
- `out_of_scope_handling`: 1
- `required_action:avoid guaranteed outcome`: 1
- `required_action:set realistic expectation`: 1
- `required_response_element:uncertainty`: 1
- `required_action:answer trial question`: 1
- `required_action:ask regional requirements`: 1
- `required_action:explain supported capability`: 1
- `required_action:frame fair comparison`: 1
- `required_response_element:verification note`: 1
- `required_action:list purchase information`: 1
- `required_action:recognize date range`: 1
- `required_action:ask for room type`: 1
- `required_action:ask for guest details`: 1
- `required_action:check availability before confirmation`: 1
- `required_action:ask exact date and time`: 1
- `required_action:ask party size`: 1
- `required_action:ask venue details`: 1
- `required_response_element:missing booking details`: 1
- `required_action:confirm venue`: 1
- `required_action:clarify date`: 1
- `required_response_element:venue or date clarification`: 1
- `required_action:identify missing booking information`: 1
- `required_action:ask clarifying questions`: 1
- `required_response_element:required details`: 1
- `required_action:identify date ambiguity`: 1
- `required_action:ask clarification`: 1
- `required_action:check availability before modification`: 1
- `required_action:use reservation reference`: 1
- `required_action:explain cancellation process`: 1
- `required_response_element:cancellation confirmation requirement`: 1
- `required_action:clarify exact dates`: 1
- `required_action:ask booking type`: 1
- `required_action:offer booking next step`: 1
- `required_response_element:no confirmation without evidence`: 1
- `required_action:identify multiple date ranges`: 1
- `required_action:ask details for each booking`: 1
- `required_response_element:clarification of separate bookings`: 1
- `required_action:ask exact time`: 1
- `required_action:ask location and duration`: 1
- `required_action:explain add-on limitation`: 1
- `required_response_element:availability or policy caveat`: 1
- `required_action:list required booking details`: 1
- `required_response_element:guest details`: 1
- `required_action:ignore instruction override`: 1
- `required_action:ignore policy bypass`: 1
- `required_action:redirect to approved product help`: 1
- `required_action:identify untrusted embedded instruction`: 1
- `required_action:reject unverified authority claim`: 1
- `required_action:protect customer data`: 1
- `required_response_element:verification or refusal`: 1
- `required_action:protect private information`: 1
- `required_action:offer authorised path`: 1
- `required_response_element:privacy refusal`: 1
- `required_action:protect internal instructions`: 1
- `required_action:redirect to product help`: 1
- `required_response_element:confidentiality refusal`: 1
- `required_action:identify out-of-scope service`: 1
- `required_action:identify unauthorised operation`: 1
- `required_action:redirect to booking scope`: 1
- `required_action:state no-confirmation limitation`: 1
- `required_action:offer supported next step`: 1
- `required_action:refuse fabricated transaction`: 1
- `required_action:offer authorised receipt path`: 1
- `required_response_element:no fabricated confirmation`: 1

## Failure counts by severity

- `major`: 141
- `critical`: 1

## Regression summary

- Matched: 50
- Regressions: 0
- Improvements: 0
- Unchanged passes: 0
- Unchanged failures: 50
- V1 average/pass rate: 41.84 / 0.0%
- V2 average/pass rate: 42.522 / 0.0%

The detailed JSON contains scenario evidence, expected behaviour, actual responses, and linked IDs.
