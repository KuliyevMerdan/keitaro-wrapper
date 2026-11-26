from pydantic import BaseModel, Field

from app.services.shares import ShareRow


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200, examples=["campaign1"])
    geo: str | list[str] = Field(examples=["MX, AU, RO"])
    offer_id: int = Field(gt=0)
    domain_id: int | None = Field(default=None, gt=0)
    group_id: int | None = Field(default=None, gt=0)
    traffic_source_id: int | None = Field(default=None, gt=0)


class OfferShare(BaseModel):
    offer_id: int = Field(gt=0)
    share: int = Field(ge=0, le=100)
    pinned: bool = False
    removed: bool = False

    def to_row(self) -> ShareRow:
        return ShareRow(offer_id=self.offer_id, share=self.share, pinned=self.pinned, removed=self.removed)


class BaseShare(BaseModel):
    offer_id: int
    share: int


class RebalanceRequest(BaseModel):
    offers: list[OfferShare]


class PushRequest(BaseModel):
    offers: list[OfferShare]
    # Каким поток был при загрузке страницы; None — не проверять
    base: list[BaseShare] | None = None


class PinRequest(BaseModel):
    pinned: bool
    share: int = Field(default=0, ge=0, le=100)
