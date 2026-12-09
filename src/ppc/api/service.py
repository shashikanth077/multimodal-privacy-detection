"""What answers /analyze: the Phase 3 mock, or a real model bundle + its policy (D-049, D-050).

The real path: image → ImageDetector (ONNX encoder + calibrated head) → per-category scores
→ the policy engine on the configured policy file → findings for every category whose rule
fired. Startup fails loudly when the bundle does not verify or the policy's categories differ
from the model's: a silent fallback to the mock would misreport what the demo shows.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi import HTTPException

from ppc.api import mock
from ppc.api.categories import category_results
from ppc.api.schemas import AnalyzeResponse, Finding, ModalityView
from ppc.api.settings import Settings
from ppc.api.upload import Upload
from ppc.policy.engine import CategoryScore, decide
from ppc.policy.schema import Policy
from ppc.serving import bundle
from ppc.serving.detector import ImageDetector


class Service:
    def __init__(self, settings: Settings):
        self.detector: ImageDetector | None = None
        self.policy: Policy = Policy.load(settings.policy_path)
        if settings.model_dir or settings.model:
            folder = (
                Path(settings.model_dir)
                if settings.model_dir
                else bundle.fetch_blob(
                    settings.model_blob_url, settings.model, Path(settings.model_cache)
                )
            )
            self.detector = ImageDetector(folder)
            if set(self.policy.categories) != set(self.detector.categories):
                raise bundle.BundleError(
                    f"policy {self.policy.version} categories differ from model "
                    f"{self.detector.name}: set PPC_POLICY_FILE to the model's policy"
                )

    @property
    def model(self) -> str | None:
        return self.detector.name if self.detector else None

    @property
    def variants(self) -> list[str]:
        return list(self.detector.variants) if self.detector else ["M1", "M2", "M3", "M4"]

    @property
    def served_policy(self) -> Policy:
        """The policy /analyze applies right now (shown read-only by GET /policy)."""
        return self.policy if self.detector else mock.load_policy()

    @property
    def policy_version(self) -> str:
        return self.served_policy.version

    def analyze(self, up: Upload) -> AnalyzeResponse:
        if self.detector is None:
            return mock.analyze(up.image, up.caption, up.variant, up.policy_on)
        if up.variant not in self.detector.variants:
            raise HTTPException(
                409,
                f"Detector {up.variant} is not available yet: it needs the "
                f"frozen thesis labels (labels-v1). Available: "
                f"{', '.join(self.detector.variants)}.",
            )
        raw = self.detector.predict(up.image)
        scores = [CategoryScore(category=c, score=s, evidence="image") for c, s in raw.items()]
        d = decide(self.policy, scores, up.policy_on)
        findings = [
            Finding(
                category=f.category,
                score=f.score,
                evidence=f.evidence,
                rule_id=f.rule_id,
                reason=f.reason,
            )
            for f in sorted(d.findings, key=lambda f: -f.score)
            if f.action != "no_warning"
        ]
        return AnalyzeResponse(
            action=d.action,
            policy_on=up.policy_on,
            policy_version=d.policy_version,
            detector=up.variant,
            mock=False,
            model=self.detector.name,
            findings=findings,
            categories=category_results(self.policy, scores, d),
        )

    def compare(self, up: Upload, main: AnalyzeResponse) -> list[ModalityView]:
        """Image-only (M1), caption-only (M2) and combined views of the same upload (D-072).

        Each view runs the same detector path and the same policy as /analyze. A detector the
        server does not serve gives `available: false` with the server's own reason.
        """
        combined = up.variant if up.variant in ("M3", "M4") else "M4"
        out = []
        for view, variant in (("image", "M1"), ("caption", "M2"), ("combined", combined)):
            if variant == up.variant:
                r: AnalyzeResponse | None = main
                reason = None
            else:
                try:
                    r, reason = self.analyze(replace(up, variant=variant)), None
                except HTTPException as e:
                    r, reason = None, str(e.detail)
            if r is None:
                out.append(
                    ModalityView(view=view, detector=variant, available=False, reason=reason)
                )
            else:
                out.append(
                    ModalityView(
                        view=view,
                        detector=variant,
                        available=True,
                        action=r.action,
                        findings=r.findings,
                        categories=r.categories,
                    )
                )
        return out
