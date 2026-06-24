from app.models.expense import Expense, RecurringExpense
from app.repositories.base import BaseRepository

class ExpenseRepository(BaseRepository):
    model = Expense


class RecurringExpenseRepository(BaseRepository):
    model = RecurringExpense

    def list_active_pending_expenses(self, reference_date):
        """Finds all active recurring expense schedules that are due for generation."""
        return self.session.query(RecurringExpense).filter(
            RecurringExpense.tenant_id == self.tenant_id,
            RecurringExpense.status == "active",
            RecurringExpense.next_expense_date <= reference_date
        ).all()
