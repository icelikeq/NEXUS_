"""seed department actions

Revision ID: 001_seed_department_actions
Revises: 
Create Date: 2026-06-18 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '001_seed_department_actions'
down_revision = None # Replace with your previous revision ID if applicable
branch_labels = None
depends_on = None

def upgrade():
    # Create an ad-hoc table reference for the bulk insert operation
    department_actions_table = sa.table(
        'department_actions',
        sa.column('department', sa.String),
        sa.column('action_id', sa.String),
        sa.column('output_title_template', sa.String),
        sa.column('result_template', sa.String)
    )

    op.bulk_insert(department_actions_table, [
        {
            "department": "hr",
            "action_id": "jd-gen",
            "output_title_template": "Drafted Job Description: {context_input}",
            "result_template": "### Role: {context_input}\n\n**Core Competencies Required:**\n* Strategic communication and cross-team alignment\n* Proven compliance management within business operational guardrails\n\n**Key Responsibilities:**\n* Architect onboarding workflows that seamlessly align with internal department parameters.\n* Manage employee relation cycles and documentation standards."
        },
        {
            "department": "hr",
            "action_id": "review-assist",
            "output_title_template": "Performance Review Draft: {context_input}",
            "result_template": "### Performance Assessment: {context_input}\n\n**Key Achievements:**\n* Demonstrated high velocity in delivering department milestones.\n* Effectively navigated cross-functional project requirements.\n\n**Areas for Development:**\n* Focus on scaling technical mentorship for junior peers.\n* Strategic alignment with long-term infrastructure objectives."
        },
        {
            "department": "accounting",
            "action_id": "policy-audit",
            "output_title_template": "Expense Compliance Audit Complete",
            "result_template": "### Audit Report: Internal Discrepancy Verification\n\n* **Analyzed Parameter:** {context_input}\n* **Compliance Status:** [FLAGGED] Verification Needed\n* **Flagged Action Item:** Found a mismatch between historical vendor billing logs and the latest policy caps. Manual intervention is recommended before final closing sign-off."
        },
        {
            "department": "accounting",
            "action_id": "month-close",
            "output_title_template": "Month-End Closing Sequence Initiated",
            "result_template": "### Checklist for Period Ending: {context_input}\n\n1. Reconcile intercompany accounts and eliminate intercompany balances.\n2. Review and record depreciation and amortization expenses.\n3. Perform final analytical review of the income statement and balance sheet."
        },
        {
            "department": "it",
            "action_id": "kb-search",
            "output_title_template": "Incident Guide: {context_input}",
            "result_template": "### Resolution Checklist for '{context_input}'\n\n1. Check the local cluster ingress gateway controller logs to ensure correct route parsing.\n2. Ensure all deployment environment configurations are completely synced with the target repository configurations.\n3. Clear the distributed service cache keys if replication delay is detected."
        },
        {
            "department": "it",
            "action_id": "saas-audit",
            "output_title_template": "SaaS Stack Utilization Audit",
            "result_template": "### License Report: {context_input}\n\n* **Total Provisioned Licenses:** 250\n* **Active Users (Last 30 Days):** 180\n* **Potential Savings:** Flagged 70 underutilized accounts. Total projected savings: $2,100 / month."
        },
        {
            "department": "engineering",
            "action_id": "api-gen",
            "output_title_template": "API Schema Blueprint: {context_input}",
            "result_template": "### Schema Definition: {context_input}\n\n```json\n{{\n  \"type\": \"object\",\n  \"properties\": {{\n    \"id\": {{ \"type\": \"string\", \"format\": \"uuid\" }},\n    \"tenant_id\": {{ \"type\": \"string\" }},\n    \"created_at\": {{ \"type\": \"string\", \"format\": \"date-time\" }}\n  }},\n  \"required\": [\"id\", \"tenant_id\"]\n}}\n```"
        },
        {
            "department": "engineering",
            "action_id": "log-analyzer",
            "output_title_template": "Log Pattern Intelligence Report",
            "result_template": "### Pattern Analysis for: {context_input}\n\n* **Detected Anomaly:** Frequency of 504 Gateway Timeout increased by 15%.\n* **Likely Root Cause:** Latency detected in the distributed cache layer (Redis cluster).\n* **Recommended Action:** Scale the Redis read replicas and verify connection pooling limits."
        }
    ])

def downgrade():
    op.execute(
        "DELETE FROM department_actions WHERE action_id IN ('jd-gen', 'review-assist', 'policy-audit', 'month-close', 'kb-search', 'saas-audit', 'api-gen', 'log-analyzer')"
    )