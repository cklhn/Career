from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Awaitable, Callable

import httpx
from pydantic import BaseModel, Field, ValidationError

PROHIBITED_WORDING = (
    "心理诊断",
    "临床诊断",
    "心理疾病",
    "人格缺陷",
    "确保录用",
    "确保录取",
    "保证录用",
    "保证录取",
    "必然录用",
    "必然录取",
    "百分之百录用",
    "百分之百录取",
)


DEFAULT_MODEL_BASE_URL = "http://aigw.dlut.edu.cn/v1"
DEFAULT_MODEL_NAME = "DeepSeek-V4-Flash-0731-W8A8"


@dataclass(slots=True)
class LLMResponse:
    content: str
    model: str
    token_usage: dict[str, int]
    latency_ms: int
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    logprobs: dict[str, Any] | None = None


class DeepSeekError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class DeepSeekClient:
    """OpenAI 兼容协议异步客户端，默认面向统一网关 http://aigw.dlut.edu.cn/v1。"""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model_name: str | None = None,
        timeout_seconds: int = 600,
        temperature: float = 0.3,
        top_p: float = 1.0,
        max_tokens: int = 61440,
        frequency_penalty: float = 0.0,
        presence_penalty: float = 0.0,
        seed: int | None = None,
        stream: bool = False,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = (base_url or DEFAULT_MODEL_BASE_URL).rstrip("/")
        self.api_key = (api_key or "").strip()
        self.model_name = (model_name or DEFAULT_MODEL_NAME).strip()
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.top_p = top_p
        self.max_tokens = max_tokens
        self.frequency_penalty = frequency_penalty
        self.presence_penalty = presence_penalty
        self.seed = seed
        self.stream = stream
        self._injected_client = client

    @property
    def is_configured(self) -> bool:
        return bool(
            self.base_url
            and self.api_key
            and self.model_name
            and not self.api_key.startswith("replace-with-")
        )

    def masked_config(self) -> dict[str, Any]:
        key = self.api_key
        if not key:
            masked = ""
        elif len(key) <= 10:
            masked = key[:2] + "****"
        else:
            masked = f"{key[:6]}****{key[-4:]}"
        return {
            "provider": "OpenAI Compatible Gateway (DLUT / DeepSeek)",
            "base_url": self.base_url,
            "model_name": self.model_name,
            "api_key_masked": masked,
            "configured": self.is_configured,
            "timeout_seconds": self.timeout_seconds,
            "temperature": self.temperature,
            "top_p": self.top_p,
            "max_tokens": self.max_tokens,
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
            "seed": self.seed,
            "stream": self.stream,
        }

    def update_runtime(
        self,
        *,
        base_url: str | None = None,
        model_name: str | None = None,
        timeout_seconds: int | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        seed: int | None = None,
        stream: bool | None = None,
        api_key: str | None = None,
    ) -> None:
        if base_url is not None and base_url.strip():
            self.base_url = base_url.strip().rstrip("/")
        if model_name is not None and model_name.strip():
            self.model_name = model_name.strip()
        if timeout_seconds is not None:
            self.timeout_seconds = max(5, min(600, int(timeout_seconds)))
        if temperature is not None:
            self.temperature = max(0.0, min(2.0, float(temperature)))
        if top_p is not None:
            self.top_p = max(0.0, min(1.0, float(top_p)))
        if max_tokens is not None:
            self.max_tokens = max(1, min(131072, int(max_tokens)))
        if frequency_penalty is not None:
            self.frequency_penalty = max(-2.0, min(2.0, float(frequency_penalty)))
        if presence_penalty is not None:
            self.presence_penalty = max(-2.0, min(2.0, float(presence_penalty)))
        if seed is not None:
            self.seed = int(seed)
        if stream is not None:
            self.stream = bool(stream)
        if api_key is not None and api_key.strip() and "****" not in api_key:
            self.api_key = api_key.strip()

    @staticmethod
    def _parse_sse_response(raw_text: str, default_model: str) -> tuple[str, str, dict[str, int]]:
        """兼容返回 text/event-stream（SSE 分块）的 OpenAI 兼容网关。"""
        content_parts: list[str] = []
        model_name = default_model
        token_usage = {"prompt": 0, "completion": 0, "total": 0}
        for line in raw_text.splitlines():
            stripped = line.strip()
            if not stripped.startswith("data:"):
                continue
            data_str = stripped[5:].strip()
            if not data_str or data_str == "[DONE]":
                continue
            try:
                chunk = json.loads(data_str)
            except json.JSONDecodeError:
                continue
            if chunk.get("model"):
                model_name = str(chunk["model"])
            usage_raw = chunk.get("usage")
            if isinstance(usage_raw, dict):
                token_usage = {
                    "prompt": int(usage_raw.get("prompt_tokens", 0)),
                    "completion": int(usage_raw.get("completion_tokens", 0)),
                    "total": int(usage_raw.get("total_tokens", 0)),
                }
            for choice in chunk.get("choices") or []:
                delta = choice.get("delta") or {}
                piece = delta.get("content")
                if isinstance(piece, str):
                    content_parts.append(piece)
        return "".join(content_parts), model_name, token_usage

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        json_mode: bool = True,
        response_format: dict[str, Any] | None = None,
        temperature: float | None = None,
        top_p: float | None = None,
        max_tokens: int | None = None,
        frequency_penalty: float | None = None,
        presence_penalty: float | None = None,
        stop: list[str] | None = None,
        seed: int | None = None,
        n: int | None = None,
        stream: bool | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: str | dict[str, Any] | None = None,
        logprobs: bool | None = None,
        top_logprobs: int | None = None,
        logit_bias: dict[str, float] | None = None,
        user: str | None = None,
        retries: int = 2,
    ) -> LLMResponse:
        if not self.is_configured:
            raise DeepSeekError("missing_api_key", "未配置模型 API Key")
        use_stream = self.stream if stream is None else stream
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": messages,
            "temperature": self.temperature if temperature is None else max(0.0, min(2.0, float(temperature))),
            "top_p": self.top_p if top_p is None else max(0.0, min(1.0, float(top_p))),
            "max_tokens": self.max_tokens if max_tokens is None else max(1, int(max_tokens)),
            "frequency_penalty": (
                self.frequency_penalty
                if frequency_penalty is None
                else max(-2.0, min(2.0, float(frequency_penalty)))
            ),
            "presence_penalty": (
                self.presence_penalty
                if presence_penalty is None
                else max(-2.0, min(2.0, float(presence_penalty)))
            ),
            "stream": use_stream,
        }
        if response_format is not None:
            payload["response_format"] = response_format
        elif json_mode:
            payload["response_format"] = {"type": "json_object"}
        if stop:
            payload["stop"] = list(stop)[:4]
        effective_seed = self.seed if seed is None else seed
        if effective_seed is not None:
            payload["seed"] = int(effective_seed)
        if n is not None and int(n) >= 1:
            payload["n"] = int(n)
        if tools:
            payload["tools"] = tools
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice
        if logprobs is not None:
            payload["logprobs"] = bool(logprobs)
            if logprobs and top_logprobs is not None:
                payload["top_logprobs"] = max(0, min(20, int(top_logprobs)))
        if logit_bias:
            payload["logit_bias"] = logit_bias
        if user:
            payload["user"] = str(user)

        owned = self._injected_client is None
        client = self._injected_client or httpx.AsyncClient(timeout=self.timeout_seconds)
        start = time.perf_counter()
        last_error: DeepSeekError | None = None
        try:
            for attempt in range(retries + 1):
                try:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                    if response.status_code == 429:
                        last_error = DeepSeekError("rate_limited", "模型接口触发限流")
                    elif response.status_code >= 500:
                        last_error = DeepSeekError(
                            "provider_error", f"模型服务异常（HTTP {response.status_code}）"
                        )
                    else:
                        response.raise_for_status()
                        ctype = (response.headers.get("content-type") or "").lower()
                        latency_ms = int((time.perf_counter() - start) * 1000)
                        if "text/event-stream" in ctype or response.text.lstrip().startswith("data:"):
                            content, model_name, token_usage = self._parse_sse_response(
                                response.text, self.model_name
                            )
                            return LLMResponse(
                                content=content,
                                model=model_name,
                                token_usage=token_usage,
                                latency_ms=latency_ms,
                            )
                        body = response.json()
                        choice = body["choices"][0]
                        message = choice["message"]
                        content = message.get("content") or ""
                        usage_raw = body.get("usage") or {}
                        token_usage = {
                            "prompt": int(usage_raw.get("prompt_tokens", 0)),
                            "completion": int(usage_raw.get("completion_tokens", 0)),
                            "total": int(usage_raw.get("total_tokens", 0)),
                        }
                        return LLMResponse(
                            content=content if isinstance(content, str) else json.dumps(content),
                            model=str(body.get("model") or self.model_name),
                            token_usage=token_usage,
                            latency_ms=latency_ms,
                            tool_calls=list(message.get("tool_calls") or []),
                            logprobs=choice.get("logprobs"),
                        )
                except httpx.TimeoutException:
                    last_error = DeepSeekError("model_timeout", "模型调用超时")
                except httpx.HTTPError as exc:
                    last_error = DeepSeekError("network_error", f"模型请求失败：{exc}")
                except (KeyError, IndexError, TypeError, ValueError) as exc:
                    last_error = DeepSeekError("invalid_response", f"模型响应结构异常：{exc}")
                    break

                if attempt < retries:
                    await asyncio.sleep(0.5 * (2**attempt))
            raise last_error or DeepSeekError("model_failure", "模型调用失败")
        finally:
            if owned:
                await client.aclose()

    async def test_connection(self) -> dict[str, Any]:
        if not self.is_configured:
            return {"ok": False, "message": "未配置 API Key", **self.masked_config()}
        try:
            resp = await self.chat(
                [
                    {"role": "system", "content": "只返回合法 JSON。"},
                    {"role": "user", "content": '请返回 {"status":"ok","gateway":"ready"}'},
                ],
                json_mode=True,
                max_tokens=64,
                stream=False,
                user="admin-health-check",
                retries=0,
            )
            return {
                "ok": True,
                "message": "AI 模型网关连通正常",
                "base_url": self.base_url,
                "model": resp.model,
                "latency_ms": resp.latency_ms,
                "token_usage": resp.token_usage,
            }
        except DeepSeekError as exc:
            return {"ok": False, "code": exc.code, "message": exc.message}


class ToolQuery(BaseModel):
    student_id: int | None = None
    target_id: int | None = None
    goal_id: int | None = None
    keyword: str | None = None
    top_k: int = Field(default=5, ge=1, le=10)


class ToolRegistry:
    """概要设计 3.11.3 白名单只读工具注册表（禁止写操作）。"""

    WHITELIST = frozenset(
        {"read_profile", "read_goal", "read_target_requirement", "search_knowledge"}
    )

    def __init__(self, handlers: dict[str, Callable[[ToolQuery], Awaitable[Any]]]) -> None:
        self._handlers = {k: v for k, v in handlers.items() if k in self.WHITELIST}

    async def invoke(self, tool_name: str, args: dict[str, Any]) -> Any:
        if tool_name not in self.WHITELIST or tool_name not in self._handlers:
            raise PermissionError(f"工具 {tool_name} 不在白名单内，拒绝调用")
        validated = ToolQuery.model_validate(args)
        return await self._handlers[tool_name](validated)


class AIMilestoneSchema(BaseModel):
    no: int = Field(ge=1, le=12)
    title: str = Field(min_length=2, max_length=120)
    start_date: str | None = None
    due_date: str
    acceptance_criteria: list[str] = Field(min_length=1)
    depends_on: list[int] = Field(default_factory=list)


class AITaskSchema(BaseModel):
    week_no: int = Field(ge=1, le=52)
    milestone_no: int = Field(ge=1, le=12)
    task_title: str = Field(min_length=2, max_length=200)
    task_detail: str = Field(default="", max_length=1000)
    priority: str = Field(default="P1")
    estimated_hours: float = Field(gt=0, le=40)
    due_date: str
    acceptance_criteria: str = Field(min_length=2, max_length=500)
    competency_code: str | None = None


class AIPlanOutputSchema(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    summary: str = Field(min_length=5, max_length=1000)
    feasibility_score: float = Field(default=82.0, ge=0, le=100)
    milestones: list[AIMilestoneSchema] = Field(min_length=1, max_length=8)
    draft_tasks: list[AITaskSchema] = Field(min_length=3, max_length=15)
    risks: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class AIResumeItemSchema(BaseModel):
    type: str = Field(default="PROJECT")
    competency_code: str = Field(default="project_execution")
    title: str = Field(min_length=1, max_length=120)
    org: str | None = None
    description: str = Field(min_length=2, max_length=600)
    demonstrated_level: int = Field(default=3, ge=1, le=4)
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class AIResumeOutputSchema(BaseModel):
    items: list[AIResumeItemSchema] = Field(default_factory=list)


@dataclass(slots=True)
class PlanGenerationOutcome:
    generation_mode: str  # AGENT or RULES
    model_name: str | None
    prompt_version: str
    fallback_reason: str | None
    token_usage: dict[str, int]
    latency_ms: int
    steps: list[dict[str, Any]]
    retrieval_sources: list[dict[str, Any]]
    match_score: float
    match_result: dict[str, Any]
    validation_result: dict[str, Any]
    plan_content: dict[str, Any]
    milestones: list[dict[str, Any]]
    feasibility_score: float


class CareerAgentOrchestrator:
    """基于状态机与白名单工具的生涯规划智能体编排器。"""

    PROMPT_VERSION_PLAN = "deepseek-plan-v2.0"
    PROMPT_VERSION_REPLAN = "deepseek-replan-v2.0"
    PROMPT_VERSION_CHAT = "deepseek-chat-v2.0"
    PROMPT_VERSION_RESUME = "deepseek-resume-v2.0"
    PROMPT_VERSION_REPORT = "deepseek-report-v2.0"

    def __init__(self, llm: DeepSeekClient) -> None:
        self.llm = llm

    async def generate_plan(
        self,
        *,
        goal: dict[str, Any],
        target: dict[str, Any] | None,
        profile: dict[str, Any] | None,
        competency: dict[str, Any] | None,
        gap_items: list[dict[str, Any]],
        knowledge_chunks: list[dict[str, Any]],
        replan_context: dict[str, Any] | None = None,
    ) -> PlanGenerationOutcome:
        steps: list[dict[str, Any]] = []
        t0 = time.perf_counter()

        def mark(step: str, detail: str) -> None:
            steps.append(
                {"step": step, "detail": detail, "at": datetime.now(UTC).isoformat()}
            )

        mark("QUEUED", "规划任务已入队，固化输入快照")
        mark("PROFILE_LOADING", "已加载学生档案、能力画像与职业偏好快照")
        mark("RETRIEVING", f"检索到 {len(knowledge_chunks)} 条目标与能力知识依据")

        met_count = sum(1 for item in gap_items if item.get("status") == "SATISFIED")
        total_req = max(len(gap_items), 1)
        match_score = round(min(100.0, max(25.0, (met_count / total_req) * 100.0)), 2)
        unknowns_from_gap = [
            str(item.get("code"))
            for item in gap_items
            if item.get("status") in {"UNKNOWN", "unknown"}
        ]
        sources_from_gap = sorted(
            {
                str(item.get("source") or (target or {}).get("source_name") or "目标库标准")
                for item in gap_items
            }
            | {str(chunk.get("title")) for chunk in knowledge_chunks if chunk.get("title")}
        )
        match_result = {
            "summary": f"共比对 {len(gap_items)} 项要求，已满足 {met_count} 项，待核验 {len(unknowns_from_gap)} 项（仅为能力差距参考，不代表录取概率）",
            "gap_items": gap_items,
        }
        mark("GAP_ANALYZING", match_result["summary"])

        prompt_version = (
            self.PROMPT_VERSION_REPLAN if replan_context else self.PROMPT_VERSION_PLAN
        )
        weekly_hours = float(goal.get("weekly_hours") or 8)
        today = date.today()
        target_date_raw = goal.get("target_date")
        if isinstance(target_date_raw, date):
            deadline = target_date_raw
        elif isinstance(target_date_raw, str) and target_date_raw:
            deadline = date.fromisoformat(target_date_raw)
        else:
            deadline = today + timedelta(days=120)
        if deadline <= today:
            deadline = today + timedelta(days=30)

        # 尝试 DeepSeek 生成 + 校验 + 自修复
        if self.llm.is_configured:
            mark("PLANNING", f"正在调用 {self.llm.model_name} 生成阶段里程碑与任务拆解")
            messages = self._build_plan_messages(
                goal=goal,
                target=target,
                profile=profile,
                competency=competency,
                gap_items=gap_items,
                knowledge_chunks=knowledge_chunks,
                deadline=deadline,
                weekly_hours=weekly_hours,
                replan_context=replan_context,
            )
            token_usage = {"prompt": 0, "completion": 0, "total": 0}
            fallback_reason: str | None = None
            try:
                audit_user = f"student:{goal.get('student_id') or 'anon'}"
                resp = await self.llm.chat(messages, json_mode=True, user=audit_user)
                for k in token_usage:
                    token_usage[k] += resp.token_usage.get(k, 0)
                mark("TASK_DECOMPOSING", "已完成里程碑与周任务结构化拆解")
                parsed, errors = self._parse_and_validate_plan(
                    resp.content, deadline, weekly_hours
                )
                retry_count = 0
                if errors:
                    retry_count = 1
                    mark("VALIDATING", f"首次校验发现 {len(errors)} 项问题，触发模型自动修复")
                    repair_messages = [
                        *messages,
                        {"role": "assistant", "content": resp.content},
                        {
                            "role": "user",
                            "content": (
                                "你刚才输出的 JSON 未通过规则校验，请修复以下问题并仅输出完整合法 JSON："
                                + json.dumps(errors, ensure_ascii=False)
                            ),
                        },
                    ]
                    resp2 = await self.llm.chat(repair_messages, json_mode=True, user=audit_user)
                    for k in token_usage:
                        token_usage[k] += resp2.token_usage.get(k, 0)
                    parsed, errors = self._parse_and_validate_plan(
                        resp2.content, deadline, weekly_hours
                    )

                if parsed is not None and not errors:
                    mark("VALIDATING", "Schema、工时负荷、截止日期与合规词校验全部通过")
                    mark("WAITING_CONFIRMATION", "规划草稿已就绪，等待学生审核确认后激活")
                    merged_sources = sorted(set(parsed.sources) | set(sources_from_gap))
                    merged_unknowns = sorted(set(parsed.unknowns) | set(unknowns_from_gap))
                    plan_content = {
                        "title": parsed.title,
                        "summary": parsed.summary,
                        "weekly_hours": weekly_hours,
                        "draft_tasks": [t.model_dump() for t in parsed.draft_tasks],
                        "risks": parsed.risks
                        or ["规划建议基于当前档案与目标库快照，信息变化时请及时重规划。"],
                        "unknowns": merged_unknowns,
                        "sources": merged_sources,
                        "generation_mode": "AGENT",
                        "model_name": resp.model,
                        "prompt_version": prompt_version,
                    }
                    if replan_context:
                        plan_content["change_summary"] = replan_context.get("change_reason", "")
                    milestones = [m.model_dump() for m in parsed.milestones]
                    return PlanGenerationOutcome(
                        generation_mode="AGENT",
                        model_name=resp.model,
                        prompt_version=prompt_version,
                        fallback_reason=None,
                        token_usage=token_usage,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                        steps=steps,
                        retrieval_sources=knowledge_chunks,
                        match_score=match_score,
                        match_result=match_result,
                        validation_result={
                            "valid": True,
                            "schema_ok": True,
                            "mode": "AGENT",
                            "rule_violations": [],
                            "retry_count": retry_count,
                        },
                        plan_content=plan_content,
                        milestones=milestones,
                        feasibility_score=round(parsed.feasibility_score, 2),
                    )
                fallback_reason = "validation_failed: " + "; ".join(errors[:3])
            except DeepSeekError as exc:
                fallback_reason = f"{exc.code}: {exc.message}"
        else:
            fallback_reason = "missing_api_key"

        # 确定性 Gap 驱动规则兜底
        mark("FALLBACK", f"已启用确定性规则引擎兜底（原因：{fallback_reason}）")
        plan_content, milestones = self._build_rules_fallback(
            goal=goal,
            gap_items=gap_items,
            sources=sources_from_gap,
            unknowns=unknowns_from_gap,
            deadline=deadline,
            weekly_hours=weekly_hours,
            replan_context=replan_context,
        )
        mark("VALIDATING", "规则方案校验通过")
        mark("WAITING_CONFIRMATION", "规划草稿已就绪，等待学生审核确认后激活")
        return PlanGenerationOutcome(
            generation_mode="RULES",
            model_name=self.llm.model_name if self.llm.is_configured else "rules-fallback",
            prompt_version=prompt_version,
            fallback_reason=fallback_reason,
            token_usage={"prompt": 0, "completion": 0, "total": 0},
            latency_ms=int((time.perf_counter() - t0) * 1000),
            steps=steps,
            retrieval_sources=knowledge_chunks,
            match_score=match_score,
            match_result=match_result,
            validation_result={
                "valid": True,
                "schema_ok": True,
                "mode": "RULES",
                "fallback_reason": fallback_reason,
                "rule_violations": [],
                "retry_count": 0,
            },
            plan_content=plan_content,
            milestones=milestones,
            feasibility_score=80.0,
        )

    async def chat(
        self,
        *,
        user_message: str,
        history: list[dict[str, Any]],
        context_summary: dict[str, Any],
        knowledge_chunks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        refs = [
            {
                "doc_id": c.get("doc_id"),
                "title": c.get("title"),
                "source": c.get("source"),
            }
            for c in knowledge_chunks[:4]
        ]
        if self.llm.is_configured:
            system_prompt = (
                "你是高校大学生职业生涯规划 AI 智能体助手（由 DeepSeek 驱动）。"
                "请基于提供的学生档案、能力画像、目标岗位/院校要求和当前规划进度回答问题，"
                "给出可执行、结构化、可核验的建议。\n"
                "严格边界：\n"
                "1. 不得做心理疾病诊断或人格定性；\n"
                "2. 不得承诺或保证录用/录取结果；\n"
                "3. 信息缺失时请明确标注“待核验”，切勿编造官方政策；\n"
                "4. 回答简洁清晰，分点给出下一步可落地的行动建议。"
            )
            messages: list[dict[str, str]] = [
                {"role": "system", "content": system_prompt},
                {
                    "role": "system",
                    "content": "【学生当前数据快照与检索资料】\n"
                    + json.dumps(
                        {"student_context": context_summary, "knowledge": knowledge_chunks},
                        ensure_ascii=False,
                        default=str,
                    ),
                },
            ]
            for turn in history[-8:]:
                role = turn.get("role")
                if role in {"user", "assistant"} and turn.get("content"):
                    messages.append({"role": role, "content": str(turn["content"])})
            messages.append({"role": "user", "content": user_message})
            try:
                resp = await self.llm.chat(messages, json_mode=False, max_tokens=1024)
                return {
                    "reply": resp.content.strip(),
                    "mode": "AGENT",
                    "model_name": resp.model,
                    "token_usage": resp.token_usage,
                    "latency_ms": resp.latency_ms,
                    "refs": refs,
                }
            except DeepSeekError as exc:
                fallback_note = f"（当前模型暂不可用：{exc.message}，已切换规则建议）\n"
        else:
            fallback_note = "（未配置 DeepSeek API Key，当前由规则助手回复）\n"

        goals = context_summary.get("goals") or []
        primary = goals[0]["target_title"] if goals else "你的职业目标"
        reply = (
            f"{fallback_note}"
            f"围绕「{primary}」，建议你按以下三步推进：\n"
            f"1. 核对目标岗位/院校的硬性要求与待核验项，优先补齐核心技能证据；\n"
            f"2. 在“智能规划”页面生成并激活阶段计划，将每周可用时间拆解为可验证的小任务；\n"
            f"3. 每周坚持任务打卡并生成成长周报，根据实际投入动态重规划。"
        )
        return {
            "reply": reply,
            "mode": "RULES",
            "model_name": "rules-fallback",
            "token_usage": {"prompt": 0, "completion": 0, "total": 0},
            "latency_ms": 0,
            "refs": refs,
        }

    async def extract_resume_items(self, text: str) -> tuple[list[dict[str, Any]] | None, str | None]:
        """使用 DeepSeek 抽取简历结构化条目与置信度，失败返回 None 供规则解析兜底。"""
        if not self.llm.is_configured or not text.strip():
            return None, None
        trimmed = text.strip()[:6000]
        messages = [
            {
                "role": "system",
                "content": (
                    "你是高校简历结构化解析助手。请从简历原文中抽取客观的教育、项目、实习、竞赛、技能或证书条目，"
                    "过滤身份证号、家庭住址等无关敏感信息。\n"
                    "仅返回合法 JSON 对象，格式为："
                    '{"items":[{"type":"EDUCATION|PROJECT|INTERNSHIP|CONTEST|SKILL|CERT",'
                    '"competency_code":"programming|data_analysis|communication|project_execution|research_analysis|product_requirements",'
                    '"title":"简短标题","org":"机构/学校","description":"客观描述（含具体产出）",'
                    '"demonstrated_level":1到4整数,"confidence":0到1小数}]}。'
                    "信息模糊的条目请将 confidence 设为 0.5 以下供学生人工核对。"
                ),
            },
            {"role": "user", "content": trimmed},
        ]
        try:
            resp = await self.llm.chat(messages, json_mode=True, temperature=0.1, max_tokens=1500)
            raw = self._extract_json(resp.content)
            parsed = AIResumeOutputSchema.model_validate(raw)
            if not parsed.items:
                return None, None
            return [item.model_dump() for item in parsed.items], resp.model
        except (DeepSeekError, ValidationError, ValueError, json.JSONDecodeError):
            return None, None

    async def advise_weekly_report(
        self,
        *,
        metrics: dict[str, Any],
        tasks_summary: list[dict[str, Any]],
        self_reflection: str | None = None,
    ) -> tuple[str, str, dict[str, Any]]:
        """基于不可篡改的统计事实，使用 DeepSeek 生成周度复盘评语与建议。"""
        if self.llm.is_configured:
            messages = [
                {
                    "role": "system",
                    "content": (
                        "你是高校大学生生涯成长周报复盘顾问。请严格依据给定的真实统计数据撰写 150-300 字的中文复盘与下周建议。\n"
                        "硬性要求：\n"
                        "1. 绝对不能改写或编造任务数、完成数、完成率和工时等事实统计；\n"
                        "2. 不得使用羞辱性或临床诊断表述（禁止出现“懒惰”“人格缺陷”“心理异常”“保证录用”等词）；\n"
                        "3. 输出结构清晰：包含【本周事实回顾】【主要阻碍分析】【下周 2-3 条具体调整建议】。"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "metrics": metrics,
                            "tasks": tasks_summary[:12],
                            "self_reflection": self_reflection or "",
                        },
                        ensure_ascii=False,
                        default=str,
                    ),
                },
            ]
            try:
                resp = await self.llm.chat(messages, json_mode=False, temperature=0.3, max_tokens=600)
                text = resp.content.strip()
                if text and not any(w in text for w in PROHIBITED_WORDING):
                    return (
                        text,
                        "AI",
                        {
                            "model_name": resp.model,
                            "prompt_version": self.PROMPT_VERSION_REPORT,
                            "token_usage": resp.token_usage,
                            "latency_ms": resp.latency_ms,
                        },
                    )
            except DeepSeekError:
                pass

        completed = metrics.get("completed_count", 0)
        total = metrics.get("task_count", 0)
        actual = metrics.get("actual_hours", 0)
        estimated = metrics.get("estimated_hours", 0)
        if total == 0:
            advice = "本周尚未激活或创建任务。建议前往“智能规划”生成并激活阶段方案，或手动添加 1-2 项本周优先行动。"
        elif completed == total:
            advice = f"本周全部 {total} 项任务已完成（实际投入 {actual} / 计划 {estimated} 小时）。建议保持节奏，并将产出沉淀为能力证据。"
        elif completed > 0:
            advice = (
                f"本周完成 {completed}/{total} 项任务（实际投入 {actual} / 计划 {estimated} 小时）。"
                "建议优先收尾剩余 P0 任务，若下周课业较忙可通过“重规划”动态调整周工时。"
            )
        else:
            advice = (
                f"本周 {total} 项任务尚未完成（已记录投入 {actual} 小时）。"
                "建议拆小首项 P0 任务为 30-60 分钟的可完成动作并立即打卡，避免目标停滞。"
            )
        return advice, "RULES", {"model_name": "rules-fallback"}

    def _build_plan_messages(
        self,
        *,
        goal: dict[str, Any],
        target: dict[str, Any] | None,
        profile: dict[str, Any] | None,
        competency: dict[str, Any] | None,
        gap_items: list[dict[str, Any]],
        knowledge_chunks: list[dict[str, Any]],
        deadline: date,
        weekly_hours: float,
        replan_context: dict[str, Any] | None,
    ) -> list[dict[str, str]]:
        today = date.today().isoformat()
        schema_desc = {
            "title": "规划方案标题（如：软件开发工程师 12 周成长规划）",
            "summary": "整体策略摘要（说明依据、重点突破方向与节奏）",
            "feasibility_score": 85,
            "milestones": [
                {
                    "no": 1,
                    "title": "阶段里程碑名称",
                    "start_date": today,
                    "due_date": "YYYY-MM-DD（不得晚于目标截止日）",
                    "acceptance_criteria": ["可第三方核验的验收标准1", "验收标准2"],
                    "depends_on": [],
                }
            ],
            "draft_tasks": [
                {
                    "week_no": 1,
                    "milestone_no": 1,
                    "task_title": "具体可执行任务标题",
                    "task_detail": "步骤与参考方法",
                    "priority": "P0|P1|P2",
                    "estimated_hours": 2.5,
                    "due_date": "YYYY-MM-DD（不得晚于目标截止日）",
                    "acceptance_criteria": "可核验交付物标准",
                    "competency_code": "对应能力编码",
                }
            ],
            "risks": ["结合约束与差距的风险提示"],
            "unknowns": ["尚缺证据、需学生核验的事项"],
            "sources": ["引用的目标要求来源或知识依据标题"],
        }
        system_prompt = (
            "你是高校大学生职业生涯规划智能体（Career Planning Agent）。\n"
            "职责：依据学生档案、胜任力画像、目标岗位/院校要求、能力 Gap 和每周可用工时，生成可执行、可核验的阶段里程碑和周任务草案。\n"
            "硬性约束：\n"
            "1. 仅输出严格合法的 JSON 对象，必须符合给定 Schema；\n"
            "2. 所有里程碑和任务的 due_date 必须在今天（"
            + today
            + "）之后且不得晚于目标截止日（"
            + deadline.isoformat()
            + "）；\n"
            "3. 同一 week_no 下所有任务的 estimated_hours 之和不得超过学生每周可用工时（"
            + str(weekly_hours)
            + " 小时）；\n"
            "4. 生成 3 个递进里程碑和 4-6 个可执行周任务（第 1-3 周为主），每个里程碑和任务都必须包含可核验的 acceptance_criteria；\n"
            "5. 对状态为 UNKNOWN 的能力要求，安排证据核验或短期体验任务，不得当作 0 分；\n"
            "6. 若 student_profile_summary 中包含 assessment_summary（职业兴趣/价值观/工作风格测评结果），请在规划摘要与任务执行方式中结合学生优势倾向给出个性化建议，并在 sources 中注明引用了测评结果；\n"
            "7. 严禁出现违禁词（诊断、保证、必然、确保录用、百分之百、心理疾病、人格缺陷）；不得编造不存在的官方政策。"
        )
        user_payload = {
            "today": today,
            "goal": {
                "target_title": goal.get("target_title"),
                "goal_type": goal.get("goal_type"),
                "target_date": deadline.isoformat(),
                "weekly_hours": weekly_hours,
                "constraints": goal.get("constraints"),
                "hard_constraints": goal.get("hard_constraints"),
                "preference_weights": goal.get("preference_weights"),
            },
            "target_info": {
                "target_name": (target or {}).get("target_name"),
                "target_type": (target or {}).get("target_type"),
                "org_name": (target or {}).get("org_name"),
                "source_name": (target or {}).get("source_name"),
                "verified_at": (target or {}).get("verified_at"),
                "materials": (target or {}).get("materials"),
                "deadlines": (target or {}).get("deadlines"),
            },
            "student_profile_summary": {
                "college_code": (profile or {}).get("college_code"),
                "major_code": (profile or {}).get("major_code"),
                "grade_level": (profile or {}).get("grade_level"),
                "available_hours": (profile or {}).get("available_hours"),
                "skills": (profile or {}).get("skills"),
                "career_preference": (profile or {}).get("career_preference"),
                "assessment_summary": (profile or {}).get("assessment_summary"),
            },
            "competency_summary": (competency or {}).get("dimension_scores"),
            "gap_items": gap_items,
            "retrieved_knowledge": knowledge_chunks,
            "replan_context": replan_context,
            "required_json_schema": schema_desc,
        }
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False, default=str)},
        ]

    def _parse_and_validate_plan(
        self, raw_text: str, deadline: date, weekly_hours: float
    ) -> tuple[AIPlanOutputSchema | None, list[str]]:
        try:
            data = self._extract_json(raw_text)
            parsed = AIPlanOutputSchema.model_validate(data)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            return None, [f"JSON/Schema 校验失败: {exc}"]

        errors: list[str] = []
        all_texts = [parsed.title, parsed.summary, *parsed.risks]
        for m in parsed.milestones:
            all_texts.append(m.title)
            all_texts.extend(m.acceptance_criteria)
            try:
                m_due = date.fromisoformat(m.due_date)
                if m_due > deadline:
                    errors.append(f"里程碑「{m.title}」截止日 {m.due_date} 晚于目标截止日 {deadline}")
            except ValueError:
                errors.append(f"里程碑「{m.title}」日期格式非法: {m.due_date}")

        hours_by_week: dict[int, float] = {}
        for t in parsed.draft_tasks:
            all_texts.extend([t.task_title, t.task_detail, t.acceptance_criteria])
            if t.priority not in {"P0", "P1", "P2"}:
                t.priority = "P1"
            try:
                t_due = date.fromisoformat(t.due_date)
                if t_due > deadline:
                    errors.append(f"任务「{t.task_title}」截止日 {t.due_date} 晚于目标截止日 {deadline}")
            except ValueError:
                errors.append(f"任务「{t.task_title}」日期格式非法: {t.due_date}")
            hours_by_week[t.week_no] = hours_by_week.get(t.week_no, 0.0) + float(t.estimated_hours)

        for week_no, total_h in hours_by_week.items():
            if total_h > weekly_hours + 0.5:
                errors.append(
                    f"第 {week_no} 周任务总工时 {total_h:.1f}h 超过每周可用工时 {weekly_hours:.1f}h"
                )

        joined = " ".join(all_texts)
        hits = [word for word in PROHIBITED_WORDING if word in joined]
        if hits:
            errors.append(f"内容包含禁用表述: {', '.join(hits)}")

        return parsed, errors

    @staticmethod
    def _extract_json(text: str) -> Any:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        return json.loads(cleaned)

    @staticmethod
    def _build_rules_fallback(
        *,
        goal: dict[str, Any],
        gap_items: list[dict[str, Any]],
        sources: list[str],
        unknowns: list[str],
        deadline: date,
        weekly_hours: float,
        replan_context: dict[str, Any] | None,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        today = date.today()
        span = max((deadline - today).days, 21)
        m1_due = (today + timedelta(days=span // 3)).isoformat()
        m2_due = (today + timedelta(days=(span * 2) // 3)).isoformat()
        m3_due = deadline.isoformat()
        milestones = [
            {
                "no": 1,
                "title": "夯实核心能力与证据核验",
                "start_date": today.isoformat(),
                "due_date": m1_due,
                "acceptance_criteria": ["完成核心知识梳理并上传至少 1 份能力佐证材料"],
                "depends_on": [],
            },
            {
                "no": 2,
                "title": "完成代表性项目/科研实践",
                "start_date": m1_due,
                "due_date": m2_due,
                "acceptance_criteria": ["产出可展示的作品集/代码仓库或研究报告"],
                "depends_on": [1],
            },
            {
                "no": 3,
                "title": "完善材料并开展模拟演练",
                "start_date": m2_due,
                "due_date": m3_due,
                "acceptance_criteria": ["完成简历/申请文书定稿及至少 2 次模拟面试复盘"],
                "depends_on": [2],
            },
        ]

        priority_order = {"HARD_UNMET": 0, "DEVELOPABLE_GAP": 1, "UNKNOWN": 2, "SATISFIED": 3}
        actionable = sorted(
            [g for g in gap_items if g.get("status") != "SATISFIED"],
            key=lambda g: (priority_order.get(str(g.get("status")), 2), str(g.get("code"))),
        )
        draft_tasks: list[dict[str, Any]] = []
        if actionable:
            count = min(max(len(actionable), 3), 6)
            per_hour = round(max(min(weekly_hours / min(count, 3), weekly_hours), 0.5), 1)
            for idx, gap in enumerate(actionable[:3], start=1):
                code = str(gap.get("code", "core_skill"))
                is_unknown = str(gap.get("status")) == "UNKNOWN"
                draft_tasks.append(
                    {
                        "week_no": idx,
                        "milestone_no": min(idx, 3),
                        "task_title": (
                            f"核验「{code}」现有能力证据"
                            if is_unknown
                            else f"补齐「{code}」至目标要求等级（L{gap.get('required_level', 3)}）"
                        ),
                        "task_detail": (
                            f"补充与 {code} 相关的课程项目、实习或竞赛证明，并在能力画像页确认。"
                            if is_unknown
                            else f"围绕 {code} 制定专项学习与实践练习，产出可验证成果。"
                        ),
                        "priority": "P0" if idx == 1 else "P1",
                        "estimated_hours": per_hour,
                        "due_date": min(today + timedelta(days=7 * idx), deadline).isoformat(),
                        "acceptance_criteria": f"提交与 {code} 相关的可核验记录或作品链接",
                        "competency_code": code,
                    }
                )
        while len(draft_tasks) < 3:
            idx = len(draft_tasks) + 1
            defaults = [
                ("学习目标岗位/项目核心知识", "梳理目标要求清单并整理学习笔记"),
                ("完成一个可展示的实践成果", "围绕目标方向交付可运行的项目或研究总结"),
                ("复盘进展并更新求职/升学材料", "更新简历与申请材料并完成一次模拟演练"),
            ]
            title, detail = defaults[idx - 1]
            draft_tasks.append(
                {
                    "week_no": idx,
                    "milestone_no": idx,
                    "task_title": title,
                    "task_detail": detail,
                    "priority": "P0" if idx == 1 else "P1",
                    "estimated_hours": round(max(weekly_hours / 3, 0.5), 1),
                    "due_date": min(today + timedelta(days=7 * idx), deadline).isoformat(),
                    "acceptance_criteria": "提交可核验的学习或实践记录",
                    "competency_code": None,
                }
            )

        summary = "按目标截止日期与能力差距倒排，以“证据核验—能力补强—实践演练”形成可执行闭环。"
        if replan_context and replan_context.get("change_reason"):
            summary = f"根据调整原因（{replan_context['change_reason']}）动态重排剩余阶段计划，已保留历史完成记录。"

        plan_content = {
            "title": f"{goal.get('target_title', '职业目标')}成长规划",
            "summary": summary,
            "weekly_hours": weekly_hours,
            "draft_tasks": draft_tasks,
            "risks": ["当前由确定性规则引擎生成，资料或目标变化后请重新评估与调整。"],
            "unknowns": unknowns,
            "sources": sources or ["目标库标准"],
            "generation_mode": "RULES",
            "model_name": "rules-fallback",
            "prompt_version": "rules-v2.0",
        }
        if replan_context:
            plan_content["change_summary"] = replan_context.get("change_reason", "")
        return plan_content, milestones
