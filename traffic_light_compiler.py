"""
CS4110 – Compiler Construction | Summer 2025
Part 4 + Part 5: Full Compiler Pipeline Simulation
Intersection: Carrefour Warda, Yaoundé, Cameroon
Author: Bilogui

════════════════════════════════════════════════════════════════
  COMPILER PHASES SIMULATED
  ─────────────────────────
  Phase 1 │ LEXER          — Tokenises raw symbol input
  Phase 2 │ PARSER         — Validates syntax via DFA (q0→q5)
  Phase 3 │ SEMANTIC CHECK — Enforces domain rules & durations
  Phase 4 │ CODE GENERATOR — Emits structured "traffic bytecode"
════════════════════════════════════════════════════════════════

Grammar (Regular Language over Σ = {R, P, G, L, Y}):
    cycle   ::= R P G L Y
    program ::= cycle+

DFA States:
    q0 (start)  → R → q1
    q1          → P → q2
    q2          → G → q3
    q3          → L → q4
    q4          → Y → q5
    q5 (accept) → R → q1  (next cycle)
    Any unexpected symbol → qERR (stuck / rejected)
"""

import sys
import time

# ─────────────────────────────────────────────────────────────
# 1. ALPHABET & TOKEN DEFINITIONS
# ─────────────────────────────────────────────────────────────

TOKENS: dict[str, str] = {
    'R': 'RED',
    'P': 'PEDESTRIAN',
    'G': 'GREEN',
    'L': 'LEFT_TURN',
    'Y': 'YELLOW',
}

CYCLE: list[str] = ['R', 'P', 'G', 'L', 'Y']

DURATIONS: dict[str, int] = {
    'R': 45,
    'P': 20,
    'G': 40,
    'L': 15,
    'Y':  5,
}

DESCRIPTIONS: dict[str, str] = {
    'R': 'Vehicles stop',
    'P': 'Pedestrians cross',
    'G': 'Vehicles go',
    'L': 'Left-turn arrow',
    'Y': 'Warning / slow down',
}

# ─────────────────────────────────────────────────────────────
# 2. DFA DEFINITION
# ─────────────────────────────────────────────────────────────
# States: q0=idle, q1–q5=within cycle, qERR=stuck
# q5 is both accept AND loops back to q1 on next R

DFA_STATES = ['q0', 'q1', 'q2', 'q3', 'q4', 'q5', 'qERR']

DFA_DELTA: dict[str, dict[str, str]] = {
    'q0':   {'R': 'q1',   'P': 'qERR', 'G': 'qERR', 'L': 'qERR', 'Y': 'qERR'},
    'q1':   {'R': 'qERR', 'P': 'q2',   'G': 'qERR', 'L': 'qERR', 'Y': 'qERR'},
    'q2':   {'R': 'qERR', 'P': 'qERR', 'G': 'q3',   'L': 'qERR', 'Y': 'qERR'},
    'q3':   {'R': 'qERR', 'P': 'qERR', 'G': 'qERR', 'L': 'q4',   'Y': 'qERR'},
    'q4':   {'R': 'qERR', 'P': 'qERR', 'G': 'qERR', 'L': 'qERR', 'Y': 'q5'},
    'q5':   {'R': 'q1',   'P': 'qERR', 'G': 'qERR', 'L': 'qERR', 'Y': 'qERR'},
    'qERR': {'R': 'qERR', 'P': 'qERR', 'G': 'qERR', 'L': 'qERR', 'Y': 'qERR'},
}

DFA_ACCEPT = {'q5'}

# ─────────────────────────────────────────────────────────────
# 3. ANSI COLOURS
# ─────────────────────────────────────────────────────────────

C = {
    'RED':    '\033[91m',
    'GRN':    '\033[92m',
    'YEL':    '\033[93m',
    'BLU':    '\033[94m',
    'CYN':    '\033[96m',
    'MAG':    '\033[95m',
    'WHT':    '\033[97m',
    'DIM':    '\033[2m',
    'BOLD':   '\033[1m',
    'UND':    '\033[4m',
    'RESET':  '\033[0m',
}

TOKEN_COLOUR: dict[str, str] = {
    'RED':        C['RED'],
    'PEDESTRIAN': C['BLU'],
    'GREEN':      C['GRN'],
    'LEFT_TURN':  C['CYN'],
    'YELLOW':     C['YEL'],
}

def col(key: str, text: str) -> str:
    return f"{C.get(key, '')}{text}{C['RESET']}"

def tok_col(token_name: str, text: str) -> str:
    return f"{TOKEN_COLOUR.get(token_name, '')}{text}{C['RESET']}"

def sep(char: str = '─', width: int = 70) -> None:
    print(col('DIM', char * width))

def phase_banner(num: int, title: str) -> None:
    print()
    sep('─')
    print(f"  {col('BOLD', col('MAG', f'PHASE {num}'))}  {col('BOLD', title)}")
    sep('─')

# ─────────────────────────────────────────────────────────────
# 4. PHASE 1 — LEXER
# ─────────────────────────────────────────────────────────────

class LexError(Exception):
    pass

class Token:
    def __init__(self, symbol: str, name: str, position: int):
        self.symbol   = symbol
        self.name     = name
        self.position = position

    def __repr__(self) -> str:
        return f"Token({self.symbol!r}, {self.name!r}, pos={self.position})"

def lex(raw: str) -> list[Token]:
    """
    Phase 1: Scan input character by character.
    Produces a list of Token objects or raises LexError.
    """
    tokens: list[Token] = []
    pos = 0
    for ch in raw.upper():
        if ch in (' ', '\t', '\n', ','):
            pos += 1
            continue
        if ch not in TOKENS:
            raise LexError(
                f"Lexical error at position {pos+1}: "
                f"unknown symbol '{ch}' — not in Σ = {{R, P, G, L, Y}}"
            )
        tokens.append(Token(ch, TOKENS[ch], pos + 1))
        pos += 1
    return tokens

# ─────────────────────────────────────────────────────────────
# 5. PHASE 2 — PARSER / DFA SIMULATOR
# ─────────────────────────────────────────────────────────────

class ParseError(Exception):
    pass

class DFAResult:
    def __init__(self):
        self.trace: list[tuple[str, str, str]] = []  # (state_before, symbol, state_after)
        self.errors: list[str] = []
        self.accepted: bool = False
        self.cycles_completed: int = 0
        self.final_state: str = 'q0'

def parse(tokens: list[Token]) -> DFAResult:
    """
    Phase 2: Feed token stream into DFA.
    Records full state trace for display.
    """
    result = DFAResult()

    if not tokens:
        result.errors.append("Syntax error: empty token stream — program requires at least one cycle R P G L Y.")
        return result

    state = 'q0'
    cycle_num = 1

    for tok in tokens:
        sym = tok.symbol
        next_state = DFA_DELTA[state][sym]
        result.trace.append((state, sym, next_state))

        if next_state == 'qERR':
            expected = _expected_in(state)
            result.errors.append(
                f"Syntax error at position {tok.position} (token {tok.name}): "
                f"unexpected '{sym}' in state {state}. "
                f"Expected: {expected}."
            )
        else:
            if next_state == 'q5':
                cycle_num += 1
                result.cycles_completed += 1

        state = next_state

    result.final_state = state

    # Check end state
    if state in DFA_ACCEPT:
        if not result.errors:
            result.accepted = True
    else:
        if state == 'qERR':
            if not result.errors:
                result.errors.append("Syntax error: DFA reached error state qERR.")
        else:
            # Incomplete cycle
            step_names = [TOKENS[s] for s in CYCLE]
            step_idx   = DFA_STATES.index(state)  # q1=1, q2=2 …
            done   = CYCLE[:step_idx - 1] if step_idx > 1 else []
            needed = CYCLE[step_idx - 1:] if step_idx > 0 else CYCLE
            result.errors.append(
                f"Syntax error: incomplete cycle — DFA ended in state {state}. "
                f"Received {done}, still need {needed} to complete the cycle."
            )

    return result

def _expected_in(state: str) -> str:
    expected = [sym for sym, nxt in DFA_DELTA[state].items() if nxt != 'qERR']
    if not expected:
        return 'nothing (error state)'
    return ', '.join(f"'{s}'" for s in expected)

# ─────────────────────────────────────────────────────────────
# 6. PHASE 3 — SEMANTIC ANALYSER
# ─────────────────────────────────────────────────────────────

class SemanticWarning:
    def __init__(self, msg: str):
        self.msg = msg

def semantic_check(tokens: list[Token], dfa: DFAResult) -> list[SemanticWarning]:
    """
    Phase 3: Domain-level checks beyond syntax.
    Only runs on syntactically valid programs.
    """
    warnings: list[SemanticWarning] = []

    if not dfa.accepted:
        return warnings   # pointless to check semantics on broken code

    total = sum(DURATIONS[t.symbol] for t in tokens)
    cycle_duration = sum(DURATIONS.values())  # 125s per cycle

    if dfa.cycles_completed == 0:
        warnings.append(SemanticWarning("No complete cycle found — this is a no-op program."))

    if total > 600:
        warnings.append(SemanticWarning(
            f"Total sequence duration is {total}s ({total//60}m {total%60}s) — "
            f"consider whether this is intentional."
        ))

    if dfa.cycles_completed > 10:
        warnings.append(SemanticWarning(
            f"{dfa.cycles_completed} consecutive cycles ({total}s total) — unusually long program."
        ))

    return warnings

# ─────────────────────────────────────────────────────────────
# 7. PHASE 4 — CODE GENERATOR
# ─────────────────────────────────────────────────────────────

def generate_code(tokens: list[Token], cycles: int) -> list[str]:
    """
    Phase 4: Emit structured 'traffic bytecode' instructions.
    Each instruction: PHASE <name> DURATION <Xs> ; # description
    """
    lines: list[str] = []
    lines.append("; ── Carrefour Warda Traffic Bytecode ──────────────")
    lines.append(f"; Cycles : {cycles}")
    lines.append(f"; Tokens : {len(tokens)}")
    lines.append(f"; Total  : {sum(DURATIONS[t.symbol] for t in tokens)}s")
    lines.append(";")
    cycle_n = 1
    step = 0
    for tok in tokens:
        if step == 0:
            lines.append(f"; ── Cycle {cycle_n} ──")
        lines.append(
            f"  PHASE {tok.name:<12} DURATION {DURATIONS[tok.symbol]:>3}s"
            f"  ; {DESCRIPTIONS[tok.symbol]}"
        )
        step += 1
        if step == 5:
            step = 0
            cycle_n += 1
    lines.append(";")
    lines.append("; ── END ───────────────────────────────────────────")
    return lines

# ─────────────────────────────────────────────────────────────
# 8. DISPLAY HELPERS
# ─────────────────────────────────────────────────────────────

def display_tokens(tokens: list[Token]) -> None:
    parts = []
    for t in tokens:
        badge = tok_col(t.name, f" {t.symbol} ")
        parts.append(f"{badge}")
    print("  Stream : " + "  →  ".join(parts))
    print()
    # Table
    print(f"  {'Pos':>4}  {'Sym':<4}  {'Token':<14}  {'Duration':>9}  Description")
    sep('·', 60)
    for t in tokens:
        sym_str = tok_col(t.name, t.symbol)
        print(f"  {t.position:>4}  {sym_str:<4}  {t.name:<14}  {DURATIONS[t.symbol]:>6}s     {DESCRIPTIONS[t.symbol]}")

def display_dfa_trace(result: DFAResult) -> None:
    print(f"  {'Step':>4}  {'From':<6}  {'Input':<6}  {'To':<6}  Status")
    sep('·', 55)
    for i, (frm, sym, to) in enumerate(result.trace, 1):
        status = col('GRN', '✓ OK   ') if to != 'qERR' else col('RED', '✗ ERROR')
        to_str = col('RED', to) if to == 'qERR' else col('GRN', to)
        frm_str = col('RED', frm) if frm == 'qERR' else frm
        print(f"  {i:>4}  {frm_str:<6}  {sym:<6}  {to_str:<6}  {status}")

    verdict = col('GRN', f"ACCEPTED  (final state: {result.final_state})") \
        if result.accepted else col('RED', f"REJECTED  (final state: {result.final_state})")
    print()
    print(f"  DFA verdict : {verdict}")

def display_codegen(lines: list[str]) -> None:
    for line in lines:
        if line.startswith(';'):
            print(col('DIM', "  " + line))
        else:
            # colour the phase name
            parts = line.split()
            if len(parts) >= 2:
                phase_name = parts[1]
                coloured = tok_col(phase_name, phase_name)
                line = line.replace(phase_name, coloured, 1)
            print("  " + line)

# ─────────────────────────────────────────────────────────────
# 9. FULL PIPELINE — run all 4 phases on one input
# ─────────────────────────────────────────────────────────────

def compile_sequence(raw: str, show_phases: bool = True) -> bool:
    """
    Run the full compiler pipeline. Returns True if accepted.
    """
    raw = raw.strip()
    if not raw:
        print(col('YEL', "  (empty input — skipped)"))
        return False

    # ── Phase 1: Lex ──────────────────────────────────────────
    if show_phases:
        phase_banner(1, "LEXER  —  Tokenisation")

    try:
        tokens = lex(raw)
    except LexError as e:
        print(f"\n  {col('RED', '✗ LEX ERROR')}: {e}")
        print(f"\n  {col('RED', 'COMPILATION FAILED')} at Phase 1.")
        return False

    if show_phases:
        display_tokens(tokens)

    # ── Phase 2: Parse / DFA ──────────────────────────────────
    if show_phases:
        phase_banner(2, "PARSER  —  DFA Simulation")

    dfa = parse(tokens)

    if show_phases:
        display_dfa_trace(dfa)

    # ── Phase 3: Semantic ─────────────────────────────────────
    if show_phases:
        phase_banner(3, "SEMANTIC ANALYSER")

    warnings = semantic_check(tokens, dfa)

    if show_phases:
        if not dfa.accepted:
            print(f"  {col('DIM', 'Skipped — program has syntax errors.')}")
        elif warnings:
            for w in warnings:
                print(f"  {col('YEL', '⚠ Warning')}: {w.msg}")
        else:
            print(f"  {col('GRN', '✓ No semantic issues found.')}")

    # ── Phase 4: Code Gen ─────────────────────────────────────
    if show_phases:
        phase_banner(4, "CODE GENERATOR  —  Traffic Bytecode")

    if dfa.accepted:
        code = generate_code(tokens, dfa.cycles_completed)
        if show_phases:
            display_codegen(code)
    else:
        if show_phases:
            print(f"  {col('DIM', 'Skipped — cannot generate code for invalid program.')}")

    # ── Final verdict ─────────────────────────────────────────
    print()
    sep('═')
    if dfa.accepted:
        total = sum(DURATIONS[t.symbol] for t in tokens)
        print(
            f"  {col('GRN', col('BOLD', '✓  ACCEPTED'))}  "
            f"│  {dfa.cycles_completed} cycle(s)  "
            f"│  {len(tokens)} tokens  "
            f"│  {total}s total duration"
        )
    else:
        print(f"  {col('RED', col('BOLD', '✗  REJECTED'))}")
        for e in dfa.errors:
            print(f"    {col('RED', '•')} {e}")
    sep('═')

    return dfa.accepted

# ─────────────────────────────────────────────────────────────
# 10. BUILT-IN TEST SUITE
# ─────────────────────────────────────────────────────────────

TESTS: list[tuple[str, str, bool]] = [
    ("TC-01  Single complete cycle",
     "R P G L Y",
     True),
    ("TC-02  Two consecutive complete cycles",
     "R P G L Y R P G L Y",
     True),
    ("TC-03  Three consecutive complete cycles",
     "R P G L Y R P G L Y R P G L Y",
     True),
    ("TC-04  Pedestrian phase missing  (R → G directly)",
     "R G L Y",
     False),
    ("TC-05  Incomplete cycle  (cut off after L)",
     "R P G L",
     False),
    ("TC-06  Unknown symbol Z  (lex error)",
     "R P G L Y Z",
     False),
    ("TC-07  Completely wrong order",
     "G R L P Y",
     False),
]

def run_builtin_tests() -> None:
    header = "  CS4110 | Compiler Construction — Full Pipeline Test Suite"
    print()
    sep('═')
    print(col('BOLD', header))
    print(col('DIM',  "  Intersection: Carrefour Warda, Yaoundé, Cameroon"))
    sep('═')

    passed = 0
    for label, sequence, expect_valid in TESTS:
        sep()
        tag = col('GRN', '✓ VALID  ') if expect_valid else col('RED', '✗ INVALID')
        print(f"  {tag}  {col('BOLD', label)}")
        print(f"  Input  : {col('BOLD', sequence)}\n")

        try:
            tokens = lex(sequence)
        except LexError as e:
            print(f"  {col('RED', 'LEX ERROR')}: {e}")
            outcome_ok = not expect_valid
            r = col('GRN', 'PASS') if outcome_ok else col('RED', 'FAIL')
            print(f"  Result : {r}")
            if outcome_ok:
                passed += 1
            print()
            continue

        dfa = parse(tokens)
        total = sum(DURATIONS[t.symbol] for t in tokens) if tokens else 0

        # Token stream (compact)
        parts = [tok_col(t.name, t.symbol) for t in tokens]
        print("  Tokens : " + " → ".join(parts))
        print(f"  Cycles : {dfa.cycles_completed}   │   Duration: {total}s")

        # DFA trace (compact)
        trace_str = " ".join(
            f"{frm}─{sym}→{col('RED',to) if to=='qERR' else to}"
            for frm, sym, to in dfa.trace
        )
        print(f"  DFA    : {col('DIM', trace_str)}")
        print(f"  State  : {col('RED', dfa.final_state) if dfa.final_state not in DFA_ACCEPT and dfa.final_state != 'q0' else dfa.final_state}")

        if dfa.errors:
            for e in dfa.errors:
                print(f"  {col('RED', '•')} {e}")

        verdict = col('GRN', 'ACCEPTED') if dfa.accepted else col('RED', 'REJECTED')
        print(f"  Verdict: {verdict}")

        outcome_ok = dfa.accepted == expect_valid
        r = col('GRN', 'PASS') if outcome_ok else col('RED', 'FAIL')
        print(f"  Result : {r}")
        if outcome_ok:
            passed += 1
        print()

    sep('═')
    score_col = 'GRN' if passed == len(TESTS) else ('YEL' if passed >= len(TESTS)//2 else 'RED')
    print(f"  {col(score_col, col('BOLD', f'Score: {passed}/{len(TESTS)} tests passed'))}")
    sep('═')
    print()

# ─────────────────────────────────────────────────────────────
# 11. INTERACTIVE MODE
# ─────────────────────────────────────────────────────────────

def interactive_mode() -> None:
    print()
    sep('═')
    print(col('BOLD', "  Carrefour Warda  —  Interactive Compiler"))
    print(col('DIM',  "  Enter a sequence of symbols: R  P  G  L  Y"))
    print(col('DIM',  "  Commands: 'dfa' show DFA table  |  'help'  |  'quit'"))
    sep('═')
    print()

    while True:
        try:
            raw = input(col('MAG', "  compile > ")).strip()
        except (EOFError, KeyboardInterrupt):
            print(col('DIM', "\n  Goodbye."))
            break

        if not raw:
            continue

        if raw.lower() in ('quit', 'exit', 'q'):
            print(col('DIM', "  Goodbye."))
            break

        if raw.lower() == 'dfa':
            _print_dfa_table()
            continue

        if raw.lower() == 'help':
            _print_help()
            continue

        compile_sequence(raw, show_phases=True)
        print()

def _print_dfa_table() -> None:
    print()
    sep()
    print(col('BOLD', "  DFA Transition Table  —  δ(state, input)"))
    sep('·', 55)
    header = f"  {'State':<8}" + "".join(f"  {s:<6}" for s in CYCLE)
    print(col('BOLD', header))
    sep('·', 55)
    for state in DFA_STATES:
        row = f"  {state:<8}"
        for sym in CYCLE:
            nxt = DFA_DELTA[state][sym]
            cell = col('RED', f"{nxt:<6}") if nxt == 'qERR' else col('GRN', f"{nxt:<6}")
            row += f"  {cell}"
        acc = col('GRN', ' ← ACCEPT') if state in DFA_ACCEPT else ''
        print(row + acc)
    sep()
    print(col('DIM', "  Start state: q0   |   Accept state(s): q5"))
    print()

def _print_help() -> None:
    print()
    print(col('BOLD', "  Valid symbols (Σ):"))
    for sym in CYCLE:
        print(f"    {tok_col(TOKENS[sym], sym)}  {TOKENS[sym]:<14}  {DURATIONS[sym]:>3}s  — {DESCRIPTIONS[sym]}")
    print()
    print(col('BOLD', "  Example inputs:"))
    print(col('DIM',  "    R P G L Y            → one cycle (valid)"))
    print(col('DIM',  "    R P G L Y R P G L Y  → two cycles (valid)"))
    print(col('DIM',  "    R G L Y              → missing P (invalid)"))
    print(col('DIM',  "    R P G L Y Z          → unknown symbol Z (lex error)"))
    print()

# ─────────────────────────────────────────────────────────────
# 12. FILE MODE
# ─────────────────────────────────────────────────────────────

def file_mode(path: str) -> None:
    print(col('BOLD', f"\n  Reading sequences from: {path}\n"))
    try:
        with open(path) as f:
            lines = [ln.strip() for ln in f if ln.strip() and not ln.startswith('#')]
    except FileNotFoundError:
        print(f"  {col('RED', 'ERROR')}: File not found: {path}")
        sys.exit(1)

    for i, line in enumerate(lines, 1):
        sep()
        print(f"  Line {i}: {col('BOLD', line)}")
        compile_sequence(line, show_phases=False)
        # compact output already printed by compile_sequence
    sep()

# ─────────────────────────────────────────────────────────────
# 13. ENTRY POINT
# ─────────────────────────────────────────────────────────────

def main() -> None:
    args = sys.argv[1:]

    if not args:
        run_builtin_tests()
        interactive_mode()

    elif args[0] in ('-t', '--tests'):
        run_builtin_tests()

    elif args[0] in ('-i', '--interactive'):
        interactive_mode()

    elif args[0] in ('-c', '--compile') and len(args) >= 2:
        sequence = ' '.join(args[1:])
        compile_sequence(sequence, show_phases=True)

    elif args[0] in ('-f', '--file') and len(args) == 2:
        file_mode(args[1])

    elif args[0] in ('-d', '--dfa'):
        _print_dfa_table()

    else:
        print(col('BOLD', "\n  Usage:"))
        print("    python traffic_light_compiler.py                     # tests + interactive")
        print("    python traffic_light_compiler.py -t                  # built-in tests only")
        print("    python traffic_light_compiler.py -i                  # interactive mode")
        print("    python traffic_light_compiler.py -c R P G L Y        # compile one sequence")
        print("    python traffic_light_compiler.py -f sequences.txt    # compile from file")
        print("    python traffic_light_compiler.py -d                  # show DFA table")
        print()
        sys.exit(1)


if __name__ == '__main__':
    main()
