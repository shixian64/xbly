"""Personal plans and focus records. Supervision orders are a separate domain."""
from __future__ import annotations

from ..client import ApiResult, ProtocolClient


class PlannerAPI:
    def __init__(self, client: ProtocolClient):
        self.c = client

    def _post(self, action: str, **fields: str) -> ApiResult:
        return self.c.request(
            self.c.url(action), fields, timeout=8, _allow_reauth=False, follow_redirects=False,
        )

    def day(self, date: str) -> ApiResult:
        return self._post("getDatePlan", uid=self.c.session.uid, date_ymd=date)

    def categories(self) -> ApiResult:
        return self._post("getPlanTypeByUid", uid=self.c.session.uid)

    def new_category(self, name: str) -> ApiResult:
        return self._post("newPlanType", uid=self.c.session.uid, type=name, order="0")

    def create(self, date: str, category: str, title: str) -> ApiResult:
        return self._post(
            "drawUpAPlan", uid=self.c.session.uid, supervisor_id="0", type=category,
            date_ymd=date, title=title, description="",
        )

    def edit_text(self, plan_id: str, date: str, category: str, title: str, description: str) -> ApiResult:
        return self._post(
            "updateAPlan", id=plan_id, type=category, title=title, date_ymd=date,
            description=description, postpicture="",
        )

    def change_completion(self, plan_id: str, previous_end: str) -> ApiResult:
        # The Android list sends the original end_time, not its visual placeholder.
        return self._post("completePlanById", id=plan_id, end_time=previous_end)

    def delete(self, plan_id: str) -> ApiResult:
        return self._post("deletePlanById", id=plan_id)

    def statistics(self) -> ApiResult:
        return self._post("getAllStatisticsByUid", uid=self.c.session.uid)

    def sessions(self, date: str) -> ApiResult:
        return self._post("getConcentrationByUid", uid=self.c.session.uid, date_ymd=date)

    def save_focus(self, plan_id: str, title: str, seconds: int) -> ApiResult:
        return self._post(
            "submitConcentration", uid=self.c.session.uid, plan_id=plan_id, title=title, during=str(seconds),
        )
