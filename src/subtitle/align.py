"""
Needleman-Wunsch alignment of script tokens to Whisper word timestamps.
"""

GAP_PENALTY = -0.3
TIME_WINDOW = 4.0


def similarity(a: str, b: str) -> float:
    """Character-level similarity (0..1). Handles Vietnamese diacritics."""
    a_lower = a.lower().strip(",.!?;:—")
    b_lower = b.lower().strip(",.!?;:—")
    if not a_lower or not b_lower:
        return 0.0
    if a_lower == b_lower:
        return 1.0
    matches = sum(1 for ca, cb in zip(a_lower, b_lower) if ca == cb)
    return matches / max(len(a_lower), len(b_lower))


def flatten_script(script_lines: list[str]) -> list[dict]:
    """Convert list of script lines → flat list of {word, line_idx}."""
    tokens = []
    for li, line in enumerate(script_lines):
        for w in line.split():
            tokens.append({"word": w, "line_idx": li})
    return tokens


def align_script_to_whisper(
    script_tokens: list[dict],
    wh_words: list[dict],
    total_duration: float = 0,
) -> list[dict]:
    """
    NW alignment with time-window constraint.
    Returns list of {word, line_idx, start, end}.
    """
    n = len(script_tokens)
    m = len(wh_words)

    if m == 0:
        return [
            {
                "word": t["word"],
                "line_idx": t["line_idx"],
                "start": round(i * 0.3, 3),
                "end":   round((i + 1) * 0.3, 3),
            }
            for i, t in enumerate(script_tokens)
        ]

    if total_duration == 0 and wh_words:
        total_duration = wh_words[-1]["end"]

    avg_spacing = total_duration / max(n, 1)
    window_half = max(TIME_WINDOW, avg_spacing * 3)
    INVALID = -999.0

    dp    = [[0.0] * (m + 1) for _ in range(n + 1)]
    trace = [[0]   * (m + 1) for _ in range(n + 1)]

    for i in range(n + 1):
        dp[i][0] = i * GAP_PENALTY
        trace[i][0] = 2
    for j in range(m + 1):
        dp[0][j] = j * GAP_PENALTY
        trace[0][j] = 1

    for i in range(1, n + 1):
        expected_t = (i - 1) / n * total_duration
        for j in range(1, m + 1):
            wh_t = wh_words[j - 1]["start"]
            in_window = abs(wh_t - expected_t) <= window_half

            sim          = similarity(script_tokens[i - 1]["word"], wh_words[j - 1]["text"])
            match_score  = dp[i - 1][j - 1] + (sim if in_window else INVALID)
            insert_score = dp[i][j - 1]      + GAP_PENALTY
            delete_score = dp[i - 1][j]      + GAP_PENALTY

            if match_score >= insert_score and match_score >= delete_score:
                dp[i][j] = match_score;    trace[i][j] = 0
            elif insert_score >= delete_score:
                dp[i][j] = insert_score;   trace[i][j] = 1
            else:
                dp[i][j] = delete_score;   trace[i][j] = 2

    pairs = []
    i, j = n, m
    while i > 0 or j > 0:
        if trace[i][j] == 0:
            sim        = similarity(script_tokens[i - 1]["word"], wh_words[j - 1]["text"])
            expected_t = (i - 1) / n * total_duration
            wh_t       = wh_words[j - 1]["start"]
            in_window  = abs(wh_t - expected_t) <= window_half
            pairs.append({
                "script_word": script_tokens[i - 1]["word"],
                "line_idx":    script_tokens[i - 1]["line_idx"],
                "wh_word":     wh_words[j - 1] if in_window else None,
                "sim":         sim if in_window else 0,
            })
            i -= 1; j -= 1
        elif trace[i][j] == 1:
            j -= 1
        else:
            pairs.append({
                "script_word": script_tokens[i - 1]["word"],
                "line_idx":    script_tokens[i - 1]["line_idx"],
                "wh_word":     None,
                "sim":         0,
            })
            i -= 1

    pairs.reverse()

    match_count = sum(1 for p in pairs if p["wh_word"] is not None)
    print(f"  NW alignment: {n} script ↔ {m} Whisper → {match_count} matched, "
          f"{n - match_count} unmatched")

    return _interpolate_timing(pairs, wh_words)


def _interpolate_timing(pairs: list[dict], wh_words: list[dict]) -> list[dict]:
    """Matched words get Whisper timing; unmatched words are interpolated."""
    result    = []
    last_time = wh_words[0]["start"] if wh_words else 0.0

    for i, p in enumerate(pairs):
        if p["wh_word"] is not None:
            tw = p["wh_word"]
            result.append({
                "word":     p["script_word"],
                "line_idx": p["line_idx"],
                "start":    tw["start"],
                "end":      tw["end"],
            })
            last_time = tw["end"]
        else:
            prev_end   = last_time
            next_start = None
            for k in range(i + 1, len(pairs)):
                if pairs[k]["wh_word"] is not None:
                    next_start = pairs[k]["wh_word"]["start"]
                    break
            est_end = prev_end + (next_start - prev_end) / 2 if next_start else prev_end + 0.3
            result.append({
                "word":     p["script_word"],
                "line_idx": p["line_idx"],
                "start":    round(prev_end, 3),
                "end":      round(est_end,  3),
            })
            last_time = est_end

    return result
