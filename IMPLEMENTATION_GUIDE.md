# Mail Analysis Agent — license implementation guide

Prepared for the public repository `sanrodma/mail-analysis-agent`.

## Project license values

- Copyright notice: `Copyright (c) 2026 Mario Alberto Sanchez Rodriguez. All rights reserved.`
- License: PolyForm Free Trial License 1.0.0.
- Python packaging expression: `LicenseRef-PolyForm-Free-Trial-1.0.0`.
- Intended coverage: original, copyrightable project materials owned by Mario Alberto Sanchez Rodriguez. Third-party components remain under their own licenses.

## Important date check before publishing

This package uses 2026 as the year of first public release to GitHub, based on the information provided. Under U.S. law, copyright protection begins when original expression is created and fixed; an earlier private Jupyter notebook may therefore contain code that was already protected before the public repository existed. The conventional year in a copyright notice on a published copy is generally the year of first publication. If the notebook or substantially the same code was already published or distributed publicly before 2026, check the proper notice year with counsel. Keep the original notebook, file timestamps, and development history as evidence of creation. Do not use a year range merely because development continued; use one only when it accurately reflects the publication history of the work or versions at issue.

## 1. Create a branch

From the repository root:

```powershell
git switch main
git pull origin main
git switch -c legal/add-polyform-free-trial
```

## 2. Copy the prepared files into the repository root

Copy these files from this update package into the repository root, replacing the matching files:

- `LICENSE`
- `COPYRIGHT.md`
- `README.md`
- `README.TXT`
- `pyproject.toml`
- `.gitignore`
- `THIRD_PARTY_NOTICES.md`

The Hugging Face YAML front matter at the top of `README.md` has been preserved. Existing technical content in `README.TXT` has been retained, with a licensing section appended.

`LICENSE` is the unmodified official PolyForm Free Trial License 1.0.0 text. Do not edit the standard license wording.

## 3. Add source-file notices

The helper `apply_license_headers.py` adds SPDX notices to `app.py`, Python files under `mail_analysis/`, and `index.html`. It does not replace application logic.

From the update-package directory, run a dry run first:

```powershell
python .\apply_license_headers.py --root "C:\path\to\mail-analysis-agent" --dry-run
```

Review the file list. Then apply:

```powershell
python .\apply_license_headers.py --root "C:\path\to\mail-analysis-agent"
```

The Python header is:

```python
# SPDX-FileCopyrightText: 2026 Mario Alberto Sanchez Rodriguez
# SPDX-License-Identifier: LicenseRef-PolyForm-Free-Trial-1.0.0
```

The HTML header is inserted immediately after `<!doctype html>` so the doctype remains first:

```html
<!-- SPDX-FileCopyrightText: 2026 Mario Alberto Sanchez Rodriguez -->
<!-- SPDX-License-Identifier: LicenseRef-PolyForm-Free-Trial-1.0.0 -->
```

The helper is a one-time utility; it does not need to be committed. Review all generated source diffs manually before committing. If the correct copyright year is a range, update the constants in the helper before running it.

## 4. Remove generated egg-info from Git tracking

The current public repository contains `mail_analysis_agent.egg-info/`. Generated packaging metadata should not normally be version-controlled. The updated `.gitignore` excludes `*.egg-info/`.

Run:

```powershell
git rm -r --cached mail_analysis_agent.egg-info
```

This removes the generated directory from the Git index while leaving the working copy in place. If Git reports that the path is not tracked, inspect `git status` and continue without this command.

## 5. Regenerate the lockfile and build metadata

The updated `pyproject.toml` raises the build requirement to `setuptools>=77.0.3`, which supports the standardized PEP 639 `license` and `license-files` fields.

Run from the repository root:

```powershell
uv lock
uv sync --locked
uv build
```

`uv lock` should update `uv.lock` for the changed build requirement. Review the lockfile diff; do not hand-edit it. If your development environment has an older `uv`, update it before proceeding.

## 6. Check the built distributions

Inspect the generated wheel and source distribution to confirm that the license/notice files are present. For example:

```powershell
python -m zipfile -l .\dist\mail_analysis_agent-0.1.0-py3-none-any.whl
```

The exact wheel filename may differ. Confirm the distribution metadata contains `License-Expression: LicenseRef-PolyForm-Free-Trial-1.0.0` and `License-File` entries for the listed legal files.

## 7. Complete the third-party license review

`THIRD_PARTY_NOTICES.md` is intentionally marked as an initial inventory, not a completed audit. It lists direct dependencies from the current `pyproject.toml`, but does not yet state licenses for direct or transitive dependencies.

Before commercial or redistributable releases:

1. Review every locked direct and transitive dependency in `uv.lock`.
2. Record exact package name, version, license identifier, source, and any required attribution/notice.
3. Preserve and distribute required license texts and notices.
4. Review any bundled assets, copied snippets, fonts, icons, or other non-Python materials.
5. Confirm each dependency's terms are compatible with the planned distribution model.

Do not treat the preliminary inventory as proof that the dependency audit is complete.

## 8. Validate the working tree

Run the repository's normal CI/test commands. At minimum:

```powershell
git diff --check
git status --short
```

Review that:

- The Hugging Face YAML front matter remains at the top of `README.md`.
- No application logic changed.
- `README.TXT` still contains its existing technical documentation.
- The official `LICENSE` text is unchanged.
- Source headers were added only to original project files.
- `uv.lock` was regenerated by `uv`, not manually edited.
- No generated output, database, token, secret, or `.env` file is staged.

## 9. Commit and open a pull request

```powershell
git add LICENSE COPYRIGHT.md README.md README.TXT pyproject.toml .gitignore THIRD_PARTY_NOTICES.md uv.lock app.py index.html mail_analysis/
git add -u

git diff --cached --check
git diff --cached --stat
git commit -m "Add PolyForm Free Trial license and ownership notices"
git push -u origin legal/add-polyform-free-trial
```

Open a pull request and merge after reviewing CI and the full diff.

## Licensing and GitHub public-repository behavior

PolyForm Free Trial permits evaluation of suitability for a particular application for fewer than 32 consecutive calendar days, on behalf of an individual or company. It does not grant general redistribution or sublicensing rights. Read the complete `LICENSE` rather than relying only on this summary.

A public GitHub repository is not confidential. Under the GitHub Terms of Service effective April 27, 2026, Section D.4 grants GitHub and its affiliates rights to host, process, display, copy, and use user content as needed to provide, develop, and improve GitHub's services, including AI Features and AI/ML models of its affiliates. Section D.5 separately allows other GitHub users to view and fork public repositories within GitHub. These platform-specific grants are separate from PolyForm and are not removed by adding a `LICENSE` file. The opt-out described in Section J.3 concerns inputs/outputs supplied to GitHub AI Features; the terms say it does not apply to content stored in public repositories. Review the current Terms before deciding to keep commercially sensitive source public.

If you do not want to grant the public-repository platform permissions, consider making the repository private. GitHub says private repository content is treated as confidential, subject to the access exceptions in Section E.3. If you submit private repository content as input to GitHub AI Features, Section J.3 may also apply; the Terms describe an account-setting opt-out for that use. Changing a public repository to private does not remove existing forks or downloaded copies.

## Private Agensi repository and future commercial licensing

The public repository license does not, by itself, grant Agensi or marketplace customers commercial distribution/use rights. Before distributing an Agensi version, use a separate written commercial agreement that defines the permitted distribution, end-user rights, modifications, sublicensing, fees/revenue share, support, termination, and ownership of improvements.

If you create a private Agensi-specific repository, mark it proprietary and all-rights-reserved, but do not assume that a private repository alone is a commercial license. As the owner, you may separately license the original project to multiple parties only to the extent you own or control all necessary rights. Obtain contributor assignments or a suitable Contributor License Agreement before accepting outside contributions that you may later want to sublicense commercially.

## Scope and legal review

The PolyForm license applies to original project materials you own, not third-party dependencies or materials you do not own. A copyright notice does not make ideas, functionality, or purely AI-generated material copyrightable. The U.S. Copyright Office says AI assistance does not itself prevent protection, while purely AI-generated material without sufficient human authorship is not protected; assess the actual human contributions and the terms of the AI tools used.

This implementation guide is practical software documentation, not legal advice. Have a U.S. intellectual-property attorney review ownership, the license choice, and the future commercial agreement before taking commercial customers or granting marketplace distribution rights.
