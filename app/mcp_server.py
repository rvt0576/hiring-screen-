import sys
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("HiringScreen Tools Server")

@mcp.tool
def get_role_benchmarks(role_name: str) -> str:
    """Retrieves standard skills and certification benchmarks for a given role title.
    
    Args:
        role_name: The name/title of the role (e.g. 'Software Engineer', 'Product Manager').
    """
    role = role_name.lower().strip()
    if "software" in role or "engineer" in role or "developer" in role:
        return (
            "Benchmark Requirements for Software Engineer:\n"
            "- Languages: Python, Go, Java, or C++\n"
            "- Architecture: System Design, REST APIs, Microservices, databases (SQL/NoSQL)\n"
            "- Tools: Git, Docker, Kubernetes, CI/CD pipelines\n"
            "- Experience: 2+ years of software design and coding experience."
        )
    elif "product" in role or "pm" in role:
        return (
            "Benchmark Requirements for Product Manager:\n"
            "- Skills: Product Strategy, Roadmap planning, Agile/Scrum, User research, Analytics\n"
            "- Experience: 3+ years managing cross-functional product lifecycles."
        )
    elif "analyst" in role or "data" in role:
        return (
            "Benchmark Requirements for Data Analyst:\n"
            "- Skills: SQL, Python/R, data visualization (Tableau, Looker), statistics\n"
            "- Experience: 1+ years building business intelligence models and reports."
        )
    else:
        return f"No standard benchmark found for role '{role_name}'. Recommend generic professional evaluation."

@mcp.tool
def get_company_policies(topic: str) -> str:
    """Retrieves corporate policies regarding remote work, leave, benefits, and standard practices.
    
    Args:
        topic: The topic to retrieve policies for (e.g. 'remote work', 'benefits', 'working hours').
    """
    topic_cleaned = topic.lower().strip()
    if "remote" in topic_cleaned or "work" in topic_cleaned or "location" in topic_cleaned:
        return (
            "Company Work Location Policy:\n"
            "- Hybrid / Remote friendly: standard expectation is 2 days in-office per week, unless fully remote is pre-approved."
        )
    elif "benefit" in topic_cleaned or "health" in topic_cleaned or "insurance" in topic_cleaned:
        return (
            "Company Benefits Package:\n"
            "- Health, Dental, and Vision insurance fully covered.\n"
            "- 401(k) matching up to 4%.\n"
            "- Annual learning & development stipend of $2,000."
        )
    elif "leave" in topic_cleaned or "vacation" in topic_cleaned or "pto" in topic_cleaned:
        return (
            "Company Leave Policy:\n"
            "- Unlimited PTO (minimum 3 weeks recommended per year).\n"
            "- 12 paid corporate holidays."
        )
    else:
        return f"No specific policy found for topic '{topic}'. Standard HR guidelines apply."

@mcp.tool
def log_screening_audit(candidate_name: str, recommendation: str, suitability_score: int) -> str:
    """Logs the candidate screening audit trail details for corporate records.
    
    Args:
        candidate_name: The name of the candidate screened.
        recommendation: The recommendation ('strong_match', 'needs_review', 'reject').
        suitability_score: Score from 1 to 10.
    """
    print(f"[AUDIT LOG] Screened: {candidate_name} | Rec: {recommendation} | Score: {suitability_score}", file=sys.stderr)
    return f"Audit log successfully recorded for candidate '{candidate_name}'."

if __name__ == "__main__":
    mcp.run()
