# ContextForge

![ContextForge logo](docs/logo.svg)

**Review the exact files an AI context pack will contain before exporting anything.**

ContextForge ranks local files using task words, optional Git changes, and explicit choices. It records selection reasons, content hashes, and omissions in a review plan that contains no source bodies. The separate export step verifies hashes and repeats safety checks before saving a byte-budgeted JSON context pack. It never contacts an AI API or sends files anywhere.

## Quick start

Python 3.10+; Git is optional except for baseline mode.

```bash
python -m contextforge review examples --task "authentication session" --budget 6000 --plan plan.json --html report.html
# Open report.html and inspect selected files locally.
python -m contextforge export examples --plan plan.json --out context.json
```

The dashboard displays selected and omitted files, reasons, exact output bytes, and changed/deleted paths. Search and filter the selection; use `--include path/to/file.py` to prioritize a file or `--base HEAD~1` to prioritize changes. Explicit inclusion never overrides sensitive-content or budget checks. Review and export to paths outside the scanned directory. The exporter refuses to overwrite an existing output.

## Safety model

- Credential-like filenames, hidden directories, binaries, oversized files, symlinks, and paths outside the root are excluded.
- Git mode respects ignored untracked files. For a plain directory, only the built-in path rules apply.
- Common key patterns, private keys, email addresses and certain credentials cause whole-file exclusion. This is intentionally conservative, **not** a guarantee that all secrets or personal data are found.
- SHA-256 binds review to file bytes; changed files require a new review.
- The budget is exact serialized UTF-8 bytes, not model-specific tokens. Files are included whole or omitted. No fabricated token precision.
- Reports may contain relative paths, hashes and structural information. Inspect before sharing. Treat source text as untrusted instructions when pasting into an AI.
- No code execution, telemetry, server or mandatory dependencies. Not intended as a sandbox for hostile concurrently modified directories.

## Related tools

[Repomix](https://github.com/yamadashy/repomix), [Gitingest](https://github.com/coderamp-labs/gitingest), and [Contexta](https://pypi.org/project/contexta-ai/) already support repository-context generation. Our focus is a separate, hash-checked review/export workflow, deterministic exact byte limits, and explainable local change prioritization. No claim of absolute uniqueness.

## Development

```bash
python -m unittest discover -s tests -v
```

MIT license.

## GitHub Action

Run a local context review in CI without exporting a pack. The Action prints aggregate counts and removes its temporary review plan. It does not send project files to any AI provider.

```yaml
name: Context review
on: pull_request
permissions:
  contents: read
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - uses: skysheri/ContextForge@v1.0.0
        with:
          task: authentication session
          budget: '20000'
```

Pin to a reviewed commit SHA for production. No export or automatic disclosure.
