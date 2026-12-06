# Research Data Protection Policy

## 1. Core Principle

Original research data must be preserved in its original state.

No AI agent, automated workflow, script, or researcher should modify or overwrite original raw data during routine processing.

## 2. Data Classification

### Raw Data
- Original research data.
- Must remain unchanged after being collected or acquired.
- Must not be overwritten or deleted by AI agents.
- Must be stored separately from working files.

### Processed Data
- Copies of raw data used for cleaning, anonymization, coding, or transformation.
- AI agents may process these copies when explicitly authorized.
- All transformations must be documented.

### Analytical Outputs
- Tables, statistical results, visualizations, coding matrices, and analytical outputs.
- Must be traceable to the processed data and analysis procedures.

## 3. AI Access Rules

- AI agents may access raw data only when necessary and authorized.
- AI agents must never modify, overwrite, or delete raw data.
- AI agents must perform processing on working copies.
- AI agents must not independently decide to exclude research observations.
- AI agents must report errors, missing values, and unexpected findings.
- Human approval is required for consequential analytical decisions.

## 4. Traceability

Every substantive data-processing activity must record:
- Input file and version.
- Output file and version.
- Processing date.
- Tool and software version.
- Processing instructions or code.
- Changes made.
- Errors and limitations.
- Human verification and approval.

## 5. Data Security

- Raw and processed research data must not be uploaded to GitHub by default.
- Confidential or identifiable data must not be submitted to external AI services without appropriate authorization and security review.
- Research data must be backed up securely.
- Access must be limited to authorized users and tools.

## 6. Non-Negotiable Rule

Raw Data is the original evidence.

AI may help process research data, but it must never silently alter the original evidence.

The human researcher retains responsibility for data integrity, analytical decisions, and research conclusions.
## 7. Raw Data Processing Workflow

1. Raw Data must never be modified by AI agents.
2. AI agents must create working copies before processing data.
3. All cleaning, anonymization, coding, and transformation must take place in Processed Data.
4. If any unexpected change to Raw Data is detected, processing must stop.
5. Human approval is required before accepting any change to the original data.

## 8. External AI Governance Gate

- Every AI request must include one of: `public`, `internal`, `confidential`, or `restricted`.
- Missing or unknown classifications are blocked before task inputs are persisted or sent to a provider.
- `confidential` and `restricted` content requires explicit `external_ai_authorized` and `privacy_basis_confirmed` flags.
- The gate is enforced by the shared AI client, provider manager, and Gemini HTTP provider. Provider fallback carries the same authorization context.
- These flags are explicit task-level attestations; the system does not independently determine whether the legal or privacy basis is valid.
