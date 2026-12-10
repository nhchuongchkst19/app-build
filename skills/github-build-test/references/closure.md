# Finish sessions and verify runner lifecycle

Download the required screenshots/reports before closing the socket; keep only the minimum needed evidence in a private local directory (for example, a task-specific directory created under `umask 077`). Do not duplicate all private source/binaries locally when the task only needs a few screenshots and a result summary. Only queue Loadly if publishing is authorized. Record the state file's `runId`, `repository` and session ID so every cleanup operation targets this task's sessions.

```bash
rc finish passed --reason 'Required automated checks passed' --state SESSION_FILE
# If abandoning unresolved failures, use finish failed instead.
gh run view RUN_ID --repo OWNER/BUILDER --json status,conclusion,jobs,url
```

`finish` stops worker processes/Metro, records worker `result.json`, and closes its socket/tunnel. The same job can still be running a requested device build/Loadly upload, evidence upload or post steps. An accepted finish response, worker result=passed, HTTP 530 from a closed tunnel, or downloadable artifacts alone does not establish that the GitHub runner/job ended.

## Check both run and job detail

```bash
gh api repos/OWNER/BUILDER/actions/runs/RUN_ID/jobs --jq '[.jobs[]|{id,name,status,conclusion,started_at,completed_at}]'
# If list/summary disagree, query the particular job directly.
gh api repos/OWNER/BUILDER/actions/jobs/JOB_ID --jq '{id,name,status,conclusion,started_at,completed_at}'
```

- Run and all jobs completed: report the real conclusion. A completed failed/cancelled job is stopped but is not a successful test/release.
- Job still in progress: inspect its current step. Wait for an authorized Loadly build/upload or normal evidence/post processing; do not cancel it just because the socket closed.
- Job completed with an actual completed_at while run summary still says queued/in_progress: distinguish the completed job from inconsistent workflow metadata, and report both accurately. Do not silently turn metadata disagreement into a claim that everything is closed.
- HTTP 409 from cancel/force-cancel ("completed" or "not in progress") is supporting evidence, not sufficient proof by itself when job state is missing or contradictory.

Allow normal cleanup time and recheck with modest backoff rather than polling aggressively. If completion remains unverified, state that uncertainty with the run/job links. Do not keep creating replacement sessions or invent a final green conclusion.

## End an unwanted task-owned job

The instruction to close this task's sessions authorizes cleanup of those sessions. Do not cancel unrelated runs or wipe other sessions. Privacy deletion after completion is authorized below; deleting a run or its artifacts is not a substitute for stopping a live runner and must not be used to conceal an unresolved lifecycle state.

If a task-owned session should end but normal finish is unavailable or the job is actually stuck:

```bash
gh run cancel RUN_ID --repo OWNER/BUILDER
```

Recheck job status after a reasonable grace period. If ordinary cancellation does not stop an active job, force cancellation is available:

```bash
gh api --method POST repos/OWNER/BUILDER/actions/runs/RUN_ID/force-cancel
```

After one normal/force-cancel attempt and fresh status checks, repeated 409s plus conflicting run metadata call for an accurate unresolved-status report, not an endless mutation loop. GitHub documents stuck/out-of-sync workflow runs; self-service cancellation may not clear their display state. Do not contact support or message others without user authorization.

References: https://docs.github.com/en/rest/actions/workflow-runs#force-cancel-a-workflow-run and https://docs.github.com/en/actions/how-tos/troubleshoot-workflows . Read current official guidance if service behavior differs.

Remove private temporary key files created for this task once they are no longer needed; preserve the user's existing persistent credential configuration.

## Required post-task GitHub data cleanup

The user explicitly requests cleanup/deletion after these build/test sessions to reduce data exposure. Apply this as standing authorization to the session runs created for the current task; do not request confirmation again for those exact runs. Respect a later explicit request to retain a particular report/run. This skill update itself does not authorize bulk deletion of historical runs from other tasks.

1. Record the exact builder repository, run IDs, source SHA/patches, job conclusions and any publishing URL before deleting records. Include task-owned failed/replaced session attempts. Identify them from saved session state and this task's dispatch records, not a broad repository-wide age/name filter.
2. Download only the evidence needed for the user and inspect/verify that copy. Preserve requested screenshots and reports privately; do not commit them or private source patches into a public repository. If a required copy fails, report that and recover it before irreversible deletion. When no retained evidence is needed, skip downloading unnecessary data.
3. Finish/cancel and verify the jobs as above. If Loadly was authorized, wait for its post-session build/upload and save the real result/installation URL first. Do not delete endpoint artifacts while the agent still needs the active session for recovery.
4. Prefer deleting the completed workflow **run**, which removes its GitHub logs and associated artifacts. This means the individual Actions execution, not `build.yml`, `expo-agent-session.yml`, an action implementation, repository or branch.

```bash
# Use only the exact completed run belonging to this task.
gh run delete RUN_ID --repo OWNER/BUILDER
# Non-interactive REST alternative to the same operation:
gh api --method DELETE repos/OWNER/BUILDER/actions/runs/RUN_ID
```

Choose one deletion method; do not treat both as required. A successful REST deletion returns HTTP 204. Afterwards, verify the run is absent; an authenticated GET returning 404 is expected after successful deletion. A failed DELETE, cancellation response or expired credential is not proof of deletion.

```bash
# Expected 404 after successful run deletion; gh exits nonzero for this expected response.
gh api repos/OWNER/BUILDER/actions/runs/RUN_ID
```

5. If the user explicitly wants to retain the run record, or whole-run deletion is unavailable because of status/permissions, remove its sensitive artifacts and logs where authorized/possible. Enumerate **all** pages, including endpoint generations, results, APK/IPA files, screenshots, source patches and Loadly response reports. Delete only the artifact IDs from that task-owned run. Never loop over every repository artifact/run.

```bash
gh api --paginate repos/OWNER/BUILDER/actions/runs/RUN_ID/artifacts --jq '.artifacts[] | {id,name}'
gh api --method DELETE repos/OWNER/BUILDER/actions/artifacts/ARTIFACT_ID
gh api --method DELETE repos/OWNER/BUILDER/actions/runs/RUN_ID/logs
```

Re-list artifacts to check that none remain, or verify that the previously recorded artifact IDs return 404 after deletion. Verify log deletion separately. If the API remains inconsistent or denies deletion, state precisely what was deleted and what is still exposed; do not claim cleanup succeeded. Do not circumvent permission failures or delete unrelated records as a workaround.

6. Remove task-created temporary credentials and unnecessary sensitive archives after they are no longer needed; retain the screenshots/report files needed by the user's answer. Preserve existing persistent credentials, source checkouts and user-owned files. Report the completed job outcome and cleanup results separately, including remaining GitHub data if any. Do not provide a deleted workflow run URL as the sole evidence of success.

Deleting a GitHub run does not revoke copies already downloaded, erase leaked secrets, remove a Loadly release, or delete Telegram messages. Do not perform those additional external mutations unless requested. Use private artifact storage for private-app data when possible: post-task cleanup cannot prevent reads during the run's public exposure window.

Deletion references: https://cli.github.com/manual/gh_run_delete and https://docs.github.com/en/actions/how-tos/manage-workflow-runs/remove-workflow-artifacts .
