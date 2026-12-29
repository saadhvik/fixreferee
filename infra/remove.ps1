# Deletes everything FixReferee made in AWS, including the uploaded files and the budget alerts.
# Add -PlanOnly to see what it would delete without deleting anything.
param([switch]$PlanOnly, [string]$AwsProfile = "fixreferee-admin")

$aws = (Get-Command aws -ErrorAction SilentlyContinue).Source
if (-not $aws) { $aws = "$env:LOCALAPPDATA\Programs\Amazon\AWSCLIV2\aws.exe" }
$project = (Split-Path $PSScriptRoot).Replace("\", "/")

if (-not $PlanOnly) {
    Write-Host "This deletes the site, the data, the monthly check and the budget alerts. It cannot be undone."
    if ((Read-Host "Type REMOVE to go on") -cne "REMOVE") { Write-Host "Nothing was deleted."; exit 1 }
}

# Temporary credentials, in this window's environment only. If this fails, run: aws login
$keys = & $aws configure export-credentials --profile $AwsProfile --format powershell
if ($LASTEXITCODE) { Write-Host "Not signed in, so nothing was deleted."; exit 1 }
$keys | Out-String | Invoke-Expression
# Deleting needs these to have a value, but does not use it.
$env:TF_VAR_email = "nobody@example.com"
$env:TF_VAR_image_uri = "removed@sha256:" + ("0" * 64)

function Invoke-Terraform([string]$Folder, [string[]]$Rest) {
    & docker run --rm -v "${project}:/w" -w "/w/infra/$Folder" -e AWS_ACCESS_KEY_ID `
        -e AWS_SECRET_ACCESS_KEY -e AWS_SESSION_TOKEN -e TF_VAR_email -e TF_VAR_image_uri `
        hashicorp/terraform:1.17.3 @Rest | Out-Host
    if ($LASTEXITCODE) { throw "Terraform stopped in $Folder. Read the error above, then run this again." }
}

try {
    $state = & docker run --rm -v "${project}:/w" -w /w/infra/1-first hashicorp/terraform:1.17.3 output -raw state_bucket
    if ($LASTEXITCODE -or -not $state) { throw "infra/1-first/terraform.tfstate is missing. Run this from the folder that created everything." }
    $how = if ($PlanOnly) { @("plan", "-destroy", "-input=false", "-lock=false") } else { @("destroy", "-input=false", "-auto-approve") }
    Invoke-Terraform "2-app" @("init", "-input=false", "-reconfigure", "-backend-config=bucket=$state")
    Invoke-Terraform "2-app" $how
    # The budget goes last, so the alerts work until everything else is gone.
    Invoke-Terraform "1-first" $how
    if (-not $PlanOnly) { Write-Host "Everything FixReferee made in AWS is gone. Your AWS account and its users are still there." }
}
finally {
    Remove-Item Env:AWS_ACCESS_KEY_ID, Env:AWS_SECRET_ACCESS_KEY, Env:AWS_SESSION_TOKEN, Env:TF_VAR_email, Env:TF_VAR_image_uri -ErrorAction SilentlyContinue
}
