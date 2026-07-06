# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import datetime
import json
import logging
import re
from typing import List, Optional
from pydantic import BaseModel, Field

from google.adk.agents import LlmAgent
from google.adk.apps import App
from google.adk.tools.agent_tool import AgentTool
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset, StdioConnectionParams, StdioServerParameters
from google.adk.workflow import Workflow, START
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.genai import types

from .config import config

# Setup security audit logger
logger = logging.getLogger("hiring_security")
logger.setLevel(logging.INFO)

# Define schemas for input and outputs
class HiringInput(BaseModel):
    resume_text: str = Field(description="The text content of the candidate's resume")
    job_description: str = Field(description="The job description to screen against")

class ScreeningResult(BaseModel):
    candidate_name: str = Field(description="Name of the candidate")
    suitability_score: int = Field(description="Suitability score from 1 to 10")
    summary: str = Field(description="Brief summary of strengths and weaknesses")
    recommendation: str = Field(description="Recommendation: 'strong_match', 'needs_review', or 'reject'")
    interview_questions: List[str] = Field(description="Tailored interview questions if candidate is a strong match or needs review, empty list otherwise")


# Define security checkpoint node (checks for PII, prompt injections, and domain rule)
def security_checkpoint(ctx: Context, node_input: HiringInput) -> Event:
    """Performs PII scrubbing, prompt injection checks, and minimum length verification."""
    resume = node_input.resume_text
    jd = node_input.job_description
    
    # 1. PII Scrubbing (Regex for emails and phone numbers)
    email_pattern = r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+"
    phone_pattern = r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
    
    scrubbed_resume = re.sub(email_pattern, "[REDACTED_EMAIL]", resume)
    scrubbed_resume = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed_resume)
    
    scrubbed_jd = re.sub(email_pattern, "[REDACTED_EMAIL]", jd)
    scrubbed_jd = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed_jd)

    # 2. Prompt Injection Detection (keywords)
    injection_keywords = ["ignore previous instructions", "system prompt", "you are now a", "bypass", "override"]
    is_injection = False
    for kw in injection_keywords:
        if kw in resume.lower() or kw in jd.lower():
            is_injection = True
            break
            
    # 3. Domain-specific rule: minimum resume length check (avoid empty or tiny inputs)
    is_too_short = len(resume.strip()) < 50
    
    # 4. Audit logging
    audit_data = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "session_id": ctx.session.id,
        "pii_detected": scrubbed_resume != resume or scrubbed_jd != jd,
        "injection_detected": is_injection,
        "too_short": is_too_short,
    }
    
    if is_injection:
        audit_data["severity"] = "CRITICAL"
        audit_data["message"] = "Possible prompt injection detected!"
        logger.warning(json.dumps(audit_data))
        return Event(output="Security Error: Prompt injection detected.", route="invalid")
        
    if is_too_short:
        audit_data["severity"] = "WARNING"
        audit_data["message"] = "Candidate resume is too short."
        logger.warning(json.dumps(audit_data))
        return Event(output="Security Error: Resume must be at least 50 characters long.", route="invalid")
        
    audit_data["severity"] = "INFO"
    audit_data["message"] = "Security checks passed successfully."
    logger.info(json.dumps(audit_data))
    
    # Forward the sanitized inputs to the orchestrator as a prompt
    formatted_prompt = f"Candidate Resume:\n{scrubbed_resume}\n\nJob Description:\n{scrubbed_jd}"
    return Event(output=formatted_prompt, route="valid")


# Define security event handler node
def security_event_handler(node_input: str) -> Event:
    """Outputs a warning for security violations."""
    yield Event(content=types.Content(
        role="model",
        parts=[types.Part.from_text(text=f"⚠️ **Security Violation**: {node_input}")]
    ))
    yield Event(output={"error": node_input})


# Initialize MCP Toolset to connect to our local stdio MCP server
mcp_toolset = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="uv",
            args=["run", "python", "-m", "app.mcp_server"]
        )
    )
)

# Initialize sub-agents
resume_screener = LlmAgent(
    name="resume_screener",
    model=config.model,
    instruction="""You are an expert recruitment screening assistant. 
    Analyze the candidate's resume against the job description.
    Use the get_role_benchmarks tool to understand the standard requirements for the role.
    Identify:
    1. Key matching skills and strengths.
    2. Missing skills or gaps.
    Give a summary of your screening analysis and a score from 1-10.
    Provide a clear recommendation: 'strong_match', 'needs_review', or 'reject'.""",
    tools=[mcp_toolset]
)

interview_planner = LlmAgent(
    name="interview_planner",
    model=config.model,
    instruction="""You are an experienced interviewer.
    Based on the candidate resume, job description, and screening feedback,
    generate 3 to 5 behavior-based interview questions to verify their strengths
    and dig deeper into any identified gaps. Be specific and contextual."""
)

# Wrap sub-agents as tools
resume_screener_tool = AgentTool(agent=resume_screener)
interview_planner_tool = AgentTool(agent=interview_planner)

# Initialize parent orchestrator agent
hiring_orchestrator = LlmAgent(
    name="hiring_orchestrator",
    model=config.model,
    instruction="""You are the hiring team lead orchestrating candidate screening.
    Your task is to screen a candidate for a role.
    
    1. Call the resume_screener tool to analyze the candidate's resume against the job description.
    2. If the recommendation is 'strong_match' or 'needs_review', call the interview_planner tool with the screening feedback to generate tailored interview questions.
    3. Call the log_screening_audit tool to log the screening outcome details.
    4. Construct and return a final JSON output matching the ScreeningResult schema. 
       - candidate_name: extract from resume (default 'Candidate')
       - suitability_score: score from the screener
       - summary: summary of findings
       - recommendation: recommendation from the screener
       - interview_questions: list of questions generated, or empty list if reject.
       
    Make sure you call the tools to do the screening, planning, and logging; do not make up the details yourself.""",
    tools=[resume_screener_tool, interview_planner_tool, mcp_toolset],
    sub_agents=[resume_screener, interview_planner],
    output_schema=ScreeningResult,
    output_key="screening_result"
)


# Define evaluation gate node
def evaluation_gate(node_input: dict) -> Event:
    """Evaluates orchestrator recommendation and routes the candidate accordingly."""
    rec = node_input.get("recommendation") if isinstance(node_input, dict) else getattr(node_input, "recommendation", "")
    rec = str(rec).lower().strip()
    
    if "strong_match" in rec or "strong" in rec:
        return Event(output=node_input, route="strong_match")
    elif "reject" in rec:
        return Event(output=node_input, route="reject")
    else:
        return Event(output=node_input, route="needs_review")


# Define action nodes
def auto_approve_node(node_input: dict) -> dict:
    """Node for candidate auto-approval."""
    result = node_input if isinstance(node_input, dict) else node_input.model_dump()
    return {
        "status": "APPROVED",
        "decision_by": "System Auto-Approve",
        "screening": result
    }

def reject_node(node_input: dict) -> dict:
    """Node for candidate auto-rejection."""
    result = node_input if isinstance(node_input, dict) else node_input.model_dump()
    return {
        "status": "REJECTED",
        "decision_by": "System Auto-Reject",
        "screening": result
    }

async def hitl_review_node(ctx: Context, node_input: dict):
    """Node for recruiter human-in-the-loop (HITL) review."""
    if not ctx.resume_inputs or "recruiter_decision" not in ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="recruiter_decision",
            message="The candidate requires manual review. Should we approve them for an interview? (Reply with 'yes' or 'no')"
        )
        return
        
    decision = ctx.resume_inputs["recruiter_decision"].strip().lower()
    result = node_input if isinstance(node_input, dict) else node_input.model_dump()
    
    if "yes" in decision or "approve" in decision:
        yield Event(output={
            "status": "APPROVED",
            "decision_by": f"Recruiter Review (Approved)",
            "screening": result
        })
    else:
        yield Event(output={
            "status": "REJECTED",
            "decision_by": f"Recruiter Review (Rejected)",
            "screening": result
        })


# Define final decision formatting node
def final_decision_node(node_input: dict):
    """Formats and displays the final decision for the recruiter."""
    status = node_input.get("status", "UNKNOWN")
    decision_by = node_input.get("decision_by", "Unknown")
    screening = node_input.get("screening", {})
    
    candidate = screening.get("candidate_name", "Candidate")
    score = screening.get("suitability_score", 0)
    summary = screening.get("summary", "")
    questions = screening.get("interview_questions", [])
    
    q_str = "\n".join([f"- {q}" for q in questions]) if questions else "None generated."
    
    report = f"""# Final Decision: **{status}**
**Decision Made By**: {decision_by}

### Candidate Screening Report
* **Candidate**: {candidate}
* **Suitability Score**: {score}/10
* **Summary**: {summary}

### Custom Interview Questions
{q_str}
"""
    yield Event(content=types.Content(
        role="model",
        parts=[types.Part.from_text(text=report)]
    ))
    yield Event(output=node_input)


# Construct workflow edges (ensuring NO duplicate edges between same nodes)
edges = [
    (START, security_checkpoint),
    (security_checkpoint, {"valid": hiring_orchestrator, "invalid": security_event_handler}),
    (hiring_orchestrator, evaluation_gate),
    (evaluation_gate, {"strong_match": auto_approve_node, "reject": reject_node, "needs_review": hitl_review_node}),
    (auto_approve_node, final_decision_node),
    (reject_node, final_decision_node),
    (hitl_review_node, final_decision_node),
]

# Define root agent workflow
root_agent = Workflow(
    name="hiring_workflow",
    description="Orchestrates candidate screening and interview questions generation",
    edges=edges,
    input_schema=HiringInput,
)

# App wrapping the workflow
app = App(
    root_agent=root_agent,
    name="app",
)
