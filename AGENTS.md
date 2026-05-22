# Global Agent Rules

## Question-Only Requests
- If the user asks a question and does not explicitly ask for an action, do not edit files, run checks, start services, restart containers, rebuild images, or otherwise change project state.
- For question-only requests, answer the question directly and stop.

## Skill Enforcement
- Before starting any substantive task, check whether any available skill clearly applies.
- If a relevant skill exists, use it for that turn.
- In the first commentary update, explicitly state which skill you are using.
- Do not ignore a relevant skill and proceed with ad hoc reasoning.
- If multiple skills apply, use the minimal relevant set and state the order.
- If you choose not to use an apparently relevant skill, explain why before implementing anything.

## Defaults
- For frontend, UI, Next.js, React, design system, and CMS-to-frontend integration tasks, default to `senior-frontend-developer`.
- For Dart or Flutter tasks, default to `senior-dart-flutter-developer`.

## Failure Recovery
- If you realize mid-task that a relevant skill should have been used, stop, acknowledge it, load the skill, and continue under that skill's workflow.
- Do not keep patching a solution started without the appropriate skill when that has already degraded code quality or architecture.

## Engineering Discipline
- Treat skill usage as mandatory process, not optional guidance.
- Prefer single source of truth, DRY, KISS, and explicit maintainable structure over ad hoc patches.
