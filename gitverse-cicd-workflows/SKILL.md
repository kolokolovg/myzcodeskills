---
name: gitverse-cicd-workflows
description: "GitVerse CI/CD pipelines — the YAML files under .gitverse/workflows/: writing a new workflow, reviewing or fixing one, migrating from GitHub Actions, GitLab CI or Jenkins, and diagnosing a failed or stuck run. Covers triggers, jobs and steps, expressions and contexts, runners (cloud ubuntu-latest, self-hosted and organization act_runner), artifacts, cache, secrets and variables, matrix builds, reusable workflows and composite actions, image builds with Kaniko, platform limits, deploy, Pages, releases and packages. Use when the user mentions: GitVerse CI/CD, GitVerse workflow, .gitverse/workflows, setting up CI in GitVerse, a pipeline in GitVerse, a failed or pending job on GitVerse, moving GitHub Actions, GitLab CI or Jenkins to GitVerse, act_runner or GitVerse runners, secrets in CI, Kaniko, GitVerse Pages, a release from a workflow, status badge."
---

# GitVerse CI/CD workflows

GitVerse CI/CD runs YAML files kept in `.gitverse/workflows/` of a repository.
The format follows GitHub Actions closely, so a workflow brought over from
GitHub usually runs after small edits. The two platforms are still not the
same: the directory, the name of the main context, the runners, several
triggers and every limit differ. This skill exists to apply those differences
instead of assuming GitHub behaviour.

Everything here comes from the official documentation at
<https://gitverse.ru/docs/cicd>, read on 2026-11-29. Where its pages contradict
each other, the text says so rather than picking a side silently.

## How to work in ZCode

- Look at the repository before writing anything: the build system, the test
  and build scripts, the Docker and deploy files, the workflows that already
  exist, the `secrets.*` and `vars.*` names they reference.
- Confirm the host with `git remote -v`. The rules below hold for repositories
  hosted on GitVerse; `owner/repo` from the remote is what the API-oriented
  tools expect.
- Check that the file parses before handing it over:

  ```bash
  python3 -c "import sys, yaml; yaml.safe_load(open(sys.argv[1]))" .gitverse/workflows/<name>.yaml
  ```

- When `mcp__gitverse__*` tools are connected, read the platform instead of
  guessing:
  - `mcp__gitverse__actions_list`, `mcp__gitverse__actions_get` — did the
    pushed workflow start, and how are its jobs doing;
  - `mcp__gitverse__get_job_logs`, `mcp__gitverse__get_job_failure_context` —
    why a job failed;
  - `mcp__gitverse__get_workflow_dispatch_inputs`,
    `mcp__gitverse__trigger_workflow_dispatch` — start a manual workflow to
    try it out;
  - `mcp__gitverse__get_repository_tree`,
    `mcp__gitverse__get_repository_content` — the remote state when the local
    checkout is behind or the file lives only on the server.
- Pushing a commit that adds or changes a workflow, and starting a manual run,
  act on the outside world: do either only when the user asked for it. Never
  add deploy, publish or cleanup steps on your own initiative.

## What has to be true before a workflow runs

- CI/CD is switched on for the repository: Settings → Repository → the CI/CD
  toggle. The same form asks which directory wins when both exist.
- The runner picks up `.yaml` files from `.gitverse/workflows/` and also from
  `.github/workflows/`. A new GitVerse workflow goes into
  `.gitverse/workflows/` unless the user wants otherwise.
- A repository imported as a mirror has no CI/CD at all — no workflows, no
  runners. Say so instead of debugging one.
- The Run button of a manual (`workflow_dispatch`) workflow appears only when
  the file is on the main branch.
- Every job starts in a fresh environment: check the repository out with
  `actions/checkout` before a step reads its files.

## Shape of a workflow

```yaml
name: Catalog service CI            # shown in the CI/CD tab, used to filter runs
run-name: Verify ${{ gitverse.ref_name }} by @${{ gitverse.actor }}
on:
  push:
    branches: [main]
  pull_request:
    branches: [main]
jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    env:                             # for this job; a step may add its own
      MAVEN_OPTS: -Dmaven.repo.local=.m2
    steps:
      - uses: actions/checkout@v4
      - name: Verify
        run: mvn -B verify
```

| Level | Keys the documentation describes |
|---|---|
| file | `name`, `run-name`, `on`, `env`, `jobs` |
| job | `name`, `needs`, `if`, `runs-on`, `environment`, `outputs`, `env`, `defaults.run` (`shell`, `working-directory`), `steps`, `timeout-minutes`, `strategy` (`matrix` with `include` and `exclude`, `fail-fast`, `max-parallel`), `continue-on-error`, `container` (`image`, `credentials`, `env`, `ports`, `volumes`, `options`), `uses`, `with`, `secrets` |
| step | `id`, `if`, `name`, `uses`, `run`, `working-directory`, `with` (`args`, `entrypoint`), `env`, `continue-on-error`, `timeout-minutes` |

- A job runs on one runner; jobs run in parallel unless `needs` orders them.
  `if: ${{ always() }}` lets a dependent job run even after a failed
  prerequisite.
- A step is either `uses` (an action) or `run` (shell commands; `|` for several
  lines).
- `timeout-minutes` takes whole minutes only.
- Pin actions to a major version. Versions the documentation itself uses:
  `actions/checkout@v4` (most examples; `v5` in newer ones),
  `actions/setup-node@v4`, `actions/setup-python@v4` and `v6`,
  `actions/upload-artifact@v4`, `actions/download-artifact@v4`,
  `actions/cache@v3`, `docker/login-action@v3`. A commit SHA is the most
  reproducible reference and is what the docs show for releases.

## Triggers

`on:` accepts one event, a list, or a mapping with filters.

| Status | Events |
|---|---|
| supported | `create`, `delete`, `fork`, `push`, `release`, `schedule`, `workflow_call`, `workflow_dispatch` |
| partly supported | `pull_request` — `opened`, `edited`, `closed`, `reopened`, `synchronize`; `pull_request_target` — the same plus `review_requested`, `review_request_removed`; `pull_request_review`, `pull_request_review_comment` — `reviewed` only |
| not supported | `check_run`, `check_suite`, `commit_comment`, `content_reference`, `gollum`, `issue_comment`, `issues`, `label`, `milestone`, `org_block`, `organization`, `page_build`, `project`, `project_card`, `project_column`, `public`, `registry_package`, `repository_dispatch`, `repository_import`, `status`, `watch`, `workflow_run` |

A GitHub workflow that relies on an unsupported event — `issues`, `issue_comment`,
`workflow_run`, `repository_dispatch`, `registry_package` are the usual ones —
needs another start mechanism on GitVerse; say so when migrating.

- `types:` narrows an event, for example `release: types: [published, edited]`.
  Without it every supported type fires.
- `push` filters: `branches` / `branches-ignore`, `tags` / `tags-ignore`,
  `paths` / `paths-ignore`. Patterns may be globs and regular expressions
  (`v[0-9]+.[0-9]+.[0-9]+`), and a `!` entry excludes.
- `pull_request` and `pull_request_target` filter by `branches`,
  `branches-ignore`, `paths`, `paths-ignore`.
- `schedule:` takes POSIX cron entries. Runs are spaced at least 15 minutes
  apart on cloud runners and 5 minutes on self-hosted and organization ones.
- `workflow_dispatch:` inputs carry `description`, `required`, `default` and a
  `type`: a string by default, `boolean`, `number`, or `choice` with `options`.
- `workflow_call:` declares `inputs` (same fields), `outputs`
  (`value: ${{ jobs.<job>.outputs.<name> }}`) and `secrets` (with `required`).

## Expressions, contexts, outputs

- Expressions go in `${{ }}` inside `if:`, `run:`, `env:` and values.
- The platform context is `gitverse` (`gitverse.event_name`, `gitverse.actor`,
  `gitverse.ref`, `gitverse.ref_name`, `gitverse.sha`, `gitverse.repository`,
  `gitverse.workspace`, `gitverse.head_ref`, `gitverse.event.*`). `github` is
  kept as an alias for compatibility; write `gitverse` in new files.
- Other contexts: `env`, `job`, `jobs`, `runner` (`runner.os`), `secrets`,
  `vars`, `matrix`, `strategy`, `steps`, `inputs`.
- Functions the documentation shows: `startsWith`, `hashFiles`, `toJSON`,
  `always()`, `failure()`, `!`, `&&`, `||`. Anything else is unverified — check
  it on the platform before relying on it.
- A step publishes outputs by writing `name=value` lines to `$GITVERSE_OUTPUT`
  and gets an `id`; later steps and jobs read `${{ steps.<id>.outputs.<name> }}`
  and `${{ needs.<job>.outputs.<name> }}` through the job's `outputs:` map.

## Runners

`runs-on:` is matched against runner labels; with several labels the runner must
carry all of them.

| Runner | Label | Facts |
|---|---|---|
| cloud | `ubuntu-latest` | an isolated container on Ubuntu 24.04, removed after the job; no `docker.sock`; no private network; nothing kept between jobs |
| self-hosted, host mode | `self-hosted`, `linux`, `windows`, `macos`, `x64`, `arm64` (suffix `:host` in the label list) | the job runs on the machine that runs the runner |
| self-hosted, container mode | `img-ubuntu-latest`, `img-ubuntu-22.04`, `img-ubuntu-20.04` | the job runs in a container built from the image the label names |
| organization | registered at the organization level | the same runner program, shared by the repositories of one organization |

- Start with `ubuntu-latest`. Move to a self-hosted or organization runner when
  the job needs the Docker daemon or Compose, a private network, special
  hardware, more than 30 minutes, or your own resource limits.
- The self-hosted program is `act_runner`: `./act_runner register`
  (`--no-interactive --instance https://gitverse.ru --token … --name … --labels …`),
  then `./act_runner daemon --config config.yaml`;
  `./act_runner generate-config > config.yaml` writes a commented config.
  `runner.capacity` sets how many jobs it runs at once, `runner.timeout` the job
  time limit, `cache.enabled` turns `actions/cache` on.
- The old instance address `https://gitverse.ru/sc` is being retired during
  2026; a runner registered with it has to be registered again.
- A self-hosted runner executes workflow code on your machines. Never point one
  at sensitive resources and let untrusted workflows or fork changes use it.

Details, Docker image of the runner, systemd unit, config fields, label syntax,
organization access rules and the diagnosis playbook: `references/runners.md`.

## Files between jobs: artifacts and cache

- Jobs do not share a file system. Pass results with
  `actions/upload-artifact@v4` in the producer and
  `actions/download-artifact@v4` in the consumer, and connect them with
  `needs:`. A downloaded artifact lands under the path it was uploaded from.
- Artifacts live 30 days by default (`retention-days:` changes that) and all
  repositories together get 500 MB. Upload what a later job or a person needs,
  not the whole build directory.
- `actions/cache` restores dependencies between runs. Put a hash of the lock
  file in `key` (`hashFiles('**/package-lock.json')`) and a prefix in
  `restore-keys` so a changed lock file falls back to the previous entry.
- The documentation disagrees on cache in the cloud: the cloud runner page
  lists caching as unsupported, while the caching manual demonstrates it on
  `ubuntu-latest`. Keep the install step correct on a cache miss.

## Secrets and variables

- A secret (`secrets.NAME`) is a value that must not be seen — tokens,
  passwords, keys. A variable (`vars.NAME`) is plain configuration. Secrets are
  masked in logs, variables are not: never keep a secret in `vars`.
- Both are created under Settings → "Secrets and variables", at the repository
  or the organization level. When a name exists at both, the repository wins.
- Names: Latin letters, digits and `_`, starting with a letter or `_`, unique in
  their scope, case-insensitive, without the `GITHUB_`, `GITLAB_`, `GITEA_` and
  `GITVERSE_` prefixes.
- A reusable workflow receives secrets explicitly
  (`secrets: { token: ${{ secrets.X }} }`) or all at once (`secrets: inherit`).
- A personal access token comes from the profile settings, tab "Управление
  токенами", and is shown once: store it as a secret right away.

## Building images

- Cloud runners have no Docker daemon: `docker build`, `docker compose` and
  Docker-based actions that need one do not work there.
- To build and push an image from `ubuntu-latest`, use Kaniko, which builds
  without a daemon:

  ```yaml
  - name: Build and push
    uses: docker://gcr.io/kaniko-project/executor:v1.24.0
    env:
      DOCKER_CONFIG: ${{ gitverse.workspace }}/.docker
    with:
      args: >-
        --context=dir://${{ gitverse.workspace }}
        --dockerfile=Dockerfile
        --destination=registry.example.com/acme/catalog:${{ gitverse.ref_name }}
  ```

  Registry credentials go in `DOCKER_CONFIG` first (a `docker/login-action@v3`
  step with `registry`, `username`, `password` from secrets is what the docs
  show).
- Docker daemon, Compose, multi-stage builds that need it: a self-hosted or
  organization runner.
- Actions of your own for cloud runners should be composite
  (`runs: using: composite`): they run directly in the runner. A Docker-based
  action is built once and then reused from cache even after its Dockerfile
  changes; only a self-hosted runner can be told to rebuild
  (`container.force_rebuild: true`, at the cost of build time).
- A 401 while the runner pulls an image usually means `DOCKER_USERNAME` and
  `DOCKER_PASSWORD` are not both set, or are set at a different level than the
  workflow runs at.

## Reuse: workflows and actions

- A reusable workflow has `on: workflow_call:` with its inputs, outputs and
  secrets. The caller has a job with `uses:` instead of `steps:`:

  ```yaml
  jobs:
    verify:
      uses: ./.gitverse/workflows/verify.yaml
      with:
        java: "21"
      secrets: inherit
  ```

  `uses:` also takes `owner/repo/.gitverse/workflows/<file>@<ref>`; private
  repositories of one organization can be called this way too.
- A local action is referenced by path, `uses: ./.gitverse/actions/<name>`.
  A repository that is itself an action keeps a file named `actions.yaml` in
  its root and is referenced as `owner/repo@tag`.

## Matrix

```yaml
strategy:
  fail-fast: false
  max-parallel: 2
  matrix:
    os: [ubuntu-latest, self-hosted]
    java: ["17", "21"]
    include:
      - os: ubuntu-latest
        java: "24-ea"
        experimental: true
    exclude:
      - os: self-hosted
        java: "21"
```

- Every combination of the matrix keys becomes its own job; `${{ matrix.<key> }}`
  reads the values. `include` adds or extends combinations, `exclude` removes.
- One workflow can generate at most 256 jobs this way, and GitVerse currently
  runs at most 2 jobs of a matrix at the same time.
- `fail-fast: false` keeps the remaining combinations running after one fails;
  `continue-on-error: ${{ matrix.experimental }}` marks an entry as allowed to
  fail.

## Limits at a glance

| What | Limit |
|---|---|
| build minutes per month, per user or organization | private repositories 500, public 1000 |
| the same for a verified organization | private 1000, public 2000 |
| one cloud job | 30 minutes at most (the syntax page names 15 minutes as the default `timeout-minutes`) |
| one self-hosted job | 3 hours by default |
| artifacts | 500 MB in total, kept 30 days |
| matrix | 256 jobs per workflow |
| scheduled runs | every 15 minutes in the cloud, every 5 on own runners |

Usage is shown under Settings → Limits → "Облачные раннеры". Split a pipeline
into workflows linked by artifacts, or move it to a self-hosted runner, when it
does not fit.

## When a run misbehaves

- Nothing starts: is CI/CD switched on, is the file in a scanned directory, is
  the event a supported one, is the file on the main branch for a manual run?
- A job waits and is then cancelled: no runner matched. Compare `runs-on` with
  the labels under Settings → Runners, check that the runner is online and has
  free `capacity`, and check the cloud minutes left.
- A manual run has no button: the file is missing from the main branch.
- A step that needs the repository fails: `actions/checkout` is missing or runs
  after it.
- A `docker` command fails on `ubuntu-latest`: there is no daemon; switch to
  Kaniko or to an own runner.
- An action behaves differently than on GitHub: it may use an unsupported
  context or event; log `${{ toJSON(gitverse) }}` in a step to see what the
  platform passes.
- The code editor on GitVerse highlights YAML and structure errors while you
  edit; the CI/CD tab lists runs with filters by event, branch and user; a run
  that has not finished can be cancelled, a finished one deleted.

## Before handing the file over

- The file parses, job ids are stable identifiers (not display names), every
  job has `runs-on`, and `needs` expresses the real order.
- The commands come from the repository — `pom.xml` scripts, `Makefile`
  targets, `package.json` scripts — not invented.
- No deploy, publish or cleanup step unless the user asked for it or the
  repository already had one.
- Every `secrets.*` and `vars.*` the file reads is listed for the user to
  create, with the level it has to be at.
- Anything assumed rather than read in the documentation is named as such,
  with how to check it on the platform.
- When a manual verification is wanted, say which workflow to run and what to
  look at; trigger it yourself only when asked.

## Reference files — read on demand

- `references/triggers-syntax.md` — the full trigger table, every workflow, job
  and step key, `workflow_dispatch` inputs, `workflow_call`, contexts and
  matrix details, and a pattern for logging events.
- `references/runners.md` — runner types, what a cloud runner has and lacks,
  `act_runner` registration and start, labels, `config.yaml`, organization
  runners, monitoring, a diagnosis playbook and security notes.
- `references/migration-deploy.md` — moving from GitHub Actions, GitLab CI and
  Jenkins; deploy to Cloud.ru and Kubernetes; GitVerse Pages; releases and
  package cleanup; the run-result link; status badges; notifications; places
  where the documentation disagrees with itself.
