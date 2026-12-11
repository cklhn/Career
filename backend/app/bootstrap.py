from datetime import UTC, date, datetime
from uuid import uuid4

from app.agents.deepseek_agent import CareerAgentOrchestrator, DeepSeekClient
from app.agents.planning_graph import PlanningGraph
from app.core.security import hash_password
from app.domain.access import Role
from app.repositories.ai_runs import InMemoryAIRunRepository
from app.repositories.assessment_v1 import InMemoryAssessmentV1Repository
from app.repositories.assessments import InMemoryAssessmentRepository
from app.repositories.audits import InMemoryAuditRepository
from app.repositories.competencies import InMemoryCompetencyRepository
from app.repositories.events import InMemoryEventRepository
from app.repositories.grants import (
    InMemoryGrantCache,
    InMemoryGrantRepository,
    InMemoryMentorRelationRepository,
)
from app.repositories.operations_v1 import InMemoryOperationsV1Repository
from app.repositories.planning_v1 import InMemoryPlanningV1Repository
from app.repositories.plans import InMemoryPlanRepository
from app.repositories.profiles import (
    InMemoryProfileRepository,
    InMemoryV1ProfileRepository,
    V1StudentProfileRecord,
)
from app.repositories.reports import InMemoryReportRepository
from app.repositories.resume_v1 import InMemoryResumeV1Repository
from app.repositories.target_v1 import InMemoryTargetV1Repository
from app.repositories.targets import GoalRecord, InMemoryTargetRepository
from app.repositories.tasks import InMemoryTaskRepository
from app.repositories.users import InMemoryUserRepository, UserRecord
from app.schemas.planning import PlanningContext, PlanningGap
from app.seed.assessments import build_demo_scales, build_v1_scale_specs
from app.seed.targets import DEMO_SKILLS, build_demo_targets, build_v1_targets
from app.services.admin import AdminService
from app.services.ai_runs import AIRunService
from app.services.assessment_v1 import AssessmentV1Service
from app.services.assessments import AssessmentService
from app.services.auth import AuthService
from app.services.competencies import CompetencyService
from app.services.events import EventService
from app.services.grants import GrantService, MentorRelationService
from app.services.mentor import MentorService
from app.services.operations_v1 import OperationsV1Service
from app.services.planning_v1 import PlanningV1Service
from app.services.plans import PlanService
from app.services.profiles import ProfileService, StudentProfileService
from app.services.reports import ReportService
from app.services.resume_v1 import ResumeV1Service
from app.services.resumes import MemoryFileStore, ResumeParser, ResumeService
from app.services.target_v1 import TargetV1Service
from app.services.targets import GoalService, TargetService
from app.services.tasks import TaskService


def configure_demo_services(app, settings) -> None:
    audits = InMemoryAuditRepository()
    users = InMemoryUserRepository()
    for user_id, identifier, role, real_name, recovery_value in (
        (1001, "20260001", Role.student, "演示学生", "2004-01-01"),
        (1002, "T20260001", Role.mentor, "演示导师", "MENTOR-2026"),
        (1003, "E20260001", Role.employment_admin, "就业中心管理员", "EMPLOY-2026"),
        (1004, "admin", Role.system_admin, "系统管理员", "ADMIN-RESET"),
    ):
        users.add(
            UserRecord(
                user_id,
                identifier,
                hash_password("Demo!2026"),
                role,
                real_name=real_name,
                recovery_hash=hash_password(recovery_value),
            )
        )
    student_id = 1001
    events = EventService(InMemoryEventRepository())
    app.state.event_service = events
    v1_profiles = InMemoryV1ProfileRepository()
    v1_profiles.add(
        V1StudentProfileRecord(
            student_id=1001,
            student_no="20260001",
            cohort_year=2026,
            college_code="CS",
            major_code="SE",
            grade_level="大二",
        )
    )
    app.state.auth_service = AuthService(
        users=users, audits=audits, settings=settings, events=events, profiles=v1_profiles
    )
    app.state.student_profile_service = StudentProfileService(v1_profiles, events)
    mentor_relation_service = MentorRelationService(InMemoryMentorRelationRepository(), events)
    app.state.mentor_relation_service = mentor_relation_service
    app.state.profile_service = ProfileService(InMemoryProfileRepository())
    grant_repo = InMemoryGrantRepository()
    app.state.grant_service = GrantService(
        repository=grant_repo, cache=InMemoryGrantCache(), audits=audits
    )
    app.state.assessment_service = AssessmentService(
        InMemoryAssessmentRepository(build_demo_scales())
    )
    assessment_v1_repository = InMemoryAssessmentV1Repository(build_v1_scale_specs())
    app.state.assessment_v1_service = AssessmentV1Service(assessment_v1_repository, events)
    competencies = InMemoryCompetencyRepository()
    app.state.competency_service = CompetencyService(competencies)
    app.state.resume_service = ResumeService(
        repository=competencies,
        files=MemoryFileStore(),
        parser=ResumeParser(),
        max_bytes=settings.upload_max_bytes,
    )
    deepseek_client = DeepSeekClient(
        base_url=settings.model_base_url,
        api_key=settings.model_api_key,
        model_name=settings.model_name,
        timeout_seconds=settings.model_timeout_seconds,
        temperature=settings.model_temperature,
        top_p=settings.model_top_p,
        max_tokens=settings.model_max_tokens,
        frequency_penalty=settings.model_frequency_penalty,
        presence_penalty=settings.model_presence_penalty,
        seed=settings.model_seed,
        stream=settings.model_stream,
    )
    career_agent = CareerAgentOrchestrator(deepseek_client)
    app.state.deepseek_client = deepseek_client
    app.state.career_agent = career_agent

    resume_v1_repository = InMemoryResumeV1Repository()
    app.state.resume_v1_service = ResumeV1Service(
        resume_v1_repository,
        MemoryFileStore(),
        ResumeParser(),
        events,
        settings.upload_max_bytes,
        agent=career_agent,
    )
    target_v1_repository = InMemoryTargetV1Repository(build_v1_targets(), DEMO_SKILLS)
    app.state.target_v1_service = TargetV1Service(
        target_v1_repository,
        resume_v1_repository,
        events,
        profiles=v1_profiles,
        assessments=assessment_v1_repository,
    )
    planning_v1_repository = InMemoryPlanningV1Repository()
    app.state.planning_v1_service = PlanningV1Service(
        planning_v1_repository,
        target_v1_repository,
        events,
        agent=career_agent,
        profiles=v1_profiles,
        resumes=resume_v1_repository,
        assessments=assessment_v1_repository,
    )
    app.state.operations_v1_service = OperationsV1Service(
        InMemoryOperationsV1Repository(),
        planning_v1_repository,
        mentor_relation_service,
        events,
        profiles=v1_profiles,
        resumes=resume_v1_repository,
        llm_client=deepseek_client,
        users=users,
    )
    targets = InMemoryTargetRepository(build_demo_targets())
    app.state.target_service = TargetService(targets, competencies)
    app.state.goal_service = GoalService(targets)
    target = next(iter(targets.targets.values()))
    goal_id = uuid4()
    targets.goals[goal_id] = GoalRecord(
        goal_id, student_id, target.id, date(2027, 6, 30), 5, None, True, datetime.now(UTC)
    )
    plans = InMemoryPlanRepository()
    tasks = InMemoryTaskRepository()
    app.state.plan_service = PlanService(plans, tasks)
    app.state.task_service = TaskService(tasks, plans)
    context = PlanningContext(
        goal_deadline=date(2027, 6, 30),
        weekly_hours=5,
        gaps=[
            PlanningGap(
                competency_code="programming",
                status="developable_gap",
                required_level=3,
                current_level=2,
                source="教学演示岗位数据",
            )
        ],
        input_references={"goal_id": str(goal_id)},
    )
    app.state.ai_run_service = AIRunService(
        repository=InMemoryAIRunRepository(),
        graph=PlanningGraph(None),
        context_provider=lambda _id: context,
        audits=audits,
    )
    app.state.report_service = ReportService(InMemoryReportRepository(), tasks, plans)
    app.state.mentor_service = MentorService(grant_repo, plans)
    app.state.admin_service = AdminService(audits)
