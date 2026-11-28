from fastapi import APIRouter, Depends

from app.api.routers.artifacts import router as artifacts_router
from app.api.routers.avatar_videos import router as avatar_videos_router
from app.api.routers.cards import router as cards_router
from app.api.routers.cliq import router as cliq_router
from app.api.routers.brand_voices import router as brand_voices_router
from app.api.routers.design_system import router as design_system_router
from app.api.routers.codebase import router as codebase_router
from app.api.routers.code_ask import router as code_ask_router
from app.api.routers.comms import router as comms_router
from app.api.routers.competitors import router as competitors_router
from app.api.routers.connections import router as connections_router
from app.api.routers.copilot import router as copilot_router
from app.api.routers.google_calendar import public_router as google_calendar_public_router
from app.api.routers.google_calendar import router as google_calendar_router
from app.api.routers.gmail import public_router as gmail_public_router
from app.api.routers.gmail import router as gmail_router
from app.api.routers.insights import router as insights_router
from app.api.routers.internal import router as internal_router
from app.api.routers.issues import router as issues_router
from app.api.routers.knowledge import router as knowledge_router
from app.api.routers.marketing import router as marketing_router
from app.api.routers.pipelines import router as pipelines_router
from app.api.routers.platform import router as platform_router
from app.api.routers.prd import router as prd_router
from app.api.routers.prototype_preview import router as prototype_preview_router
from app.api.routers.prototypes import router as prototypes_router
from app.api.routers.public import router as public_router
from app.api.routers.release_asks import router as release_asks_router
from app.api.routers.releases import router as releases_router
from app.api.routers.repositories import router as repositories_router
from app.api.routers.sales import router as sales_router
from app.api.routers.sales_evidence import router as sales_evidence_router
from app.api.routers.sales_understanding import router as sales_understanding_router
from app.api.routers.sales_outreach import router as sales_outreach_router
from app.api.routers.sales_library import router as sales_library_router
from app.api.routers.sales_team import router as sales_team_router
from app.api.routers.roadmap import router as roadmap_router
from app.api.routers.session import router as session_router
from app.api.routers.native_auth import router as native_auth_router
from app.api.routers.standup import router as standup_router
from app.api.routers.workspace_admin import router as workspace_admin_router
from app.access import module_gate
from app.auth import current_principal
from app.marketing_mode import require_pm_modules
from app.sales_mode import require_sales

# The sandboxed prototype preview cannot send cookies; its signed link is the credential.
public_router.include_router(prototype_preview_router)
# Signed in but before a workspace (Enter workspace screen): authenticated inside the routes.
public_router.include_router(session_router)
# Our own sign-in (AUTH_MODE=native, AC-4587): login, refresh, logout, password reset. 404 in other modes.
public_router.include_router(native_auth_router)
# Google Calendar OAuth return (personal Sales integration): the signed, single-use state is the credential.
public_router.include_router(google_calendar_public_router)
public_router.include_router(gmail_public_router)

router = APIRouter(dependencies=[Depends(current_principal)])
# Workspace-wide: every route checks its own permission (settings, members, integrations, pipelines).
for _sub in (
    workspace_admin_router,
    internal_router,
    connections_router,
    google_calendar_router,
    gmail_router,
    pipelines_router,
    repositories_router,
    platform_router,
    design_system_router,
    brand_voices_router,
):
    router.include_router(_sub)

# Section modules (app/access.py): reading needs View on the module, any change needs Edit. Finer actions
# (approve, publish, settings) keep their own permission.
for _sub, modules in (
    (marketing_router, ("marketing.launches",)),
    (comms_router, ("marketing.releases",)),
    (artifacts_router, ("marketing.releases",)),
    (releases_router, ("marketing.releases",)),
    (competitors_router, ("marketing.market_watch",)),
    (knowledge_router, ("knowledge.notes",)),
    (avatar_videos_router, ("marketing.avatar_videos",)),
):
    router.include_router(_sub, dependencies=[module_gate(*modules)])

# Product-management modules: 404 in a marketing-only workspace (app/marketing_mode.py), then the module gate.
for _sub, modules in (
    (standup_router, ("product.briefing",)),
    (issues_router, ("product.jira",)),
    (cards_router, ("product.briefing",)),
    (cliq_router, ("product.cliq",)),
    (insights_router, ("product.briefing",)),
    (codebase_router, ("product.codebase",)),
    (prd_router, ("product.prds",)),
    (roadmap_router, ("product.roadmap",)),
    (copilot_router, ("product.briefing",)),
    (release_asks_router, ("product.briefing",)),
    (prototypes_router, ("product.prototypes",)),
):
    router.include_router(_sub, dependencies=[Depends(require_pm_modules), module_gate(*modules)])

# Codebase questions: for everyone who can view the Codebase (asking only reads), also in marketing-only
# workspaces. Indexing checks codebase.manage itself; projects and kept branches live in Settings.
router.include_router(code_ask_router, dependencies=[module_gate("product.codebase", write="view")])

# Sales (docs/sales-plan.md): 404 when internal staff turned the section off (app/sales_mode.py), then the gate.
router.include_router(sales_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])
router.include_router(sales_evidence_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])
router.include_router(sales_understanding_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])
router.include_router(sales_outreach_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])
router.include_router(sales_library_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])
router.include_router(sales_team_router, dependencies=[Depends(require_sales), module_gate("sales.opportunities")])

__all__ = ["router", "public_router"]
