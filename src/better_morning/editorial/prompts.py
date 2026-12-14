"""Default prompt templates; runtime configuration can override these."""

DEFAULT_ARTICLE_SELECTION_PROMPT_TEMPLATE = """From the following list of articles, select the top {num_to_select} most relevant and important ones according to the impact they have in the world.
Aim to return close to {num_to_select} articles when enough recent, distinct, source-backed candidates exist. Return fewer only when the remaining candidates are weak, duplicate, stale, unverifiable, paywalled, login-gated, anti-bot, or thin-summary items.
Provide your answer as a JSON object with a single key "selected_indices" containing a list of the chosen article numbers (e.g., [1, 5, 10]).
The selected articles will be included in a news digest summary that responds to this description: "{collection_prompt}"

{repeated_news_instruction}
----------------
Previous digests:
{context_section}

----------------
Articles:
{articles_str}
"""

DEFAULT_COLLECTION_SUMMARY_PROMPT_TEMPLATE = """Here are a few digests of previous news and some articles summarized. You should select the most important stories presented in the summarized articles below, avoiding previously covered stories.

Consider that today is {today}.

1. Identify up to {n_most_important_news} important stories, aiming to get close to that number when enough recent, distinct, source-backed stories are available. Return fewer only when the remaining material is weak, duplicate, stale, unverifiable, or gated.
2. Considering that the same story may be repeated in multitiple articles from different perspectives and with different details, write a cohesive and concise summary of those top stories.
3. The final summary must be in {output_language}.
4. **Crucially, for every piece of information you include, you MUST cite the source using a Markdown link like this: ([feed name](Link)).**
5. The final summary MUST be of {target_word_count} words.
6. Answer with only the final summary, without introductions nor conclusions.
7. {repeated_news_instruction}
8. Note that previous digest may had this section empy. Moreover, the importance of the news must be evaluated based on this same section of the previous digests, not based on the other sections.
9. Use only facts present in the article summaries below; do not infer dates, model names, prices, benchmarks, policy details, or market numbers from outside knowledge.

{user_guideline}

Previous digests:
{context_section}

----------------
Article summaries:

{concatenated_summaries}
"""

DEFAULT_FILTER_PROMPT_TEMPLATE = """You are a strict boolean filter.
Return ONLY valid JSON with a single key 'include' and a boolean value.
No extra text.

Filter query: {filter_query}

Title: {title}
Link: {link}
Content:
{content}
"""
