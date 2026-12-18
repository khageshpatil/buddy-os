# Engineering Standards

This document defines the engineering standards that all Buddy OS code must meet.
These are not guidelines — they are requirements.

## Code Quality

### SOLID Principles
Every class and module must follow SOLID:
- **S**ingle Responsibility: One reason to change
- **O**pen/Closed: Open for extension, closed for modification  
- **L**iskov Substitution: Implementations must be substitutable for their abstractions
- **I**nterface Segregation: Small, focused interfaces over large ones
- **D**ependency Inversion: Depend on abstractions, not concretions

### No God Classes
A class that exceeds 300 lines is a warning. A class that exceeds 500 lines must be refactored.

### No Global State
Modules must not use global variables for state. All state flows through the Kernel State Manager.

### No Magic Values
All constants must be named and documented. No unexplained numeric literals.

## Documentation Requirements

### Every public function must have a Google-style docstring:

```python
def retrieve_memories(
    query: str,
    limit: int = 10,
    memory_types: list[MemoryType] | None = None,
) -> list[MemoryChunk]:
    """Retrieve relevant memories from long-term storage.

    Performs a semantic similarity search across the requested memory types
    and returns results ranked by relevance score.

    Args:
        query: The search query in natural language.
        limit: Maximum number of results to return. Defaults to 10.
        memory_types: Memory types to search. Searches all types if None.

    Returns:
        A list of MemoryChunk objects ranked by descending relevance.

    Raises:
        MemoryUnavailableError: If the memory backend is unreachable.
        ValueError: If limit is less than 1.

    Example:
        >>> chunks = await retrieve_memories("python project structure", limit=5)
        >>> print(chunks[0].content)
    """
```

### Every module must have a module-level docstring.
### Every class must have a class-level docstring.

## Testing Requirements

| Metric | Requirement |
|---|---|
| Kernel coverage | ≥ 90% |
| Cognitive coverage | ≥ 85% |
| Memory coverage | ≥ 85% |
| Events coverage | ≥ 90% |
| API coverage | ≥ 80% |
| **Overall** | **≥ 80%** |

### Test naming convention:
```
test_<function_name>_<scenario>_<expected_outcome>
```
Example: `test_scheduler_high_priority_event_preempts_background_task`

### Every bug fix must include a regression test.
### Every new feature must include unit tests AND at minimum one integration test.

## Type Safety

- All public function signatures must be fully typed.
- `mypy --strict` must pass with zero errors.
- `Any` type is banned in production code. Use `TypeVar` or `Protocol` instead.

## Security

- Secrets are never logged, even at DEBUG level.
- API keys are stored in system keyring, never in plain text files.
- All user input is validated with Pydantic before processing.
- SQL queries use parameterized statements only (SQLAlchemy ORM handles this).

## Performance Targets

| Path | Target Latency (p99) |
|---|---|
| System 1 (fast path) cognitive response | < 200ms |
| System 2 (deliberate path) first token | < 2000ms |
| Memory retrieval (semantic search) | < 500ms |
| API health check | < 50ms |
| Event bus round-trip (in-memory) | < 5ms |

## Definition of Done

A task is DONE when:
- [ ] Implementation is complete
- [ ] All tests pass (`make test`)
- [ ] Linting passes (`make lint`)
- [ ] Type checking passes (`make typecheck`)
- [ ] Coverage does not decrease
- [ ] Documentation is updated
- [ ] CHANGELOG entry is added (for user-facing changes)
- [ ] PR description explains the WHY
- [ ] Self-review checklist is complete
