# Publish a CodeSentinel report to GitHub

Download SARIF from a completed scan. In the web UI, select **Scan a specific
commit** and enter the full commit SHA. API callers can set `commit_sha` in
the scan request. For pull requests, scan the public repository and the exact
commit checked out by the upload job.
For a fork PR, use the public fork URL and head SHA. The synthetic merge SHA
may be rejected if it is outside the repository's supported branch history.
The export publishes open scanner findings and omits evidence and AI output.

In an existing Actions job on a runner with Bash and jq, check out the
repository, place the SARIF file in the workspace, and add this step:

```yaml
- uses: ./.github/actions/upload-codesentinel-sarif
  with:
    sarif-file: codesentinel.sarif
```

Set job permissions to `contents: read` and `security-events: write`. The
target repository needs GitHub code scanning enabled. Keep the upload in the
same trust context as the report and checkout. This action accepts a report
file supplied by the caller. For local scans, download it from the web UI.
It checks the report against the checkout commit and requires a completed
scan so an incomplete report cannot replace results from a complete scan.

Private repositories need an eligible plan and GitHub Code Security (or
GitHub Advanced Security) enabled to upload to code scanning. A workflow
token's permissions cannot enable the feature.
See [GitHub's private repository requirements](https://docs.github.com/en/code-security/reference/code-scanning/troubleshoot-analysis-errors/private-repository-enablement).
