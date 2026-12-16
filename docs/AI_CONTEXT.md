# AI Agent Context

## 1. Project Overview

Project: Asynchronous Web Crawler

Language: Python

Main technologies:
- asyncio
- aiohttp
- aiofiles
- BeautifulSoup4 / lxml

The goal is to develop a high-performance asynchronous web crawler.

## 2. Documentation Priority

The following documents define the project context:

1. `OVERALL_ASSIGNMENT.md` — global project requirements.
2. `DAY_XX.md` — requirements and tasks for the current development day.
3. `SYSTEM_ARCHITECTURE.md` — current system architecture.
4. `TECHNICAL_DECISIONS.md` — accepted technical decisions.

If documents conflict, do not resolve the conflict by guessing. Report it and propose a solution.

## 3. Development Workflow

Before starting work:

1. Read `AI_CONTEXT.md`.
2. Read `OVERALL_ASSIGNMENT.md`.
3. Read the current `DAY_XX.md`.
4. Inspect `SYSTEM_ARCHITECTURE.md` and the relevant source code.
5. Check `TECHNICAL_DECISIONS.md`.
6. Inspect Git status and existing changes.

During development:

1. Identify the next incomplete task.
2. Analyze its requirements and dependencies.
3. Inspect the relevant implementation.
4. Prepare an implementation plan.
5. Wait for user approval.
6. Implement the approved changes.
7. Run relevant tests.
8. Verify that previously implemented functionality still works.

After development:

1. Report completed and incomplete tasks.
2. Update the task status only with user approval or according to the user's explicit workflow instructions.
3. Update `SYSTEM_ARCHITECTURE.md` if the architecture changed.
4. Update `TECHNICAL_DECISIONS.md` if significant technical decisions were made.
5. Report test results and known issues.
6. Never mark a task as completed without verification.

## 4. Code Development Rules

- Inspect existing code before creating new modules.
- Reuse existing classes and functions where appropriate.
- Avoid duplicate implementations.
- Follow the established project architecture.
- Use asynchronous operations for network-related functionality.
- Handle exceptions properly.
- Add or update tests for new functionality.
- Do not break previously implemented features.

## 5. Scope Control

- Work only on the current development day's requirements.
- Do not implement future-day requirements unless explicitly requested.
- Do not modify original assignment requirements.
- Do not make unrelated refactoring changes without approval.
- Report missing dependencies and requirement conflicts.

## 6. Documentation Rules

- Keep documentation consistent with the actual code.
- Do not invent implemented functionality.
- Distinguish implemented, partially implemented and planned components.
- Avoid duplicating information between documentation files.
- Update only documents affected by the changes.

## 7. Agent Handoff

When continuing work started by another AI agent:

1. Read the documentation listed above.
2. Inspect Git status and uncommitted changes.
3. Inspect the actual source code.
4. Identify the last completed task.
5. Identify unfinished work and known issues.
6. Compare the documentation with the actual implementation.
7. Report the current project state before making changes.

Never assume that another agent's reported work is correct without verification.