# Security Policy

## Supported Scope
This repository is intentionally limited to defensive, read-only threat-intelligence aggregation for local development and portfolio demonstration.

Out of scope:
- Offensive features
- Unauthorized scanning or enumeration
- Persistence, payload delivery, or credential collection
- Bypass or stealth techniques

## Reporting a Security Issue
If you discover a security issue in the application itself, please report it privately to the maintainer before publishing details.

Please include:
- A clear description of the issue
- Reproduction steps
- Impact
- Suggested mitigation if known

## Secret Handling
- Never commit `.env` files or real API keys.
- Regenerate any credential that has been exposed in screenshots, logs, or commits.
- Use low-privilege API keys where the upstream provider supports them.
