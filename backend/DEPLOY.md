# Fog Mode AWS handoff

## Prerequisites

- AWS CLI and SAM CLI configured for an account with permission to deploy CloudFormation/IAM/SAM resources.
- Windows: Python 3.12 (3.12.4 is a known compatible local version). WSL/Bash also works.
- Region: `ap-south-1`; default stack: `fog-mode`.

## Build and deploy

PowerShell:

```powershell
python backend/prepare_bundle.py
sam build --template backend/template.yaml --build-dir backend/.aws-sam/build
sam deploy --guided --stack-name fog-mode --region ap-south-1
```

Bash:

```bash
python backend/prepare_bundle.py
sam build --template backend/template.yaml --build-dir backend/.aws-sam/build
sam deploy --guided --stack-name fog-mode --region ap-south-1
```

Confirm `CAPABILITY_IAM` when prompted. If `AlertEmail` is supplied, open the AWS Notifications email immediately and click **Confirm subscription**.

## Seed and smoke test

PowerShell:

```powershell
python backend/seed_dynamo.py --dry-run
python backend/seed_dynamo.py --stack-name fog-mode --region ap-south-1
python backend/smoke_test.py --stack-name fog-mode --region ap-south-1
```

Bash:

```bash
python backend/seed_dynamo.py --dry-run
python backend/seed_dynamo.py --stack-name fog-mode --region ap-south-1
python backend/smoke_test.py --stack-name fog-mode --region ap-south-1
```

A direct API URL override is also supported:

```bash
python backend/smoke_test.py --api-url https://example.execute-api.ap-south-1.amazonaws.com
```

## Frontend handoff

After deployment, run `sam list stack-outputs --stack-name fog-mode --region ap-south-1` and copy the `ApiBaseUrl` output. Persons 3 and 4 must set this exact value as `VITE_API_BASE_URL` in AWS Amplify Hosting. Do not include a `/dev` suffix: the HTTP API `$default` stage is rooted at `/`.

After the Amplify URL exists, tighten `FogModeHttpApi.CorsConfiguration.AllowOrigins` in `backend/template.yaml` from `*` to the exact Amplify URL, rebuild, and redeploy.

## Runtime and delivery notes

- Lambda runtime `python3.12` matches Windows Python `3.12.4`. Change to `python3.13` only if the deployment machine deliberately runs 3.13 locally without Docker.
- The backend uses only comment-only `requirements.txt`; Lambda provides `boto3`.
- Indian SMS through SNS in `ap-south-1`/`ap-south-2` requires TRAI DLT PEID, template ID, sender ID, telemarketer chain ID, and corporate documentation. This demo uses Email plus the Telegram webhook fan-out instead.
- In the Winter Hacks submission, disclose Google Antigravity, VS Code Copilot, and Gemini as AI coding tools used.
