package com.mathnotes.solver.data.api

internal const val ARRAY_SPLIT = "array"

private val array = Regex(
    """\\begin\s*\{array\}\s*(?:\[[tcb]\]\s*)?\{[^{}]*\}(.*)\\end\s*\{array\}""",
    RegexOption.DOT_MATCHES_ALL,
)
private val latexToken = Regex(
    """\\(?:begin|end)\s*\{[^{}]+\}|\\\\\*?(?:\[[^\]\r\n]*\])?|\\[a-zA-Z]+|\\[^\r\n]|\r\n?|\n|[{}=&]""",
)

/** Mathpix sometimes wraps a single handwritten chain in an array. Keep every row for Review. */
internal fun RecognizeResponse.withArraySteps(): RecognizeResponse {
    val body = arrayBody(latex) ?: return this
    val rows = arrayRows(body)
    val firstRow = rows.firstOrNull() ?: return this
    val boundaries = listOf(-1) + firstRow.topLevelEquals().map { it.range.first } + firstRow.length
    val expressions = boundaries.zipWithNext { start, end -> firstRow.substring(start + 1, end).trim() }
    val given = expressions.firstOrNull { it.isNotEmpty() } ?: return this
    val identified = problemLatex.trim()
    // Identify can normalize a series and extract a convergence claim written on the same row.
    val inlineSeriesClaim = topicGuess == "series" && problemIndex == 0 && splitAt != "line" &&
        firstRow.startsWith("\\sum") && identified.startsWith("\\sum") && steps.any(Claim::isClaim)
    val sameProblem = identified.isNotEmpty() && (identified in expressions || inlineSeriesClaim)
    val problem = if (sameProblem) identified else given
    val topicMatches = sameProblem || (problemIndex == 0 && (identified.isEmpty() || identified.startsWith("$problem ")))
    return copy(
        problemLatex = problem,
        steps = rows,
        splitAt = ARRAY_SPLIT,
        splitUncertain = false,
        parseError = parseError.takeIf { sameProblem },
        topicGuess = if (topicMatches) topicGuess else "unknown",
        problems = emptyList(),
        problemIndex = 0,
    )
}

/** Review shows the given as an array row, while verification checks the work that follows it. */
internal fun verificationExpressions(problem: String, steps: List<String>, splitAt: String): List<String> {
    if (splitAt != ARRAY_SPLIT) {
        return steps.map { it.trim().removePrefix("=").trim() }.filter { it.isNotEmpty() }
    }
    val expressions = steps.map { it.verificationExpression() }
    val work = if (expressions.firstOrNull() == problem.trim()) expressions.drop(1) else expressions
    return work.filter { it.isNotEmpty() }
}

private fun arrayBody(latex: String): String? {
    val unwrapped = latex.trim()
        .removeSurrounding("\\[", "\\]").removeSurrounding("\\(", "\\)")
        .removeSurrounding("\$\$").removeSurrounding("\$").trim()
    return array.matchEntire(unwrapped)?.groupValues?.get(1)
}

private fun arrayRows(body: String): List<String> = buildList {
    val row = StringBuilder()
    var start = 0
    for (token in body.topLevelTokens()) {
        val value = token.value
        val rowBreak = value.startsWith("\\\\") || value.startsWith('\n') || value.startsWith('\r')
        if (!rowBreak && value != "&") continue
        row.append(body, start, token.range.first)
        start = token.range.last + 1
        if (rowBreak) {
            row.toString().trim().takeIf { it.isNotEmpty() }?.let(::add)
            row.clear()
        } else if (row.lastOrNull()?.isWhitespace() == false && body.getOrNull(start)?.isWhitespace() == false) {
            row.append(' ')
        }
    }
    row.append(body, start, body.length)
    row.toString().trim().takeIf { it.isNotEmpty() }?.let(::add)
}

private fun String.verificationExpression(): String =
    substring((topLevelEquals().lastOrNull()?.range?.last ?: -1) + 1).trim()

private fun String.topLevelEquals(): Sequence<MatchResult> = topLevelTokens().filter { it.value == "=" }

private fun String.topLevelTokens(): Sequence<MatchResult> = sequence {
    var braces = 0
    var environments = 0
    var delimiters = 0
    for (token in latexToken.findAll(this@topLevelTokens)) {
        val value = token.value
        when {
            value == "{" -> braces++
            value == "}" -> braces = (braces - 1).coerceAtLeast(0)
            value == "\\left" -> delimiters++
            value == "\\right" -> delimiters = (delimiters - 1).coerceAtLeast(0)
            value.startsWith("\\begin") && value.endsWith('}') -> environments++
            value.startsWith("\\end") && value.endsWith('}') -> environments = (environments - 1).coerceAtLeast(0)
            braces == 0 && environments == 0 && delimiters == 0 -> yield(token)
        }
    }
}
