from collections import Counter
from dataclasses import dataclass, field


@dataclass
class CollectionOutcome:
    account_id: str
    outcome: str
    reason: str
    document_id: str | None = None
    review_id: str | None = None
    details: dict | None = None


@dataclass(frozen=True)
class CollectRequest:
    month: str
    account_ids: tuple[str, ...]
    dry_run: bool = False


@dataclass
class RunSummary:
    run_id: str
    started_at: str
    completed_at: str
    outcomes: list[dict]
    coverage: list[dict]
    interrupted: bool = False
    schema_version: int = 1
    account_ids: list[str] = field(default_factory=list)

    @property
    def counts(self):
        return dict(Counter(item["outcome"] for item in self.outcomes))

    @property
    def account_results(self):
        """Per selected account: what was stored, found again, left for review, and whether the run failed."""
        results = []
        for account_id in self.account_ids:
            items = [item for item in self.outcomes if item["account_id"] == account_id]
            source_items=[item for item in self.outcomes if not item['account_id'] and account_id in (item.get('details') or {}).get('candidate_account_ids',[])]
            failure = next((item for item in items+source_items if item["outcome"] in ("failed", "auth_required")), None)
            stored = [item for item in items if item["document_id"] and item["outcome"] in ("saved", "review_required")]
            if failure:
                status, reason = failure["outcome"], failure["reason"]
            elif items or source_items:
                status, reason = "completed", None
            else:
                status, reason = "no_matches", None
            results.append(dict(
                account_id=account_id, status=status, reason=reason,
                saved=len(stored),
                metadata_review=sum(item["outcome"] == "review_required" and (item.get("details") or {}).get("metadata_review",not item["reason"].startswith("pdf_")) for item in stored),
                structural_review=sum(item["outcome"] == "review_required" and ((item.get("details") or {}).get("pdf_validation",{}).get("structure")=="accessible_with_warnings" or (item.get("details") or {}).get("pdf_validation",{}).get("text_status")=="failed") for item in stored),
                duplicate=sum(item["outcome"] == "duplicate" for item in items),
                review=sum(item["outcome"] == "review_required" and not item["document_id"] for item in items+source_items),
                skipped=sum(item["outcome"] == "skipped" for item in items),
                manual=sum(item["outcome"] == "manual_required" for item in items),
            ))
            if not results[-1]["structural_review"]:
                results[-1].pop("structural_review")
        return results
