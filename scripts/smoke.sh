#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${CAREER_BASE_URL:-http://localhost:8081/api}"

echo "[1/6] 健康检查..."
curl --noproxy '*' -fsS "$BASE_URL/health" | grep -q '"status":"ok"'
echo "  PASS 健康检查"

login() {
  local id="$1"
  curl --noproxy '*' -fsS -X POST "$BASE_URL/auth/login" \
    -H "Content-Type: application/json" \
    -d "{\"identifier\":\"$id\",\"password\":\"Demo!2026\"}" \
    | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['access_token'])"
}

echo "[2/6] 四角色登录..."
STU_TOKEN=$(login "20260001")
MEN_TOKEN=$(login "T20260001")
EMP_TOKEN=$(login "E20260001")
ADM_TOKEN=$(login "admin")
echo "  PASS 四角色登录"

echo "[3/6] 验证 DeepSeek 连通性（管理员配置接口）..."
AI_TEST=$(curl --noproxy '*' -fsS -X POST "$BASE_URL/admin/ai-config/test" -H "Authorization: Bearer $ADM_TOKEN")
echo "  AI 连通测试返回: $AI_TEST"

echo "[4/6] 验证目标库、主目标创建与 DeepSeek AI 规划生成..."
TARGET_ID=$(curl --noproxy '*' -fsS "$BASE_URL/targets" -H "Authorization: Bearer $STU_TOKEN" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['items'][0]['target_id'])")
GOAL_ID=$(curl --noproxy '*' -fsS -X POST "$BASE_URL/goals" \
  -H "Authorization: Bearer $STU_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"target_id\":$TARGET_ID,\"target_date\":\"2027-06-30\",\"weekly_hours\":10,\"is_primary\":true}" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['goal_id'])")
RUN_JSON=$(curl --noproxy '*' -fsS -X POST "$BASE_URL/agent-runs" \
  -H "Authorization: Bearer $STU_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"goal_id\":$GOAL_ID}")
echo "$RUN_JSON" | python3 -c "import sys, json; d=json.load(sys.stdin)['data']; print('  PASS 规划生成 mode=', d['generation_mode'], 'model=', d.get('model_name'), 'plan_id=', d['plan_id'])"
PLAN_ID=$(echo "$RUN_JSON" | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['plan_id'])")

echo "[5/6] 验证规划激活、任务打卡与成长周报..."
curl --noproxy '*' -fsS -X POST "$BASE_URL/plans/$PLAN_ID/activate" \
  -H "Authorization: Bearer $STU_TOKEN" \
  -H "Idempotency-Key: smoke-act-$PLAN_ID" >/dev/null
TASK_ID=$(curl --noproxy '*' -fsS "$BASE_URL/tasks" -H "Authorization: Bearer $STU_TOKEN" \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['data']['items'][0]['task_id'])")
curl --noproxy '*' -fsS -X POST "$BASE_URL/tasks/$TASK_ID/checkins" \
  -H "Authorization: Bearer $STU_TOKEN" \
  -H "Idempotency-Key: smoke-ci-$TASK_ID" \
  -H "Content-Type: application/json" \
  -d '{"content":"完成核心知识点学习与实践代码提交","actual_hours":2.0}' >/dev/null
REP_JSON=$(curl --noproxy '*' -fsS -X POST "$BASE_URL/weekly-reports" \
  -H "Authorization: Bearer $STU_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"force":true}')
echo "$REP_JSON" | python3 -c "import sys, json; d=json.load(sys.stdin)['data']; print('  PASS 成长周报 mode=', d.get('advice_mode'), 'tasks=', d['task_count'])"

echo "[6/6] 验证导师协同与管理中心脱敏导出..."
curl --noproxy '*' -fsS "$BASE_URL/mentor/students" -H "Authorization: Bearer $MEN_TOKEN" >/dev/null
curl --noproxy '*' -fsS "$BASE_URL/admin/dashboard" -H "Authorization: Bearer $EMP_TOKEN" >/dev/null
curl --noproxy '*' -fsS "$BASE_URL/admin/export/students.csv" -H "Authorization: Bearer $ADM_TOKEN" | grep -q '\*\*\*\*'
echo "  PASS 导师协同与管理中心脱敏导出"
echo "全部冒烟验证通过！"
