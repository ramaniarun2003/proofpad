"""Rule-based integral steps (starter: linearity, power/table rules,
u-substitution, integration by parts, CAS fallback).

Same chain invariant as derivative.py: every `after` equals the original
integral up to an additive constant. Definite integrals are finished with
the fundamental theorem of calculus as a final step.
"""
from __future__ import annotations

import sympy as sp
from sympy.polys.polyerrors import PolynomialError

from .base import Solution, StepRec

MAX_STEPS = 40
_TABLE_FUNCS = (sp.sin, sp.cos, sp.exp, sp.log, sp.tan, sp.sinh, sp.cosh)


def _first_integral_node(expr: sp.Basic) -> sp.Integral | None:
    for node in sp.preorder_traversal(expr):
        if isinstance(node, sp.Integral):
            return node
    return None


def _I(f: sp.Basic, x: sp.Symbol) -> sp.Basic:
    return sp.Integral(f, x)


def _inverse_tangent_coefficient(f: sp.Basic, x: sp.Symbol) -> sp.Basic | None:
    coefficient = sp.cancel(f * (x**2 + 1))
    if not coefficient.has(x) and sp.cancel(f - coefficient / (x**2 + 1)) == 0:
        return coefficient
    return None


def _polynomial_degree(expr: sp.Basic, x: sp.Symbol) -> int | None:
    try:
        return sp.degree(expr, x)
    except PolynomialError:
        return None


def _try_atan_split(f: sp.Basic, x: sp.Symbol):
    _, denominator = sp.fraction(sp.cancel(f))
    degree = _polynomial_degree(denominator, x)
    if degree is None or degree < 4 or degree % 2:
        return None
    n = degree // 2
    if sp.cancel(denominator - (x**(2 * n) + 1)) != 0:
        return None
    first = 1 / (x**2 + 1)
    second = x**(n - 1) / denominator
    if sp.cancel(f - first - second) == 0:
        return first, second
    return None


def _try_binomial_atan_usub(f: sp.Basic, x: sp.Symbol):
    numerator, denominator = sp.fraction(sp.cancel(f))
    degree = _polynomial_degree(denominator, x)
    if degree is None or degree < 6 or degree % 2:
        return None
    n = degree // 2
    if n % 2 == 0 or sp.cancel(denominator - (x**(2 * n) + 1)) != 0:
        return None
    coefficient = sp.cancel(numerator / x**(n - 1))
    if coefficient.has(x) or sp.cancel(
        f - coefficient * x**(n - 1) / denominator
    ) != 0:
        return None
    U = sp.Dummy("u")
    return x**n, coefficient / (n * (U**2 + 1)), U


def _try_usub(f: sp.Basic, x: sp.Symbol):
    """Find g(u(x)) * u'(x) * c. Returns (u, integrand_in_U, U) or None."""
    U = sp.Dummy("u")
    binomial_atan = _try_binomial_atan_usub(f, x)
    if binomial_atan is not None:
        return binomial_atan
    power_bases = []
    candidates = []
    denominator = f.as_numer_denom()[1]
    candidate_expr = f if denominator.has(x) else sp.factor(f)
    for node in sp.preorder_traversal(candidate_expr):
        if isinstance(node, sp.Function) and node.args and node.args[0].has(x):
            if node.args[0] != x:
                candidates.append(node.args[0])   # inner argument, e.g. x^2 in cos(x^2)
            candidates.append(node)               # the function itself, e.g. sin(x) in sin(x)cos(x)
        elif isinstance(node, sp.Pow) and node.base != x and node.base.has(x) and not node.exp.has(x):
            power_bases.append(node.base)
    negative_candidate = None
    fallback_candidate = None
    seen_candidates = []
    for u in power_bases + candidates:
        if u in seen_candidates:
            continue
        seen_candidates.append(u)
        du = sp.diff(u, x)
        if du == 0:
            continue
        ratio = sp.factor(f / du)
        g = ratio.subs(sp.factor(u), U)
        if not g.has(x) and g.has(U):
            result = (u, g, U)
            _, body = g.as_independent(U, as_Add=False)
            is_power = body == U or (
                isinstance(body, sp.Pow) and body.base == U and not body.exp.has(U)
            )
            if is_power and not g.could_extract_minus_sign():
                return result
            if is_power and negative_candidate is None:
                negative_candidate = result
            elif fallback_candidate is None:
                fallback_candidate = result
    return negative_candidate or fallback_candidate


def _usub_steps(expr: sp.Basic, node: sp.Integral, x: sp.Symbol, u: sp.Basic,
                g: sp.Basic, U: sp.Symbol, replacement: sp.Basic) -> tuple[list[StepRec], sp.Basic]:
    """Expand a substitution into equivalent x-expressions with the u-work in each note."""
    du_dx = sp.diff(u, x)
    rewritten_integrand = sp.Mul(g.subs(U, u), du_dx, evaluate=False)
    rewritten_integral = sp.Integral(rewritten_integrand, x)
    rewritten_expr = expr.xreplace({node: rewritten_integral})
    u_symbol = sp.Symbol("u")
    g_in_u = g.subs(U, u_symbol)
    atan_coefficient = _inverse_tangent_coefficient(g, U)
    if atan_coefficient is None:
        g_in_u_latex = sp.latex(g_in_u)
    else:
        coefficient_latex = "" if atan_coefficient == 1 else sp.latex(atan_coefficient)
        g_in_u_latex = f"{coefficient_latex}\\frac{{1}}{{1+u^2}}"
    steps = [StepRec(
        rule="u-substitution",
        before=expr,
        after=rewritten_expr,
        note=(f"Let $u = {sp.latex(u)}$, so $du = {sp.latex(du_dx)}\\,dx$. "
              f"The integral becomes ${g_in_u_latex}\\,du$."),
    )]

    coefficient, body = g.as_independent(U, as_Add=False)
    is_power = body == U or (
        isinstance(body, sp.Pow) and body.base == U and not body.exp.has(U)
    )
    if is_power:
        is_log_rule = isinstance(body, sp.Pow) and body.base == U and body.exp == -1
        primitive = sp.log(sp.Abs(U)) if is_log_rule else sp.integrate(body, U)
        if is_log_rule:
            replacement = coefficient * sp.log(sp.Abs(u))
        power_form = sp.Mul(coefficient, primitive.subs(U, u), evaluate=False)
        power_expr = expr.xreplace({node: power_form})
        coefficient_latex = sp.latex(coefficient)
        body_latex = sp.latex(body.subs(U, u_symbol))
        primitive_latex = sp.latex(primitive.subs(U, u_symbol))
        steps.append(StepRec(
            rule="log rule" if is_log_rule else "power rule",
            before=rewritten_expr,
            after=power_expr,
            note=(f"In $u$, apply the {'logarithm' if is_log_rule else 'power'} rule: ${coefficient_latex}"
                  f"\\int {body_latex}\\,du = {coefficient_latex}\\cdot {primitive_latex}$."),
        ))
        if power_expr != expr.xreplace({node: replacement}):
            final_expr = expr.xreplace({node: replacement})
            steps.append(StepRec(
                rule="simplify",
                before=power_expr,
                after=final_expr,
                note="substitute back for $u$ and simplify the coefficient",
            ))
            return steps, final_expr
        return steps, power_expr

    if atan_coefficient is not None:
        final_expr = expr.xreplace({node: atan_coefficient * sp.atan(u)})
        steps.append(StepRec(
            rule="inverse tangent rule",
            before=rewritten_expr,
            after=final_expr,
            note=(f"In $u$, use $\\int \\frac{{1}}{{1+u^2}}\\,du = \\arctan(u)$ "
                  f"with coefficient ${sp.latex(atan_coefficient)}$, then substitute back."),
        ))
        return steps, final_expr

    final_expr = expr.xreplace({node: replacement})
    steps.append(StepRec(
        rule="evaluate integral",
        before=rewritten_expr,
        after=final_expr,
        note=f"Integrate ${sp.latex(g_in_u)}\\,du$ and substitute back for $u$.",
    ))
    return steps, final_expr


def _try_by_parts(f: sp.Basic, x: sp.Symbol):
    """LIATE heuristic for a two-factor product: returns (u, dv) or None."""
    if not isinstance(f, sp.Mul):
        return None
    factors = list(f.args)
    if len(factors) != 2:
        return None

    def rank(t):  # lower = better choice for u
        if t.has(sp.log):
            return 0
        if t.has(sp.asin, sp.acos, sp.atan):
            return 1
        if t.is_polynomial(x):
            return 2
        if t.has(sp.sin, sp.cos):
            return 3
        if t.has(sp.exp):
            return 4
        return 5

    a, b = sorted(factors, key=rank)
    if rank(a) == rank(b) or rank(b) == 5:
        return None
    return a, b


def _apply_rule(f: sp.Basic, x: sp.Symbol, depth: int) -> tuple[str, sp.Basic, str]:
    if not f.has(x):
        return "constant rule", f * x, f"∫ c d{x} = c{x}"
    if isinstance(f, sp.Add):
        return "linearity (sum)", sp.Add(*[_I(t, x) for t in f.args]), "integrate each term"
    sub = _try_usub(f, x)
    if sub is not None:
        u, g, U = sub
        inner = sp.integrate(g, U)
        return ("u-substitution",
                inner.subs(U, u),
                f"let u = {sp.latex(u)}, du = {sp.latex(sp.diff(u, x))} d{x}; integrand becomes {sp.latex(g).replace(sp.latex(U), 'u')}")
    atan_coefficient = _inverse_tangent_coefficient(f, x)
    if atan_coefficient is not None:
        return (
            "inverse tangent rule",
            atan_coefficient * sp.atan(x),
            (f"use $\\int \\frac{{dx}}{{1+x^2}} = \\arctan(x)$ with coefficient "
             f"${sp.latex(atan_coefficient)}$"),
        )
    const, rest = f.as_independent(x)
    if const != 1:
        return "linearity (constant multiple)", const * _I(rest, x), f"pull out {sp.latex(const)}"
    if f == x:
        return "power rule", x**2 / 2, "∫ x dx = x²/2"
    if isinstance(f, sp.Pow) and f.base == x and not f.exp.has(x):
        n = f.exp
        if n == -1:
            return "log rule", sp.log(sp.Abs(x)), "∫ 1/x dx = ln|x|"
        return "power rule", x**(n + 1) / (n + 1), f"∫ x^n dx = x^(n+1)/(n+1), n = {sp.latex(n)}"
    if isinstance(f, _TABLE_FUNCS) and f.args[0] == x:
        return f"table: ∫ {f.func.__name__}", sp.integrate(f, x), "standard antiderivative"
    if isinstance(f, sp.exp) and f.args[0] == x:
        return "table: ∫ e^x", f, "∫ e^x dx = e^x"

    parts = _try_by_parts(f, x) if depth < 3 else None
    if parts is not None:
        u, dv = parts
        v = sp.integrate(dv, x)
        du = sp.diff(u, x)
        return ("integration by parts",
                u * v - _I(v * du, x),
                f"u = {sp.latex(u)}, dv = {sp.latex(dv)} d{x}; ∫u dv = uv − ∫v du")

    if f.is_rational_function(x):
        atan_split = _try_atan_split(f, x)
        if atan_split is not None:
            first, second = atan_split
            return (
                "algebraic decomposition",
                _I(first, x) + _I(second, x),
                f"rewrite ${sp.latex(f)} = {sp.latex(first)} + {sp.latex(second)}$",
            )
        pf = sp.apart(f, x)
        if pf != f and isinstance(pf, sp.Add):
            return "partial fractions", _I(pf, x), "decompose the rational integrand"

    return "computer algebra system", sp.integrate(f, x), "no hand rule matched; SymPy computed this integral"


def generate(inner: sp.Basic, x: sp.Symbol, limits: tuple | None = None) -> Solution:
    sol = Solution()
    expr: sp.Basic = sp.Integral(inner, x)
    depth = 0
    for _ in range(MAX_STEPS):
        node = _first_integral_node(expr)
        if node is None:
            break
        rule, replacement, note = _apply_rule(node.function, x, depth)
        if rule == "u-substitution":
            sub = _try_usub(node.function, x)
            if sub is not None:
                u, g, U = sub
                steps, expr = _usub_steps(expr, node, x, u, g, U, replacement)
                sol.steps.extend(steps)
                continue
        if rule == "integration by parts":
            depth += 1
        new_expr = expr.xreplace({node: replacement})
        sol.steps.append(StepRec(rule=rule, before=expr, after=new_expr, note=note))
        expr = new_expr
    final = sp.simplify(expr)
    already_simplified = (
        bool(sol.steps)
        and sol.steps[-1].rule == "simplify"
        and sp.simplify(final - sol.steps[-1].after) == 0
    )
    if final != expr and not already_simplified:
        sol.steps.append(StepRec(rule="simplify", before=expr, after=final, note="simplify the antiderivative"))
    if limits is not None:
        a, b = limits
        value = sp.simplify(final.subs(x, b) - final.subs(x, a))
        sol.steps.append(StepRec(rule="fundamental theorem of calculus",
                                 before=final, after=value,
                                 note=f"$F({sp.latex(b)}) - F({sp.latex(a)})$"))
        sol.answer = value
    else:
        sol.answer = final
    return sol


def generate_iterated(integral: sp.Integral) -> Solution:
    sol = Solution()
    integrand = integral.function
    before = integral
    for i, limit in enumerate(integral.limits, start=1):
        integrand = sp.integrate(integrand, limit)
        remaining = integral.limits[i:]
        after = sp.Integral(integrand, *remaining) if remaining else integrand
        sol.steps.append(StepRec(
            rule="evaluate integral",
            before=before,
            after=after,
            note=f"Integrate with respect to {limit[0]}.",
        ))
        before = after
    if integrand.has(sp.Integral, sp.nan):
        raise ValueError("could not evaluate the iterated integral symbolically")
    sol.answer = integrand
    return sol
