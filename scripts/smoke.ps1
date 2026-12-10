$ErrorActionPreference = 'Stop'
$base = if ($env:CAREER_BASE_URL) { $env:CAREER_BASE_URL } else { 'http://localhost:8080/api' }

function Pass($name) { Write-Host "PASS $name" -ForegroundColor Green }
function Login($identifier) {
    $result = Invoke-RestMethod -Method Post -Uri "$base/auth/login" -ContentType 'application/json' -Body (@{
        identifier = $identifier
        password = 'Demo!2026'
    } | ConvertTo-Json)
    if ($result.code -ne 0) { throw "登录失败：$identifier" }
    return $result.data
}
function AuthHeaders($token) { return @{ Authorization = "Bearer $token" } }

$health = Invoke-RestMethod -Uri "$base/health"
if ($health.code -ne 0 -or $health.data.status -ne 'ok') { throw '新版健康检查失败' }
Pass '新版健康检查'

$student = Login '20260001'
$mentor = Login 'T20260001'
$employment = Login 'E20260001'
$admin = Login 'admin'
if (@($student, $mentor, $employment, $admin).Count -ne 4) { throw '四角色登录失败' }
Pass '四角色登录'

$studentHeaders = AuthHeaders $student.access_token
$profileBody = @{
    available_hours = 12
    consent_status = 'GRANTED'
    contact_visibility = 'MASKED'
    skills = @(@{ name = 'Python'; level = 3 })
} | ConvertTo-Json -Depth 5
$profile = Invoke-RestMethod -Method Put -Uri "$base/students/me/profile" -Headers $studentHeaders -ContentType 'application/json' -Body $profileBody
if ($profile.data.content_version -lt 2) { throw '档案版本未递增' }
Pass '学生档案更新'

$adminHeaders = AuthHeaders $admin.access_token
$relations = Invoke-RestMethod -Uri "$base/mentor-relations" -Headers $adminHeaders
$relation = @($relations.data) | Where-Object {
    $_.mentor_id -eq 1002 -and $_.student_id -eq 1001 -and $_.mentor_role -eq 'CAREER_MENTOR'
} | Select-Object -First 1
if (-not $relation) {
    $adminHeaders['Idempotency-Key'] = 'smoke-mentor-1001-1002'
    $relationBody = @{
        mentor_id = 1002
        student_id = 1001
        mentor_role = 'CAREER_MENTOR'
        access_scopes = @('PROFILE_READ', 'PLAN_READ')
        valid_from = '2026-01-01'
        valid_to = '2099-12-31'
        data_categories = @('PROFILE', 'PLAN')
        purpose = '容器化冒烟验证'
    } | ConvertTo-Json
    $created = Invoke-RestMethod -Method Post -Uri "$base/mentor-relations" -Headers $adminHeaders -ContentType 'application/json' -Body $relationBody
    $relation = $created.data
}
if (-not $relation.relation_id) { throw '导师关系创建失败' }
Pass '管理员分配导师关系'

$consent = Invoke-RestMethod -Method Patch -Uri "$base/mentor-relations/$($relation.relation_id)/consent" -Headers $studentHeaders -ContentType 'application/json' -Body (@{
    consent_status = 'REVOKED'
    reason = '容器化冒烟验证撤回'
} | ConvertTo-Json)
if ($consent.data.consent_status -ne 'REVOKED') { throw '授权撤回失败' }
Pass '学生撤回导师授权'

$audits = Invoke-RestMethod -Uri "$base/audit-events?limit=20" -Headers (AuthHeaders $admin.access_token)
if (@($audits.data).Count -eq 0) { throw '审计查询为空' }
if (($audits | ConvertTo-Json -Depth 8) -match 'password|before_data|after_data|payload') {
    throw '审计列表泄露敏感字段'
}
Pass '脱敏审计查询'

Write-Host 'M1 容器冒烟全部通过' -ForegroundColor Cyan
