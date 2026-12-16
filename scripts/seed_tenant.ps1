<#
Adds the fictional Fernhill staff and groups to an empty Microsoft Entra TEST tenant.
Run it as a tenant administrator. It is safe to run again: anything that exists is left alone.
Needs: Install-Module Microsoft.Graph.Authentication -Scope CurrentUser
#>
param([Parameter(Mandatory)][string]$Domain)
$ErrorActionPreference = 'Stop'
$base = 'https://graph.microsoft.com/v1.0'
$seed = Get-Content (Join-Path $PSScriptRoot '..\data\directory.json') -Raw -Encoding UTF8 | ConvertFrom-Json

function Get-GraphRows([string]$Uri) {
    while ($Uri) {
        $page = Invoke-MgGraphRequest -Method GET -Uri $Uri -OutputType PSObject
        $page.value
        $next = $page.PSObject.Properties['@odata.nextLink']
        $Uri = if ($next) { $next.Value } else { $null }
    }
}
function Send-Graph([string]$Method, [string]$Path, $Body) {
    Invoke-MgGraphRequest -Method $Method -Uri "$base$Path" -Body ($Body | ConvertTo-Json -Depth 5) -ContentType 'application/json' -OutputType PSObject
}
function ConvertTo-TenantName([string]$Upn) { ($Upn -split '@')[0] + '@' + $Domain }
function New-Password {
    $bytes = New-Object byte[] 24
    $random = [Security.Cryptography.RandomNumberGenerator]::Create()
    $random.GetBytes($bytes)
    $random.Dispose()
    'Aa1!' + [Convert]::ToBase64String($bytes)
}

Connect-MgGraph -Scopes 'User.ReadWrite.All', 'Group.ReadWrite.All', 'Organization.Read.All' -NoWelcome
$org = @(Get-GraphRows "$base/organization")[0]
if ($org.verifiedDomains.name -notcontains $Domain) { throw "$Domain does not belong to the tenant you signed in to ($($org.displayName))." }
$users = @{}
Get-GraphRows "$base/users?`$select=id,userPrincipalName&`$top=100" | ForEach-Object { $users[$_.userPrincipalName] = $_.id }
if ($users.Count -gt 60) { throw "This tenant has $($users.Count) users. Use an empty test tenant." }
$groups = @{}
Get-GraphRows "$base/groups?`$select=id,displayName&`$top=100" | ForEach-Object { $groups[$_.displayName] = $_.id }

$answer = Read-Host "Add $($seed.users.Count) test users and the groups to '$($org.displayName)'? Type the domain to confirm"
if ($answer -ne $Domain) { Write-Host 'Nothing was changed.'; return }

$newUsers = @{}
foreach ($u in $seed.users) {
    $upn = ConvertTo-TenantName $u.upn
    if ($users.ContainsKey($upn)) { continue }
    $body = @{
        accountEnabled = $u.enabled; displayName = $u.name; jobTitle = $u.title; department = $u.dept
        mailNickname = ($u.upn -split '@')[0]; userPrincipalName = $upn
        passwordProfile = @{ password = New-Password; forceChangePasswordNextSignIn = $true }
    }
    if ($u.usage_location) { $body.usageLocation = $u.usage_location }
    $users[$upn] = (Send-Graph POST '/users' $body).id
    $newUsers[$upn] = $true
    Write-Host "Added $upn"
}
foreach ($u in $seed.users | Where-Object { $_.manager }) {
    $id = $users[(ConvertTo-TenantName $u.upn)]
    $manager = $users[(ConvertTo-TenantName $u.manager)]
    $null = Send-Graph PUT "/users/$id/manager/`$ref" @{ '@odata.id' = "$base/users/$manager" }
}

$newGroups = @{}
foreach ($g in $seed.groups) {
    if ($groups.ContainsKey($g.name)) { continue }
    if ($g.dynamic) { Write-Host "Skipped $($g.name): self-filling groups need Entra ID P1"; continue }
    $owners = @($g.owners | ForEach-Object { "$base/users/" + $users[(ConvertTo-TenantName $_)] })
    $body = @{
        displayName = $g.name; description = $g.description; mailNickname = $g.name
        mailEnabled = $false; securityEnabled = $true; 'owners@odata.bind' = $owners
    }
    $groups[$g.name] = (Send-Graph POST '/groups' $body).id
    $newGroups[$g.name] = $true
    Write-Host "Added group $($g.name)"
}

# Only fills memberships where this run created the user or the group, so later changes are not undone.
foreach ($u in $seed.users) {
    $upn = ConvertTo-TenantName $u.upn
    foreach ($name in $u.groups) {
        if (-not $groups[$name] -or -not ($newUsers[$upn] -or $newGroups[$name])) { continue }
        try { $null = Send-Graph POST "/groups/$($groups[$name])/members/`$ref" @{ '@odata.id' = "$base/directoryObjects/$($users[$upn])" } }
        catch { Write-Warning "Could not add $upn to ${name}: $($_.Exception.Message)" }
    }
}
Write-Host 'Done. The passwords were random and were not kept, so use a reset when you need to sign in as someone.'
