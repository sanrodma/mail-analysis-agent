# Third-party notices and dependency-license review

Mail Analysis Agent uses third-party Python packages and may rely on additional
transitive dependencies. Those components are not relicensed by the PolyForm
Free Trial License that applies to the original project materials.

The direct runtime dependencies declared in `pyproject.toml` include:

- `google-api-python-client`
- `google-auth-oauthlib`
- `langchain-anthropic`
- `langchain-core`
- `langchain-groq`
- `langchain-openai`
- `mcp`
- `openpyxl`
- `python-docx`
- `python-dotenv`
- `python-pptx`
- `streamlit`

The exact resolved versions are recorded in `uv.lock`. Each dependency and
transitive dependency remains subject to the license and notices supplied by
its respective copyright holder.

## Distribution review status

This file is an initial inventory, not a completed third-party license audit.
Before distributing source or binary packages, review the exact locked
versions, identify each package's license, preserve any required copyright
and attribution notices, and check compatibility with the intended
redistribution model. Include bundled assets and any copied or adapted code
in that review as well.

Do not describe the application as containing only permissively licensed
components until that review has been completed.
