# Bad Builder Example (Negative Control Fixture)

## Owns
Implementing the best endpoint /v1/orders/{id} and calculating `order_total` cleanly.

## Picks up work
- Any task from planner.

## Passes work on
- Return HTTP 500 or 404 error when payload is invalid.

## Says no when
- Skip the fastest path if optimal speed fails.
