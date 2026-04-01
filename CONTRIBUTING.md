# Contributing

Thanks for contributing to the Defensive Threat Dashboard.

## Project Rules
- Keep the project strictly defensive, educational, and legal.
- Do not add scanning, exploitation, persistence, credential theft, stealth, payload delivery, bypasses, or any workflow intended for abuse.
- If a capability is dual-use, implement only the safe, read-only, lab-safe version.

## Local Setup
1. Create a virtual environment:
   ```bash
   python3 -m venv .venv
   ```
2. Activate it:
   ```bash
   source .venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env`.
5. Run the app:
   ```bash
   uvicorn app.main:app --reload
   ```

## Development Workflow
- Keep changes small and reviewable.
- Add or update tests for behavior changes.
- Run the test suite before opening a pull request:
  ```bash
  pytest
  ```
- Update README or docs when setup, behavior, or API usage changes.

## Pull Request Guidelines
- Describe the user-facing or analyst-facing change clearly.
- Call out any schema, API, or dashboard behavior changes.
- Include screenshots for meaningful UI changes when possible.
- Note any limitations, assumptions, or intentionally deferred work.
