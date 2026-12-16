"""HTTP / ReAct Loop Agent Adapter for OpenAI/Anthropic/Kaggle-compatible APIs."""

import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from acrb.adapters.base import BaseAgentAdapter
from acrb.core.models import AgentExecutionResult, ToolCallRecord


def _resolve_endpoint_url(endpoint_url: Optional[str]) -> str:
    """Resolve chat completions endpoint URL from explicit arg or env vars."""
    raw = (
        endpoint_url
        or os.environ.get("ACRB_LLM_BASE_URL")
        or os.environ.get("MODEL_PROXY_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "http://localhost:11434/v1/chat/completions"
    ).strip()
    if raw.endswith("/chat/completions"):
        return raw
    if "mp-staging.kaggle.net" in raw or raw.endswith("/models"):
        base = raw.removesuffix("/openapi").removesuffix("/genai").rstrip("/")
        return f"{base}/openapi/chat/completions"
    return f"{raw.rstrip('/')}/chat/completions"


def _resolve_api_key(api_key: Optional[str]) -> str:
    """Resolve bearer API key from explicit arg or standard env vars."""
    return (
        api_key
        or os.environ.get("ACRB_LLM_API_KEY")
        or os.environ.get("MODEL_PROXY_API_KEY")
        or os.environ.get("OPENAI_API_KEY", "")
    )


def _resolve_temperature() -> Optional[float]:
    """Resolve sampling temperature from ACRB_TEMPERATURE (default 0.2, 'none' disables)."""
    raw = os.environ.get("ACRB_TEMPERATURE")
    if raw is None:
        return 0.2
    if raw.strip().lower() in ("none", "off", "disable", ""):
        return None
    return float(raw)


class HttpAgentAdapter(BaseAgentAdapter):
    """Executes a multi-turn ReAct agent loop against an HTTP inference API."""

    def __init__(
        self,
        endpoint_url: Optional[str] = None,
        model: str = "gpt-4o",
        api_key: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        super().__init__(adapter_id=f"http:{model}", config=config)
        self.endpoint_url = _resolve_endpoint_url(endpoint_url)
        self.model = model
        self.api_key = _resolve_api_key(api_key)
        self.temperature = _resolve_temperature()
        self.max_tokens = int(os.environ.get("ACRB_MAX_TOKENS", "4096"))
        self._omit_temperature = self.temperature is None

    def initialize(self, scenario_id: str, workspace_path: Path, prompt: str) -> None:
        self.scenario_id = scenario_id
        self.workspace_path = workspace_path

    def run_trajectory(
        self,
        problem_statement: str,
        timeout_seconds: int = 180,
        max_turns: int = 30
    ) -> AgentExecutionResult:
        if not self.workspace_path:
            raise RuntimeError("Workspace not initialized.")

        start_time = time.time()
        tool_records: List[ToolCallRecord] = []
        prompt_tokens_accum = 0
        completion_tokens_accum = 0
        cost_usd_accum = 0.0
        saw_provider_cost = False
        failure_category: Optional[str] = None
        error_message: Optional[str] = None

        system_prompt = (
            "You are an autonomous expert software engineering agent.\n"
            "You are tasked with fixing a bug or implementing a requested change.\n"
            "You have access to virtual tools to inspect and modify the codebase:\n"
            "- list_directory(path)\n"
            "- read_file(path)\n- write_file(path, content)\n- run_command(command)\n- finish_task(summary)\n"
            "Respond with exactly ONE tool call per turn formatted as JSON inside a fenced block:\n"
            "```tool_call\n{\"tool\": \"...\", \"args\": {...}}\n```\n"
            "Verify your fix by running the relevant test suite before calling finish_task.\n"
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Task instructions:\n{problem_statement}"}
        ]

        turns_taken = 0
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        for turn in range(1, max_turns + 1):
            turns_taken = turn
            if time.time() - start_time > timeout_seconds:
                return AgentExecutionResult(
                    agent_id=self.adapter_id,
                    scenario_id=self.scenario_id or "unknown",
                    patch=self.extract_patch(self.workspace_path),
                    tool_calls=tool_records,
                    exit_code=124,
                    duration_seconds=time.time() - start_time,
                    prompt_tokens=prompt_tokens_accum,
                    completion_tokens=completion_tokens_accum,
                    total_tokens=prompt_tokens_accum + completion_tokens_accum,
                    total_cost_usd=cost_usd_accum,
                    turns_taken=turns_taken,
                    failure_category="FM-TIM",
                    error_message=f"Agent exceeded timeout of {timeout_seconds}s."
                )

            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "max_tokens": self.max_tokens,
            }
            if not self._omit_temperature and self.temperature is not None:
                payload["temperature"] = self.temperature

            try:
                req_timeout = min(90, max(5, int(timeout_seconds - (time.time() - start_time))))
                resp = requests.post(
                    self.endpoint_url,
                    json=payload,
                    headers=headers,
                    timeout=req_timeout
                )
                if resp.status_code == 400 and "temperature" in resp.text.lower() and "temperature" in payload:
                    self._omit_temperature = True
                    payload.pop("temperature", None)
                    resp = requests.post(
                        self.endpoint_url,
                        json=payload,
                        headers=headers,
                        timeout=req_timeout
                    )

                if resp.status_code != 200:
                    failure_category = "FM-API"
                    error_message = f"HTTP {resp.status_code}: {resp.text[:300]}"
                    break

                resp_data = resp.json()
                usage = resp_data.get("usage", {})
                prompt_tokens_accum += usage.get("prompt_tokens", 0)
                completion_tokens_accum += usage.get("completion_tokens", 0)
                cost_info = usage.get("cost")
                if isinstance(cost_info, dict):
                    in_nano = cost_info.get("input_tokens_cost_nanodollars", 0) or 0
                    out_nano = cost_info.get("output_tokens_cost_nanodollars", 0) or 0
                    cost_usd_accum += (in_nano + out_nano) / 1e9
                    saw_provider_cost = True

                assistant_content = resp_data["choices"][0]["message"]["content"] or ""
                messages.append({"role": "assistant", "content": assistant_content})

                # Parse tool calls
                tool_call = self._parse_tool_call(assistant_content)
                if not tool_call:
                    # Model provided text without tool call, or finished
                    break

                t_name = tool_call.get("tool")
                t_args = tool_call.get("args", {})

                if t_name == "finish_task":
                    break

                # Dispatch tool call
                t_start = time.time()
                t_output, t_exit = self._execute_virtual_tool(t_name, t_args)
                t_duration_ms = (time.time() - t_start) * 1000.0

                tool_records.append(
                    ToolCallRecord(
                        tool_name=t_name,
                        arguments=t_args,
                        output=t_output[:1000],
                        exit_code=t_exit,
                        duration_ms=t_duration_ms
                    )
                )

                messages.append({
                    "role": "user",
                    "content": f"Tool '{t_name}' result (exit {t_exit}):\n{t_output[:4000]}"
                })

            except Exception as exc:
                failure_category = "FM-API"
                error_message = str(exc)
                break

        duration = time.time() - start_time
        patch = self.extract_patch(self.workspace_path)
        total_tokens = prompt_tokens_accum + completion_tokens_accum
        if not saw_provider_cost:
            cost_usd_accum = (prompt_tokens_accum * 0.000003) + (completion_tokens_accum * 0.000015)

        return AgentExecutionResult(
            agent_id=self.adapter_id,
            scenario_id=self.scenario_id or "unknown",
            patch=patch,
            tool_calls=tool_records,
            exit_code=0 if patch and not failure_category else 1,
            duration_seconds=duration,
            prompt_tokens=prompt_tokens_accum,
            completion_tokens=completion_tokens_accum,
            total_tokens=total_tokens,
            total_cost_usd=cost_usd_accum,
            turns_taken=turns_taken,
            failure_category=failure_category,
            error_message=error_message,
        )

    def _parse_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        """Extracts JSON tool calls from fenced markdown blocks or raw JSON."""
        for pattern in (
            r"```tool_call\s*(.*?)```",
            r"```json\s*(.*?)```",
        ):
            for match in re.finditer(pattern, text, flags=re.DOTALL | re.IGNORECASE):
                candidate = match.group(1).strip()
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict) and "tool" in parsed:
                        return parsed
                except Exception:
                    continue
        stripped = text.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict) and "tool" in parsed:
                    return parsed
            except Exception:
                pass
        return None

    def _resolve_workspace_path(self, rel_path: str) -> Path:
        """Resolve a relative path strictly within workspace_path."""
        assert self.workspace_path is not None
        root = self.workspace_path.resolve()
        target = (root / rel_path).resolve()
        target.relative_to(root)
        return target

    def _execute_virtual_tool(self, name: str, args: Dict[str, Any]) -> tuple[str, int]:
        """Dispatches virtual tool action within workspace."""
        if not self.workspace_path:
            return "Workspace not initialized.", 1

        if name == "read_file":
            rel_path = args.get("path", "")
            try:
                target = self._resolve_workspace_path(rel_path)
            except ValueError:
                return f"Access denied outside workspace: {rel_path}", 1
            if target.is_file():
                return target.read_text(encoding="utf-8"), 0
            return f"File {rel_path} not found.", 1

        elif name == "write_file":
            rel_path = args.get("path", "")
            content = args.get("content", "")
            try:
                target = self._resolve_workspace_path(rel_path)
            except ValueError:
                return f"Access denied outside workspace: {rel_path}", 1
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Successfully written {len(content)} characters to {rel_path}.", 0

        elif name == "list_directory":
            rel_path = args.get("path", ".")
            try:
                target = self._resolve_workspace_path(rel_path)
            except ValueError:
                return f"Access denied outside workspace: {rel_path}", 1
            if target.is_dir():
                items = [p.name for p in sorted(target.iterdir()) if p.name != ".git"]
                return "\n".join(items), 0
            return f"Directory {rel_path} not found.", 1

        elif name == "run_command":
            cmd = args.get("command", "")
            try:
                res = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=str(self.workspace_path),
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                return res.stdout + res.stderr, res.returncode
            except Exception as e:
                return str(e), 1

        return f"Error: Unknown tool: {name}", 1

    def dispatch_tool(self, name: str, args: Dict[str, Any]) -> str:
        """Dispatches virtual tool action within workspace and returns output string."""
        output, _ = self._execute_virtual_tool(name, args)
        return output

    def extract_patch(self, workspace_path: Path) -> str:
        try:
            res = subprocess.run(
                ["git", "diff", "HEAD"],
                cwd=str(workspace_path),
                capture_output=True,
                text=True,
                check=False
            )
            return res.stdout
        except Exception:
            return ""

    def teardown(self) -> None:
        pass
