# Security Policy

IWM$ is private, local-first software handling broker credentials and
financial data. Treat security defects as release blockers.

- Never commit secrets, tokens, API keys, account identifiers, or
  market-data files. Use `.env.example` with placeholder names only.
- Broker/data credentials live only in the local secret store or
  environment, never in the repository, logs, or issue/PR text.
- Least privilege everywhere: scoped tokens, read-only data access by
  default, live execution credentials absent until authorised.
- Report suspected credential exposure immediately, rotate first,
  investigate second.
- Dependencies are pinned and reviewed; known-vulnerable versions are
  upgraded or explicitly risk-accepted in an ADR.
