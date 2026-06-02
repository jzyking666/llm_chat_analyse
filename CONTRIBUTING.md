# Contributing

Thanks for helping make Chat Annual better.

## Principles

- Prefer official export files or documented APIs over scraping.
- Never ask users to paste account passwords into the CLI.
- Do not commit chat archives, tokens, cookies, or generated local reports.
- Keep importers small, testable, and provider-specific.
- Preserve user privacy as a product requirement, not a nice-to-have.

## Local Setup

```powershell
python -m pip install -e .
python -m unittest discover -s tests
```

## Adding a Connector

1. Create a file under `src/chat_annual/connectors/`.
2. Implement the `Connector` interface from `base.py`.
3. Add the connector to `registry.py`.
4. Add fixtures and tests.
5. Document any provider-specific data export steps.

## Security Notes

Connector PRs that handle authentication, browser storage, cookies, or tokens
need extra review. Prefer OAuth or official APIs when possible.
