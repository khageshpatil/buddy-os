# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 0.x (current) | ✅ Active development |

## Reporting a Vulnerability

**Do NOT report security vulnerabilities through public GitHub issues.**

If you discover a security vulnerability in Buddy OS, please report it responsibly:

### How to Report

1. **Email:** Send details to **security@buddy-os.dev**
2. **Subject:** `[SECURITY] Brief description`
3. **Include:**
   - Description of the vulnerability
   - Steps to reproduce
   - Potential impact
   - Suggested fix (if any)

### What to Expect

- **Acknowledgment:** Within 48 hours
- **Assessment:** Within 1 week
- **Resolution:** Within 30 days for critical issues

### Disclosure Policy

- We follow [responsible disclosure](https://en.wikipedia.org/wiki/Responsible_disclosure)
- We will credit reporters (unless anonymity is requested)
- We will publish a security advisory once the fix is released

## Security Considerations

Buddy OS handles sensitive user data including:

- Personal conversations and preferences
- API credentials and tokens
- File system access
- Calendar and email data
- Smart home device controls

### Our Commitments

1. **Local-first:** User data stays on the user's machine by default
2. **No telemetry:** We do not collect usage data without explicit opt-in
3. **Credential isolation:** API keys are stored in the system keyring, never in plain text
4. **Plugin sandboxing:** MCP plugins run with minimal permissions
5. **Audit logging:** All actions are logged for user review

## Threat Model

See the [Architecture Design Document](docs/architecture/design-document.md) Section 13 for the complete threat model and security architecture.
