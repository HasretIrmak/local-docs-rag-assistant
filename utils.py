"""Text helpers and web search."""
import logging
import re
import urllib.parse
from typing import Tuple

import requests

from config import AUTO_WEB_TRIGGERS, ENGLISH_INDICATORS, SEARXNG_URLS, TURKISH_INDICATORS

logger = logging.getLogger("rag.utils")


def needs_web_search(question: str) -> bool:
    text = question.lower()
    return any(trigger in text for trigger in AUTO_WEB_TRIGGERS)


def is_turkish(text: str) -> bool:
    """Cheap check that is reliable on short questions, unlike statistical detectors."""
    if set("çğışÇĞİŞ") & set(text):
        return True
    return bool(TURKISH_INDICATORS.intersection(re.findall(r"\w+", text.lower())))


def answer_language(question: str) -> str:
    """Language name for the prompt. Models follow a name far better than "same as the question"."""
    if is_turkish(question):
        return "Turkish"
    if ENGLISH_INDICATORS.intersection(re.findall(r"\w+", question.lower())):
        return "English"
    return "the same language as the question"


def not_found_message(question: str) -> str:
    if is_turkish(question):
        return "Bunu belgede bulamadım."
    return "I couldn't find this in the document."


def split_thinking(text: str) -> Tuple[str, str]:
    """
    Separate a model's visible reasoning (<think> tags or leaked planning) from the answer.
    """
    if not text:
        return "", ""

    thinking = ""
    answer = text

    # 1. <think> ... </think> tags
    if "<think>" in text:
        m = re.search(r"<think>(.*?)</think>", text, flags=re.DOTALL)
        if m:
            thinking = m.group(1).strip()
            answer = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
        else:
            parts = text.split("<think>", 1)
            thinking = parts[1].strip() if len(parts) > 1 else ""
            answer = parts[0].strip()

    # 2. Untagged reasoning written before the answer
    elif any(pattern in text for pattern in [
        "Here's a thinking process", "Analyze User Input:", "Check Constraints:", "Draft Response"
    ]):
        lines = text.splitlines()
        thinking_lines = []
        answer_lines = []
        in_thinking = True

        for line in lines:
            l_strip = line.strip()
            if any(l_strip.startswith(prefix) for prefix in [
                "Here's a thinking process", "Analyze User Input", "Task:", "Check Constraints",
                "Draft Construction", "Evaluate Context", "Rule ", "Snippet ", "Excerpt ", "Identify Entities",
                "Formulate Answer", "Draft Response", "Final Output"
            ]):
                in_thinking = True
                thinking_lines.append(line)
                continue

            # First line that looks like prose: the answer starts here
            if in_thinking:
                if (re.search(r"^[A-ZÇĞİÖŞÜa-zçğıöşü]", l_strip)
                    and not any(k in l_strip for k in [
                        "Draft", "Constraint", "Prompt", "System", "Rule", "Snippet", "Excerpt", "Process", "Analyze"
                    ])
                    and not l_strip.endswith(":")):
                    in_thinking = False
                    answer_lines.append(line)
                else:
                    thinking_lines.append(line)
            else:
                answer_lines.append(line)

        thinking = "\n".join(thinking_lines).strip()
        answer = "\n".join(answer_lines).strip()

    return thinking, answer


def web_search(query: str, num_results: int = 5) -> str:
    headers = {
        "User-Agent": "local-docs-rag-assistant/16.1"
    }

    found = []

    # 1. Public SearXNG instances
    for base_url in SEARXNG_URLS:
        try:
            url = f"{base_url.rstrip('/')}/search?q={urllib.parse.quote(query)}&format=json&language=tr"
            res = requests.get(url, headers=headers, timeout=3)
            if res.status_code == 200:
                data = res.json()
                results = data.get("results", [])
                if results:
                    for item in results[:num_results]:
                        title = item.get("title", "")
                        snippet = item.get("content", item.get("snippet", ""))
                        link = item.get("url", "")
                        if snippet:
                            found.append(f"• **[{title}]({link})**\n  {snippet}")
                    if found:
                        return "\n\n".join(found)
        except Exception as e:
            logger.debug("SearXNG %s failed: %s", base_url, e)
            continue

    # 2. Wikipedia (Turkish)
    try:
        wiki_url = f"https://tr.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote(query)}&format=json"
        res = requests.get(wiki_url, headers=headers, timeout=3)
        if res.status_code == 200:
            wdata = res.json()
            search_items = wdata.get("query", {}).get("search", [])
            if search_items:
                for item in search_items[:3]:
                    w_title = item.get("title", "")
                    w_snippet = re.sub(r'<[^>]+>', '', item.get("snippet", ""))
                    w_link = f"https://tr.wikipedia.org/wiki/{urllib.parse.quote(w_title)}"
                    found.append(f"• **[Wikipedia: {w_title}]({w_link})**\n  {w_snippet}...")
                if found:
                    return "\n\n".join(found)
    except Exception as e:
        logger.debug("Wikipedia search failed: %s", e)

    # 3. DuckDuckGo instant answers
    try:
        ddg_api = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_redirect=1"
        res = requests.get(ddg_api, headers=headers, timeout=4)
        if res.status_code == 200:
            d_json = res.json()
            abstract = d_json.get("AbstractText", "")
            heading = d_json.get("Heading", query)
            abstract_url = d_json.get("AbstractURL", "")
            if abstract:
                return f"• **[{heading}]({abstract_url})**\n  {abstract}"

            related = d_json.get("RelatedTopics", [])
            for r in related[:num_results]:
                r_text = r.get("Text", "")
                r_url = r.get("FirstURL", "")
                if r_text:
                    found.append(f"• **[DuckDuckGo]({r_url})**\n  {r_text}")
            if found:
                return "\n\n".join(found)
    except Exception as e:
        logger.debug("DuckDuckGo search failed: %s", e)

    return "(no results, or the search services could not be reached)"
