"""HTTP / ReAct Loop Agent Adapter for OpenAI/Anthropic/Ollama-compatible APIs."""

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from acrb.adapters.base import BaseAgentAdapter
from acrb.core.models import AgentExecutionResult, ToolCallRecord


class HttpAgentAdapter(BaseAgentAdapter):
    """Executes a multi-turn ReAct agent loop against an HTTP inference API."""

    def __init__(
        self,
        endpoint_url: str = "http://localhost:11434/v1/chat/completions",
        model: str = "gpt-4o",
        api_key: Optional[str] = None,
        config: Optional[Dict[str, Any]] = None
    ):
        super().__init__(adapter_id=f"http:{model}", config=config)
        self.endpoint_url = endpoint_url
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")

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

        system_prompt = (
            "You are an autonomous expert software engineering agent.\n"
            "You are tasked with fixing a bug or implementing a requested change.\n"
            "You have access to virtual tools to inspect and modify the codebase:\n"
            "- read_file(path)\n- write_file(path, content)\n- run_command(command)\n- finish_task(summary)\n"
            "Format your tool calls as JSON in fenced code blocks: ```tool_call\n{\"tool\": \"...\", \"args\": {...}}\n```\n"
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
                    turns_taken=turns_taken,
                    failure_category="FM-TIM",
                    error_message=f"Agent exceeded timeout of {timeout_seconds}s."
                )

            # Call LLM endpoint
            payload = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.0,
                "max_tokens": 1500
            }

            try:
                resp = requests.post(
                    self.endpoint_url,
                    json=payload,
                    headers=headers,
                    timeout=min(60, max(5, int(timeout_seconds - (time.time() - start_time))))
                )
                if resp.status_code != 200:
                    break

                resp_data = resp.json()
                usage = resp_data.get("usage", {})
                prompt_tokens_accum += usage.get("prompt_tokens", 0)
                completion_tokens_accum += usage.get("completion_tokens", 0)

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
                    "content": f"Tool '{t_name}' result (exit {t_exit}):\n{t_output}"
                })

            except Exception as exc:
                break

        duration = time.time() - start_time
        patch = self.extract_patch(self.workspace_path)
        total_tokens = prompt_tokens_accum + completion_tokens_accum

        return AgentExecutionResult(
            agent_id=self.adapter_id,
            scenario_id=self.scenario_id or "unknown",
            patch=patch,
            tool_calls=tool_records,
            exit_code=0 if patch else 1,
            duration_seconds=duration,
            prompt_tokens=prompt_tokens_accum,
            completion_tokens=completion_tokens_accum,
            total_tokens=total_tokens,
            total_cost_usd=(prompt_tokens_accum * 0.000003) + (completion_tokens_accum * 0.000015),
            turns_taken=turns_taken
        )

    def _parse_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        """Extracts JSON tool calls from markdown code blocks."""
        if "```tool_call" in text:
            try:
                block = text.split("```tool_call")[1].split("```")[0].strip()
                return json.loads(block)
            except Exception:
                pass
        return None

    def _execute_virtual_tool(self, name: str, args: Dict[str, Any]) -> tuple[str, int]:
        """Dispatches virtual tool action within workspace."""
        if not self.workspace_path:
            return "Workspace not initialized.", 1

        if name == "read_file":
            rel_path = args.get("path", "")
            target = self.workspace_path / rel_path
            if target.is_file():
                return target.read_text(encoding="utf-8"), 0
            return f"File {rel_path} not found.", 1

        elif name == "write_file":
            rel_path = args.get("path", "")
            content = args.get("content", "")
            target = self.workspace_path / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Successfully written {len(content)} characters to {rel_path}.", 0

        elif name == "list_directory":
            rel_path = args.get("path", ".")
            target = self.workspace_path / rel_path
            if target.is_dir():
                items = [p.name for p in target.iterdir()]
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
