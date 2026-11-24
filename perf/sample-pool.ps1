param([int]$Samples = 45)
$ErrorActionPreference = 'Stop'
$sql = @'
SELECT count(*) FILTER (WHERE state = 'active'), count(*)
FROM pg_stat_activity WHERE application_name = 'codesentinel-api';
'@
$compose = @('compose', '-f', 'docker-compose.yml', '-f', 'docker-compose.e2e.yml')
foreach ($sample in 1..$Samples) {
    $counts = $sql | docker @compose exec -T postgres sh -c 'exec psql -XAt -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    if ($LASTEXITCODE -ne 0 -or $counts -notmatch '^\d+\|\d+$') {
        throw 'PostgreSQL connection sample failed'
    }
    "$(Get-Date -Format o) $counts"
    Start-Sleep -Milliseconds 500
}
