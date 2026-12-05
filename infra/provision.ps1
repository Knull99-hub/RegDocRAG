# Recreate the RegDoc RAG Azure resources (decision D-006). Run from the repo root:
#   pwsh infra/provision.ps1 -Suffix p1xf9
# Tear down everything:   az group delete -n rg-regdoc --subscription "Azure for Students"
# Keys are written straight into .env; nothing secret is printed.

param(
    [string]$Subscription = "Azure for Students",
    [string]$Location = "switzerlandnorth",
    [string]$ResourceGroup = "rg-regdoc",
    [Parameter(Mandatory = $true)][string]$Suffix
)
$ErrorActionPreference = "Stop"
$ai = "regdoc-ai-$Suffix"
$search = "regdoc-search-$Suffix"

az account set --subscription $Subscription
az provider register -n Microsoft.Search --wait
az group create -n $ResourceGroup -l $Location --tags project=regdoc-rag | Out-Null

# AIServices (not OpenAI kind): the student subscription allows one OpenAI-kind resource per region.
az cognitiveservices account create -n $ai -g $ResourceGroup -l $Location --kind AIServices --sku S0 `
    --custom-domain $ai --tags project=regdoc-rag --yes | Out-Null

az cognitiveservices account deployment create -n $ai -g $ResourceGroup --deployment-name text-embedding-3-small `
    --model-name text-embedding-3-small --model-version 1 --model-format OpenAI --sku-name Standard --sku-capacity 300 | Out-Null
az cognitiveservices account deployment create -n $ai -g $ResourceGroup --deployment-name gpt-5.4-mini `
    --model-name gpt-5.4-mini --model-version 2026-03-17 --model-format OpenAI --sku-name GlobalStandard --sku-capacity 50 | Out-Null

az search service create -n $search -g $ResourceGroup -l $Location --sku free --tags project=regdoc-rag | Out-Null

# Budget: $50/year on the resource group, alerts to the subscription Owner role (no email address needed).
$subId = az account show --query id -o tsv
$start = (Get-Date -Day 1).ToString("yyyy-MM-01T00:00:00Z")
$end = (Get-Date -Day 1).AddMonths(12).AddDays(-1).ToString("yyyy-MM-ddT00:00:00Z")
$notify = { param($t, $type) @{ enabled = $true; operator = "GreaterThan"; threshold = $t; thresholdType = $type; contactRoles = @("Owner") } }
$budget = @{ properties = @{ category = "Cost"; amount = 50; timeGrain = "Annually"
        timePeriod = @{ startDate = $start; endDate = $end }
        notifications = @{ actual50 = (& $notify 50 "Actual"); actual80 = (& $notify 80 "Actual")
            actual100 = (& $notify 100 "Actual"); forecast100 = (& $notify 100 "Forecasted") } } }
$tmp = New-TemporaryFile
$budget | ConvertTo-Json -Depth 6 -Compress | Set-Content $tmp -Encoding utf8
az rest --method put --body "@$tmp" `
    --url "https://management.azure.com/subscriptions/$subId/resourceGroups/$ResourceGroup/providers/Microsoft.Consumption/budgets/regdoc-budget?api-version=2023-05-01" | Out-Null
Remove-Item $tmp

# Write endpoints and keys into .env (create from .env.example if missing).
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
$vals = [ordered]@{
    AZURE_OPENAI_ENDPOINT         = "https://$ai.openai.azure.com/"
    AZURE_OPENAI_API_KEY          = (az cognitiveservices account keys list -n $ai -g $ResourceGroup --query key1 -o tsv)
    AZURE_OPENAI_API_VERSION      = "2025-04-01-preview"
    AZURE_OPENAI_CHAT_DEPLOYMENT  = "gpt-5.4-mini"
    AZURE_OPENAI_EMBED_DEPLOYMENT = "text-embedding-3-small"
    AZURE_SEARCH_ENDPOINT         = "https://$search.search.windows.net"
    AZURE_SEARCH_API_KEY          = (az search admin-key show --service-name $search -g $ResourceGroup --query primaryKey -o tsv)
    AZURE_SEARCH_INDEX            = "regdoc-fca"
}
$lines = [System.Collections.Generic.List[string]](Get-Content .env -Encoding utf8)
foreach ($k in $vals.Keys) {
    $i = $lines.FindIndex({ param($l) $l -match "^\s*$k\s*=" })
    if ($i -ge 0) { $lines[$i] = "$k=$($vals[$k])" } else { $lines.Add("$k=$($vals[$k])") }
}
[System.IO.File]::WriteAllLines((Resolve-Path .env), $lines, [System.Text.UTF8Encoding]::new($false))
Write-Host "Provisioned $ai and $search in $ResourceGroup; .env updated."
