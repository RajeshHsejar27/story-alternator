# Remaining Product Work

Updated: 13 December 2026

## Current status

The production revamp is implemented through the durable library, reader, story graph, story alternator, saved alterations, local storage selection, Electron shell, provider settings, OpenRouter key storage, and provider model discovery flows.

The latest GitHub Actions run completed the Python integration suite and frontend build successfully. Its browser smoke test failed because the CI runner did not have Ollama running with the `mistral` model. The application reached Story Graph, but analysis ended with `All connection attempts failed` before the expected story summary appeared.

## Priority 1: make CI trustworthy

- Make the browser smoke test select a deterministic fake provider, or start a controlled Ollama service and model fixture in CI.
- Add a smoke-test assertion for OpenRouter configuration using a mocked provider response; never place a real API key in CI.
- Rerun the workflow and require build, API integration, and browser smoke checks to pass before release branches are accepted.

## Priority 2: finish AI workflow reliability

- Add durable checkpoints and restart recovery for analysis, outline, and story-generation jobs.
- Ensure cancellation interrupts provider requests, discards late responses, and leaves a clear retry state.
- Add provider and model identifiers, prompt version, source revision, and scope to analysis cache keys.
- Add bounded retries, request timeouts, token budgets, and content-free latency/error diagnostics.
- Evaluate summaries, scenes, characters, pivot suggestions, and continuations on a fixed long-book corpus for unsupported facts and future-event leakage.

## Priority 3: improve story graph quality

- Replace the current deterministic scene sampling and character-name heuristics with validated AI scene extraction.
- Resolve recurring characters and relationships across chapters.
- Generate graph nodes and edges from the same analysis used by Story Alternator.
- Keep every graph item linked to source passages and make stale analysis visibly refreshable.

## Priority 4: qualify desktop and storage lifecycle

- Test Electron on clean Linux machines and then qualify Windows and macOS separately.
- Sign installers, rehearse upgrades, and verify rollback with an existing populated library.
- Exercise custom-folder selection, locked folders, permissions, disk-full errors, interrupted imports, and orphan cleanup.
- Run backup and restore drills and compare source checksums, graph links, saved alterations, and reading positions.

## Priority 5: release quality

- Complete accessibility review for keyboard navigation, focus restoration, screen-reader labels, contrast, and responsive layouts.
- Test remote-provider consent, secret redaction, cross-library isolation, archived links, and invalid/stale revisions.
- Pilot the reader workflow on real long books and record latency, generation quality, and recovery feedback.
- Publish recovery instructions, supported-platform limits, model requirements, and release ownership.

## Release gate

The app is ready for a production pilot when CI is green, a clean-machine Electron install and upgrade pass, backup restore is verified, AI jobs recover after interruption, every graph and generated continuation has source context, and the reader pilot finds no data-loss, ancestry, or secret-disclosure issues.
