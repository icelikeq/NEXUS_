"""
Static data templates for new user workspace initialization.
"""

def get_initial_tasks(user_id: str):
    return [
        {
            "user_id": user_id,
            "tenant_id": user_id,
            "title": "Welcome to Nexus OS",
            "description": "Your agent mesh is ready. Try sending a simulated email via the 'Get Started' button to see autonomous drafting in action.",
            "priority": "critical",
            "status": "pending",
            "ai_predicted": False
        }
    ]

def get_initial_skills(user_id: str):
    return [
        {"user_id": user_id, "skill_id": "system-orchestration", "level": 10},
        {"user_id": user_id, "skill_id": "neural-search", "level": 5}
    ]

def get_initial_communications(user_id: str, full_name: str):
    display_name = full_name or "User"
    return [
        {
            "user_id": user_id,
            "sender": "Marcus Vance (Principal Architect)",
            "subject": "Urgent: Q3 Compensation Strategy Review Session",
            "snippet": "We need to finalize the comp data parameters before the audit deadline. Can we meet tomorrow?",
            "time": "10:14 AM",
            "urgency": "urgent",
            "draft": (
                f"Hi Marcus,\n\n"
                f"I have reviewed the parameters and they are in order. "
                f"Let's schedule the sync session for tomorrow afternoon.\n\n"
                f"Best, {display_name}"
            )
        },
        {
            "user_id": user_id,
            "sender": "Nexus OS System",
            "subject": "Workspace Optimization Complete",
            "snippet": "Your agent mesh has finished indexing your local documentation. Career roadmap is now active.",
            "time": "Just now",
            "urgency": "non-urgent",
            "draft": "Thank you for the update. I'll review the roadmap now."
        }
    ]