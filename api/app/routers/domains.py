"""Custom domains (D1, 06 §C): Settings → Domain. Owner only. Without a Vercel token GET says
`available: false` and the others answer 503, like GitHub push."""

from fastapi import APIRouter, Response

from app.deps import AppSettings, Db, Owner
from app.errors import ApiError
from app.schemas.models import DomainIn, DomainStatus
from app.services import domains

router = APIRouter(tags=["domains"])


@router.get("/sites/{site_id}/domain", response_model=DomainStatus)
async def domain_status(access: Owner, db: Db, settings: AppSettings) -> DomainStatus:
    """The panel polls this while the domain is pending; it's where pending → live happens."""
    return await domains.check(db, access.site, access.user, settings)


@router.post("/sites/{site_id}/domain", response_model=DomainStatus)
async def add_domain(body: DomainIn, access: Owner, db: Db, settings: AppSettings) -> DomainStatus:
    return await domains.attach(db, access.site, access.user, body.domain, settings)


@router.delete("/sites/{site_id}/domain", status_code=204)
async def remove_domain(access: Owner, db: Db, settings: AppSettings) -> Response:
    if not domains.enabled(settings):
        raise ApiError("unavailable", domains.OFF)
    await domains.detach(db, access.site, settings)
    return Response(status_code=204)
