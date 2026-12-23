"""Security hardening: resource ownership and PostgreSQL RLS.

Revision ID: 0002_security_hardening
Revises: 0001_current_app
Create Date: 2026-12-24
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_security_hardening"
down_revision = "0001_current_app"
branch_labels = None
depends_on = None


APP_TABLES = (
    "users",
    "workspaces",
    "projects",
    "tasks",
    "agent_runs",
    "evaluations",
    "github_repos",
)

POLICIES = {
    "users": (
        "users_select_self_or_login",
        "users_insert_registration",
        "users_update_self_or_login",
        "users_delete_self",
    ),
    "workspaces": (
        "workspaces_select_owner_or_public",
        "workspaces_insert_owner",
        "workspaces_update_owner",
        "workspaces_delete_owner",
    ),
    "projects": (
        "projects_select_visible",
        "projects_insert_owner",
        "projects_update_owner",
        "projects_delete_owner",
    ),
    "tasks": (
        "tasks_select_visible_project",
        "tasks_insert_project_owner",
        "tasks_update_project_owner",
        "tasks_delete_project_owner",
    ),
    "agent_runs": (
        "agent_runs_select_owner_or_project",
        "agent_runs_insert_owner",
        "agent_runs_update_owner_or_project",
        "agent_runs_delete_owner_or_project",
    ),
    "evaluations": (
        "evaluations_select_owner",
        "evaluations_insert_owner",
        "evaluations_update_owner",
        "evaluations_delete_owner",
    ),
    "github_repos": (
        "github_repos_select_owner_or_project",
        "github_repos_insert_owner",
        "github_repos_update_owner_or_project",
        "github_repos_delete_owner_or_project",
    ),
}


def upgrade() -> None:
    for table in ("agent_runs", "evaluations", "github_repos"):
        op.add_column(table, sa.Column("owner_id", sa.Integer(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_owner_id_users",
            table,
            "users",
            ["owner_id"],
            ["id"],
        )
        op.create_index(f"ix_{table}_owner_id", table, ["owner_id"], unique=False)

    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.current_app_user_id()
        RETURNS integer
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog
        AS $$
            SELECT NULLIF(current_setting('app.current_user_id', true), '')::integer
        $$
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.current_app_username()
        RETURNS text
        LANGUAGE sql
        STABLE
        SET search_path = pg_catalog
        AS $$
            SELECT NULLIF(current_setting('app.auth_username', true), '')
        $$
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.current_app_user_id() FROM PUBLIC")
    op.execute("REVOKE ALL ON FUNCTION public.current_app_username() FROM PUBLIC")

    for table in APP_TABLES:
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY")

    # users: global identities, but the runtime role can only see its own row
    # or the row being looked up for login/token validation.
    op.execute(
        """
        CREATE POLICY users_select_self_or_login ON public.users
        FOR SELECT USING (
            id = public.current_app_user_id()
            OR username = public.current_app_username()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_insert_registration ON public.users
        FOR INSERT WITH CHECK (
            public.current_app_username() IS NOT NULL
            AND username = public.current_app_username()
            AND role = 'viewer'
            AND is_active = true
            AND disabled = false
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_update_self_or_login ON public.users
        FOR UPDATE USING (
            id = public.current_app_user_id()
            OR username = public.current_app_username()
        )
        WITH CHECK (
            id = public.current_app_user_id()
            OR username = public.current_app_username()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY users_delete_self ON public.users
        FOR DELETE USING (id = public.current_app_user_id())
        """
    )

    # workspaces: owner has full access; public workspaces are readable only
    # when an authenticated identity is present in the transaction.
    op.execute(
        """
        CREATE POLICY workspaces_select_owner_or_public ON public.workspaces
        FOR SELECT USING (
            owner_id = public.current_app_user_id()
            OR (
                is_private = false
                AND public.current_app_user_id() IS NOT NULL
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_insert_owner ON public.workspaces
        FOR INSERT WITH CHECK (owner_id = public.current_app_user_id())
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_update_owner ON public.workspaces
        FOR UPDATE USING (owner_id = public.current_app_user_id())
        WITH CHECK (owner_id = public.current_app_user_id())
        """
    )
    op.execute(
        """
        CREATE POLICY workspaces_delete_owner ON public.workspaces
        FOR DELETE USING (owner_id = public.current_app_user_id())
        """
    )

    # projects: visible to project owner, workspace owner, or as a public
    # project in a public workspace (no workspace is treated as public scope).
    op.execute(
        """
        CREATE POLICY projects_select_visible ON public.projects
        FOR SELECT USING (
            owner_id = public.current_app_user_id()
            OR EXISTS (
                SELECT 1 FROM public.workspaces w
                WHERE w.id = projects.workspace_id
                  AND w.owner_id = public.current_app_user_id()
            )
            OR (
                is_private = false
                AND public.current_app_user_id() IS NOT NULL
                AND (
                    workspace_id IS NULL
                    OR EXISTS (
                        SELECT 1 FROM public.workspaces w
                        WHERE w.id = projects.workspace_id
                          AND w.is_private = false
                    )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY projects_insert_owner ON public.projects
        FOR INSERT WITH CHECK (
            owner_id = public.current_app_user_id()
            AND (
                workspace_id IS NULL
                OR EXISTS (
                    SELECT 1 FROM public.workspaces w
                    WHERE w.id = projects.workspace_id
                      AND w.owner_id = public.current_app_user_id()
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY projects_update_owner ON public.projects
        FOR UPDATE USING (
            owner_id = public.current_app_user_id()
            OR EXISTS (
                SELECT 1 FROM public.workspaces w
                WHERE w.id = projects.workspace_id
                  AND w.owner_id = public.current_app_user_id()
            )
        )
        WITH CHECK (
            owner_id = public.current_app_user_id()
            OR EXISTS (
                SELECT 1 FROM public.workspaces w
                WHERE w.id = projects.workspace_id
                  AND w.owner_id = public.current_app_user_id()
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY projects_delete_owner ON public.projects
        FOR DELETE USING (
            owner_id = public.current_app_user_id()
            OR EXISTS (
                SELECT 1 FROM public.workspaces w
                WHERE w.id = projects.workspace_id
                  AND w.owner_id = public.current_app_user_id()
            )
        )
        """
    )

    # tasks: visibility follows the parent project visibility; owners/assignees
    # of tasks without a project can see their own projectless tasks.
    op.execute(
        """
        CREATE POLICY tasks_select_visible_project ON public.tasks
        FOR SELECT USING (
            (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM public.projects p
                    WHERE p.id = tasks.project_id
                )
            )
            OR (
                project_id IS NULL
                AND public.current_app_user_id() IS NOT NULL
                AND (
                    owner_id = public.current_app_user_id()
                    OR assignee_id = public.current_app_user_id()
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY tasks_insert_project_owner ON public.tasks
        FOR INSERT WITH CHECK (
            owner_id = public.current_app_user_id()
            AND (
                project_id IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = tasks.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY tasks_update_project_owner ON public.tasks
        FOR UPDATE USING (
            owner_id = public.current_app_user_id()
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = tasks.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        WITH CHECK (
            owner_id = public.current_app_user_id()
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = tasks.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY tasks_delete_project_owner ON public.tasks
        FOR DELETE USING (
            owner_id = public.current_app_user_id()
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = tasks.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )

    # evaluations: strict per-user ownership. Legacy rows with NULL owner_id
    # are intentionally invisible to the runtime role (not a cross-user leak).
    op.execute(
        """
        CREATE POLICY evaluations_select_owner ON public.evaluations
        FOR SELECT USING (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY evaluations_insert_owner ON public.evaluations
        FOR INSERT WITH CHECK (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY evaluations_update_owner ON public.evaluations
        FOR UPDATE USING (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
        )
        WITH CHECK (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
        )
        """
    )
    op.execute(
        """
        CREATE POLICY evaluations_delete_owner ON public.evaluations
        FOR DELETE USING (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
        )
        """
    )

    # agent_runs: owner, or readable through a visible project.
    op.execute(
        """
        CREATE POLICY agent_runs_select_owner_or_project ON public.agent_runs
        FOR SELECT USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM public.projects p
                    WHERE p.id = agent_runs.project_id
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY agent_runs_insert_owner ON public.agent_runs
        FOR INSERT WITH CHECK (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
            AND (
                project_id IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = agent_runs.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY agent_runs_update_owner_or_project ON public.agent_runs
        FOR UPDATE USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = agent_runs.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        WITH CHECK (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = agent_runs.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY agent_runs_delete_owner_or_project ON public.agent_runs
        FOR DELETE USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = agent_runs.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )

    # github_repos: owner, or readable through a visible project.
    op.execute(
        """
        CREATE POLICY github_repos_select_owner_or_project ON public.github_repos
        FOR SELECT USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM public.projects p
                    WHERE p.id = github_repos.project_id
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY github_repos_insert_owner ON public.github_repos
        FOR INSERT WITH CHECK (
            public.current_app_user_id() IS NOT NULL
            AND owner_id = public.current_app_user_id()
            AND (
                project_id IS NULL
                OR EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = github_repos.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY github_repos_update_owner_or_project ON public.github_repos
        FOR UPDATE USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = github_repos.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        WITH CHECK (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = github_repos.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )
    op.execute(
        """
        CREATE POLICY github_repos_delete_owner_or_project ON public.github_repos
        FOR DELETE USING (
            (
                public.current_app_user_id() IS NOT NULL
                AND owner_id = public.current_app_user_id()
            )
            OR (
                project_id IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM public.projects p
                    LEFT JOIN public.workspaces w ON w.id = p.workspace_id
                    WHERE p.id = github_repos.project_id
                      AND (
                          p.owner_id = public.current_app_user_id()
                          OR w.owner_id = public.current_app_user_id()
                      )
                )
            )
        )
        """
    )


def downgrade() -> None:
    for table, policies in POLICIES.items():
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON public.{table}")
        op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP FUNCTION IF EXISTS public.current_app_username()")
    op.execute("DROP FUNCTION IF EXISTS public.current_app_user_id()")

    for table in ("agent_runs", "evaluations", "github_repos"):
        op.drop_index(f"ix_{table}_owner_id", table_name=table)
        op.drop_constraint(f"fk_{table}_owner_id_users", table, type_="foreignkey")
        op.drop_column(table, "owner_id")
