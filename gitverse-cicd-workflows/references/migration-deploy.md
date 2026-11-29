# Migration, deploy, Pages, releases, packages, badges, notifications

Reference for porting CI from other systems and for GitVerse-specific
delivery features. Docs: https://gitverse.ru/docs/cicd/manuals
(migration-guides, deployment, release-action, delete-old-packages-action,
notifications, status-badge) and https://gitverse.ru/docs/pages.

## Migration from GitHub Actions

Syntax is largely GitHub Actions compatible (most Marketplace actions work).
Differences to apply when porting:

1. Move files `.github/workflows/*.yml` → `.gitverse/workflows/*.yaml`
   (both dirs are processed; repo settings define priority — start with
   `.gitverse/workflows/`).
2. Replace unsupported triggers (`issues`, `issue_comment`, `watch`,
   `workflow_run`, `repository_dispatch`, `page_build`, …) with supported
   ones (see triggers-syntax.md). Restrict `pull_request` `types:` to
   `opened/edited/closed/reopened/synchronize`.
3. Runner labels: `ubuntu-latest` exists; macOS/Windows cloud runners do not
   — use self-hosted labels instead.
4. Replace `github.*` contexts with `gitverse.*`; step outputs use
   `$GITVERSE_OUTPUT`; GitHub-specific actions (`actions/github-script`,
   those needing `GITHUB_TOKEN` semantics) need adaptation — for GitVerse API
   use a personal/public API token from secrets.
5. Docker builds on cloud runners: switch `docker build` to Kaniko.
6. Enabling: repo Settings → Repository → CI/CD toggle must be on; mirror
   repos have no CI/CD.

## Migration from GitLab CI (`.gitlab-ci.yml`)

| GitLab | GitVerse |
|---|---|
| `.gitlab-ci.yml` | `.gitverse/workflows/*.yaml` |
| Pipeline / Job | Workflow / Job |
| `stages` ordering | `needs` dependencies (no implicit stages) |
| `script` / `before_script` / `after_script` | `steps[*].run` / prep steps / final step with `if: ${{ always() }}` |
| `rules`, `only`, `except` | `on` triggers + `if` conditions |
| `rules:changes` | `on.push.paths` (filters whole workflow, not one job — split workflows if jobs need different paths) |
| `tags` | `runs-on` |
| `image` | `container.image` |
| `variables` | `env` (inline), `vars` (repo/org settings), `secrets` |
| `cache` | `actions/cache` (reliable on self-hosted; cloud unsupported per runner table) |
| `artifacts` | `actions/upload-artifact@v4` |
| artifact `dependencies` | `needs` + `actions/download-artifact@v4` |
| `when: manual` | `workflow_dispatch` (runs the whole workflow, not one job) |
| `allow_failure` | `continue-on-error: true` |
| `include` / `extends` | reusable workflows (`workflow_call`) and custom actions |
| `services:` (sidecar containers) | no direct equivalent — verify target environment, often needs self-hosted runner |
| File-type variables | store file content Base64 in a secret, decode in a step |
| `CI_COMMIT_SHA` / `CI_COMMIT_REF_NAME` / `CI_PROJECT_PATH` / `CI_PIPELINE_SOURCE` | `${{ gitverse.sha }}` / `${{ gitverse.ref_name }}` / `${{ gitverse.repository }}` / `${{ gitverse.event_name }}` |
| GitLab Runner | cannot be reused — register GitVerse act_runner |

Notes: complex `rules` chains (ordered first-match with `when`, `changes`,
`exists`) cannot be auto-converted — re-derive logic. Replace migrated tokens;
check `protected`/`masked` variable semantics do not carry over.

## Migration from Jenkins (Jenkinsfile)

| Jenkins | GitVerse |
|---|---|
| `Jenkinsfile` (Groovy) | `.gitverse/workflows/*.yml` |
| `agent` / `agent { docker … }` | `runs-on` / `container` |
| `stages` / `steps` | `jobs` or step groups / `steps[*]` |
| `sh`, `bat` | `steps[*].run` |
| `post` | steps with `if: always()/success()/failure()` |
| `environment` / `credentials` | `env` / `secrets` |
| `parameters` | `on.workflow_dispatch.inputs` |
| `triggers { cron('H/15 * * * 1-5') }` | `on.schedule` `- cron: '*/15 * * * 1-5'` (no `H` hash — explicit minutes; min interval 15/5 min) |
| `when` | `jobs.<id>.if` / `steps[*].if` |
| `options { timeout() }` | `timeout-minutes` |
| `parallel` | independent jobs |
| `matrix` / `axes` | `strategy.matrix` |
| `input` (pause for approval) | only `workflow_dispatch` pre-run parameters, no mid-pipeline approval |
| shared libraries / plugins | reusable workflows / actions / shell scripts |
| `archiveArtifacts`, `stash`/`unstash` | upload/download-artifact |

Jenkins stages share a workspace; GitVerse jobs are isolated — pass files via
artifacts.

## Deploy: Cloud.ru Container Apps

Two-job pattern: Kaniko build+push, then deploy with the GitVerse action.
Secrets: `CLOUD_RU_REGISTRY`, `CLOUD_RU_USERNAME`, `CLOUD_RU_PASSWORD`,
`CLOUD_RU_PROJECT_ID`. App must listen on a platform-allowed port (e.g.
8080/8443).

```yaml
on:
  workflow_dispatch:
jobs:
  build-push-image:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - name: Write registry login for Kaniko
        shell: bash
        run: |
          DOCKER_DIR="${{ gitverse.workspace }}/.docker"
          mkdir -p "$DOCKER_DIR"
          AUTH=$(printf '%s:%s' "${{ secrets.CLOUD_RU_USERNAME }}" "${{ secrets.CLOUD_RU_PASSWORD }}" | base64 -w0)
          printf '{"auths":{"%s":{"auth":"%s"}}}\n' "${{ secrets.CLOUD_RU_REGISTRY }}" "$AUTH" > "$DOCKER_DIR/config.json"
          chmod 600 "$DOCKER_DIR/config.json"
      - name: Build and push via Kaniko
        uses: docker://gcr.io/kaniko-project/executor:v1.24.0
        env:
          DOCKER_CONFIG: ${{ gitverse.workspace }}/.docker
        with:
          args: >-
            --context=dir://${{ gitverse.workspace }}/distribution
            --dockerfile=container-app.Dockerfile
            --destination=${{ secrets.CLOUD_RU_REGISTRY }}/gitverse_hello:container_app
            --verbosity=info
  up-container-app:
    needs: build-push-image
    runs-on: ubuntu-latest
    steps:
      - uses: actions/evo-container-app-action@v1
        with:
          client_id: ${{ secrets.CLOUD_RU_USERNAME }}
          client_secret: ${{ secrets.CLOUD_RU_PASSWORD }}
          registry_uri: ${{ secrets.CLOUD_RU_REGISTRY }}
          image_name: gitverse_hello
          tag_name: container_app
          project_id: ${{ secrets.CLOUD_RU_PROJECT_ID }}
          name: container-app-gitverse-hello
          port: 8080
```

(Docs mention both `@v1` and `@v5` for this action — prefer the newest tag
that works and pin it.)

## Deploy: Kubernetes via kubectl

Secrets: `KUBE_CONFIG` (contents of `~/.kube/config`, apply/delete rights),
`KUBE_INGRESS_IP`. Install kubectl in a step (no preinstalled kubectl
guaranteed), write kubeconfig with mode 600.

```yaml
on:
  workflow_dispatch:
jobs:
  deploy-k8s-kubectl:
    runs-on: ubuntu-latest   # docs example shows "ubuntu-cloud-runner" — a doc typo; canonical label is ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - name: Install kubectl
        run: bash ./distribution/dependencies/install_k8s_dependencies.sh
      - name: Store the cluster credentials
        shell: bash
        run: |
          umask 077
          mkdir -p ~/.kube
          printf '%s' "${{ secrets.KUBE_CONFIG }}" > ~/.kube/config
      - run: kubectl get nodes && kubectl get ns
      - name: Apply manifests
        run: |
          kubectl apply -f ./distribution/k8s-manifests/deployment.yaml --force
          kubectl apply -f ./distribution/k8s-manifests/ingress.yaml --force
      - name: Smoke test
        run: |
          sleep 15
          curl -f http://${{ secrets.KUBE_INGRESS_IP }} || exit 1
      - name: Cleanup
        if: always()
        run: kubectl delete -f ./distribution/k8s-manifests/deployment.yaml --grace-period=5 || true
```

More deploy examples (SSH to VMs, other clouds):
https://gitverse.ru/actions/starter-workflows — official starter workflows
repo (`deploy_workflows` folder), plus template gallery in repo CI/CD tab →
"New workflow".

## GitVerse Pages from a workflow

Requirements (else `deploy-pages` errors):

1. Repo Settings → Pages: enable and set Source = **Workflow**.
2. Build static site; artifact **must contain `index.html`**.
3. `actions/upload-pages-artifact` defaults to the `_site` directory — pass
   `path:` (e.g. `dist`) when different.
4. Publish with `actions/deploy-pages`; result URL in
   `steps.<id>.outputs.page_url`.

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - name: Install site dependencies
        run: npm ci
      - name: Build the static site
        run: npm run build
      - uses: actions/upload-pages-artifact
        with:
          path: dist
  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - id: publish
        uses: actions/deploy-pages
        with:
          artifact_name: gitverse-pages
      - run: echo "Published at ${{ steps.publish.outputs.page_url }}"
```

Site updates only from workflow runs once Source = Workflow. Templates
(Simple HTML, Jekyll) are offered in settings and in the starter-workflows
repo (`pages` folder).

## Releases (GitVerse Release Action)

`actions/create-release@v1` creates/updates a release by tag and uploads
files. Auth: **public API key** (not a GitHub-style token) stored as secret
`GITVERSE_API_KEY`, scope Repositories → Write. Required inputs: `api_key`,
`title`, `body`, `files` (newline-separated); optional: `draft`,
`pre_release`. Trigger typically `on.push.tags: ['*']`. Same-named artifacts
are replaced; file size limited by platform policy.

## Package cleanup

`actions/delete-old-packages@v1` (fork of smartsquaregmbh/delete-old-packages).
Scans the **last 100 versions** — older versions are never matched. Inputs:
`names` (required), `type` (required; `container`, `maven`, `npm`, `pypi`,
`helm`, `generic`, `nuget`, `go`, `rpm`, `debian`), `user` XOR `organization`,
`semver-pattern` XOR `version-pattern` (regex, escape it: `"^\\d+\\.\\d+-rc\\d+$"`),
`keep` (default 2), `token` (GitVerse token secret, e.g. `GV_ACCESS_TOKEN`,
when required for the package type), `dry-run: true` to log without deleting.
Rate-limited by the public API.

```yaml
- uses: actions/delete-old-packages@v1
  with:
    organization: my-organization
    type: npm
    keep: 5
    names: |
      package
```

## Run-result link

`actions/upload-link@v1` pins a URL to the workflow run screen:

```yaml
- uses: https://gitverse.ru/actions/upload-link@v1
  with:
    public_api_route: public/api
    insecure: true
    link: 'https://gitverse.ru'
    name: 'GitVerse Platform'
    description: 'Platform link'
```

## Status badges

Badge image:
`https://gitverse.ru/api/repos/OWNER/REPO/actions/workflows/WORKFLOW-FILE/badge.svg`
with optional `?branch=`, `?event=`, `?lang=ru|en` (combinable via `&`).
Wrap in a link to the CI/CD page:

```markdown
[![Tests](https://gitverse.ru/api/repos/OWNER/docs/actions/workflows/test.yml/badge.svg?branch=main&event=push)](https://gitverse.ru/OWNER/docs/cicd?workflow=test.yml&workflowName=Tests)
```

Default: last run on the default branch, else last run on any branch; unknown
branch shows "no status". UI generator: CI/CD tab → workflow → ⋯ → "Create
status badge". Private-repo badges require auth — don't embed them externally.
`WORKFLOW-FILE` is the file name (e.g. `main.yml`), not the `name:` field.

## Notifications

Slack via rtCamp action (webhook secret `SLACK_WEBHOOK`):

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
          SLACK_TITLE: "CI/CD Notification"
```

Telegram/email: same shape — a final `if: always()` job calling the bot HTTP
API or an email action from a webhook secret.

## Language-specific notes

- Maven packages: GitVerse registry URL
  `https://gitverse.ru/api/packages/<owner>/maven/` (also for
  `distributionManagement` in pom.xml). Cloud runner may not preinstall
  Maven: `apt-get update && apt-get -y install maven` in a step, or use a
  container image / self-hosted runner.
- Android → RuStore: first version uploaded manually in RuStore Console; CI
  needs RuStore API private key + key ID (secrets `PRIVATE_KEY`, `KEY_ID`);
  reference template repo `evangelism/rustore` on GitVerse; app must listen
  on RuStore-allowed ports; permission changes must be mirrored in the
  console.
- Composite action from another repo: `uses: <username>/<repo>@<tag>` where
  the repo root contains `actions.yaml` with `runs.using: composite`.

## Known doc inconsistencies (do not copy blindly)

- Runner table says cloud caching unsupported; caching manual shows
  `actions/cache` on `ubuntu-latest`.
- k8s deploy example uses `runs-on: ubuntu-cloud-runner` (canonical:
  `ubuntu-latest`).
- `evo-container-app-action` referenced as both `@v1` and `@v5`.
- `toJSON` vs `toJson` both appear; GitHub-style `toJSON` is the safe bet.
