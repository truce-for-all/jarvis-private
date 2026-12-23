"""Exact sums. Parses arithmetic itself; never runs text as code."""
import ast
import math
import re
from decimal import Decimal, getcontext
from fractions import Fraction

getcontext().prec = 40
FUN = {"sqrt", "round", "abs", "min", "max", "floor", "ceil"}


class CalcError(ValueError):
    pass


def tidy(e):
    e = e.strip().lower().replace("×", "*").replace("÷", "/").replace("−", "-").replace("–", "-").replace("^", "**")
    e = re.sub(r"[£$€]", "", e)
    e = re.sub(r"(?<=\d),(?=\d{3}(\D|$))", "", e)
    e = re.sub(r"(\d+(?:\.\d+)?)\s*(?:%|percent)\s*of\b", r"(\1/100)*", e)
    # "200 + 10%" means ten percent of what came before
    m = re.fullmatch(r"(.+?)\s*([+-])\s*(\d+(?:\.\d+)?)\s*(?:%|percent)", e)
    if m and "%" not in m.group(1):
        e = f"({m[1]})*(1{m[2]}{m[3]}/100)"
    e = re.sub(r"(\d+(?:\.\d+)?)\s*(?:%|percent)(?!\s*[\d(])", r"(\1/100)", e)
    return e.replace(" x ", " * ")


def ev(n):
    if isinstance(n, ast.Expression):
        return ev(n.body)
    if isinstance(n, ast.Constant) and type(n.value) in (int, float):
        return Fraction(str(n.value))
    if isinstance(n, ast.Name) and n.id == "pi":
        return Fraction(str(math.pi))
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v = ev(n.operand)
        return -v if isinstance(n.op, ast.USub) else v
    if isinstance(n, ast.BinOp):
        a, b = ev(n.left), ev(n.right)
        if isinstance(n.op, ast.Add): return a + b
        if isinstance(n.op, ast.Sub): return a - b
        if isinstance(n.op, ast.Mult): return a * b
        if isinstance(n.op, (ast.Div, ast.FloorDiv, ast.Mod)):
            if b == 0:
                raise CalcError("that divides by zero")
            return a / b if isinstance(n.op, ast.Div) else Fraction(a // b) if isinstance(n.op, ast.FloorDiv) else a % b
        if isinstance(n.op, ast.Pow):
            if abs(b) > 200 or abs(a) > 10**12:
                raise CalcError("that number is too large")
            if a == 0 and b < 0:
                raise CalcError("that divides by zero")
            if b.denominator == 1:
                return Fraction(a) ** int(b)
            if a < 0:
                raise CalcError("that has no ordinary answer")
            return Fraction(Decimal(a.numerator) / Decimal(a.denominator)) if b == 1 else Fraction(str(float(a) ** float(b)))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUN and not n.keywords:
        a = [ev(x) for x in n.args]
        f = n.func.id
        if f == "sqrt" and len(a) == 1:
            if a[0] < 0:
                raise CalcError("that has no ordinary answer")
            return Fraction((Decimal(a[0].numerator) / Decimal(a[0].denominator)).sqrt())
        if f in ("abs", "floor", "ceil") and len(a) == 1:
            return Fraction({"abs": abs, "floor": math.floor, "ceil": math.ceil}[f](a[0]))
        if f == "round" and len(a) in (1, 2):
            return Fraction(round(a[0], int(a[1]) if len(a) == 2 else 0))
        if f in ("min", "max") and a:
            return (min if f == "min" else max)(a)
    raise CalcError("I can only do ordinary sums")


def calculate(expr):
    if len(expr) > 300:
        raise CalcError("that sum is too long")
    try:
        v = ev(ast.parse(tidy(expr), mode="eval"))
    except CalcError:
        raise
    except Exception:
        raise CalcError("I couldn't read that as a sum")
    if v.denominator == 1:
        if abs(v) >= 10**30:
            raise CalcError("that number is too large")
        return f"{int(v):,}"
    d = Decimal(v.numerator) / Decimal(v.denominator)
    r = round(d, 6)
    s = f"{r.normalize():,f}"
    return s if Fraction(r) == v else "about " + s
