"""按概要设计 M1 至 M10 验证业务。只使用临时内存服务和模拟数据。"""

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from run_browser import demo

out = Path(os.environ.get("QA_OUT", Path(__file__).resolve().parent / "results"))
out.mkdir(exist_ok=True, parents=True)
results, trace = [], []
today = date.today()


def day(n):
    return (today + timedelta(days=n)).isoformat()


def call(verb, route, data=None, role="s", key=None, *, files=None, raw=False):
    headers = dict(roles.get(role, {}))
    if key:
        headers["Idempotency-Key"] = key
    res = client.request(verb, "/api/" + route, headers=headers, json=data, files=files)
    trace.append([verb, route, res.status_code])
    if raw:
        return res
    if res.status_code not in (200, 201):
        raise AssertionError((verb, route, res.status_code, res.text[:180]))
    return res.json()["data"]


def get(route, role="s"):
    return call("GET", route, role=role)


def post(route, data=None, role="s", **kw):
    return call("POST", route, data, role, **kw)


def items(route, role="s"):
    return get(route, role)["items"]


def check(fr, title, pre, steps, expected, actual, ok):
    code = f"F{len(results) + 1:02d}"
    results.append(
        dict(
            id=code,
            fr="FR-M" + fr,
            title=title,
            pre=pre,
            steps=steps,
            expected=expected,
            actual=actual,
            status="OK" if ok else "NG",
            requests=trace.copy(),
        )
    )
    trace.clear()
    (out / "flows.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(code, "OK" if ok else "NG", title, actual, flush=True)


def run():
    for role, id_ in [("s", "20260001"), ("m", "T20260001"), ("e", "E20260001"), ("a", "admin")]:
        reply = post("auth/login", dict(identifier=id_, password="Demo!2026"), role=role)
        roles[role] = {"Authorization": "Bearer " + reply["access_token"]}
    check(
        "1-01",
        "四类演示账号登录",
        "全新演示环境",
        "依次用学生、导师、就业中心和系统管理员的演示账号登录。",
        "4 次均返回成功，并能建立会话。",
        f"{len(roles)} 个角色均取得登录凭据。",
        len(roles) == 4,
    )
    menu = [get("users/me", k)["role_code"] for k in roles]
    check(
        "1-02",
        "登录身份与角色映射",
        "四类账号均已登录",
        "按登录顺序读取各自的用户信息，核对角色代码。",
        "四种身份与所选账号逐一对应。",
        "、".join(menu),
        menu == ["student", "mentor", "employment_admin", "system_admin"],
    )
    profile = "students/me/profile"
    p = get(profile)
    call(
        "PUT",
        profile,
        dict(
            college_code="CS",
            major_code="SE",
            grade_level="2023",
            gpa_scale=5,
            gpa_value=3.75,
            available_hours=8,
            skills=[dict(name="Python", level=3)],
        ),
    )
    p2 = get(profile)
    check(
        "1-03",
        "档案持久化与内容版本",
        "学生已登录",
        "写入 CS、SE、2023、GPA 3.75、每周 8 小时和 Python L3，再读档案。",
        "读回相同字段，内容版本递增。",
        f"版本由 {p['content_version']} 变为 {p2['content_version']}，GPA 为 {p2['gpa_value']}，"
        f"每周 {p2['available_hours']} 小时。",
        all(
            p2[k] == v
            for k, v in dict(
                college_code="CS",
                major_code="SE",
                grade_level="2023",
                gpa_value=3.75,
                available_hours=8,
            ).items()
        )
        and p2["skills"][0]["level"] == 3
        and p2["content_version"] > p["content_version"],
    )
    grant = post(
        "mentor-relations/student-grant",
        dict(mentor_identifier="T20260001", valid_to=day(7), purpose="规划复盘"),
    )
    rid = grant["relation_id"]

    def consent(state):
        return call("PATCH", f"mentor-relations/{rid}/consent", dict(consent_status=state))

    before = len(items("mentor/students", "m"))
    consent("REVOKED")
    after = len(items("mentor/students", "m"))
    consent("ACTIVE")
    check(
        "1-04",
        "导师授权撤回与恢复",
        "学生与导师均已登录",
        "向导师授权 7 天，查看导师列表。撤回后重查，再恢复授权。",
        "授权后有 1 人，撤回后为 0，恢复后为 1。",
        f"三个阶段的学生人数为 {before}、{after}、{len(items('mentor/students', 'm'))}。",
        (before, after, len(items("mentor/students", "m"))) == (1, 0, 1),
    )
    call("PUT", profile, dict(contact_visibility="PRIVATE"))
    vis = get(profile)["contact_visibility"]
    changes = [
        x
        for x in get("audit-events?limit=50", "a")
        if x.get("action_code") == "MENTOR_CONSENT_CHANGE"
    ]
    check(
        "1-05",
        "隐私偏好和授权审计",
        "已撤销并恢复导师授权",
        "把联系方式设为仅本人可见，再由系统管理员核对变更记录。",
        "隐私值为 PRIVATE，撤回和恢复均有审计记录。",
        f"读回 {vis}，查到 {len(changes)} 条导师授权变更。",
        vis == "PRIVATE" and len(changes) >= 2,
    )
    scales = get("scales")
    counts = [len(get(f"scales/{s['scale_dict_id']}")["questions"]) for s in scales]
    check(
        "2-01",
        "量表题数核对",
        "使用内置题库",
        "按兴趣、价值观、工作方式依次读取量表详情，与列表题数比较。",
        "详情分别有 36、21、15 题，且与列表一致。",
        f"详情题数依次为 {counts}，目录记录为 {[s['item_count'] for s in scales]}。",
        counts == [36, 21, 15] == [s["item_count"] for s in scales],
    )
    scale = scales[0]["scale_dict_id"]
    rec = post("assessments", dict(scale_dict_id=scale))["record_id"]
    q = get(f"scales/{scale}")["questions"]
    ans = {s["id"]: 4 for s in q}
    route = f"assessments/{rec}"
    call("PUT", route + "/answers", dict(answers={q[0]["id"]: 4}))
    incomplete = post(route + "/submit", {}, key="incomplete", raw=True).status_code
    call("PUT", route + "/answers", dict(answers=ans))
    a, b = [post(route + "/submit", {}, key="submit-complete") for _ in range(2)]
    check(
        "2-02",
        "缺答拦截与交卷幂等",
        "新建 36 题兴趣测评",
        "先只答第 1 题并交卷。补齐全部答案后，用相同请求编号提交两次。",
        "缺答被拒绝，完整答卷提交成功，重复提交不生成新结果。",
        f"缺答返回 HTTP {incomplete}。完整答卷为 {a['record_status']}，"
        f"两次结果{'一致' if a == b else '不一致'}。",
        400 <= incomplete < 500 and a == b and a["record_status"] == "SUBMITTED",
    )
    rep = get(route + "/report")
    dims = len(rep["dimension_scores"])
    check(
        "2-03",
        "兴趣报告解释范围",
        "兴趣量表已交卷",
        "打开报告，查看六个分数、解释范围及是否包含原始答案。",
        "有六维得分和“不代表能力”的说明，不含答案明细。",
        f"{dims} 个维度，"
        f"解释中{'含' if '不代表能力' in rep['disclaimer'] else '缺少'}能力边界说明。"
        f"原始答案字段{'存在' if 'answers' in rep else '未返回'}。",
        dims == 6 and "不代表能力" in rep["disclaimer"] and "answers" not in rep,
    )
    p1 = call(
        "PUT",
        "preferences",
        dict(
            career_preference=dict(work_mode="TEAM"),
            self_reflection="偏好项目协作",
            revision_note="初稿",
        ),
    )
    call("PUT", "preferences", dict(self_reflection=None, revision_note="清理反思"))
    p2 = get("preferences")
    check(
        "2-04",
        "更新偏好与清空反思",
        "学生已进入工作偏好页",
        "保存团队协作偏好与反思，再清空反思并读取当前版本。",
        "版本递增，已清空的内容不会再次出现。",
        f"版本从 {p1['preference_version']} 升至 {p2['preference_version']}，"
        f"反思字段{'为空' if p2['self_reflection'] is None else '仍有内容'}。",
        p1["preference_version"] != p2["preference_version"] and p2["self_reflection"] is None,
    )
    oversized = post(
        "resumes", files={"file": ("big.md", b"a" * (10485760 + 1), "text/markdown")}, raw=True
    ).status_code
    doc = post(
        "resumes",
        files={
            "file": (
                "sample.md",
                "# 课程项目\nPython FastAPI 后端开发，SQL 数据分析与团队协作".encode(),
                "text/markdown",
            )
        },
    )
    src = doc["parsed_items"]
    did = doc["document_id"]
    check(
        "3-01",
        "简历大小上限与结构化抽取",
        "未上传过简历",
        "先传 10 MiB 加 1 字节的 MD，再上传含 Python、SQL 的短简历。",
        "拒绝超限文件，正常文件解析出至少一条待确认记录。",
        f"超限返回 HTTP {oversized}，短简历为 {doc['parse_status']}，提取 {len(src)} 条。",
        oversized == 413 and doc["parse_status"] == "PARSED" and len(src) > 0,
    )

    def recompute(all_items):
        content = [
            dict(it, confirmed=all_items or j == 0, demonstrated_level=3)
            for j, it in enumerate(src)
        ]
        call("PUT", f"resumes/{did}/items", dict(items=content))
        post(f"resumes/{did}/confirm")
        return post("competency/profiles/recompute", dict(reason="RESUME_CONFIRMED"), raw=True)

    none = post(
        "competency/profiles/recompute", dict(reason="RESUME_CONFIRMED"), raw=True
    ).status_code
    low = recompute(False)
    one = low.json().get("data") or {}
    pct = one.get("coverage_rate")
    check(
        "3-02",
        "低覆盖率画像门槛（RTM 56）",
        "解析结果尚未确认",
        "零证据时重算一次，只确认第一条编程证据后再重算。",
        "零证据或维度覆盖率低于 60% 时均不生成画像。",
        f"零证据返回 HTTP {none}。单条证据返回 HTTP {low.status_code}，覆盖率 {pct}%，"
        f"版本 {one.get('version_no')}。",
        none == 422 and low.status_code in {400, 422},
    )
    full = recompute(True).json()["data"]
    check(
        "3-02",
        "完成确认后重算五维画像",
        "已有简历解析草稿",
        "把所有条目确认为 L3，执行重算，核对证据数与维度。",
        "画像仅使用已确认条目，证据数与确认数一致，展示五个维度。",
        f"确认 {len(src)} 条，"
        f"画像含 {full['evidence_count']} 条证据和 {len(full['dimension_scores'])} 个维度。",
        full["evidence_count"] == len(src) and len(full["dimension_scores"]) == 5,
    )
    if not one:
        one, full = full, recompute(True).json()["data"]
    comp = get(
        f"competency/profiles/compare?from_version={one['version_no']}&to_version={full['version_no']}"
    )
    change = comp["evidence_count_change"]
    check(
        "3-03",
        "两个画像版本对比",
        "学生已有两个画像版本",
        "选择前后两个版本进行比较，计算证据数量差。",
        "新版本号递增，列出五维前后值，增量等于两版证据数之差。",
        f"V{one['version_no']} 与 V{full['version_no']} 返回 "
        f"{len(comp['dimension_changes'])} 维变化，证据增加 {change} 条。",
        len(comp["dimension_changes"]) == 5
        and change == full["evidence_count"] - one["evidence_count"]
        and full["version_no"] > one["version_no"],
    )
    targets = items("targets?target_type=POSITION")
    codes = [x["target_code"] for x in targets]
    skills = get("dict/skills")
    detail = get(f"targets/{targets[0]['target_id']}")
    check(
        "4-01",
        "岗位目录与技能要求",
        "内置岗位库已加载",
        "筛选就业岗位，核对岗位编码、技能词典和首个岗位的要求来源。",
        "四个样例岗位均可检索，岗位要求、数据来源和词典均有记录。",
        f"取得 {len(set(codes))} 个岗位编码、{len(skills)} 个技能。"
        f"首项来源为{detail['source_name']}。",
        set(codes) == {"software-engineer", "product-manager", "algorithm-engineer", "data-analyst"}
        and bool(detail["requirements"] and detail["source_name"] and skills),
    )
    programs = items("targets?target_type=PROGRAM")
    n = sum(bool(p.get("deadlines") and p.get("materials")) for p in programs)
    check(
        "4-02",
        "升学项目的材料与节点",
        "内置升学项目已发布",
        "将类型设为 PROGRAM，逐项检查申请材料和截止节点。",
        "至少两个项目，均列出材料与申请节点。",
        f"查到 {len(programs)} 个项目，其中 {n} 个同时含材料和截止节点。",
        len(programs) >= 2 and n == len(programs),
    )
    ids = [x["target_id"] for x in targets[:3]]
    three = get("targets/compare?" + "&".join("target_ids=" + str(i) for i in ids))
    reqs = [a for x in three for a in x["requirements"]]
    matched = sum(a["status"] == "SATISFIED" for a in reqs)
    check(
        "4-03",
        "三目标对照与证据匹配",
        "已确认编程经历并维护 Python L3",
        "并列比较软件开发、数据分析与产品经理，核对技能名和编程匹配结果。",
        "仅返回所选三项，要求有名称，编程项显示已满足。",
        f"{len(three)} 个目标共 {len(reqs)} 条要求，{matched} 条已满足。",
        set(t["target_id"] for t in three) == set(ids)
        and all(s.get("name") for s in reqs)
        and any(r["code"] == "programming" and r["status"] == "SATISFIED" for r in reqs),
    )
    planning(ids)
    operations()


def planning(ids):
    post("goals", dict(target_id=ids[1], weekly_hours=6, is_primary=True))
    goal = post(
        "goals",
        dict(
            target_id=ids[0],
            weekly_hours=8,
            is_primary=True,
            target_date=day(90),
            preference_weights={"growth": 0.6, "city": 0.4},
            hard_constraints={"city": "上海"},
        ),
    )
    goals = items("goals")
    primary = [g for g in goals if g["is_primary"]]
    check(
        "5-01",
        "切换主目标并保存权重",
        "已选择两个岗位",
        "先设数据分析为主目标，再设软件开发为主目标，填写成长权重 0.6 和城市权重 0.4。",
        "旧目标降为备选，新主目标唯一且保留两个权重。",
        f"共 {len(goals)} 个目标，{len(primary)} 个主目标。主目标为{primary[0]['target_title']}。",
        len(goals) == 2
        and len(primary) == 1
        and primary[0]["goal_id"] == goal["goal_id"]
        and primary[0]["preference_weights"] == {"growth": 0.6, "city": 0.4},
    )
    run = post("agent-runs", dict(goal_id=goal["goal_id"]))
    pid = run["plan_id"]
    plan = f"plans/{pid}"
    draft = run["plan"]["plan_content"]
    sse = call("GET", f"agent-runs/{run['run_uuid']}/stream", raw=True)
    check(
        "5-02",
        "差距分析与规划依据",
        "主目标、测评与能力证据就绪",
        "读取规划运行事件流，定位 GAP_ANALYZING，并检查草稿来源。",
        "包含差距分析、可追溯来源和结束事件。",
        f"事件流 HTTP {sse.status_code}，"
        f"差距分析阶段{'存在' if 'GAP_ANALYZING' in sse.text else '缺失'}，"
        f"来源 {len(draft.get('sources', []))} 条。",
        sse.status_code == 200
        and "GAP_ANALYZING" in sse.text
        and "event: completed" in sse.text
        and bool(draft.get("sources")),
    )
    edited = call("PATCH", plan + "/draft", dict(title="软件开发实践规划"))
    pre = len(items("tasks"))
    check(
        "5-03",
        "无外部模型时生成并编辑草稿",
        "主目标每周 8 小时，无在线模型配置",
        "生成方案，修改草稿标题并在激活前读取正式任务。",
        "规则模式给出可编辑草稿，激活前不写正式任务。",
        f"{run['generation_mode']} 模式，草稿含 {len(draft['draft_tasks'])} 项任务。"
        f"标题保存后正式任务为 {pre} 项。",
        run["generation_mode"] == "RULES"
        and len(draft["draft_tasks"]) > 0
        and edited["plan_content"]["title"] == "软件开发实践规划"
        and pre == 0,
    )
    a, b = [post(plan + "/activate", key="one-activation") for _ in range(2)]
    ms = items(plan + "/milestones")
    tasks = items("tasks")
    check(
        "6-01",
        "重复激活与里程碑拆解",
        "已编辑并确认草稿",
        "用同一请求编号连续激活两次，查询里程碑和任务清单。",
        "只保留一组里程碑和正式任务，数量分别等于草稿数量。",
        f"两次激活均返回 {a['plan_status']}，查询到 {len(ms)} 个里程碑和 {len(tasks)} 项任务。",
        a["plan_status"] == b["plan_status"] == "ACTIVE"
        and len(ms) == len(run["plan"]["milestones"]) > 0
        and len(tasks) == len(draft["draft_tasks"]) > 0,
    )
    task = "tasks/" + str(tasks[0]["task_id"])
    started = call("PATCH", task, dict(status="DOING"))
    check(
        "6-02",
        "启动待办任务",
        "规划已激活",
        "将第一项任务从待开始切换为进行中，并读回任务。",
        "同一任务由 TODO 变为 DOING。",
        f"更新前 {tasks[0]['status']}，更新后 {started['status']}。",
        tasks[0]["status"] == "TODO"
        and started["status"] == "DOING"
        and any(
            t["task_id"] == tasks[0]["task_id"] and t["status"] == "DOING" for t in items("tasks")
        ),
    )
    ch = task + "/checkins"
    stamps = [
        post(ch, dict(content="完成课程练习", actual_hours=1.5), key="practice-checkin")
        for _ in range(2)
    ]
    logs = items(ch)
    check(
        "6-03",
        "重复打卡不重复计时",
        "第一项任务进行中",
        "以相同请求编号提交两次 1.5 小时打卡，重新查询流水。",
        "仅有一条打卡且时长为 1.5 小时。",
        f"两次打卡编号为 {stamps[0]['checkin_id']} 和 {stamps[1]['checkin_id']}，"
        f"流水 {len(logs)} 条，首条 {logs[0]['actual_hours']} 小时。",
        len(logs) == 1
        and logs[0]["actual_hours"] == 1.5
        and stamps[0]["checkin_id"] == stamps[1]["checkin_id"],
    )
    task2 = "tasks/" + str(tasks[1]["task_id"])
    ch2 = task2 + "/checkins"
    entry = dict(content="补录项目复盘", actual_hours=0.5, checkin_type="MAKEUP")
    bad = post(ch2, entry, key="bad-makeup", raw=True).status_code
    made = post(ch2, dict(**entry, makeup_reason="课程冲突"), key="good-makeup")
    check(
        "6-03",
        "补卡原因必填",
        "第二项任务尚未打卡",
        "补录 0.5 小时，第一次不填原因，第二次填写“课程冲突”。",
        "缺原因返回 422，填写后仅新增一条补卡。",
        f"首次 HTTP {bad}，再次返回 {made['checkin_type']}，流水 {len(items(ch2))} 条。",
        bad == 422 and made["checkin_type"] == "MAKEUP" and len(items(ch2)) == 1,
    )
    fail = post(task2 + "/delay", dict(action="DELAYED", reason=""), raw=True).status_code
    delayed = post(task2 + "/delay", dict(action="DELAYED", reason="准备期末考试"))
    check(
        "6-04",
        "延期原因校验",
        "第二项任务未完成",
        "先留空延期原因，再填“准备期末考试”重新提交。",
        "空原因被拒，重试后状态为 DELAYED 且保留原因。",
        f"空值返回 HTTP {fail}，再次提交后为 {delayed['status']}，"
        f"原因是{delayed['delay_reason']}。",
        fail == 422
        and delayed["status"] == "DELAYED"
        and delayed["delay_reason"] == "准备期末考试",
    )
    week = post("weekly-reports", dict(week_start=day(0)))
    monday = today - timedelta(days=today.weekday())
    check(
        "7-01",
        "自然周与投入工时核算",
        "本周有一次正常打卡和一次补卡",
        "以当天生成周报，核对起止日以及 1.5 与 0.5 小时的合计。",
        "周期为周一至周日，两次打卡合计 2 小时。",
        f"{week['week_start']} 至 {week['week_end']}，实际投入 {week['actual_hours']} 小时。",
        week["week_start"] == monday.isoformat()
        and week["week_end"] == (monday + timedelta(days=6)).isoformat()
        and week["actual_hours"] == 2,
    )
    fb = post(
        f"weekly-reports/{week['report_id']}/feedback",
        dict(action="MODIFY", action_text="优先完成复盘"),
    )
    check(
        "7-02",
        "周报建议与学生反馈",
        "已生成本周复盘",
        "读取规则建议，修改为“优先完成复盘”并提交。",
        "建议有内容，反馈动作和修改文本保存一致。",
        f"建议模式为 {week['advice_mode']}，反馈为 {fb['action']}，内容为“{fb['action_text']}”。",
        bool(week["advice"]) and fb["action"] == "MODIFY" and fb["action_text"] == "优先完成复盘",
    )
    alerts = items("events/alerts")
    done = (
        call("PATCH", f"events/alerts/{alerts[0]['event_id']}", dict(status="RESOLVED"))
        if alerts
        else {}
    )
    check(
        "7-03",
        "滞后提醒处理",
        "周报完成率为零，已有延期任务",
        "打开提醒列表，标记第一条为已处理，重新查询。",
        "出现滞后提醒，处理后状态为 RESOLVED。",
        f"共 {len(alerts)} 条提醒，处理结果为 {done.get('status', '无提醒')}。",
        done.get("status") == "RESOLVED" and items("events/alerts")[0]["status"] == "RESOLVED",
    )
    prior = post("weekly-reports", dict(week_start=day(-14)))
    check(
        "7-01",
        "空白历史周的任务范围",
        "演示实例今天新建，此前没有任务和打卡",
        "对两周前的自然周生成复盘，逐项核对任务数、预计和实际工时。",
        "历史周的任务数、预计和实际投入均为 0。",
        f"{prior['week_start']} 当周出现 {prior['task_count']} 项任务，"
        f"预计 {prior['estimated_hours']} 小时，实际 {prior['actual_hours']} 小时。",
        prior["task_count"] == prior["estimated_hours"] == prior["actual_hours"] == 0,
    )
    call("PATCH", task, dict(status="DONE"))
    replan = post(plan + "/replan", dict(weekly_hours=6, change_reason="考试周下调周工时"))
    retained = any(
        t["task_id"] == tasks[0]["task_id"] and t["status"] == "DONE" for t in items("tasks")
    )
    check(
        "5-04",
        "重规划与已完成记录保留",
        "第一项任务标记为已完成",
        "把每周投入由 8 调为 6 小时，申请新版本并核对旧任务。",
        "生成 2.0 版草稿，已完成任务保持原状态。",
        f"新版本为 {replan['plan']['version_no']}，已完成任务{'仍在' if retained else '未找到'}。",
        retained and replan["plan"]["version_no"] == "2.0",
    )
    mentor(pid)


def mentor(pid):
    d = get("mentor/students/1001", "m")
    no = d["profile_summary"]["student_no"]
    size = d["task_summary"]["total"]
    check(
        "9-01",
        "导师查看学生摘要",
        "学生已授权档案与规划",
        "导师选中学生，核对学号显示、画像版本与任务数。",
        "学号只显示末四位，画像和任务数与学生端一致。",
        f"显示 {no}，画像 V{d['competency_summary']['version_no']}，任务 {size} 项。",
        no == "****0001"
        and size == len(items("tasks"))
        and d["competency_summary"]["version_no"]
        == get("competency/profiles/current")["version_no"],
    )
    comment = post(
        f"mentor/plans/{pid}/comments", dict(student_id=1001, content="补充项目验证记录"), "m"
    )
    eid = comment["event_id"]
    reply = call("PATCH", f"mentor/engagements/{eid}", dict(reply="已补充", decision="ADOPT"))
    hit = next(x for x in items("collaboration") if x["event_id"] == eid)
    check(
        "9-02",
        "导师批注与学生回复",
        "已授权且存在规划",
        "导师对规划批注“补充项目验证记录”，学生采纳并回复“已补充”，重读协同列表。",
        "批注保留，状态更新为 REPLIED，回复可回读。",
        f"事件 {eid} 的状态为 {hit['status']}，回复为“{hit['payload'].get('student_reply')}”。",
        reply["status"] == hit["status"] == "REPLIED"
        and hit["payload"].get("student_reply") == "已补充"
        and hit["content"] == "补充项目验证记录",
    )
    meeting = post(
        "mentor/students/1001/appointments",
        dict(scheduled_at=day(3) + "T10:00:00+08:00", topic="规划复盘"),
        "m",
    )
    ticket = post(
        "mentor/students/1001/tickets", dict(title="面试辅导", measures="组织一次模拟面试"), "m"
    )
    route = "mentor/engagements/" + str(ticket["event_id"])
    bad = call("PATCH", route, dict(status="CLOSED"), "m", raw=True).status_code
    closed = call("PATCH", route, dict(status="CLOSED", result_note="已完成模拟面试"), "m")
    check(
        "9-03",
        "约谈登记与工单关闭",
        "导师已选择授权学生",
        "登记“规划复盘”，再创建帮扶工单。先不填结论关闭，然后补填结论重试。",
        "约谈保存成功。无结论时拒绝关闭，补填后状态为 CLOSED。",
        f"议题为{meeting['topic']}，第一次关闭返回 HTTP {bad}，第二次为 {closed['status']}。",
        meeting["topic"] == "规划复盘" and bad == 422 and closed["status"] == "CLOSED",
    )


def operations():
    job = post(
        "outcomes",
        dict(
            track_type="JOB",
            org_name="演示科技",
            role_name="测试工程师",
            current_stage="APPLIED",
            channel="校园招聘",
            started_at=day(0),
        ),
    )
    jid = job["track_id"]
    change = call(
        "PATCH", f"outcomes/{jid}/stage", dict(current_stage="INTERVIEW", note="进入一面")
    )
    recorded = items("outcomes")[0]
    check(
        "8-01",
        "求职阶段流转及历史",
        "学生无投递记录",
        "新增校园招聘投递，将已投递更新为面试，回到列表查事件。",
        "当前阶段和最后一条流转记录均为 INTERVIEW。",
        f"投递由 {job['current_stage']} 变为 {change['current_stage']}，"
        f"最后事件为 {recorded['events'][-1]['stage']}。",
        change["current_stage"] == recorded["events"][-1]["stage"] == "INTERVIEW",
    )
    study = post(
        "outcomes",
        dict(
            track_type="PROGRAM",
            org_name="演示大学",
            role_name="计算机硕士",
            current_stage="SUBMITTED",
        ),
    )
    sid = study["track_id"]

    def schedule(key, title, start, end):
        def at(t):
            return day(10) + "T" + t + ":00+08:00"

        return post(
            f"outcomes/{key}/events",
            dict(event_type="INTERVIEW", title=title, start_at=at(start), end_at=at(end)),
        )

    schedule(jid, "一面", "14:00", "15:00")
    schedule(sid, "复试", "14:30", "15:30")
    conflicts = get("outcomes/calendar")["conflict_count"]
    check(
        "8-02",
        "面试与复试时间重叠",
        "已有求职和升学记录",
        "同一天安排 14:00 至 15:00 一面和 14:30 至 15:30 复试，读取日历。",
        "两个事件均标记冲突。",
        f"重叠 30 分钟，日历标记 {conflicts} 个冲突事件。",
        conflicts == 2,
    )
    schedule(jid, "二面", "15:30", "16:00")
    touching = get("outcomes/calendar")["conflict_count"]
    check(
        "8-02",
        "相邻时间段不误报",
        "前两项冲突，复试于 15:30 结束",
        "再添加 15:30 至 16:00 二面，检查冲突总数。",
        "首尾相接不增加冲突，仍为 2 个。",
        f"新增后冲突数量为 {touching}。",
        touching == 2,
    )
    n = len(items("tasks"))
    review = post(
        f"outcomes/{jid}/review",
        dict(
            questions=["如何设计边界用例"],
            self_rating=4,
            reflection="缺少边界数据",
            improvements="补充测试集",
            create_followup_task=True,
        ),
    )
    new = len(items("tasks")) - n
    check(
        "8-03",
        "面试复盘生成补强任务",
        "已登记一面",
        "录入一道面试题、自评 4 分、改进项“补充测试集”，勾选生成任务后保存。",
        "复盘关联一项新成长任务，任务总数增加 1。",
        f"复盘{'已关联' if review.get('followup_task') else '未关联'}任务，任务总数增加 {new}。",
        new == 1 and bool(review.get("followup_task")),
    )
    mat = [dict(name="成绩单", status="DONE"), dict(name="推荐信", status="TODO")]
    post(f"outcomes/{sid}/materials", dict(materials=mat))
    rec = next(x for x in items("outcomes") if x["track_id"] == sid)
    check(
        "8-04",
        "升学材料清单回读",
        "已有升学申请",
        "把成绩单标记为已完成，推荐信标记为待办，重新查询申请。",
        "两项材料与各自状态逐一保留。",
        "，".join(x["name"] + " " + x["status"] for x in rec["materials"]) + "。",
        rec["materials"] == mat,
    )
    dash = get("admin/dashboard", "e")
    check(
        "10-01",
        "去向类型统计",
        "已新增求职和升学各一条",
        "就业中心读取统计大屏，比较去向总数和类型分布。",
        "总计 2 条，其中求职和升学各 1 条。",
        f"总计 {dash['outcomes']}，求职 {dash['by_track_type'].get('JOB', 0)}，"
        f"升学 {dash['by_track_type'].get('PROGRAM', 0)}。",
        dash["outcomes"] == 2 and dash["by_track_type"] == {"JOB": 1, "PROGRAM": 1},
    )
    active = sum(x["plan_status"] == "ACTIVE" for x in items("plans"))
    check(
        "10-01",
        "学生与管理端激活数核对",
        "同一实例已有一份激活规划和一份重规划草稿",
        "查询学生端 ACTIVE 数量，与就业中心的激活计划数核对。",
        "统计口径相同，两个数量一致。",
        f"学生端 ACTIVE 为 {active}，大屏 active_plans 为 {dash['active_plans']}。",
        active == dash["active_plans"],
    )
    rule = post(
        "admin/dict",
        dict(
            dict_type="WARNING_RULE",
            item_code="QA_WEEK",
            item_name="延期提醒",
            extra={"threshold": 2},
        ),
        "a",
    )
    changed = call(
        "PUT",
        f"admin/warning-rules/{rule['dict_id']}",
        dict(extra={"threshold": 3}, change_note="调整延期阈值"),
        "e",
    )
    now = next(
        i for i in items("admin/dict?dict_type=WARNING_RULE", "e") if i["item_code"] == "QA_WEEK"
    )
    check(
        "10-02",
        "预警规则阈值更新",
        "系统管理员已创建测试规则",
        "就业中心将延期阈值从 2 改为 3，按规则类型重新查询。",
        "目标规则的阈值保存为 3。",
        f"更新响应为 {changed['extra']['threshold']}，再次查询为 {now['extra']['threshold']}。",
        changed["extra"]["threshold"] == now["extra"]["threshold"] == 3,
    )
    csv = call("GET", "admin/export/students.csv", role="e", raw=True)
    hidden = "****0001" in csv.text and "20260001" not in csv.text
    check(
        "10-03",
        "脱敏导出抽查",
        "当前学生学号末四位为 0001",
        "就业中心下载学生 CSV，在文本中核对学号是否按末四位展示。",
        "下载成功，包含 ****0001 且无完整演示学号。",
        f"导出 HTTP {csv.status_code}，学号脱敏检查{'通过' if hidden else '未通过'}。",
        csv.status_code == 200 and hidden,
    )
    published = post(
        "admin/dict", dict(dict_type="COLLEGE", item_code="QA_MATH", item_name="数学学院"), "a"
    )
    saved = any(
        i["item_code"] == "QA_MATH" and i["item_name"] == "数学学院"
        for i in items("admin/dict?dict_type=COLLEGE", "a")
    )
    check(
        "10-04",
        "学院字典发布",
        "系统管理员已登录",
        "发布编码 QA_MATH、名称“数学学院”的学院条目，重新读取字典。",
        "新条目为 ACTIVE，编码和名称匹配。",
        f"发布状态为 {published['status']}，查询{'找到' if saved else '未找到'}新增条目。",
        saved and published["status"] == "ACTIVE",
    )


if __name__ == "__main__":
    roles = {}
    with TemporaryDirectory() as folder, TestClient(demo(folder)) as client:
        run()
    failed = sum(r["status"] == "NG" for r in results)
    print(f"{len(results)} 项，{len(results) - failed} 项 OK，{failed} 项 NG。")
    sys.exit(1 if failed else 0)
