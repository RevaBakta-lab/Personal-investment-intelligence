"""Target keuangan (Financial Goals)."""
from datetime import date

from database.db import connection, query_df
from services.simulator_service import months_to_target, required_monthly


def list_goals():
    return query_df("SELECT * FROM financial_goals ORDER BY target_amount")


def add_goal(name, target_amount, target_date, monthly_contribution, current_amount,
             expected_return):
    if not name.strip():
        raise ValueError("Nama target wajib diisi.")
    if target_amount <= 0:
        raise ValueError("Target harus lebih dari 0.")
    if min(monthly_contribution, current_amount) < 0:
        raise ValueError("Setoran dan jumlah saat ini tidak boleh negatif.")
    with connection() as conn:
        conn.execute("INSERT INTO financial_goals (name, target_amount, target_date, "
                     "monthly_contribution, current_amount, expected_return) "
                     "VALUES (?, ?, ?, ?, ?, ?)",
                     (name.strip(), target_amount, str(target_date) if target_date else None,
                      monthly_contribution, current_amount, expected_return))


def update_goal_amount(goal_id, current_amount):
    with connection() as conn:
        conn.execute("UPDATE financial_goals SET current_amount = ? WHERE id = ?",
                     (current_amount, goal_id))


def delete_goal(goal_id):
    with connection() as conn:
        conn.execute("DELETE FROM financial_goals WHERE id = ?", (goal_id,))


def goal_progress(goal, today=None):
    """Progres, sisa, estimasi tanggal tercapai, dan setoran bulanan yang dibutuhkan."""
    today = today or date.today()
    target, current = goal["target_amount"], goal["current_amount"]
    months = months_to_target(target, current, goal["monthly_contribution"],
                              goal["expected_return"])
    done_on = None
    if months is not None:
        total = today.year * 12 + today.month - 1 + months
        done_on = date(total // 12, total % 12 + 1, 1)
    needed = None
    if goal.get("target_date"):
        deadline = date.fromisoformat(str(goal["target_date"])[:10])
        left = (deadline.year - today.year) * 12 + deadline.month - today.month
        needed = required_monthly(target, current, goal["expected_return"], left)
    return {"progress_pct": min(100.0, current / target * 100), "remaining": max(0.0, target - current),
            "months_left": months, "estimated_date": done_on, "required_monthly": needed}
