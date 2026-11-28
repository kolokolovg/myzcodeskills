---
name: gitverse-cicd-workflows
description: GitVerse CI/CD workflow YAML (.gitverse/workflows/*.yaml): creating, reviewing, improving, and debugging pipelines. Triggers, jobs, needs, matrix, artifacts, cache, Docker/Kaniko, cloud (ubuntu-latest) and self-hosted/organization runners (act_runner), secrets and variables, reusable workflows, composite actions, GitVerse Pages, releases and packages (create-release, delete-old-packages), status badges, deploy (Cloud.ru, Kubernetes), platform limits, migration from GitHub Actions / GitLab CI / Jenkins, differences from GitHub Actions. Use when mentioning: GitVerse CI/CD, GitVerse workflow, .gitverse/workflows, "set up CI in GitVerse", "a pipeline in GitVerse", "move GitHub Actions/GitLab CI/Jenkins to GitVerse", "a build/job failed in GitVerse", GitVerse Pages, runner/act_runner, secrets in CI, Kaniko, release from CI, status badge.
---

# Purpose

Help an agent create, review, and improve GitVerse CI/CD workflows for `.gitverse/workflows/*.yaml`. Prefer repository-specific commands and established GitVerse workflow patterns over generic guesses. Treat GitVerse as GitHub-Actions-like but not identical: apply GitVerse-specific paths, contexts, runner constraints, triggers, secrets, variables, and limits whenever they differ.

# Working in ZCode

Repository discovery and validation use the standard ZCode tools:

- Inspect the repo with Glob/Grep/Read directly (checklist below). Use `git remote -v` via Bash to confirm the repository is actually hosted on GitVerse and to extract `owner/repo` — the platform rules below apply only to GitVerse-hosted repos.
- Validate YAML before finalizing: run `python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" <file>` via Bash (or `yamllint` if available).
- If `mcp__gitverse__*` tools are connected, use them instead of guessing platform state:
  - `mcp__gitverse__actions_list` / `mcp__gitverse__actions_get` — verify that a pushed workflow actually started, check job status, confirm a migration didn't break existing runs.
  - `mcp__gitverse__trigger_workflow_dispatch` — run a `workflow_dispatch` workflow to validate it.
  - `mcp__gitverse__get_job_failure_context` / `mcp__gitverse__get_job_logs` — diagnose a failed job when the user asks why a build broke.
  - `mcp__gitverse__get_repository_content` / `get_repository_tree` — read the repo state on GitVerse when the local checkout is stale or the workflow lives only on the remote.
- Pushing a workflow commit and triggering a dispatch are outward-facing actions: confirm with the user first unless they explicitly asked for the push/run. Never add deployment, publishing, or destructive steps on your own initiative (see rule 7 below).

# Reference files — read on demand

- **Runners / act_runner setup / labels / config / diagnosis** → read `references/runners.md` before advising on self-hosted or organization runners, custom labels, `img-*` container labels, runner config, or "job stuck in pending / cancelled".
- **Full trigger table, workflow/job/step syntax, contexts and expressions, matrix rules** → read `references/triggers-syntax.md` when a workflow needs unusual triggers (`create`, `delete`, `fork`, `release`, `pull_request` types), expressions, step outputs, or complex matrices.
- **Migration (GitHub/GitLab/Jenkins), deploy (Cloud.ru, Kubernetes), GitVerse Pages, releases/packages, badges, notifications** → read `references/migration-deploy.md` for those tasks.

# When generating a workflow

1. Inspect the repository before writing YAML. Identify the stack, package manager, test/build scripts, Docker/deploy files, existing `.gitverse/workflows/`, and required `secrets.*` or `vars.*`.
2. Generate workflows under `.gitverse/workflows/<name>.yaml`. GitVerse also processes `.yaml` files in `.github/workflows/` (and repo settings define the priority between the two directories), but new GitVerse workflows go in `.gitverse/workflows/` unless the user explicitly asks otherwise.
3. CI/CD must be enabled for the repository (Settings → Repository → CI/CD toggle). Mirror (imported) repositories do not support CI/CD at all — if `git remote -v` or repo settings show a mirror, tell the user instead of debugging workflows.
4. Use the basic shape: `name`, optional `run-name`, `on`, `jobs`, each job's `runs-on`, and `steps`.
5. Add `actions/checkout` before any step that reads repository files.
6. Prefer existing repo scripts such as `npm test`, `npm run build`, `pytest`, `mvn verify`, `go test ./...`, `docker build` targets, Makefile targets, or deploy scripts. Do not invent commands when scripts already exist.
7. Keep workflows explicit and readable: clear workflow names, job IDs, step names, `needs` for ordering, sparse comments only for non-obvious GitVerse/platform decisions.
8. Do not add deployment, publishing, destructive cleanup, or production changes unless the user requested them or the repository already clearly supports them.
9. Pin action versions where practical. Current versions used across GitVerse docs: `actions/checkout@v5` (v4 also still shown in many examples), `actions/setup-node@v4`, `actions/setup-python@v6`, `actions/setup-java@v4`, `actions/setup-go@v4`, `actions/setup-dotnet@v4`, `ruby/setup-ruby@v1`, `shivammathur/setup-php@v2`, `actions/upload-artifact@v4`, `actions/download-artifact@v4`, `actions/cache@v3`, `docker/login-action@v3`, `rtCamp/action-slack-notify@v2`. GitVerse-specific actions: `actions/create-release@v1`, `actions/delete-old-packages@v1`, `actions/upload-link@v1`, `actions/evo-container-app-action@v1`, `actions/upload-pages-artifact`, `actions/deploy-pages`. Pinning by commit SHA is the most reproducible option and is what docs recommend.
10. Prefer `${{ gitverse.* }}` contexts, `${{ inputs.* }}` for workflow inputs, and `$GITVERSE_OUTPUT` for step outputs (details in `references/triggers-syntax.md`).
11. If an exact GitVerse context field, action behavior, or platform feature is uncertain, state the assumption and require validation rather than silently relying on it.

# Repository discovery checklist

Check, as relevant:

- Package files: `package.json`, `package-lock.json`, `pnpm-lock.yaml`, `yarn.lock`, `pyproject.toml`, `requirements.txt`, `poetry.lock`, `pom.xml`, `build.gradle`, `gradle.lockfile`, `go.mod`, `.csproj`, `composer.json`, `Gemfile`, `Cargo.toml`.
- Test commands: package scripts, Makefile targets, framework CLIs, existing CI docs.
- Build commands: package scripts, compiler/build tool settings, output directories.
- Docker files: `Dockerfile`, `*.Dockerfile`, `.dockerignore`, image names/tags, registry docs.
- Deployment files: Kubernetes manifests, Helm charts, Terraform, Ansible, SSH scripts, cloud CLI configs, Pages/static output directories.
- Existing scripts: `scripts/`, `bin/`, `Makefile`, `Taskfile.yml`, `justfile`, deploy scripts.
- Existing workflows: `.gitverse/workflows/`, `.github/workflows/` as migration/context input.
- Secrets/variables: grep docs/scripts/workflows for `secrets.`, `vars.`, token names, registry credentials, kubeconfig, SSH, cloud credentials.

# GitVerse workflow syntax quick reference

Minimal shape:

```yaml
name: CI
run-name: CI for ${{ gitverse.ref_name }} by @${{ gitverse.actor }}

on:
  push:
    branches: [master, main]
  pull_request:
    branches: [master, main]
  workflow_dispatch:

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: echo "Hello, GitVerse"
```

Trigger selection (full table in `references/triggers-syntax.md`):

- `workflow_dispatch`: manual runs (workflow file must exist on the default branch); `inputs` support `choice`, `number`, `boolean`, and string types.
- `push` / `pull_request`: filters `branches`, `branches-ignore`, `tags`, `tags-ignore`, `paths`, `paths-ignore`; `!` entries exclude; tag filters accept regex like `v[0-9]+.[0-9]+.[0-9]+`.
- `pull_request` activity types supported: `opened`, `edited`, `closed`, `reopened`, `synchronize` only (no `assigned`, `labeled`, `ready_for_review`, etc.).
- Also supported: `create`, `delete`, `fork`, `release` (`types: [published, edited]`).
- NOT supported (breaks GitHub imports): `issues`, `issue_comment`, `watch`, `workflow_run`, `repository_dispatch`, `page_build`, `check_run`, `label`, `milestone`, `project*`, `public`, `status`, `gollum`, `registry_package`.
- `schedule`: cron in UTC; minimum interval 15 minutes on cloud runners, 5 minutes on local/organization runners.
- `workflow_call`: reusable workflows with `inputs`, `outputs`, `secrets`; callable across private repos of the same organization.

Job design:

- One job is fine for simple sequential CI. Multiple jobs with `needs` for build/test/deploy chains and cross-job artifacts.
- `strategy.matrix` for language versions, runner labels, target environments (`include`, `exclude`, `fail-fast`, `max-parallel`); max 256 matrix jobs per workflow.
- `if:` at job or step level; status functions `always()`, `failure()`, `success()`; prefer `${{ gitverse.* }}` expressions.
- A job that calls a reusable workflow uses `uses:` (plus optional `with:`/`secrets:`) and has **no** `runs-on` and no `steps`.
- Supported job fields: `name`, `needs`, `if`, `runs-on`, `environment`, `outputs`, `env`, `defaults.run.shell`/`working-directory`, `steps`, `timeout-minutes`, `strategy`, `continue-on-error`, `container` (`image`, `credentials`, `env`, `ports`, `volumes`, `options`), `uses`/`with`/`secrets` for workflow calls.

Step outputs use `$GITVERSE_OUTPUT` (the GitVerse analogue of `GITHUB_OUTPUT`):

```yaml
- id: step1
  run: echo "test=hello" >> "$GITVERSE_OUTPUT"
# later: ${{ steps.step1.outputs.test }}
```

Contexts available: `gitverse` (preferred; `github` kept for compatibility), `env`, `job`, `jobs`, `runner`, `secrets`, `strategy`, `matrix`, `steps`, `inputs`, `vars`. Common fields: `gitverse.actor`, `gitverse.repository`, `gitverse.ref`, `gitverse.ref_name`, `gitverse.sha`, `gitverse.event_name`, `gitverse.event`, `gitverse.workspace`, `gitverse.head_ref`. Functions: `hashFiles(...)`, `toJSON(...)`/`toJson(...)`, `contains`, `startsWith`, `format`.

# Actions: use composite, not Docker, on cloud runners

- Actions with `runs.using: docker` are built once on global runners and **are not rebuilt** when their Dockerfile changes — a cached image keeps being used. On cloud runners use composite actions (`runs.using: composite`) instead; they run directly in the runner environment and pick up changes on `@ref` change.
- A composite action published from a repository root must be a file named `actions.yaml`; local actions live under `./.gitverse/actions/<name>`.
- Local self-hosted runners can force image rebuilds via `force_rebuild: true` in the runner config (slows every run).

# Runner rules

- Cloud runner label: `ubuntu-latest` — an ephemeral, isolated container (Ubuntu 24.04 based). No state persists between jobs, no access to private networks, no `docker.sock`, and per the official runner table **caching is not supported** (see caveat below).
- Cloud job time limits: default `timeout-minutes` is 15, hard maximum is **30 minutes** (the job is then killed). Self-hosted default timeout is 3 hours and configurable. Split heavy pipelines across jobs/workflows or move them to self-hosted runners.
- Cloud build minutes per month: 500 (private repos) / 1000 (public repos) per user or organization; verified organizations get 1000 / 2000. Check remaining time in Settings → Limits.
- Docker build/push on cloud runners: use Kaniko (pattern below). Docker daemon, `docker compose`, private network access, special hardware, GPU, long jobs, and cache servers require `self-hosted`/organization runners (`runs-on: [self-hosted, linux, x64]`, or `img-ubuntu-latest` to run the job inside a container).
- Runner registration and management use `act_runner` — see `references/runners.md` before walking a user through setup.

Cache caveat: `actions/cache@v3` needs the runner-side cache service (`cache.enabled` in act_runner config). The docs' cloud-runner table says caching is unsupported on `ubuntu-latest`, yet a manual shows `actions/cache` on `ubuntu-latest` — treat cloud caching as unreliable, verify on first use, and prefer self-hosted runners when cache hit rate matters. Cache is an optimization only; use artifacts for required cross-job state.

# Secrets and variables rules

- Never hardcode tokens, passwords, SSH keys, kubeconfigs, registry credentials, or API keys.
- Use `secrets.*` for confidential values and `vars.*` only for non-secret configuration. GitVerse masks secrets in logs; variables are not masked.
- Never echo secrets. Avoid commands that print auth files, kubeconfigs, Docker configs, or cloud CLI profiles.
- List all required secrets and vars in the final response after creating/modifying workflows.
- Naming rules: Latin letters, digits, underscores; must start with a letter or underscore; unique within scope; case-insensitive; reserved prefixes `GITHUB_`, `GITLAB_`, `GITEA_`, `GITVERSE_` are forbidden.
- Repository-level values take precedence over organization-level values when names conflict.
- Reusable workflow calls can pass `secrets: inherit` to forward all caller secrets.
- Organization runners get access to all repositories of the organization (including private ones, within one owner) — factor this into secret exposure decisions.

# Artifacts and cache rules

- Upload artifacts with `actions/upload-artifact@v4`; download with `actions/download-artifact@v4`.
- Cross-job artifact use requires `needs` so download happens after upload.
- Artifacts are for build outputs, reports, release bundles, and deploy inputs. Do not upload entire build directories unless necessary.
- Artifact limits: 500 MB total per account across all repositories, 30-day retention. Use `retention-days` when shorter retention is enough. Large artifact downloads through the web UI cannot resume — use the public API link for big files.

# Docker and Kaniko rules

- On `ubuntu-latest`, prefer Kaniko over `docker build` because cloud runners do not expose `docker.sock`.
- Use `docker build`, `docker push`, `docker compose`, and image scanning against local Docker only on `self-hosted` unless the repository validates a supported alternative.
- Always check `Dockerfile` path, build context, image tag, registry URL, and credentials.
- Keep registry username/password/token in `secrets.*`; registry host or image namespace may be `vars.*` if non-confidential.
- Kaniko cloud pattern:

```yaml
jobs:
  image:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - name: Prepare Kaniko credentials
        shell: bash
        run: |
          mkdir -p "${{ gitverse.workspace }}/.docker"
          AUTH="$(echo -n "${{ secrets.REGISTRY_USER }}:${{ secrets.REGISTRY_PASSWORD }}" | base64 -w0)"
          cat > "${{ gitverse.workspace }}/.docker/config.json" <<EOF
          {"auths":{"${{ vars.REGISTRY_URL }}":{"auth":"${AUTH}"}}}
          EOF
          chmod 600 "${{ gitverse.workspace }}/.docker/config.json"
      - name: Build and push image
        uses: docker://gcr.io/kaniko-project/executor:v1.24.0
        env:
          DOCKER_CONFIG: ${{ gitverse.workspace }}/.docker
        with:
          args: >-
            --context=dir://${{ gitverse.workspace }}
            --dockerfile=Dockerfile
            --destination=${{ vars.REGISTRY_URL }}/myapp:${{ gitverse.sha }}
            --verbosity=info
```

# Common workflow patterns

Minimal hello:

```yaml
name: Hello GitVerse
on:
  workflow_dispatch:
jobs:
  hello:
    runs-on: ubuntu-latest
    steps:
      - run: echo "Hello, GitVerse"
```

Build and test chain:

```yaml
name: Build and Test
on:
  push:
    branches: [master, main]
  pull_request:
    branches: [master, main]
  workflow_dispatch:
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm ci
      - run: npm run build --if-present
      - uses: actions/upload-artifact@v4
        with:
          name: app-build
          path: dist
          retention-days: 7
  test:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm ci
      - run: npm test
```

Language CI snippets:

```yaml
# Node.js
- uses: actions/setup-node@v4
  with: { node-version: '20' }
- run: npm ci
- run: npm test

# Python
- uses: actions/setup-python@v6
  with: { python-version: '3.12' }
- run: pip install -r requirements.txt
- run: pytest -v

# Java/Maven
- uses: actions/setup-java@v4
  with:
    distribution: temurin
    java-version: '21'
- run: mvn clean verify
```

Matrix testing:

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ['3.10', '3.11', '3.12']
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
        with:
          python-version: ${{ matrix.python-version }}
      - run: pytest -v
```

Reusable workflow (note: the calling job has no `runs-on` and no `steps`):

```yaml
# .gitverse/workflows/reusable-test.yaml
name: Reusable Test
on:
  workflow_call:
    inputs:
      command:
        description: Test command
        required: false
        default: npm test
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: ${{ inputs.command }}

# caller
jobs:
  call-tests:
    uses: ./.gitverse/workflows/reusable-test.yaml
    with:
      command: npm test
```

Manual deploy with inputs:

```yaml
on:
  workflow_dispatch:
    inputs:
      environment:
        type: choice
        options: [staging, production]
        default: staging
        description: Target environment
      version:
        required: true
        default: latest
        description: Version or image tag to deploy
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - run: ./scripts/deploy.sh "${{ inputs.environment }}" "${{ inputs.version }}"
```

Docker on self-hosted:

```yaml
jobs:
  docker:
    runs-on: self-hosted
    steps:
      - uses: actions/checkout@v5
      - run: docker build -t "${{ vars.REGISTRY_URL }}/myapp:${{ gitverse.sha }}" .
      - run: echo "${{ secrets.REGISTRY_PASSWORD }}" | docker login -u "${{ secrets.REGISTRY_USER }}" --password-stdin "${{ vars.REGISTRY_URL }}"
      - run: docker push "${{ vars.REGISTRY_URL }}/myapp:${{ gitverse.sha }}"
```

Build then deploy with `needs` and gate:

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm ci && npm run build
      - uses: actions/upload-artifact@v4
        with: { name: dist, path: dist }
  deploy:
    needs: build
    if: ${{ gitverse.ref_name == 'master' && gitverse.event_name == 'push' }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/download-artifact@v4
        with: { name: dist, path: dist }
      - run: ./scripts/deploy.sh dist
```

SSH deploy:

```yaml
jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: appleboy/ssh-action@v1
        with:
          host: ${{ secrets.VM_PUBLIC_IP }}
          username: ${{ secrets.VM_USERNAME }}
          password: ${{ secrets.VM_PASSWORD }}
          port: ${{ secrets.VM_PORT }}
          script: |
            cd /srv/myapp
            ./deploy.sh
```

Slack notification with job status:

```yaml
  notify:
    needs: build
    if: always()
    runs-on: ubuntu-latest
    steps:
      - uses: rtCamp/action-slack-notify@v2
        env:
          SLACK_WEBHOOK: ${{ secrets.SLACK_WEBHOOK }}
          SLACK_CHANNEL: ci-alerts
          SLACK_COLOR: ${{ job.status }}
          SLACK_MESSAGE: "Build job ${{ needs.build.result }}"
```

Release from a tag (GitVerse Release Action; needs a public API key secret with Repositories → write scope):

```yaml
on:
  push:
    tags: ['*']
jobs:
  release:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/create-release@v1
        with:
          api_key: ${{ secrets.GITVERSE_API_KEY }}
          title: Release v1.0.0
          body: |
            ## Changes
            - Added multi-file upload
          files: |
            dist/app.zip
          draft: false
          pre_release: false
```

Deploy patterns for Cloud.ru Container Apps and Kubernetes (kubectl), GitVerse Pages specifics, GitLab/Jenkins migration tables, package cleanup, and status badges: read `references/migration-deploy.md`.

# Debugging quick hits (from GitVerse FAQ)

- Job stuck "Pending" then "Cancelled": no runner matches the `runs-on` label — check label spelling, runner status (Idle/Building/Unavailable), and cloud minute limits.
- Workflow does not start at all: CI/CD toggle off in repo settings, the repo is a mirror, or a `workflow_dispatch` file is not on the default branch.
- 401 when pulling a Docker image on a runner: check that both `DOCKER_USERNAME` and `DOCKER_PASSWORD` are set (and correct) at the right scope.
- `deploy-pages` fails: Pages source in repo settings must be set to "Workflow".

# Validation checklist

Before finalizing a workflow, verify:

- YAML parses (run a safe_load check via Bash, not just by eye).
- File is under `.gitverse/workflows/`; CI/CD is enabled for the repo; repo is not a mirror.
- Triggers match requested behavior and use only supported trigger types/activity types.
- Every normal job has `runs-on`; reusable-workflow caller jobs have no `runs-on`.
- `actions/checkout` exists before repository-dependent commands.
- `needs` preserves required ordering.
- Artifacts are uploaded/downloaded explicitly; sizes fit the 500 MB / 30-day limits.
- Secrets and vars are identified for the final response; no reserved prefixes.
- Docker usage is compatible with the runner choice; `ubuntu-latest` Docker builds use Kaniko.
- `ubuntu-latest` jobs fit the 30-minute hard cap (default 15); cloud minute budget considered.
- Referenced files/scripts/manifests/package files exist.
- No hardcoded tokens, passwords, kubeconfigs, or SSH keys.
- Matrix sizes ≤ 256 combinations; `max-parallel` used if runner load must be bounded.
- Manual inputs have descriptions/defaults where useful.
- Any uncertain GitVerse context fields or features are marked as assumptions.
- If the workflow was pushed and GitVerse MCP tools are available, confirm the run actually started with `mcp__gitverse__actions_list` instead of assuming success.

# Output contract

When creating or modifying workflows, produce:

- Created/changed `.gitverse/workflows/*.yaml` files.
- Short summary of workflow behavior.
- Required GitVerse secrets.
- Required GitVerse variables.
- Required runner labels.
- Assumptions.
- Validation performed.
- Unresolved platform questions or manual setup, if any.

---

Sources: GitVerse CI/CD documentation (verified November 2026) —
[workflow syntax](https://gitverse.ru/docs/cicd/docs/workflow),
[triggers](https://gitverse.ru/docs/cicd/docs/triggers),
[context](https://gitverse.ru/docs/cicd/docs/context),
[runners](https://gitverse.ru/docs/cicd/docs/runners) (cloud-hosted, self-hosted, organization),
[secrets and variables](https://gitverse.ru/docs/cicd/docs/secrets-and-variables),
[limits](https://gitverse.ru/docs/cicd/docs/limits),
[manuals](https://gitverse.ru/docs/cicd/manuals) (artifacts, caching, matrix, releases, deployment, migration guides, status badge),
[FAQ](https://gitverse.ru/docs/cicd/faq),
[GitVerse Pages via workflow](https://gitverse.ru/docs/pages/docs/from-workflow),
and the [starter-workflows](https://gitverse.ru/actions/starter-workflows) repository.
Adapted from the [gitverse/skills](https://gitverse.ru/gitverse/skills) marketplace catalog (`gitverse-cicd-workflows`).
