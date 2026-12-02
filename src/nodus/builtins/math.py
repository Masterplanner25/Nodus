"""Math builtin functions for the Nodus VM."""

import math as _math
import random


def register(vm, registry) -> None:
    """Register numeric/math builtins onto the registry."""

    def builtin_math_abs(value):
        return abs(vm.ensure_number(value, "math_abs(x)"))

    def builtin_math_min(a, b):
        vm.ensure_number(a, "math_min(a, b)")
        vm.ensure_number(b, "math_min(a, b)")
        return min(a, b)

    def builtin_math_max(a, b):
        vm.ensure_number(a, "math_max(a, b)")
        vm.ensure_number(b, "math_max(a, b)")
        return max(a, b)

    def builtin_math_floor(value):
        return _math.floor(vm.ensure_number(value, "math_floor(x)"))

    def builtin_math_ceil(value):
        return _math.ceil(vm.ensure_number(value, "math_ceil(x)"))

    def builtin_math_round(value):
        return round(vm.ensure_number(value, "math_round(x)"))

    def builtin_math_sqrt(value):
        number = vm.ensure_number(value, "math_sqrt(x)")
        if number < 0:
            return vm.make_err("value_error", f"math.sqrt requires a non-negative number, got {number}")
        return _math.sqrt(number)

    def builtin_math_log(value, base=None):
        vm.ensure_number(value, "math.log(n)")
        if value <= 0:
            return vm.make_err("value_error", f"math.log requires a positive number, got {value}")
        if base is None:
            return _math.log(value)
        vm.ensure_number(base, "math.log(n, base)")
        if base <= 0 or base == 1:
            return vm.make_err("value_error", f"math.log base must be positive and not 1, got {base}")
        try:
            return _math.log(value, base)
        except (ValueError, ZeroDivisionError):
            # #1092: never CPython's wording. The checks above make this
            # unreachable today; it stays a fixed sentence if they change.
            return vm.make_err("value_error", f"math.log has no result for {value} in base {base}")

    def builtin_math_pow(base_val, exp):
        vm.ensure_number(base_val, "math.pow(base, exp)")
        vm.ensure_number(exp, "math.pow(base, exp)")
        # #1092: these interpolated CPython's exception ("math range error",
        # "math domain error") into a message the Replace contract says carries
        # no Python text. Each case now says what is wrong in Nodus's words.
        try:
            result = _math.pow(base_val, exp)
        except OverflowError:
            return vm.make_err("math_error", "math.pow overflow: result is too large")
        except ValueError:
            if base_val == 0 and exp < 0:
                reason = "zero cannot be raised to a negative power"
            elif base_val < 0:
                reason = "a negative base with a fractional exponent has no real result"
            else:
                reason = f"no real result for base {base_val} and exponent {exp}"
            return vm.make_err("math_error", f"math.pow domain error: {reason}")
        if _math.isinf(result):
            return vm.make_err("math_error", "math.pow overflow: result is infinite")
        return result

    def builtin_math_random():
        return random.random()

    def builtin_math_parse_int(s):
        vm.ensure_string(s, "math.parse_int(s)")
        try:
            return int(s)
        except ValueError:
            return vm.make_err("parse_error", f'not an integer: "{s}"')

    def builtin_math_to_int(n):
        vm.ensure_number(n, "math.to_int(n)")
        if isinstance(n, int) and not isinstance(n, bool):
            return n
        if _math.isnan(n) or _math.isinf(n):
            return 0
        return int(n)

    def builtin_math_to_float(n):
        vm.ensure_number(n, "math.to_float(n)")
        return float(n)

    def builtin_math_is_int(n):
        if isinstance(n, bool):
            return False
        return isinstance(n, int)

    def builtin_math_is_float(n):
        return isinstance(n, float)

    def builtin_math_is_numeric(n):
        if isinstance(n, bool):
            return False
        return isinstance(n, (int, float))

    def builtin_type_eq(a, b):
        """Strict equality: same type AND equal value, no coercion at all."""
        if type(a) is not type(b):
            return False
        return a == b

    def builtin_bool_equal(value, bool_value):
        """Test whether value is exactly the bool bool_value (no coercion)."""
        if not isinstance(bool_value, bool):
            return vm.make_err(
                "type_error",
                "bool.equal: second argument must be a boolean",
                payload={"category": "type_error", "expected": "bool",
                         "got": vm.builtin_type(bool_value)},
            )
        return isinstance(value, bool) and value == bool_value

    def builtin_math_idiv(a, b):
        a_is_int = isinstance(a, int) and not isinstance(a, bool)
        b_is_int = isinstance(b, int) and not isinstance(b, bool)
        # #1092: name the types given. These said "float" whatever they were
        # given, so `idiv("a", 1i)` reported a float. The shapes are unchanged,
        # and so is every message for a float argument.
        if not a_is_int and not b_is_int:
            return vm.make_err(
                "type_error",
                f"math.idiv requires int args, got {vm.builtin_type(a)} and {vm.builtin_type(b)}",
            )
        if not a_is_int:
            return vm.make_err("type_error", f"math.idiv requires int args, got {vm.builtin_type(a)}")
        if not b_is_int:
            return vm.make_err("type_error", f"math.idiv requires int args, got int and {vm.builtin_type(b)}")
        if b == 0:
            return vm.make_err("math_error", "division by zero")
        # Truncation toward zero (C/Java semantics, not Python floor division)
        result = abs(a) // abs(b)
        if (a < 0) != (b < 0):
            result = -result
        return result

    def builtin_math_is_nan(x):
        vm.ensure_number(x, "math.is_nan(x)")
        if isinstance(x, int) and not isinstance(x, bool):
            return False
        return _math.isnan(x)

    def builtin_math_is_inf(x):
        vm.ensure_number(x, "math.is_inf(x)")
        if isinstance(x, int) and not isinstance(x, bool):
            return False
        return _math.isinf(x)

    def builtin_math_is_finite(x):
        vm.ensure_number(x, "math.is_finite(x)")
        if isinstance(x, int) and not isinstance(x, bool):
            return True
        return _math.isfinite(x)

    def builtin_math_nan():
        return float('nan')

    def builtin_math_infinity():
        return float('inf')

    def builtin_math_neg_infinity():
        return float('-inf')

    def builtin_math_bit_and(a, b):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_and() expects int, got {vm.builtin_type(a)} as argument 1")
        if not (isinstance(b, int) and not isinstance(b, bool)):
            vm.runtime_error("type", f"bit_and() expects int, got {vm.builtin_type(b)} as argument 2")
        return a & b

    def builtin_math_bit_or(a, b):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_or() expects int, got {vm.builtin_type(a)} as argument 1")
        if not (isinstance(b, int) and not isinstance(b, bool)):
            vm.runtime_error("type", f"bit_or() expects int, got {vm.builtin_type(b)} as argument 2")
        return a | b

    def builtin_math_bit_xor(a, b):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_xor() expects int, got {vm.builtin_type(a)} as argument 1")
        if not (isinstance(b, int) and not isinstance(b, bool)):
            vm.runtime_error("type", f"bit_xor() expects int, got {vm.builtin_type(b)} as argument 2")
        return a ^ b

    def builtin_math_bit_not(a):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_not() expects int, got {vm.builtin_type(a)}")
        return ~a

    def builtin_math_bit_lshift(a, n):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_lshift() expects int, got {vm.builtin_type(a)} as argument 1")
        if not (isinstance(n, int) and not isinstance(n, bool)):
            vm.runtime_error("type", f"bit_lshift() expects int shift amount, got {vm.builtin_type(n)}")
        if n < 0:
            vm.runtime_error("runtime", f"bit_lshift() shift amount must be non-negative, got {n}")
        return a << n

    def builtin_math_bit_rshift(a, n):
        if not (isinstance(a, int) and not isinstance(a, bool)):
            vm.runtime_error("type", f"bit_rshift() expects int, got {vm.builtin_type(a)} as argument 1")
        if not (isinstance(n, int) and not isinstance(n, bool)):
            vm.runtime_error("type", f"bit_rshift() expects int shift amount, got {vm.builtin_type(n)}")
        if n < 0:
            vm.runtime_error("runtime", f"bit_rshift() shift amount must be non-negative, got {n}")
        return a >> n

    registry.add("math_abs", 1, builtin_math_abs)
    registry.add("math_min", 2, builtin_math_min)
    registry.add("math_max", 2, builtin_math_max)
    registry.add("math_floor", 1, builtin_math_floor)
    registry.add("math_ceil", 1, builtin_math_ceil)
    registry.add("math_sqrt", 1, builtin_math_sqrt)
    registry.add("math_log", (1, 2), builtin_math_log)
    registry.add("math_pow", 2, builtin_math_pow)
    registry.add("math_random", 0, builtin_math_random)
    registry.add("math_parse_int", 1, builtin_math_parse_int)
    registry.add("math_to_int", 1, builtin_math_to_int)
    registry.add("math_to_float", 1, builtin_math_to_float)
    registry.add("math_is_int", 1, builtin_math_is_int)
    registry.add("math_is_float", 1, builtin_math_is_float)
    registry.add("math_is_numeric", 1, builtin_math_is_numeric)
    registry.add("type_eq", 2, builtin_type_eq)
    registry.add("math_bit_and", 2, builtin_math_bit_and)
    registry.add("math_bit_or", 2, builtin_math_bit_or)
    registry.add("math_bit_xor", 2, builtin_math_bit_xor)
    registry.add("math_bit_not", 1, builtin_math_bit_not)
    registry.add("math_bit_lshift", 2, builtin_math_bit_lshift)
    registry.add("math_bit_rshift", 2, builtin_math_bit_rshift)
    registry.add("bool_equal", 2, builtin_bool_equal)
    registry.add("math_idiv", 2, builtin_math_idiv)
    registry.add("math_round", 1, builtin_math_round)
    registry.add("math_is_nan", 1, builtin_math_is_nan)
    registry.add("math_is_inf", 1, builtin_math_is_inf)
    registry.add("math_is_finite", 1, builtin_math_is_finite)
    registry.add("math_nan", 0, builtin_math_nan)
    registry.add("math_infinity", 0, builtin_math_infinity)
    registry.add("math_neg_infinity", 0, builtin_math_neg_infinity)
