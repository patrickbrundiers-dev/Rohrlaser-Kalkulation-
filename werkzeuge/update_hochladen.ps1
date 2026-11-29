# Update-Dateien in ein Release des öffentlichen Repositorys Rohrlaser-Updates hochladen (paket.yml).
# Gemeinsam für den Testkanal (update-test, Job windows) und den produktiven Kanal (update-dateien, Job produktiv nach
# der Freigabe im Environment „produktiv“, Entscheidung E-04). Bis 29.11.2026 standen diese beiden Schritte direkt im
# Workflow; der Ablauf ist unverändert: nur neue Pakete hochladen, dann Update.json und Signatur, anonym prüfen, dass
# die Dateiliste ankommt, danach Pakete löschen, die weder die neue noch die vorige Dateiliste braucht.
#
# Aufruf: pwsh werkzeuge/update_hochladen.ps1 -Ordner update_dateien -Tag update-dateien -Stand 2830 -Repo besitzer/name
# Braucht GH_TOKEN (Secret UPDATES_TOKEN, Contents Read and write für das Update-Repository).
param(
    [Parameter(Mandatory = $true)][string]$Ordner,
    [Parameter(Mandatory = $true)][string]$Tag,
    [Parameter(Mandatory = $true)][string]$Stand,
    [Parameter(Mandatory = $true)][string]$Repo
)
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $false

if (-not $env:GH_TOKEN) {
    throw ("Secret UPDATES_TOKEN fehlt: Fine-grained Token mit Contents Read and write für $Repo " +
           "anlegen und unter Settings → Secrets and variables → Actions als UPDATES_TOKEN eintragen.")
}
if (-not (Test-Path "$Ordner/Update.json")) { throw "$Ordner/Update.json fehlt" }

# Ein leeres Repository hat keinen Commit, daran lässt sich kein Release hängen: README anlegen
gh api "repos/$Repo/contents/README.md" *> $null
if ($LASTEXITCODE -ne 0) {
    $text = "# Rohrlaser-Updates`n`nDateien für das Online-Update der Rohrlaser Angebotskalkulation " +
            "(Hilfe → Nach Updates suchen). Nicht von Hand herunterladen.`n"
    $inhalt = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text))
    gh api -X PUT "repos/$Repo/contents/README.md" -f message="README für die Update-Releases" -f content=$inhalt
    if ($LASTEXITCODE -ne 0) { throw "README in $Repo lässt sich nicht anlegen (Token-Rechte prüfen)" }
}
gh release view $Tag --repo $Repo *> $null
if ($LASTEXITCODE -ne 0) {
    if ($Tag -eq "update-dateien") {
        gh release create $Tag --repo $Repo --latest `
            --title "Update-Dateien (für Hilfe → Nach Updates suchen)" `
            --notes "Dateiliste Update.json und Pakete für das Online-Update der Rohrlaser Angebotskalkulation. Nicht von Hand herunterladen."
    } else {
        gh release create $Tag --repo $Repo --prerelease --latest=false `
            --title "Update-Dateien Vorabkanal (nur Testinstallationen)" `
            --notes "Vorabkanal für Testinstallationen (RL_UPDATE_QUELLE). Nicht von Hand herunterladen."
    }
    if ($LASTEXITCODE -ne 0) { throw "Release $Tag lässt sich nicht anlegen" }
}
$id = gh api "repos/$Repo/releases/tags/$Tag" --jq ".id"
$vorhanden = @(gh api --paginate "repos/$Repo/releases/$id/assets?per_page=100" --jq ".[].name")
$neu = @(Get-ChildItem $Ordner -Filter *.zip | Where-Object { $vorhanden -notcontains $_.Name })
"{0} Pakete schon vorhanden, {1} neu ({2:N1} MB)" -f $vorhanden.Count, $neu.Count, (($neu | Measure-Object Length -Sum).Sum / 1MB)
foreach ($datei in $neu) {
    gh release upload $Tag $datei.FullName --repo $Repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "Hochladen von $($datei.Name) fehlgeschlagen" }
}
# bisherige Dateiliste merken: ihre Pakete bleiben einen Stand länger liegen (siehe unten)
$vorher = Join-Path ([IO.Path]::GetTempPath()) "update_vorher_$Tag.json"
gh release download $Tag -p Update.json -O $vorher --repo $Repo --clobber
if ($LASTEXITCODE -ne 0) { "{}" | Set-Content $vorher; $global:LASTEXITCODE = 0 }
# Dateiliste erst, wenn alle ihre Pakete da sind; Signatur direkt danach (das Programm lädt bei einer nicht
# passenden Signatur einmal neu)
gh release upload $Tag "$Ordner/Update.json" --repo $Repo --clobber
if ($LASTEXITCODE -ne 0) { throw "Hochladen von Update.json fehlgeschlagen" }
if (Test-Path "$Ordner/Update.json.sig") {
    gh release upload $Tag "$Ordner/Update.json.sig" --repo $Repo --clobber
    if ($LASTEXITCODE -ne 0) { throw "Hochladen von Update.json.sig fehlgeschlagen" }
}
# anonym (wie das Programm) prüfen, dass die Dateiliste ankommt
$url = "https://github.com/$Repo/releases/download/$Tag/Update.json"
for ($i = 1; $i -le 6; $i++) {
    try { $online = ([Text.Encoding]::UTF8.GetString((Invoke-WebRequest -UseBasicParsing $url).RawContentStream.ToArray()) | ConvertFrom-Json).stand }
    catch { $online = "Fehler: $_" }
    if ("$online" -eq "$Stand") { break }
    "Versuch ${i}: Stand online $online"
    Start-Sleep -Seconds 10
}
if ("$online" -ne "$Stand") { throw "$url liefert nicht Stand $Stand" }
"Update.json Stand $Stand in $Tag ohne Anmeldung abrufbar"

# Nicht mehr gebrauchte Pakete löschen: die des neuen und des vorigen Stands bleiben (ein Programm, das die vorige
# Dateiliste schon geholt hat, findet seine Pakete noch und holt sonst die neue Liste, update.neuere_liste)
$gebraucht = @("Update.json", "Update.json.sig", "Sperrliste.json")   # Sperrliste lädt Patrick von Hand hoch
foreach ($liste in @("$Ordner/Update.json", $vorher)) {
    $pakete = (Get-Content -Raw -Encoding utf8 $liste | ConvertFrom-Json).pakete
    if ($pakete) { $gebraucht += @($pakete.PSObject.Properties.Name) }
}
foreach ($name in @(gh api --paginate "repos/$Repo/releases/$id/assets?per_page=100" --jq ".[].name")) {
    if ($gebraucht -notcontains $name) { gh release delete-asset $Tag $name --yes --repo $Repo }
}
$global:LASTEXITCODE = 0
