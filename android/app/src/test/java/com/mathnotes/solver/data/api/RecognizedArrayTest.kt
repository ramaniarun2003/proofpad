package com.mathnotes.solver.data.api

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

class RecognizedArrayTest {
    private fun response(latex: String) = RecognizeResponse("session", latex, 0.95, "unknown", false)

    @Test fun newline_only_array_prefills_every_row() {
        val latex = """
            \begin{array}{1}
            \frac{d}{d x} x
            1
            \end{array}
        """.trimIndent()
        val flattened = """\frac{d}{d x} x 1"""
        val recognized = response(latex).copy(
            problemLatex = flattened,
            parseError = "could not parse",
            problems = listOf(ProblemSplit(flattened)),
        )

        val result = recognized.withArraySteps()

        assertEquals("""\frac{d}{d x} x""", result.problemLatex)
        assertEquals(listOf("""\frac{d}{d x} x""", "1"), result.steps)
        assertEquals(ARRAY_SPLIT, result.splitAt)
        assertNull(result.parseError)
        assertEquals(emptyList<ProblemSplit>(), result.problems)
        assertEquals(latex, result.latex)
        assertEquals(listOf("1"), verificationExpressions(result.problemLatex, result.steps, result.splitAt))
        assertEquals("derivative", recognized.copy(parseError = null, topicGuess = "derivative").withArraySteps().topicGuess)
    }

    @Test fun explicit_row_breaks_keep_equations_on_their_own_rows() {
        val problem = """\frac{d}{dx} x^2"""
        val latex = """\begin{array}{rl}$problem &= 2x \\ &= 2\cdot x \\ \end{array}"""

        val result = response(latex).copy(problemLatex = problem, topicGuess = "derivative").withArraySteps()

        assertEquals(problem, result.problemLatex)
        assertEquals("derivative", result.topicGuess)
        assertEquals(listOf("$problem = 2x", """= 2\cdot x"""), result.steps)
        assertEquals(listOf("2x", """2\cdot x"""), verificationExpressions(problem, result.steps, result.splitAt))
    }

    @Test fun nested_environments_and_equals_in_groups_stay_intact() {
        val problem = """\sum_{n=1}^{\infty} \frac{1}{n^2}"""
        val nested = """\begin{matrix} a & b \\ c & d \end{matrix}"""
        val latex = """\[\begin{array}{l}$problem \\ $nested \end{array}\]"""

        val result = response(latex).withArraySteps()

        assertEquals(problem, result.problemLatex)
        assertEquals(listOf(problem, nested), result.steps)
    }

    @Test fun a_label_before_the_given_does_not_replace_the_identified_problem() {
        val problem = """\frac{d}{dx} x"""
        val row = "y = $problem"
        val latex = "\\begin{array}{l}\r\n$row\r\n1\r\n\\end{array}"
        val result = response(latex).copy(problemLatex = problem, topicGuess = "derivative").withArraySteps()

        assertEquals(problem, result.problemLatex)
        assertEquals(listOf(row, "1"), result.steps)
        assertEquals(listOf("1"), verificationExpressions(problem, result.steps, result.splitAt))
    }

    @Test fun non_arrays_keep_the_recognition_split() {
        val recognized = response("""\begin{aligned}\int x\,dx &= \frac{x^2}{2} + C\end{aligned}""")
            .copy(problemLatex = """\int x\,dx""", steps = listOf("""\frac{x^2}{2} + C"""))
        assertSame(recognized, recognized.withArraySteps())
    }

    @Test fun a_series_claim_on_the_given_row_keeps_its_identified_problem() {
        val row = """\sum \frac{1}{n^2} \Rightarrow \text{converges}"""
        val problem = """\sum_{n=1}^{\infty} \frac{1}{n^2}"""
        val result = response("""\begin{array}{l}$row\end{array}""").copy(
            problemLatex = problem,
            topicGuess = "series",
            steps = listOf(Claim.CONVERGES),
            splitAt = "⇒",
        ).withArraySteps()

        assertEquals(problem, result.problemLatex)
        assertEquals(listOf(row), result.steps)
        assertEquals(listOf(row), verificationExpressions(problem, result.steps, result.splitAt))
    }
}
