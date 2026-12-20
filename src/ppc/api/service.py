"""What answers /analyze: the Phase 3 mock, or a real model bundle + its policy (D-049, D-050).

The real path: image → ImageDetector (ONNX encoder + calibrated head) → per-category scores
→ the policy engine on the configured policy file → findings for every category whose rule
fired. While the served model reads the image only, a policy that names a `caption_baseline`
also gets the caption read by the keyword baseline (D-095): per category the higher of the
two scores, with evidence image, caption or both, and the policy's caption rules.

Startup fails loudly when the bundle does not verify or the policy's categories differ from
the model's: a silent fallback to the mock would misreport what the demo shows.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi import HTTPException

from ppc.api import mock
from ppc.api.categories import category_results
from ppc.api.schemas import AnalyzeResponse, Finding, ModalityView, Span
from ppc.api.settings import REPO, Settings
from ppc.api.upload import Upload
from ppc.models.keyword import NAME as KW
from ppc.models.keyword import KeywordBaseline
from ppc.policy.engine import CategoryScore, Decision, decide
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
        self.keywords: KeywordBaseline | None = None
        if self.detector and self.policy.caption_baseline:
            self.keywords = KeywordBaseline.load(REPO / self.policy.caption_baseline)
            if set(self.keywords.categories) != set(self.policy.categories):
                raise bundle.BundleError(
                    f"caption baseline {self.keywords.version} categories differ from policy "
                    f"{self.policy.version}"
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

    def _image_thresholds(self) -> dict[str, float]:
        """Lowest threshold of the rules that act on image evidence, per category."""
        out: dict[str, float] = {}
        for r in self.policy.rules:
            if "image" in r.when.evidence:
                out[r.category] = min(out.get(r.category, 1.0), r.when.score_at_least)
        return out

    def _findings(self, d: Decision, spans: dict[str, list[tuple[int, int]]]) -> list[Finding]:
        return [
            Finding(
                category=f.category,
                score=f.score,
                evidence=f.evidence,
                caption_spans=[Span(start=a, end=b) for a, b in spans.get(f.category, [])]
                if f.evidence in ("caption", "both")
                else [],
                rule_id=f.rule_id,
                reason=f.reason,
            )
            for f in sorted(d.findings, key=lambda f: -f.score)
            if f.action != "no_warning"
        ]

    def analyze(self, up: Upload, read_caption: bool = True) -> AnalyzeResponse:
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
        kw = self.keywords if read_caption and (up.caption or "").strip() else None
        spans = kw.spans(up.caption) if kw else {}
        thr = self._image_thresholds()
        scores = []
        for c, s in raw.items():
            if c in spans:  # the caption names it: score 1, image evidence kept if it also fires
                ev = "both" if s >= thr.get(c, 1.0) else "caption"
                scores.append(CategoryScore(category=c, score=1.0, evidence=ev))
            else:
                scores.append(CategoryScore(category=c, score=s, evidence="image"))
        d = decide(self.policy, scores, up.policy_on)
        return AnalyzeResponse(
            action=d.action,
            policy_on=up.policy_on,
            policy_version=d.policy_version,
            detector=up.variant,
            mock=False,
            model=self.detector.name,
            findings=self._findings(d, spans),
            categories=category_results(self.policy, scores, d),
            inputs_checked=["image", "caption"] if kw else ["image"],
            caption_baseline=f"{kw.name} {kw.version}" if kw else None,
        )

    def _caption_view(self, up: Upload) -> ModalityView:
        """The keyword baseline alone on the caption (shown as KW, never as M2)."""
        kb = self.keywords
        assert kb is not None
        spans = kb.spans(up.caption or "")
        scores = [
            CategoryScore(category=c, score=v, evidence="caption")
            for c, v in kb.scores(up.caption or "").items()
        ]
        d = decide(self.policy, scores, up.policy_on)
        return ModalityView(
            view="caption",
            detector=KW,
            available=True,
            reason="Caption keyword baseline (a word list, not a trained model); "
            "the caption model M2 is not trained yet.",
            action=d.action,
            findings=self._findings(d, spans),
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
            if (
                view == "caption"
                and self.keywords
                and self.detector
                and "M2" not in self.detector.variants
            ):
                out.append(self._caption_view(up))
                continue
            if view == "image" and self.keywords and up.variant == "M1":
                # the main answer may include the caption baseline; the image view must not
                r, reason = self.analyze(up, read_caption=False), None
            elif variant == up.variant:
                r = main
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
