# Submission Write-Up: hiring-screen

## Problem Statement
In recruitment, screening high volumes of resumes against specialized job requirements is time-consuming and subjective. Recruiters need a secure, automated way to triage candidates, benchmark their skills against industry standards, formulate tailored behavioral interview questions to probe specific gaps, and involve a human in the loop for borderline cases—all while protecting candidate PII and defending against prompt injection attacks.

## Solution Architecture
The `hiring-screen` agent uses a secure, multi-agent workflow graph to manage candidate evaluation:

```mermaid
graph TD
    START[START Node] --> SecCheck[Security Checkpoint Node]
    SecCheck -->|valid| Orch[Hiring Orchestrator Agent]
    SecCheck -->|invalid| SecEvent[Security Event Handler]
    
    subgraph Multi-Agent System
        Orch -->|calls via AgentTool| Screener[Resume Screener Sub-Agent]
        Orch -->|calls via AgentTool| Planner[Interview Planner Sub-Agent]
    end
    
    subgraph MCP Server
        Screener -->|uses tool| Bench[get_role_benchmarks]
        Orch -->|uses tool| Policies[get_company_policies]
        Orch -->|uses tool| Audit[log_screening_audit]
    end

    Orch --> Eval[Evaluation Gate Node]
    Eval -->|strong_match| AutoApp[Auto Approve Node]
    Eval -->|reject| Reject[Auto Reject Node]
    Eval -->|needs_review| HITL[HITL Review Node]
    
    HITL -->|Recruiter response| Final[Final Decision Node]
    AutoApp --> Final
    Reject --> Final
```

## Concepts Used

- **ADK Workflow Graph API (ADK 2.0)**: Coordinates function nodes and sub-agents using a deterministic state graph defined in [app/agent.py](file:///c:/Users/vrt14/OneDrive/Desktop/adk-workspace%201/hiring-screen/app/agent.py#L258-L270).
- **LlmAgent**: Used for specialized sub-agents (`resume_screener`, `interview_planner`) and the supervisor `hiring_orchestrator` in [app/agent.py](file:///c:/Users/vrt14/OneDrive/Desktop/adk-workspace%201/hiring-screen/app/agent.py#L125-L188).
- **AgentTool**: Wraps sub-agents as callable tools so the orchestrator can delegate screening tasks dynamically in [app/agent.py](file:///c:/Users/vrt14/OneDrive/Desktop/adk-workspace%201/hiring-screen/app/agent.py#L140-L141).
- **MCP Server**: An stdio-based server implemented in [app/mcp_server.py](file:///c:/Users/vrt14/OneDrive/Desktop/adk-workspace%201/hiring-screen/app/mcp_server.py) providing tools to fetch benchmarks, verify HR policies, and log audit entries.
- **Security Checkpoint Node**: A dedicated `security_checkpoint` function node sanitizing inputs and validating policies before running the LLMs, defined in [app/agent.py](file:///c:/Users/vrt14/OneDrive/Desktop/adk-workspace%201/hiring-screen/app/agent.py#L49-L99).
- **Agents CLI**: Project scaffolded and managed using the `agents-cli` workspace tool.

## Security Design

1. **PII Scrubbing**: Before passing resume data to LLM models, a regex scrubber redacts email addresses and phone numbers.
2. **Prompt Injection Mitigation**: Detects malicious keywords like `ignore previous instructions` and routes the execution to a non-LLM alert handler.
3. **Structured Audit Logging**: Logs details of every check (timestamp, severity level, and compliance metrics) to python standard logging, ensuring traceability.
4. **Domain Rule Validation**: Imposes a minimum text length of 50 characters to prevent processing empty or junk files.

## MCP Server Design

- `get_role_benchmarks`: Retrieves industry-standard skill benchmarks for technical/non-technical roles, allowing the screener to make factual comparisons.
- `get_company_policies`: Allows the agents to consult corporate policies (benefits, remote work expectations) during evaluation.
- `log_screening_audit`: Records a secure log entry of candidate screening outcomes to ensure audit compliance.

## HITL Flow
Candidates falling in the borderline range (suitability score 4-7, recommendation `needs_review`) trigger the `hitl_review_node`. The workflow halts, yielding a `RequestInput` object. The recruiter is presented with a dialog in the playground UI to approve or reject the candidate. Upon reply, the workflow resumes and logs the human recruiter's decision.

## Demo Walkthrough

1. **Auto-Approve Scenario**: Screen a candidate matching all skills (Python, Git, Docker, REST, System Design). The agent benchmarks them using MCP, marks them as a `strong_match`, and auto-approves.
2. **recruiter Review Scenario**: Screen a junior candidate with partial skills. The workflow pauses in the UI at `hitl_review_node`. Replying with `yes` resumes the graph and completes the screening.
3. **Security Blocking**: Send a prompt injection. The security checkpoint node halts the process and outputs a warning.

## Impact / Value Statement
`hiring-screen` shortens time-to-hire by automating initial resume vetting, while guaranteeing data security, policy compliance, and giving recruiters full human control over borderline decisions.
