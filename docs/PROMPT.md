# PROMPT — Task Implementation

Use this prompt to implement one specific task from the project's daily requirements.

## 1. Target Task

- **Day:** DAY_XX
- **Task Number:** X
- **Task Name:** [TASK NAME]

The task must be implemented according to the requirements in:

`docs/requirements/DAY_XX.md`

## 2. Mandatory Documentation

Before starting, read the following files:

1. `docs/AI_CONTEXT.md`
2. `docs/requirements/OVERALL_ASSIGNMENT.md`
3. `docs/requirements/DAY_XX.md`
4. `docs/SYSTEM_ARCHITECTURE.md`
5. `docs/TECHNICAL_DECISIONS.md`

Also inspect relevant Mentor Review notes in the current day's requirements.

If a document does not exist or is empty, do not assume its contents.

## 3. Project Inspection

Before implementation:

- Inspect the actual project structure.
- Read relevant source files.
- Inspect existing classes, functions and modules.
- Check dependencies on previously implemented tasks.
- Inspect Git status and existing uncommitted changes.
- Identify existing functionality that can be reused.

Do not assume that a task is implemented just because it is marked as completed in the documentation.

The actual source code and tests must be inspected.

## 4. Requirements Analysis

Find Task [X] in `DAY_XX.md`.

Carefully analyze:
- The task description.
- All related requirements.
- Expected functionality.
- Dependencies on previous tasks.
- Success criteria.
- Relevant Mentor Review comments.

Determine exactly what must be implemented.

Do not implement unrelated tasks or requirements from future days.

## 5. Phase 1 — Analysis and Planning

Do not modify any files during this phase.

Provide an analysis containing:

1. Task requirements and expected behavior.
2. Existing implementation related to this task.
3. Missing functionality.
4. Files that need to be created or modified.
5. Proposed implementation approach.
6. Dependencies and possible conflicts.
7. Potential risks and edge cases.
8. Testing strategy.

Present a clear, step-by-step implementation plan.

**Stop and wait for my explicit approval before modifying code or documentation.**

## 6. Phase 2 — Implementation

After receiving my approval:

- Implement only the approved task.
- Follow the existing architecture.
- Respect accepted technical decisions.
- Reuse existing components where appropriate.
- Avoid duplicate code.
- Handle errors and edge cases.
- Add or update relevant tests.
- Do not perform unrelated refactoring.
- Do not modify original requirements.

If an unexpected issue requires a significant change to the approved plan, stop and ask for approval.

## 7. Phase 3 — Testing and Verification

After implementation:

- Run relevant tests.
- Add tests for missing cases.
- Check error handling.
- Verify integration with existing components.
- Check that previously implemented functionality still works.
- Report any failing tests or unresolved issues.

Do not claim that functionality works without verification.

## 8. Phase 4 — Documentation and Reporting

After successful verification:

Check whether any of these documents need updating:

- `SYSTEM_ARCHITECTURE.md` — if architecture or component interactions changed.
- `TECHNICAL_DECISIONS.md` — if a significant technical decision was made.

Do not duplicate existing information.

Do not automatically modify the original `DAY_XX.md` requirements, Task Checklist, Status or Mentor Review sections. Report the task result and let me decide whether to update the Obsidian Task Manager.

## 9. Final Report

Provide a final report containing:

### Task Information
- Day:
- Task number:
- Task name:

### Implementation
- What was implemented?
- Which files were created?
- Which files were modified?

### Testing
- Tests executed.
- Tests passed.
- Tests failed.
- Verification results.

### Documentation
- Which documents were updated?
- Why were they updated?

### Remaining Issues
- Known problems.
- Incomplete requirements.
- Potential improvements.

### Task Completion
State clearly whether the task is:
- Completed and verified.
- Partially completed.
- Blocked.

Do not mark the task as completed if its requirements have not been verified.