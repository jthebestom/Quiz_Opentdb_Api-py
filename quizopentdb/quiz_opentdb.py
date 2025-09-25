#!/usr/bin/env python3
"""
CLI Quiz Game (True/False) with OpenTDB
Author: Joshua

Features:
- Fetches True/False questions from OpenTDB
- Player answers with 'y' (yes/true) or 'n' (no/false)
- Keeps score and shows results at the end
- Supports difficulty & category selection
- Auto-verifies math equations (robust & safe)
- Tracks total time spent per round
- Includes replay option
"""

import requests
import html
import re
import time
import ast
import operator as op
import math

BASE_URL = "https://opentdb.com/api.php"

# Verified OpenTDB category IDs (as of stable API)
CATEGORIES = {
    "1": ("General Knowledge", 9),
    "2": ("Science & Nature", 17),
    "3": ("Entertainment (Film)", 11),
    "4": ("Mathematics", 19),
    "5": ("Politics", 24),
    "6": ("Anime & Manga", 31),
    "7": ("Celebrities", 26),
    "8": ("History", 23),
    "9": ("Mythology", 20),
    "10": ("Vehicles", 28),
    "11": ("Sports", 21),
    "12": ("Random", None),
}

# Safe operators for AST-based evaluation
_ALLOWED_OPS = {
    ast.Add: op.add,
    ast.Sub: op.sub,
    ast.Mult: op.mul,
    ast.Div: op.truediv,
    ast.Pow: op.pow,
    ast.Mod: op.mod,
    ast.FloorDiv: op.floordiv,
}
_allowed_unary = {ast.UAdd: +1, ast.USub: -1}

def safe_eval(expr: str):
    """
    Safely evaluate a numeric expression using ast.
    Supports + - * / ** % // and parentheses, integers and floats.
    Raises ValueError on anything else.
    """
    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.BinOp):
            op_type = type(node.op)
            if op_type not in _ALLOWED_OPS:
                raise ValueError("unsupported operator")
            left = _eval(node.left)
            right = _eval(node.right)
            return _ALLOWED_OPS[op_type](left, right)
        if isinstance(node, ast.UnaryOp):
            if type(node.op) not in _allowed_unary:
                raise ValueError("unsupported unary op")
            val = _eval(node.operand)
            return _allowed_unary[type(node.op)] * val
        if isinstance(node, ast.Num):  # Python <3.8
            return node.n
        if isinstance(node, ast.Constant):  # Python 3.8+
            if isinstance(node.value, (int, float)):
                return node.value
            raise ValueError("unsupported constant type")
        raise ValueError("unsupported expression element")

    parsed = ast.parse(expr, mode="eval")
    return _eval(parsed)

def clean_math_side(s: str) -> str:
    """
    Clean an expression side:
    - unescape html entities
    - replace unicode operators with ascii
    - replace 'x' used BETWEEN digits with '*' (to avoid changing letters)
    - remove thousands separators (commas)
    - strip any non-safe characters (keep digits, operators, parentheses, dots, spaces)
    """
    s = html.unescape(s)
    s = s.replace("\u00D7", "*")  # ×
    s = s.replace("×", "*").replace("⋅", "*")
    s = s.replace("\u2217", "*")  # ∗
    s = s.replace("\u2212", "-")  # −
    # Replace 'x' only when it's between digits (e.g. "2 x 3" or "2x3")
    s = re.sub(r'(?<=\d)\s*[xX]\s*(?=\d)', '*', s)
    # Remove commas (thousands separators) and thin spaces
    s = s.replace(",", "").replace("\u202F", "").replace("\u00A0", "")
    # Keep only numbers, operators, parentheses, decimal point and spaces
    s = re.sub(r'[^0-9+\-*/().% ]', '', s)
    return s.strip()

def check_math_question(text: str):
    """
    Detect and verify math/equality statements.
    Returns True or False when checkable, else None.
    """
    text_unescaped = html.unescape(text)

    # We only attempt math checks if there's an obvious equality marker
    if "=" in text_unescaped or re.search(r'\b(is|equals|=)\b', text_unescaped, flags=re.I):
        # Prefer splitting on '=' if present
        if "=" in text_unescaped:
            parts = text_unescaped.split("=", 1)
        else:
            # split on words like ' is ' or ' equals '
            m = re.search(r'\b(is|equals)\b', text_unescaped, flags=re.I)
            if not m:
                return None
            parts = [text_unescaped[:m.start()], text_unescaped[m.end():]]

        left_raw, right_raw = parts[0].strip(), parts[1].strip()
        left_clean = clean_math_side(left_raw)
        right_clean = clean_math_side(right_raw)

        if not left_clean or not right_clean:
            return None

        try:
            left_val = safe_eval(left_clean)
            right_val = safe_eval(right_clean)
            # compare ints exactly; for floats use isclose
            if isinstance(left_val, (int,)) and isinstance(right_val, (int,)):
                return left_val == right_val
            else:
                return math.isclose(float(left_val), float(right_val), rel_tol=1e-9, abs_tol=1e-9)
        except Exception:
            return None
    return None

def get_questions(difficulty=None, category=None, amount=10):
    """Fetch True/False questions from OpenTDB with optional difficulty/category."""
    params = {"amount": amount, "type": "boolean"}
    if difficulty and difficulty in ("easy", "medium", "hard"):
        params["difficulty"] = difficulty
    if category:
        params["category"] = category
    response = requests.get(BASE_URL, params=params, timeout=10)
    data = response.json()
    results = data.get("results", [])
    # If there are 0 results (possible for strict category+difficulty), try a fallback:
    if not results and category:
        # try without difficulty/category for fallback
        fallback = requests.get(BASE_URL, params={"amount": amount, "type": "boolean"}, timeout=10).json()
        return fallback.get("results", [])
    return results

def play_quiz():
    print("\n🎯 Welcome to the Trivia Quiz (True/False)!")
    print("Answer with 'y' for True and 'n' for False.\n")

    # Choose difficulty
    print("Select difficulty:")
    print("1. Easy\n2. Medium\n3. Hard\n4. Random")
    choice = input("Enter 1-4: ").strip()
    difficulty_map = {"1": "easy", "2": "medium", "3": "hard", "4": None}
    difficulty = difficulty_map.get(choice, None)

    # Choose category
    print("\nSelect category:")
    for key, (name, _) in CATEGORIES.items():
        print(f"{key}. {name}")
    cat_choice = input("Enter 1-12: ").strip()
    category_id = CATEGORIES.get(cat_choice, (None, None))[1]

    # Fetch questions
    start_time = time.time()
    questions = get_questions(difficulty=difficulty, category=category_id, amount=10)
    if not questions:
        print("⚠️ Could not fetch questions for that selection — using random questions instead.")
        questions = get_questions(amount=10)
    score = 0

    for idx, q in enumerate(questions, 1):
        question_text = html.unescape(q["question"])
        api_answer = q["correct_answer"].lower()

        # Auto-check if it's math
        math_check = check_math_question(question_text)
        if math_check is not None:
            correct_answer = "true" if math_check else "false"
        else:
            correct_answer = api_answer

        # Show question
        print(f"\nQ{idx}: {question_text}")
        user_input = input("Your answer (y/n): ").strip().lower()
        while user_input not in ("y", "n"):
            user_input = input("Please enter 'y' or 'n': ").strip().lower()
        user_answer = "true" if user_input == "y" else "false"

        if user_answer == correct_answer:
            print("✅ Correct!")
            score += 1
        else:
            print(f"❌ Wrong! Correct answer was: {correct_answer.capitalize()}")

    # End time
    elapsed = round(time.time() - start_time, 2)
    avg = round(elapsed / max(1, len(questions)), 2)

    print("\n🏁 Quiz finished!")
    print(f"Your score: {score}/{len(questions)}")
    print(f"⏱ Time taken: {elapsed} seconds (avg {avg}s per question)")

def main():
    while True:
        play_quiz()
        again = input("\n🔄 Do you want to play again? (y/n): ").strip().lower()
        if again != "y":
            print("\n👋 Thanks for playing! Goodbye!")
            break

if __name__ == "__main__":
    main()
