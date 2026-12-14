"""Deterministic article ranking, deduplication and source diversity rules."""

import datetime
import re
from typing import List, Optional
from zoneinfo import ZoneInfo

from better_morning.config import LLMSettings
from better_morning.models import Article
from better_morning.memory.search_memory import SearchMemory
from better_morning.memory.feedback_memory import FeedbackMemory
from better_morning.article_utils import (
    estimate_article_quality_signals,
    extract_domain,
    extract_topic_keywords,
    impact_keyword_score,
    infer_source_scores,
    title_similarity,
)


PAYWALL_CONTENT_MARKERS = (
    "almost there... register to read",
    "almost there ... register to read",
    "register to read",
    "member-only story",
    "member only story",
    "subscribe to read",
    "sign in to continue",
    "log in to continue",
    "create an account to continue",
    "complete digital access",
    "explore more offers",
    "terms & conditions apply",
    "performing security verification",
    "reviewing the security of your connection",
    "error code - cg000",
    "verification successful. waiting for",
    "this website uses a security service",
    "checking if the site connection is secure",
    "verify you are human",
    "verify you are not a bot",
    "enable javascript and cookies to continue",
)


class ArticleSelector:
    def __init__(self, settings: LLMSettings):
        self.settings = settings

    def source_scores(self, article: Article) -> tuple[int, int]:
        domain = extract_domain(str(article.link))
        credibility_override = getattr(article, "credibility_tier", None)
        readership_override = getattr(article, "readership_tier", None)
        return infer_source_scores(
            domain=domain,
            feed_name=article.feed_name,
            credibility_override=credibility_override,
            readership_override=readership_override,
        )

    def _coverage_cluster_size(
        self,
        article: Article,
        peer_articles: Optional[List[Article]] = None,
    ) -> int:
        if not peer_articles:
            return 1
        article_topics = set(extract_topic_keywords(article.title, article.summary))
        article_domain = extract_domain(str(article.link))
        cluster_domains = {article_domain}
        cluster_size = 1
        for peer in peer_articles:
            if peer.id == article.id:
                continue
            similarity = title_similarity(article.title, peer.title)
            peer_topics = set(extract_topic_keywords(peer.title, peer.summary))
            topic_overlap = len(article_topics & peer_topics)
            if similarity >= 0.42 or topic_overlap >= 2:
                cluster_size += 1
                cluster_domains.add(extract_domain(str(peer.link)))
        # Cross-source resonance matters more than many copies from one place.
        return min(cluster_size + max(0, len(cluster_domains) - 1), 6)

    def priority_score(
        self,
        article: Article,
        search_memory: Optional[SearchMemory] = None,
        peer_articles: Optional[List[Article]] = None,
        feedback_memory: Optional[FeedbackMemory] = None,
    ) -> float:
        credibility, readership = self.source_scores(article)
        speculative, low_signal = estimate_article_quality_signals(
            article.title, article.summary
        )

        recency_score = 0.0
        if article.published_date:
            try:
                hours_old = max(
                    0.0,
                    (
                        datetime.datetime.now(datetime.timezone.utc)
                        - article.published_date.astimezone(datetime.timezone.utc)
                    ).total_seconds()
                    / 3600,
                )
                # A softer decay works better for a weekly editorial lens than a daily sprint.
                recency_score = max(0.0, 2.0 - min(hours_old / 72, 2.0))
            except Exception:
                recency_score = 0.0

        summary_len = len((article.summary or "").split())
        information_density = min(summary_len / 80, 1.5)
        impact_score = impact_keyword_score(article.title, article.summary)
        coverage_cluster_size = self._coverage_cluster_size(article, peer_articles)
        coverage_score = min(3.0, max(0, coverage_cluster_size - 1) * 0.75)

        score = (
            credibility * 3.0
            + readership * 2.0
            + recency_score
            + information_density
            + impact_score
            + coverage_score
        )
        if speculative:
            score -= 2.0
        if low_signal:
            score -= 4.0
        if search_memory is not None:
            score += search_memory.article_memory_score(article)
        if feedback_memory is not None:
            score += feedback_memory.article_feedback_score(article)
        return score

    def prepare_candidates(
        self,
        articles: List[Article],
        search_memory: Optional[SearchMemory] = None,
        feedback_memory: Optional[FeedbackMemory] = None,
    ) -> List[Article]:
        ranked = []
        for article in articles:
            if feedback_memory is not None and feedback_memory.article_is_blocked(article):
                print(f"Skipping blocked candidate via feedback memory: '{article.title}'")
                continue
            credibility, readership = self.source_scores(article)
            speculative, low_signal = estimate_article_quality_signals(
                article.title, article.summary
            )

            # Hard gate obviously weak candidates before they reach the expensive LLM step.
            if low_signal and credibility <= 2:
                print(f"Skipping low-signal candidate: '{article.title}'")
                continue
            if speculative and credibility <= 2 and readership <= 1:
                print(f"Skipping low-trust speculative candidate: '{article.title}'")
                continue

            ranked.append(
                (
                    self.priority_score(
                        article,
                        search_memory,
                        peer_articles=articles,
                        feedback_memory=feedback_memory,
                    ),
                    article,
                )
            )

        ranked.sort(
            key=lambda item: (item[0], item[1].published_date),
            reverse=True,
        )

        deduped: List[Article] = []
        for _, article in ranked:
            if any(
                title_similarity(article.title, existing.title) >= 0.72
                for existing in deduped
            ):
                print(f"Deduplicating repeated story candidate: '{article.title}'")
                continue
            deduped.append(article)

        return deduped

    def _ashare_review_day(self, article: Article) -> Optional[str]:
        title = article.title
        if "ETF" in title.upper() or any(word in title for word in ("美股", "港股", "日股", "韩股")):
            return None
        if any(word in title for word in ("A股", "沪指", "上证", "深证", "创业板", "市场点评")) and any(
            word in title for word in ("收评", "收盘", "收涨", "收跌", "市场点评", "午评", "午后", "尾盘")
        ):
            return article.published_date.astimezone(ZoneInfo("Asia/Shanghai")).date().isoformat()
        return None

    def _article_cluster_matches(
        self,
        article: Article,
        existing: Article,
    ) -> bool:
        review_day = self._ashare_review_day(article)
        if review_day and review_day == self._ashare_review_day(existing):
            return True
        similarity = title_similarity(article.title, existing.title)
        if similarity >= 0.72:
            return True

        return False

    def is_strong_duplicate(
        self,
        article: Article,
        existing: Article,
    ) -> bool:
        review_day = self._ashare_review_day(article)
        if review_day and review_day == self._ashare_review_day(existing):
            return True
        return title_similarity(article.title, existing.title) >= 0.72

    def build_editorial_mix(
        self,
        articles: List[Article],
    ) -> List[Article]:
        articles = [
            article for article in articles if self.has_usable_source_content(article)
        ]

        ranked = sorted(
            articles,
            key=lambda article: self.priority_score(
                article,
                peer_articles=articles,
            ),
            reverse=True,
        )

        distinct_sources = {
            extract_domain(str(article.link))
            for article in ranked
        }
        source_cap = 2
        cluster_cap = 1
        target_count = min(
            len(ranked),
            max(self.settings.n_most_important_news + 3, self.settings.n_most_important_news * 2),
        )
        source_cap = max(
            source_cap,
            (target_count + max(1, len(distinct_sources)) - 1)
            // max(1, len(distinct_sources)),
        )
        if self.settings.fill_to_target:
            source_cap = max(source_cap, (target_count + 1) // 2)

        selected: List[Article] = []
        deferred: List[Article] = []
        source_counts: dict[str, int] = {}
        cluster_counts: List[int] = []

        for article in ranked:
            source_key = extract_domain(str(article.link))
            if source_counts.get(source_key, 0) >= source_cap:
                deferred.append(article)
                continue

            matched_cluster = None
            for idx, existing in enumerate(selected):
                if self._article_cluster_matches(article, existing):
                    matched_cluster = idx
                    break

            if matched_cluster is not None and cluster_counts[matched_cluster] >= cluster_cap:
                deferred.append(article)
                continue

            selected.append(article)
            source_counts[source_key] = source_counts.get(source_key, 0) + 1
            if matched_cluster is None:
                cluster_counts.append(1)
            else:
                cluster_counts[matched_cluster] += 1

            if len(selected) >= target_count:
                break

        refill_target = (
            target_count if self.settings.fill_to_target
            else min(target_count, max(self.settings.n_most_important_news, len(selected)))
        )
        for article in deferred:
            if len(selected) >= refill_target:
                break
            source_key = extract_domain(str(article.link))
            if source_counts.get(source_key, 0) >= source_cap:
                continue
            if any(self._article_cluster_matches(article, existing) for existing in selected):
                continue
            selected.append(article)
            source_counts[source_key] = source_counts.get(source_key, 0) + 1

        for article in deferred:
            if len(selected) >= refill_target:
                break
            if article in selected:
                continue
            source_key = extract_domain(str(article.link))
            if source_counts.get(source_key, 0) >= source_cap:
                continue
            if any(
                self.is_strong_duplicate(article, existing)
                for existing in selected
            ):
                continue
            selected.append(article)
            source_counts[source_key] = source_counts.get(source_key, 0) + 1

        return selected

    def has_usable_source_content(self, article: Article) -> bool:
        content = (article.content or "").lower()
        if not content:
            return True
        if any(marker in content for marker in PAYWALL_CONTENT_MARKERS):
            print(
                f"Skipping article with unusable paywall/register content: '{article.title}'"
            )
            return False
        words = re.findall(r"[a-zA-Z\u4e00-\u9fff]+", content)
        if len(words) < 40 and (article.summary or "").strip() == (article.content or "").strip():
            print(
                f"Skipping article with only a short RSS-summary fallback: '{article.title}'"
            )
            return False
        return True
