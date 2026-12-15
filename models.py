from datetime import datetime
from pydantic import BaseModel, Field, field_validator, model_validator


class LineItem(BaseModel):
    name: str = Field(..., description="Line item name, e.g. Booking Website")
    description: str = Field(..., description="What this line item covers")
    price_min: int = Field(gt=0, description="Minimum price for this item")
    price_max: int = Field(gt=0, description="Maximum price for this item")

    @field_validator("price_max")
    @classmethod
    def max_gte_min(cls, v, info):
        if info.data and "price_min" in info.data and v < info.data["price_min"]:
            raise ValueError("price_max must be >= price_min")
        return v


class ProposalRequest(BaseModel):
    brief: str = Field(min_length=5, description="Client brief describing what they need")
    location: str = Field(default="", description="Location hint for currency detection")


class ProposalResponse(BaseModel):
    client_type: str
    detected_location: str
    currency: str
    project_type: str
    summary: str
    features_list: list[str]
    estimated_price_range: str
    price_min: int = Field(ge=0)
    price_max: int = Field(ge=0)
    timeline_weeks: str
    tech_stack: list[str]
    what_is_included: list[str]
    what_is_not_included: list[str]
    next_questions: list[str]
    proposal_message: str
    line_items: list[LineItem] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=datetime.now)

    @model_validator(mode="after")
    def price_max_gte_min(self):
        if self.price_max < self.price_min:
            raise ValueError("price_max must be >= price_min")
        return self
