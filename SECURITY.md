# Security policy

## Reporting

This project is operated privately for its owner. Report vulnerabilities
through the owner's private channel only; do not open public issues with
reproduction details, account data, or credentials.

## Scope

- API, worker, web app, and Telegram channel adapter in this repository.
- Third-party services (model providers, OAuth providers, Telegram) are out
  of scope; report those to the vendor.

## Handling

- Secrets live only in the host secret store; none in this repository.
- Tenant isolation, channel link codes, and tool-gateway scopes are covered
  by the automated test suite and must stay green.
