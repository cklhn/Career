from datetime import UTC, date, datetime
from uuid import NAMESPACE_URL, uuid5

from app.domain.gap import TargetRequirement
from app.repositories.target_v1 import TargetV1Record
from app.repositories.targets import TargetRecord

DEMO_SKILLS = [
    {"code": "programming", "name": "编程开发", "parent_code": None, "prerequisites": []},
    {"code": "data_analysis", "name": "数据分析", "parent_code": None, "prerequisites": []},
    {"code": "communication", "name": "沟通协作", "parent_code": None, "prerequisites": []},
    {
        "code": "project_execution",
        "name": "项目执行",
        "parent_code": None,
        "prerequisites": [],
    },
    {
        "code": "research_analysis",
        "name": "科研与算法分析",
        "parent_code": "data_analysis",
        "prerequisites": ["programming"],
    },
    {
        "code": "product_requirements",
        "name": "产品需求分析",
        "parent_code": "communication",
        "prerequisites": ["communication"],
    },
]

DEMO_EXTRA_DICTS = [
    ("COLLEGE", "CS", "计算机与软件学院", None, 1, None),
    ("COLLEGE", "EE", "电子信息工程学院", None, 2, None),
    ("COLLEGE", "ECON", "经济与管理学院", None, 3, None),
    ("MAJOR", "SE", "软件工程", "CS", 1, None),
    ("MAJOR", "CS_SCI", "计算机科学与技术", "CS", 2, None),
    ("MAJOR", "AI", "人工智能", "CS", 3, None),
    ("MAJOR", "DS", "数据科学与大数据技术", "CS", 4, None),
    ("INDUSTRY", "INTERNET", "互联网与软件服务", None, 1, None),
    ("INDUSTRY", "AI_TECH", "人工智能与大模型", None, 2, None),
    ("INDUSTRY", "FINTECH", "金融科技", None, 3, None),
    (
        "WARNING_RULE",
        "LOW_COMPLETION_RATE",
        "周任务完成率偏低预警",
        None,
        1,
        {"metric": "completion_rate", "operator": "<", "threshold": 50, "window_days": 7},
    ),
    (
        "WARNING_RULE",
        "TASK_DELAY_STREAK",
        "连续任务延期提醒",
        None,
        2,
        {"metric": "delayed_tasks", "operator": ">=", "threshold": 2, "window_days": 14},
    ),
    (
        "WARNING_RULE",
        "NO_CHECKIN_DAYS",
        "长期无打卡停滞提醒",
        None,
        3,
        {"metric": "inactive_days", "operator": ">=", "threshold": 7, "window_days": 7},
    ),
    (
        "PROMPT_TEMPLATE",
        "PLAN_GENERATE_V2",
        "生涯规划生成主提示词模板",
        None,
        1,
        {
            "scene": "PLAN",
            "template": "基于学生画像、能力Gap与每周可用时间生成可执行、可核验的阶段里程碑与周任务，严禁诊断与录用保证。",
        },
    ),
]


def build_demo_targets() -> list[TargetRecord]:
    definitions = (
        (
            "software-engineer",
            "软件开发工程师",
            "技术",
            "设计、开发和维护软件系统",
            ("I", "R", "C"),
            ("成长成就", "自主性", "人际协作"),
            (("programming", 3, True), ("project_execution", 2, False)),
            date(2026, 11, 3),
        ),
        (
            "data-analyst",
            "数据分析师",
            "数据",
            "使用数据支持业务判断",
            ("I", "C", "E"),
            ("成长成就", "社会贡献", "稳定保障"),
            (("data_analysis", 3, True), ("communication", 2, False)),
            date(2026, 11, 3),
        ),
        (
            "product-manager",
            "产品经理",
            "产品",
            "识别需求并协同团队交付产品",
            ("E", "S", "I"),
            ("自主性", "人际协作", "成长成就"),
            (("product_requirements", 3, True), ("communication", 3, False)),
            date(2025, 12, 1),
        ),
        (
            "algorithm-engineer",
            "算法工程师",
            "技术",
            "研究和实现机器学习算法",
            ("I", "R", "C"),
            ("成长成就", "自主性", "经济回报"),
            (("programming", 4, True), ("research_analysis", 3, False)),
            date(2026, 11, 3),
        ),
    )
    records = []
    for (
        code,
        name,
        category,
        description,
        interests,
        values,
        requirements,
        verified_at,
    ) in definitions:
        target_id = uuid5(NAMESPACE_URL, f"career-planning/target/{code}")
        records.append(
            TargetRecord(
                id=target_id,
                code=code,
                name=name,
                category=category,
                description=description,
                source="教学演示岗位数据",
                verified_at=verified_at,
                interests=interests,
                values=values,
                requirements=tuple(
                    TargetRequirement(
                        id=uuid5(target_id, competency_code),
                        competency_code=competency_code,
                        required_level=level,
                        hard=hard,
                        source="教学演示岗位数据",
                        verified_at=verified_at.isoformat(),
                    )
                    for competency_code, level, hard in requirements
                ),
            )
        )
    return records


def build_v1_targets() -> list[TargetV1Record]:
    job_meta = {
        "software-engineer": (
            "互联网与软件企业（示例）",
            ["北京", "上海", "杭州", "深圳"],
            "15k-25k/月",
        ),
        "data-analyst": ("数据与金融科技企业（示例）", ["上海", "北京", "深圳"], "12k-20k/月"),
        "product-manager": ("互联网产品团队（示例）", ["北京", "杭州", "广州"], "14k-22k/月"),
        "algorithm-engineer": ("人工智能研发团队（示例）", ["北京", "上海", "深圳"], "20k-35k/月"),
    }
    positions = [
        TargetV1Record(
            target_id=3000 + index,
            target_type="POSITION",
            target_code=item.code,
            target_name=item.name,
            category=item.category,
            org_name=job_meta.get(item.code, ("示例企业", [], None))[0],
            industry_code="INTERNET",
            requirements=[
                {
                    "code": requirement.competency_code,
                    "category": "HARD" if requirement.hard else "DEVELOPABLE",
                    "required_level": requirement.required_level,
                    "hard": requirement.hard,
                    "source": requirement.source,
                    "verified_at": requirement.verified_at,
                }
                for requirement in item.requirements
            ],
            location_scope=job_meta.get(item.code, ("", [], None))[1],
            salary_range=job_meta.get(item.code, ("", [], None))[2],
            source_name=item.source,
            source_date=item.verified_at,
            verified_at=datetime.combine(item.verified_at, datetime.min.time(), UTC),
            version_no="1.0",
            status="PUBLISHED",
        )
        for index, item in enumerate(build_demo_targets(), start=1)
    ]

    programs = [
        TargetV1Record(
            target_id=3101,
            target_type="PROGRAM",
            target_code="domestic-cs-master",
            target_name="国内一流高校计算机硕士（推免/考研）",
            category="国内升学",
            org_name="双一流高校计算机学院（教学示例）",
            industry_code="AI_TECH",
            requirements=[
                {
                    "code": "programming",
                    "category": "HARD",
                    "required_level": 3,
                    "hard": True,
                    "source": "2026-2027 硕士招生简章（示例）",
                    "verified_at": "2026-11-15",
                },
                {
                    "code": "research_analysis",
                    "category": "DEVELOPABLE",
                    "required_level": 3,
                    "hard": False,
                    "source": "2026-2027 硕士招生简章（示例）",
                    "verified_at": "2026-11-15",
                },
            ],
            materials=[
                {"code": "transcript", "name": "本科成绩单与排名证明", "required": True},
                {"code": "ps", "name": "个人陈述与研究兴趣说明", "required": True},
                {"code": "rec", "name": "专家推荐信（2封）", "required": True},
                {"code": "paper", "name": "科研论文/竞赛获奖证明", "required": False},
            ],
            deadlines=[
                {"batch": "夏令营申请", "deadline": "2027-06-15", "note": "关注目标院校官网通知"},
                {"batch": "预推免报名", "deadline": "2027-09-10", "note": "需准备机试与综合面试"},
                {"batch": "全国统考初试", "deadline": "2027-12-20", "note": "英语/政治/数学/408"},
            ],
            location_scope=["北京", "上海", "杭州", "南京"],
            salary_range="升学深造",
            source_name="高校研究生院公开简章（教学示例）",
            source_date=date(2026, 11, 15),
            verified_at=datetime(2026, 11, 15, tzinfo=UTC),
            academic_year="2026-2027",
            version_no="1.0",
            status="PUBLISHED",
            source_type="SCHOOL_SITE",
        ),
        TargetV1Record(
            target_id=3102,
            target_type="PROGRAM",
            target_code="overseas-cs-msc",
            target_name="海外名校计算机科学授课型硕士（留学）",
            category="出国深造",
            org_name="QS 前 50 高校（教学示例）",
            industry_code="AI_TECH",
            requirements=[
                {
                    "code": "programming",
                    "category": "HARD",
                    "required_level": 3,
                    "hard": True,
                    "source": "院校官方申请指南（示例）",
                    "verified_at": "2026-11-10",
                },
                {
                    "code": "communication",
                    "category": "DEVELOPABLE",
                    "required_level": 3,
                    "hard": False,
                    "source": "院校官方申请指南（示例）",
                    "verified_at": "2026-11-10",
                },
            ],
            materials=[
                {"code": "ielts", "name": "雅思/托福语言成绩单", "required": True},
                {"code": "cv", "name": "英文学术简历（CV）", "required": True},
                {"code": "sop", "name": "Statement of Purpose（文书）", "required": True},
                {"code": "rl", "name": "英文学术推荐信（2-3封）", "required": True},
            ],
            deadlines=[
                {"batch": "早申批次", "deadline": "2027-10-15", "note": "建议提前准备语言成绩"},
                {"batch": "常规主申批次", "deadline": "2027-12-31", "note": "滚动录取先到先得"},
            ],
            location_scope=["新加坡", "中国香港", "英国", "美国"],
            salary_range="升学深造",
            source_name="海外高校官网申请指南（教学示例）",
            source_date=date(2026, 11, 10),
            verified_at=datetime(2026, 11, 10, tzinfo=UTC),
            academic_year="2026-2027",
            version_no="1.0",
            status="PUBLISHED",
            source_type="SCHOOL_SITE",
        ),
    ]
    return [*positions, *programs]
