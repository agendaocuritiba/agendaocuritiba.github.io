# Coleta local do Agendão Curitiba, sem Claude (Agendador de Tarefas do Windows, 21h).
# Atualiza o clone, roda run_local.py (abre uma janela de navegador por alguns minutos)
# e envia os arquivos brutos para o branch coleta-bruta (um commit só, substituído a cada noite).
# A rotina na nuvem pega esse branch às 6h e faz o resto.
$ErrorActionPreference = 'Stop'

# Aviso do Windows (toast) so para falhas. Nunca derruba a coleta se o aviso falhar.
function Show-Toast([string]$titulo, [string]$msg) {
    try {
        [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
        $xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
        $nodes = $xml.GetElementsByTagName('text')
        $nodes.Item(0).AppendChild($xml.CreateTextNode($titulo)) | Out-Null
        $nodes.Item(1).AppendChild($xml.CreateTextNode($msg)) | Out-Null
        $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
        $appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
        [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    } catch { }
}
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $repo
New-Item -ItemType Directory -Force work | Out-Null
Start-Transcript -Path (Join-Path $repo 'work\coleta_local.log') -Force | Out-Null
try {
    git fetch -q origin main
    git reset -q --hard origin/main
    $py = Join-Path $repo '.venv\Scripts\python.exe'
    $raw = Join-Path $repo 'work\raw'
    if (Test-Path $raw) { Remove-Item -Recurse -Force $raw }
    $hoje = Get-Date -Format 'yyyy-MM-dd'
    & $py -X utf8 scripts\coleta\run_local.py $raw
    if ($LASTEXITCODE -ne 0) { throw "run_local.py saiu com código $LASTEXITCODE" }

    # Sites que falharam ou vieram vazios (o ic, Ingresso.com, costuma vir vazio: ignorado).
    $logc = Join-Path $raw 'coleta_log.json'
    if (Test-Path $logc) {
        $lj = Get-Content $logc -Raw -Encoding UTF8 | ConvertFrom-Json
        $ruins = @()
        foreach ($p in $lj.sites.PSObject.Properties) {
            if ($p.Name -ne 'ic' -and ($p.Value.error -or -not $p.Value.n)) { $ruins += $p.Name }
        }
        if ($ruins.Count -gt 0) {
            Show-Toast 'Agendao: coleta com falhas' ('Sites com falha ou vazios: ' + ($ruins -join ', ') + '. Os dados foram enviados mesmo assim.')
        }
    }

    # Commit órfão com os brutos, empurrado com --force para coleta-bruta (o main não é tocado).
    $tmp = Join-Path $repo 'work\bruta'
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    New-Item -ItemType Directory $tmp | Out-Null
    Copy-Item (Join-Path $raw '*.json') $tmp
    $meta = @{ data = $hoje; at = (Get-Date).ToUniversalTime().ToString('o'); commitMain = (git rev-parse HEAD) } | ConvertTo-Json
    [IO.File]::WriteAllText((Join-Path $tmp 'meta.json'), $meta)
    $url = git remote get-url origin
    Push-Location $tmp
    git init -q -b coleta-bruta
    git add -A
    git -c user.name='Coleta local (PC)' -c user.email='noreply@anthropic.com' commit -q -m "Coleta bruta de $hoje"
    $ok = $false
    foreach ($espera in 0, 2, 4, 8, 16) {
        Start-Sleep -Seconds $espera
        git push -q --force $url coleta-bruta:coleta-bruta
        if ($LASTEXITCODE -eq 0) { $ok = $true; break }
    }
    Pop-Location
    if (-not $ok) { throw 'push para coleta-bruta falhou' }
    Write-Output "Coleta bruta de $hoje enviada."
} catch {
    Show-Toast 'Agendao: coleta NAO rodou' ($_.Exception.Message)
    throw
} finally {
    Stop-Transcript | Out-Null
}
